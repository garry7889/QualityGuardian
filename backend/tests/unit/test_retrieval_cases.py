"""独立复核 #13 的合成数据和手算表，不依赖或替代后端实现。"""

import json
import unittest
from collections import Counter
from fractions import Fraction
from pathlib import Path


HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parents[2] / "examples"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_by_hand(question, response, k):
    """逐个检查参考块首次出现的名次，避免重复命中或从第 k 位后补位。"""
    gold = set(question["reference_chunk_ids"])
    if not gold:
        if question["scenario"] != "expected_refusal":
            raise ValueError("可答题的参考集不能为空")
        return "not_applicable", None, None
    if "ranked_chunk_ids" not in response:
        return "missing", None, None

    ranking = response["ranked_chunk_ids"]
    hits = sum(block in ranking and ranking.index(block) < k for block in gold)
    return "valid", Fraction(hits, len(gold)), Fraction(hits, k)


class RetrievalCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read_json(HERE / "retrieval_cases.json")
        cls.q1 = read_json(EXAMPLES / "evaluation/case.json")
        cls.questions = {"Q1": cls.q1, **cls.data["questions"]}
        cls.rows = {row["id"]: row for row in cls.data["retrieval"]}

    def test_q1_matches_repository(self):
        response = read_json(EXAMPLES / "qa/response.json")
        expected = read_json(EXAMPLES / "evaluation/expected.json")
        row = self.rows["R01"]
        self.assertEqual(row["question"], self.q1["case_id"])
        self.assertEqual(response["case_id"], self.q1["case_id"])
        self.assertEqual(self.data["ranking_stage"], response["ranking_stage"])
        self.assertEqual(self.data["index_version"], response["index_version"])
        self.assertEqual(self.data["index_version"], self.q1["index_version"])
        self.assertEqual(row["k"], expected["k"])
        for key in ("ranked_chunk_ids", "citations"):
            self.assertEqual(row["response"][key], response[key])
        for metric in ("recall", "precision"):
            self.assertAlmostEqual(float(Fraction(row["expected"][metric])), expected[metric])

    def test_retrieval_examples(self):
        chunks = read_json(EXAMPLES / "knowledge/chunks.json")
        self.assertEqual(chunks["index_version"], self.data["index_version"])
        known = {c["id"] for c in chunks["children"]}
        self.assertCountEqual(self.rows, ["R%02d" % i for i in range(1, 11)])
        self.assertEqual(len(self.rows), len(self.data["retrieval"]))
        for case_id, row in self.rows.items():
            with self.subTest(case=case_id):
                question = self.questions[row["question"]]
                response = row["response"]
                self.assertGreater(row["k"], 0)
                self.assertLessEqual(set(question["reference_chunk_ids"]), known)
                for key in ("ranked_chunk_ids", "citations"):
                    self.assertLessEqual(set(response.get(key, [])), known)
                status, recall, precision = check_by_hand(question, response, row["k"])
                self.assertEqual(row["expected"], {
                    "status": status,
                    "recall": str(recall) if recall is not None else None,
                    "precision": str(precision) if precision is not None else None,
                })

    def test_invalid_references(self):
        with self.assertRaises(ValueError):
            check_by_hand(dict(self.q1, reference_chunk_ids=[]), {}, 3)
        with self.assertRaises(KeyError):
            check_by_hand({"scenario": "expected_refusal"}, {}, 3)

    def test_summary_examples(self):
        groups = self.data["summaries"]
        self.assertCountEqual([g["id"] for g in groups], ["S01", "S02", "S03", "S04", "S05"])
        for group in groups:
            with self.subTest(case=group["id"]):
                # 每个 R 编号作为独立题目，Q1 仅提供共用的参考块和题干。
                rows = [self.rows[key] for key in group["rows"]]
                self.assertEqual({r["k"] for r in rows}, {3})
                self.assertEqual(len(set(group["rows"])), len(rows))
                scores = [r["expected"] for r in rows]
                counts = Counter(score["status"] for score in scores)
                expected = group["expected"]
                for status in ("valid", "not_applicable", "missing"):
                    self.assertEqual(counts[status], expected[status])
                for metric in ("recall", "precision"):
                    values = [Fraction(s[metric]) for s in scores if s["status"] == "valid"]
                    self.assertEqual(values.count(0), expected["zero"])
                    mean = str(sum(values) / len(values)) if values else None
                    self.assertEqual(mean, expected[metric], metric)


if __name__ == "__main__":
    unittest.main()
