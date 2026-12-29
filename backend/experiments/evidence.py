"""R3 evidence shared by batch views, trends and immutable reports."""

import re

from backend.evaluation.judge.client import digest
from backend.storage.models import Run

FACTORS = ("top_k", "chunk_size", "rerank")
INSUFFICIENT = "insufficient_evidence"


def label(value: str) -> str:
    """External identifiers can contain tokens, URLs or even entire logs."""
    if re.fullmatch(
        r"(?:[Qq]\d{1,6}|QG-\d{3}|(?:mock-)?v\d{1,6}|D\d{1,3}-Q\d{1,6}"
        r"|t7-1:\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d:offline:\d+:\d+)",
        value,
        re.ASCII,
    ):
        return value
    return "ref-" + digest(value)[:16]


def fingerprint(value: str | None) -> str | None:
    return digest(value)[:16] if value else None


def configuration(run: Run, manifest: dict, rows: list[dict]) -> dict:
    cfg = run.config
    judge = cfg.get("judge_config", {})
    snapshot = manifest.get("snapshot", {})
    embedding = snapshot.get("health", {}).get("model")
    requested = cfg.get("top_k", cfg["k"])
    receipts = [r["response"].get("effective_config") or {} for r in rows if not r["error"]]
    conflicts = []

    def observed(key):
        values = {r.get(key) for r in receipts}
        if len(values) > 1:
            conflicts.append(key)
        return next(iter(values)) if len(values) == 1 else None

    top = observed("top_k")
    if top is not None and top != requested:
        conflicts.append("top_k")
    # Mock execution has a known local top-k. A successful HTTP request alone
    # cannot prove a server applied the requested value.
    if cfg["adapter"] == "mock" and not any(r.get("top_k") for r in receipts):
        top = requested
    return {
        "k": cfg["k"],
        "requested_top_k": requested,
        "top_k": top,
        "chunk_size": manifest.get("chunk_size"),
        "rerank": observed("rerank"),
        "service_version_ref": fingerprint(observed("service_version")),
        "conflicts": conflicts,
        "adapter": cfg["adapter"],
        "ranking_stage": cfg.get("ranking_stage", "post_rerank"),
        "judge_status": cfg["judge_status"],
        "judge_model_ref": fingerprint(judge.get("model")),
        "prompt_ref": fingerprint(judge.get("prompt_hash")),
        "judge_endpoint_ref": fingerprint(judge.get("endpoint_hash")),
        "dependency_ref": fingerprint(judge.get("lock_hash")),
        "ragas_version": judge.get("ragas_version"),
        "endpoint_ref": fingerprint(cfg.get("qa_endpoint_hash")),
        "embedding_ref": fingerprint(embedding),
        "offline_embedding": bool(embedding and embedding.startswith("offline:")),
        "unconfirmed_versions": sum(not r["version_confirmed"] for r in rows if not r["error"]),
        "policy": {
            k: cfg.get("policy", {}).get(k) for k in ("concurrency", "timeout", "retries", "idempotent")
        },
        "judge_limits": {
            k: judge[k]
            for k in (
                "temperature",
                "max_tokens",
                "timeout",
                "retries",
                "budget_micro",
                "failure_limit",
                "input_rate",
                "output_rate",
            )
            if k in judge
        },
    }


def attribution(row: dict, locations: dict, k: int) -> str:
    response = row["response"]
    refs = row["case"]["reference_chunk_ids"]
    ranks = response.get("ranked_chunk_ids")
    contexts = response.get("generation_context")
    if (
        row["error"]
        or not row["version_confirmed"]
        or not refs
        or ranks is None
        or not contexts
        or not all(s.strip() for s in contexts)
    ):
        return INSUFFICIENT
    evidence = [locations.get(key, {}) for key in refs]
    if any(
        not c.get("text") or c.get("index_version") != row["case"]["index_version"] for c in evidence
    ):
        return INSUFFICIENT
    if set(refs).difference(ranks[:k]):
        return "retrieval_miss"
    # Compare each child to an actual input segment, never concatenate
    # fragments across boundaries or substitute citations for context.
    normalized = [" ".join(text.split()) for text in contexts]
    if any(not any(" ".join(c["text"].split()) in s for s in normalized) for c in evidence):
        return "context_lost"
    rel = row["scores"].get("relevancy", {})
    if (
        response["status"] == "answered"
        and rel.get("status") == "valid"
        and rel.get("value") is not None
        and rel["value"] < 1
    ):
        return "generation_omission"
    return INSUFFICIENT
