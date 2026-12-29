"""US26 uses the selected normal response, independently of the four model scores."""

from collections import Counter


def cited_ids(response: dict) -> set[str]:
    ids = set(response.get("citations") or [])
    ids.update(c["chunk_id"] for c in response.get("citation_details", []) if "chunk_id" in c)
    return ids


def observation(scenario: str, response: dict, review, adapter: str) -> dict:
    data = review.data if review else {}
    first = None
    if adapter == "mock":
        # Synchronous T7-2 latency is never a first-character timestamp.
        first = next(
            (
                e.get("elapsed_ms")
                for e in response.get("stream_events") or []
                if e["kind"] == "body" and e.get("text", "").strip()
            ),
            None,
        )
    refused = response["status"] == "refused"
    expected = scenario == "refusal"
    correct = None
    if refused != expected or not response["answer"].strip():
        correct = False
    elif expected and (check := data.get("refusal")):
        correct = check["explicit_insufficiency"] and not check["fabricated"]
    elif not expected and (check := data.get("answer")):
        correct = check["all_points_correct"] and not check["conflict"]

    pairs = data.get("pairs", [])
    if pairs:
        state = "mapped"
    elif cited_ids(response) or response.get("citation_details"):
        state = "unmapped"
    elif response.get("citations") is None:
        state = "missing_record"
    else:
        state = "empty"
    return {
        "adapter": adapter,
        "revision": review.revision if review else 0,
        "first_ms": first,
        "latency_ms": response.get("latency_ms"),
        "correct": correct,
        "citation_status": state,
        "pairs": len(pairs),
        "supported": sum(p["valid_id"] and p["supported"] for p in pairs),
        "invalid": sum(not p["valid_id"] for p in pairs),
    }


def timing(rows: list[dict], key: str) -> dict:
    values = sorted(r[key] for r in rows if r[key] is not None)
    n = len(values)

    def percentile(p):
        return values[(n * p + 99) // 100 - 1] if n else None

    return {"valid": n, "missing": len(rows) - n, "p50": percentile(50), "p95": percentile(95)}


def rate(numerator: int, denominator: int, pending: int = 0) -> dict:
    # Do not publish a deceptively high rate for just the reviewed subset.
    return {
        "numerator": numerator,
        "denominator": denominator,
        "valid": denominator - pending,
        "pending": pending,
        "value": numerator / denominator if denominator and not pending else None,
    }


def accuracy(rows: list[dict]) -> dict:
    decisions = [r["business"]["correct"] for r in rows]
    return rate(decisions.count(True), len(rows), decisions.count(None))


def aggregate(rows: list[dict]) -> dict:
    completed = [r for r in rows if r.get("business") is not None]
    answers = [r for r in completed if r["scenario"] != "refusal"]
    refusals = [r for r in completed if r["scenario"] == "refusal"]
    observations = [r["business"] for r in completed]
    states = Counter(o["citation_status"] for o in observations)
    excluded = [r for r in rows if r.get("business") is None]
    return {
        "total": len(rows),
        "completed": len(completed),
        "coverage": len(completed) / len(rows) if rows else None,
        "excluded": dict(Counter(r["status"] for r in excluded)),
        "exclusion_reasons": dict(Counter(r.get("error") or r["status"] for r in excluded)),
        "first_response_ms": timing(observations, "first_ms"),
        "latency_ms": timing(observations, "latency_ms"),
        "answer_accuracy": accuracy(answers),
        "refusal_accuracy": accuracy(refusals),
        "false_refusal_rate": rate(
            sum(r["answer_status"] == "refused" for r in answers), len(answers)
        ),
        "citation_accuracy": {
            **rate(
                sum(o["supported"] for o in observations), sum(o["pairs"] for o in observations)
            ),
            "invalid": sum(o["invalid"] for o in observations),
            "unmapped": states["unmapped"],
            "missing_record": states["missing_record"],
            "empty": states["empty"],
            "missing_citations": sum(
                r["answer_status"] == "answered" and r["business"]["citation_status"] == "empty"
                for r in completed
            ),
        },
    }
