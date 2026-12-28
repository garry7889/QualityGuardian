"""Metric snapshots and per-indicator aggregation."""

from collections import Counter
from statistics import fmean

from backend.evaluation.retrieval import evaluate_retrieval

METRICS = ("recall", "precision", "faithfulness", "relevancy")
STATES = ("valid", "not_applicable", "missing", "failed", "not_run")


def evaluate(data: dict, response: dict | None, k: int, error: str | None) -> dict:
    # R1 never invokes a judge. An execution error cannot be a judge failure.
    scores = {
        key: {"status": "not_run", "value": None, "reason": "judge_disabled"}
        for key in ("faithfulness", "relevancy")
    }
    if error:
        status = "not_applicable" if error == "multi_turn_unsupported" else "failed"
        for key in ("recall", "precision"):
            scores[key] = {"status": status, "value": None, "reason": error}
        return scores

    result = evaluate_retrieval(
        data["reference_chunk_ids"],
        response.get("ranked_chunk_ids"),
        k,
        expected_refusal=data["scenario"] == "refusal",
    )
    for key in ("recall", "precision"):
        scores[key] = {"status": result.status, "value": getattr(result, key), "reason": result.reason}
    return scores


def summarize(items: list[dict]) -> dict:
    result = {}
    for key in METRICS:
        records = [item["scores"][key] for item in items if item["scores"]]
        counts = Counter(record["status"] for record in records)
        values = [r["value"] for r in records if r["status"] == "valid"]
        result[key] = {
            "mean": fmean(values) if values else None,
            "zero": values.count(0),
            **{state: counts[state] for state in STATES},
        }
    return result
