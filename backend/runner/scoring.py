"""Metric snapshots and per-indicator aggregation."""

from collections import Counter
from statistics import fmean

from backend.evaluation.business import aggregate
from backend.evaluation.retrieval import evaluate_retrieval

METRICS = ("recall", "precision", "faithfulness", "relevancy")
STATES = ("valid", "not_applicable", "missing", "failed", "not_run")


def faithfulness_reason(response: dict | None, error: str | None) -> str:
    # Only a usable answer can be waiting for its generation context.
    if (
        not error
        and response is not None
        and (
            not response.get("generation_context")
            or not all(s.strip() for s in response["generation_context"])
        )
    ):
        return "context_missing"
    return "judge_disabled"


def evaluate(data: dict, response: dict | None, k: int, error: str | None) -> dict:
    # R1 never invokes a judge. An execution error cannot be a judge failure.
    scores = {
        key: {"status": "not_run", "value": None, "reason": "judge_disabled"}
        for key in ("faithfulness", "relevancy")
    }
    scores["faithfulness"]["reason"] = faithfulness_reason(response, error)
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


def scenario_group(scenario: str) -> str:
    return "direct" if scenario == "single_hop" else scenario


def dashboard(rows: list[dict]) -> dict:
    metrics = summarize(rows)
    scenarios = {}
    for name in ("direct", "multi_hop", "refusal", "coreference"):
        subset = [r for r in rows if scenario_group(r["scenario"]) == name]
        scenarios[name] = {
            "total": len(subset),
            "metrics": summarize(subset),
            "refused": sum(r.get("answer_status") == "refused" for r in subset),
            "failed": sum(r["status"] == "failed" for r in subset),
            "skipped": sum(r["status"] == "skipped" for r in subset),
        }
    tools = [r["ragas"] for r in rows]
    values = [t["value"] for t in tools if t["status"] == "valid"]
    deltas = [t["delta"] for t in tools if t["delta"] is not None]
    return {
        "metrics": metrics,
        "business_metrics": aggregate(rows),
        "scenarios": scenarios,
        "radar": [
            {"metric": m, "mean": metrics[m]["mean"], "valid": metrics[m]["valid"]} for m in METRICS
        ],
        "ragas": {
            "mean": fmean(values) if values else None,
            "valid": len(values),
            "paired": len(deltas),
            "mean_delta": fmean(deltas) if deltas else None,
            "exclusions": dict(Counter(t["exclusion"] for t in tools if t["exclusion"])),
        },
    }
