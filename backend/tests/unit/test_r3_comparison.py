from datetime import UTC, datetime

import pytest

from backend.experiments.comparison import compare
from backend.experiments.evidence import attribution
from backend.experiments.retests import verdict
from backend.experiments.word import number
from backend.runner.scoring import METRICS

LOCATIONS = {
    "A": {"text": "条款 一", "index_version": "v1"},
    "B": {"text": "条款 二", "index_version": "v1"},
}


def bundle(i, score):
    return {
        "case_id": f"Q{i}",
        "scenario": "multi_hop",
        "error": None,
        "status": "succeeded",
        "case": {"reference_chunk_ids": ["A", "B"], "index_version": "v1"},
        "response": {
            "ranked_chunk_ids": ["A", "B"],
            "generation_context": ["条款\n一", "条款 二"],
            "status": "answered",
            "citations": ["A", "B"],
        },
        "version_confirmed": True,
        "attribution": "generation_omission",
        "scores": {m: {"status": "valid", "value": score} for m in METRICS},
        "attempt_id": "a",
        "score_refs": {},
    }


def batch(rows):
    return {
        "cases": rows,
        "index_version": "v1",
        "dataset_version": "same",
        "k": 2,
        "batch_id": "a",
        "created_at": datetime.now(UTC),
        "config": {
            "k": 2,
            "top_k": 2,
            "chunk_size": 512,
            "rerank": True,
            "adapter": "mock",
            "service_version_ref": None,
            "ranking_stage": "final",
            "judge_status": "enabled",
            "judge_model_ref": None,
            "prompt_ref": None,
            "endpoint_ref": None,
            "embedding_ref": None,
            "conflicts": [],
            "offline_embedding": False,
            "unconfirmed_versions": 0,
        },
    }


def test_intersections_are_independent_and_exhaustive():
    left = [bundle(i, i / 4) for i in range(4)]
    right = [bundle(i, 0) for i in range(5)]
    for i, key in enumerate(METRICS):
        for j in range(4):
            if j != i:
                (left if j % 2 else right)[j]["scores"][key] = {"status": "failed", "value": None}
    result = compare(batch(left), batch(right))
    for i, key in enumerate(METRICS):
        metric = result["metrics"][key]
        assert [r["case_id"] for r in metric["cases"]] == [f"Q{i}"]
        assert metric["count"] == 1 and len(metric["exclusions"]) == 4
        assert (
            metric["baseline"] == i / 4 and metric["experiment"] == 0 and metric["delta"] == -i / 4
        )
        assert metric["exclusions"][-1]["reasons"] == {"baseline": "missing_case"}


def test_r3_qa_hand_calculated_intersections():
    """R3-F01. Fixed inputs and expected fractions, independent of the scoring helpers."""
    a, b = ([bundle(i, 0) for i in range(1, 5)] for _ in range(2))
    for rows in (a, b):
        rows[1]["case"]["reference_chunk_ids"] = ["B"]
    # Native scores in Recall, Precision, Faithfulness, Relevancy order.
    # Q1 in B must lose A: removing the duplicate B before cutting would keep it.
    inputs = [
        (a[0], ["A", "B", "C"], (1, 1, 0.5, 1)),
        (b[0], ["B", "B", "A"], (1, 2 / 3, 1, 0.5)),
        (a[1], [], (0, 0, 1, 0)),
        (b[1], ["B", "C", "B"], (1, 1 / 3, "context_missing", 0.5)),
        (a[2], None, ("missing_ranking", "missing_ranking", 1, 0.5)),
        (b[2], ["A", "B", "C"], (1, 2 / 3, 0.5, 0)),
        (a[3], ["B", "C", "A"], (0.5, "missing_score_value", 0, 1)),
        (b[3], ["A", "B", "C"], (1, 2 / 3, 0.5, "judge_failed")),
    ]
    b[1]["response"]["generation_context"] = None
    for row, ranks, scores in inputs:
        row["response"]["ranked_chunk_ids"] = ranks
        for metric, score in zip(
            ("recall", "precision", "faithfulness", "relevancy"), scores, strict=True
        ):
            if isinstance(score, str):
                row["scores"][metric] = {"status": "failed", "reason": score, "value": None}
            else:
                row["scores"][metric]["value"] = score
    left, right = batch(a), batch(b)
    left["config"]["top_k"] = right["config"]["top_k"] = 3
    right["batch_id"] = "b"
    right["k"] = right["config"]["k"] = 3
    result = compare(left, right)
    assert result["common_k"] == 2
    rank = {"baseline": "missing_ranking"}
    expected = {
        "recall": (
            {"Q1": (1, 0.5), "Q2": (0, 1), "Q4": (0.5, 1)},
            {"Q3": rank},
            (1 / 2, 5 / 6, 1 / 3),
        ),
        "precision": (
            {"Q1": (1, 0.5), "Q2": (0, 0.5)},
            {"Q3": rank, "Q4": {"baseline": "missing_score_value"}},
            (1 / 2, 1 / 2, 0),
        ),
        "faithfulness": (
            {"Q1": (0.5, 1), "Q3": (1, 0.5), "Q4": (0, 0.5)},
            {"Q2": {"experiment": "context_missing"}},
            (1 / 2, 2 / 3, 1 / 6),
        ),
        "relevancy": (
            {"Q1": (1, 0.5), "Q2": (0, 0.5), "Q3": (0.5, 0)},
            {"Q4": {"experiment": "judge_failed"}},
            (1 / 2, 1 / 3, -1 / 6),
        ),
    }
    for key, (pairs, reasons, means) in expected.items():
        m = result["metrics"][key]
        assert {c["case_id"]: (c["baseline"], c["experiment"]) for c in m["cases"]} == pairs
        assert {e["case_id"]: e["reasons"] for e in m["exclusions"]} == reasons
        assert m["count"] == len(m["cases"]) == len(pairs)
        assert m["count"] + len(m["exclusions"]) == 4
        assert (m["baseline"], m["experiment"], m["delta"]) == pytest.approx(means)


@pytest.mark.parametrize("missing", [None, "rank", "context", "version", "reference"])
def test_common_cut_respects_evidence_and_keeps_generation_and_trace_native(missing):
    left = batch([bundle(1, 1)])
    row = bundle(1, 0.5)
    row["response"]["ranked_chunk_ids"] = ["B", "C", "A"]
    right = batch([row])
    right["k"] = right["config"]["k"] = 3
    right["chunks"] = {"children": [dict(c, id=k) for k, c in LOCATIONS.items()]}
    if missing == "rank":
        row["response"]["ranked_chunk_ids"] = None
    if missing == "context":
        row["response"]["generation_context"] = None
    if missing == "version":
        row["version_confirmed"] = False
    if missing == "reference":
        right["chunks"]["children"].pop()
    row["attribution"] = attribution(row, {} if missing == "reference" else LOCATIONS, 3)
    report = compare(left, right)
    assert report["common_k"] == 2 and "retrieval_attribution" not in row
    assert report["trace"][0]["experiment"]["attribution"] == row["attribution"]
    assert report["metrics"]["relevancy"]["cases"][0]["attribution"] == row["attribution"]
    for metric in ("recall", "precision"):
        comparison = report["metrics"][metric]
        if missing == "rank":
            assert not comparison["cases"]
            assert comparison["exclusions"][0]["reasons"] == {"experiment": "missing_ranking"}
        else:
            [case] = comparison["cases"]
            assert case["delta"] == -0.5
            assert case["attribution"] == ("insufficient_evidence" if missing else "retrieval_miss")


@pytest.mark.parametrize(
    "ranks,contexts,confirmed,cause",
    [
        (["A"], ["甲"], True, "retrieval_miss"),
        ([], ["甲"], True, "retrieval_miss"),
        (["A", "B"], ["条款 一"], True, "context_lost"),
        (["A", "B"], ["条款 一", "条款\n  二"], True, "generation_omission"),
        (None, ["甲"], True, "insufficient_evidence"),
        (["A"], [], True, "insufficient_evidence"),
        (["A"], ["   "], True, "insufficient_evidence"),
        (["A"], ["甲"], False, "insufficient_evidence"),
    ],
)
def test_attribution_requires_evidence(ranks, contexts, confirmed, cause):
    row = bundle(1, 0.5)
    row["version_confirmed"] = confirmed
    row["response"].update(ranked_chunk_ids=ranks, generation_context=contexts)
    assert attribution(row, LOCATIONS, 2) == cause


def test_no_omission_inferred_from_refusal_or_missing_evidence():
    row = bundle(1, 0)
    assert attribution(row, {}, 2) == "insufficient_evidence"
    row["response"]["status"] = "refused"
    assert attribution(row, LOCATIONS, 2) == "insufficient_evidence"
    row["response"]["status"] = "answered"
    row["scores"]["relevancy"] = {"status": "not_run", "value": None}
    assert attribution(row, LOCATIONS, 2) == "insufficient_evidence"


@pytest.mark.parametrize(
    "scores, expected",
    [
        ((None, 0, 1), "incomparable"),
        ((1, None, 1), "incomparable"),
        ((1, 0, None), "incomparable"),
        ((1, 0, 0), "still_regressed"),
        ((0.5, 0, 1), "recovered"),
        ((0.5, 0, 0.5), "recovered"),
    ],
)
def test_three_round_evidence(scores, expected):
    assert verdict(*scores) == expected


def test_dashboard_precision():
    assert number(0.0625, True) == "+0.063"
    assert number(None) == "—" and number(0) == "0.000"
