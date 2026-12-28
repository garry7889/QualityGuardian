"""Read-only dashboard views of completed runs, matching the R1 HTTP adapter."""

from fastapi import HTTPException
from tortoise.expressions import Q
from tortoise.functions import Count

from backend.storage.models import DatasetVersion, EvidenceMap, Run, RunCase

from .scoring import summarize
from .service import get_run, items_for, ranking_stage, selected_attempt, snapshot


def metadata(run: Run, count: int) -> dict:
    return {
        "batch_id": run.id,
        "title": f"R1 · {run.id[:8]}",
        "dataset_version": run.dataset_id,
        "index_version": run.config["index_version"],
        "ranking_stage": ranking_stage(run),
        "k": run.config["k"],
        "created_at": run.created_at,
        "case_count": count,
    }


async def list_batches() -> dict:
    runs = await (
        Run.annotate(
            case_count=Count("items"),
            pending=Count("items", _filter=Q(items__status="pending")),
        )
        .filter(pending=0)
        .order_by("-created_at", "-id")
    )
    return {"items": [metadata(run, run.case_count) for run in runs]}


def bundle(item: RunCase, run: Run) -> dict:
    attempt = selected_attempt(item)
    if not attempt or item.status == "pending":
        raise HTTPException(409, "run_in_progress")
    row = snapshot(item, run, attempt)
    data, scores = item.case.data, row["scores"]
    raw = attempt.response or {}
    # Keep the original failed attempt in /runs/.../cases/..., never present
    # a mismatched ranking as valid evidence or an empty (zero-score) list.
    if row["error"]:
        response = {
            "case_id": item.case.case_id,
            "request_id": attempt.request_id,
            "index_version": raw.get("index_version", data["index_version"]),
            "ranking_stage": raw.get("ranking_stage", ranking_stage(run)),
            "status": "unsupported_multi_turn" if row["status"] == "skipped" else "error",
            "ranked_chunk_ids": None,
            "generation_context": None,
            "answer": "",
            "citations": [],
        }
    else:
        response = {"ranked_chunk_ids": None, "generation_context": None, **raw}
    return {
        "case": data,
        "response": response,
        "expected": {
            "case_id": item.case.case_id,
            "k": run.config["k"],
            "judge_status": run.config["judge_status"],
            **{key: score["value"] for key, score in scores.items()},
        },
        "status": row["status"],
        "error": row["error"],
        "scores": scores,
    }


async def get_batch(batch_id: str) -> dict:
    run = await get_run(batch_id)
    cases = [bundle(item, run) for item in await items_for(run)]
    dataset = await DatasetVersion.get(id=run.dataset_id)
    chunks = await EvidenceMap.filter(dataset_id=run.dataset_id).order_by("id")
    # Older versions stored only per-block locations. Do not reconstruct a manual.
    manifest = dataset.report.get("manifest") or (chunks[0].location if chunks else {})
    return {
        **metadata(run, len(cases)),
        "cases": cases,
        "metrics": summarize(cases),
        "chunks": {
            "index_version": dataset.index_version,
            "source": manifest.get("source", ""),
            "parent_id": manifest.get("parent_id"),
            "children": [{"id": c.chunk_id, "text": c.location["text"]} for c in chunks],
        },
        "source_file": manifest.get("source"),
        "source_text": manifest.get("source_text"),
    }
