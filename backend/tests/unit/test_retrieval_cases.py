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


def check_ids(ids, case_id, field, known):
    if not isinstance(ids, list):
        raise ValueError(f"{case_id}: {field} 必须是数组")
    for pos, item in enumerate(ids):
        if not isinstance(item, str) or not item.strip() or (known is not None and item not in known):
            raise ValueError(f"{case_id}: {field}[{pos}] 编号无效")


def check_by_hand(question, response, k, case_id="QA", known=None):
    """逐个检查参考块首次出现的名次，避免重复命中或从第 k 位后补位。"""
    if type(k) is not int or k < 1:
        raise ValueError(f"{case_id}: k 必须是正整数")
    refs = question.get("reference_chunk_ids")
    check_ids(refs, case_id, "reference_chunk_ids", known)
    gold = set(refs)
    refusal = question["scenario"] == "expected_refusal"
    if (refusal and gold) or (not refusal and not gold):
        raise ValueError(f"{case_id}: reference_chunk_ids 与题目意图不符")
    ranking = response.get("ranked_chunk_ids")
    if ranking is not None:
        check_ids(ranking, case_id, "ranked_chunk_ids", known)
    check_ids(response.get("citations", []), case_id, "citations", known)
    if not gold:
        return "not_applicable", None, None
    if ranking is None:
        return "missing", None, None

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
        self.assertCountEqual(self.rows, ["R%02d" % i for i in range(1, 13)])
        self.assertEqual(len(self.rows), len(self.data["retrieval"]))
        for case_id, row in self.rows.items():
            with self.subTest(case=case_id):
                question = self.questions[row["question"]]
                response = row["response"]
                status, recall, precision = check_by_hand(question, response, row["k"], case_id, known)
                self.assertEqual(row["expected"], {
                    "status": status,
                    "recall": str(recall) if recall is not None else None,
                    "precision": str(precision) if precision is not None else None,
                })

    def test_invalid_inputs(self):
        for field in ("reference_chunk_ids", "ranked_chunk_ids", "citations"):
            for bad in ("B", {}, True, [" "], [1], [None], [[]], ["unknown"]):
                with self.subTest(field=field, bad=bad):
                    question, response = self.q1.copy(), {}
                    target = question if field == "reference_chunk_ids" else response
                    target[field] = bad
                    with self.assertRaisesRegex(ValueError, "R05: " + field):
                        check_by_hand(question, response, 3, "R05", {"A", "B"})
        for question in (dict(self.q1, reference_chunk_ids=[]),
                         dict(self.q1, reference_chunk_ids=None),
                         {"scenario": "expected_refusal"}, {"scenario": "positive"},
                         dict(self.q1, scenario="expected_refusal")):
            with self.assertRaisesRegex(ValueError, "invalid: reference_chunk_ids"):
                check_by_hand(question, {}, 3, "invalid")
        for k in (True, False, 0, -1, 1.0, "3", None):
            with self.assertRaisesRegex(ValueError, "R05: k"):
                check_by_hand(self.q1, {}, k, "R05")

    def test_case_sensitive_ids(self):
        question = dict(self.q1, reference_chunk_ids=["A"])
        for chunk, recall in (("a", 0), ("A", 1)):
            response = {"ranked_chunk_ids": [chunk]}
            self.assertEqual(check_by_hand(question, response, 3, "R13", {"A", "a"}),
                             ("valid", recall, Fraction(recall, 3)))

    def test_summary_examples(self):
        groups = self.data["summaries"]
        self.assertCountEqual([g["id"] for g in groups], ["S01", "S02", "S03", "S04", "S05"])
        for group in groups:
            with self.subTest(case=group["id"]):
                # 每个 R 编号作为独立题目，Q1 仅提供共用的参考块和题干。
                rows = [self.rows[key] for key in group["rows"]]
                self.assertEqual({r["k"] for r in rows}, {3})
                self.assertEqual(len(set(group["rows"])), len(rows))
                scores = [check_by_hand(self.questions[r["question"]], r["response"], r["k"], r["id"])
                          for r in rows]
                counts = Counter(score[0] for score in scores)
                expected = group["expected"]
                for status in ("valid", "not_applicable", "missing"):
                    self.assertEqual(counts[status], expected[status])
                for index, metric in enumerate(("recall", "precision"), 1):
                    values = [s[index] for s in scores if s[0] == "valid"]
                    self.assertEqual(values.count(0), expected["zero"])
                    mean = str(sum(values) / len(values)) if values else None
                    self.assertEqual(mean, expected[metric], metric)


if __name__ == "__main__":
    unittest.main()
