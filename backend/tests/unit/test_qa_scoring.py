"""#13：用 QA 手算表回归真实评分模块。无后端工程时仍可单独跑手算测试。"""

import json
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BACKEND = (ROOT / "backend/runner/scoring.py").is_file()
if BACKEND:
    from backend.evaluation.retrieval import evaluate_retrieval
    from backend.runner.scoring import evaluate, summarize


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


SNAPSHOTS = ROOT / "docs/collaboration/snapshots"


@unittest.skipUnless(SNAPSHOTS.is_dir(), "需先集成 #20 归档的首题快照")
class Q5SnapshotTests(unittest.TestCase):
    def test_child_rankings(self):
        """仅检验 T7-1 建议参考集，不推断 T7-2 实际收到的正文。"""
        q5 = load(SNAPSHOTS / "t7-1-q5-three-mode-retrieve-2026-12-28.json")
        health = load(SNAPSHOTS / "t7-1-11docs-version-health-2026-12-28.json")
        self.assertEqual((q5["kb_alias"], q5["query"], q5["top_k"]), ("it", "整机质保期是多久？", 3))
        self.assertEqual(q5["phase"], "post_rebuild")
        self.assertEqual(q5["snapshot_at"], health["snapshot_at"])
        kb = next(k for k in health["kbs"] if k["kb_alias"] == "it")
        self.assertEqual(kb["kb_id"], q5["kb_id"])
        self.assertTrue(kb["index_health"]["healthy"])
        docs = {d["doc_id"]: d for d in health["documents"] if d["kb_id"] == kb["kb_id"]}
        refs = q5["reference_chunk_ids"]
        self.assertEqual(len(refs), 2)
        self.assertEqual(len(set(refs)), 2)
        self.assertCountEqual([r["mode"] for r in q5["runs"]], ["bm25", "hybrid", "vector"])
        self.assertEqual(len({r["request_id"] for r in q5["runs"]}), 3)
        for run in q5["runs"]:
            with self.subTest(mode=run["mode"]):
                hits = run["hits"]
                self.assertEqual([h["rank"] for h in hits], [1, 2, 3])
                for hit in hits:
                    doc = docs[hit["doc_id"]]
                    self.assertEqual((hit["generation"], hit["source"]), (doc["active"], doc["name"]))
                    self.assertEqual(hit["chunk_id"] in refs, hit["evidence"] == "direct")
                bm25 = run["mode"] == "bm25"
                self.assertEqual(hits[2]["evidence"], "direct" if bm25 else "parent_only")
                ranking = [h["chunk_id"] for h in hits]
                direct = [h["rank"] for h in hits if h["chunk_id"] in refs]
                self.assertEqual(direct, [1, 3] if bm25 else [1])
                if BACKEND:
                    score = evaluate_retrieval(refs, ranking, q5["top_k"])
                    self.assertEqual(score.status, "valid")
                    self.assertAlmostEqual(score.recall, len(direct) / 2)
                    self.assertAlmostEqual(score.precision, len(direct) / 3)


@unittest.skipUnless(BACKEND, "需在含 #18 评分模块的集成目录运行")
class ScoringRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load(Path(__file__).with_name("retrieval_cases.json"))
        cls.questions = {"Q1": load(ROOT / "examples/evaluation/case.json"), **cls.data["questions"]}
        cls.rows = {r["id"]: r for r in cls.data["retrieval"]}

    def actual(self, key):
        row = self.rows[key]
        q = self.questions[row["question"]]
        scenario = {"positive": "single_hop", "expected_refusal": "refusal",
                    "multi_hop": "multi_hop"}[q["scenario"]]
        version = self.data["index_version"]
        case = dict(q, case_id=key, scenario=scenario, index_version=version)
        response = dict(row["response"], case_id=key, request_id="qa-" + key,
                        index_version=version, ranking_stage=self.data["ranking_stage"])
        return {"case": case, "response": response, "scores": evaluate(case, response, row["k"], None)}

    def test_retrieval(self):
        for key, row in self.rows.items():
            with self.subTest(case=key):
                item = self.actual(key)
                case, response = item["case"], item["response"]
                result = evaluate_retrieval(
                    case["reference_chunk_ids"], response.get("ranked_chunk_ids"), row["k"],
                    expected_refusal=case["scenario"] == "refusal",
                )
                expected = row["expected"]
                self.assertEqual(result.status, expected["status"])
                for metric in ("recall", "precision"):
                    score = item["scores"][metric]
                    self.assertEqual(score["status"], expected["status"])
                    self.assertEqual(score["value"], getattr(result, metric))
                    if expected[metric] is None:
                        self.assertIsNone(score["value"])
                    else:
                        self.assertAlmostEqual(score["value"], float(Fraction(expected[metric])))

    def test_intent_and_case_sensitive_ids(self):
        result = evaluate_retrieval(["A"], ["a"], 3)
        self.assertEqual((result.status, result.hits, result.recall, result.precision),
                         ("valid", (), 0, 0))
        for refs, refusal in (([], False), (["A"], True)):
            with self.assertRaises(ValueError):
                evaluate_retrieval(refs, [], 3, expected_refusal=refusal)

    def check_metric(self, result, mean, **counts):
        for field in ("valid", "zero", "not_applicable", "missing", "failed", "not_run"):
            self.assertEqual(result[field], counts.get(field, 0), field)
        if mean is None:
            self.assertIsNone(result["mean"])
        else:
            self.assertAlmostEqual(result["mean"], float(Fraction(mean)))

    def test_s01_to_s05(self):
        for group in self.data["summaries"]:
            with self.subTest(case=group["id"]):
                summary = summarize([self.actual(key) for key in group["rows"]])
                expected = group["expected"]
                for metric in ("recall", "precision"):
                    self.check_metric(summary[metric], expected[metric], valid=expected["valid"],
                                      zero=expected["zero"], missing=expected["missing"],
                                      not_applicable=expected["not_applicable"])

    def test_s06_independent_denominators(self):
        # 两条评分记录仅在生成指标上不同，不调用真实裁判。
        first, second = self.actual("R01"), self.actual("R01")
        second["scores"]["faithfulness"] = {"status": "failed", "value": None, "reason": "timeout"}
        second["scores"]["relevancy"] = {"status": "valid", "value": 1, "reason": None}
        summary = summarize([first, second])
        self.check_metric(summary["recall"], "1/2", valid=2)
        self.check_metric(summary["precision"], "1/3", valid=2)
        self.check_metric(summary["faithfulness"], None, failed=1, not_run=1)
        self.check_metric(summary["relevancy"], 1, valid=1, not_run=1)

    def test_s07_s08_failure_and_zero(self):
        failed = {"scores": evaluate({}, None, 3, "missing_fixture")}
        for key, rows, mean, counts in (
            ("S07", [failed, failed], None, {"failed": 2}),
            ("S08", [failed, self.actual("R08")], 0, {"failed": 1, "valid": 1, "zero": 1}),
        ):
            with self.subTest(case=key):
                result = summarize(rows)
                for metric in ("recall", "precision"):
                    self.check_metric(result[metric], mean, **counts)
                for metric in ("faithfulness", "relevancy"):
                    self.check_metric(result[metric], None, not_run=2)

    def test_s07_s08_judge_failure_and_zero(self):
        # 区分裁判本身失败和问答失败导致裁判未运行。
        for key, status, value in (("S07", "failed", None), ("S08", "valid", 0)):
            with self.subTest(case=key):
                first, second = self.actual("R01"), self.actual("R02")
                for metric in ("faithfulness", "relevancy"):
                    first["scores"][metric] = {"status": "failed", "value": None, "reason": "timeout"}
                    second["scores"][metric] = {"status": status, "value": value}
                summary = summarize([first, second])
                self.check_metric(summary["recall"], "3/4", valid=2)
                self.check_metric(summary["precision"], "1/3", valid=2)
                for metric in ("faithfulness", "relevancy"):
                    if status == "failed":
                        self.check_metric(summary[metric], None, failed=2)
                    else:
                        self.check_metric(summary[metric], 0, failed=1, valid=1, zero=1)
