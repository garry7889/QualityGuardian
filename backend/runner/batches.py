"""Read-only dashboard views of completed runs, matching the R1 HTTP adapter."""

from fastapi import HTTPException

from backend.experiments.evidence import attribution, configuration
from backend.storage.models import DatasetVersion, EvidenceMap, Run, RunCase

from . import service
from .scoring import dashboard, scenario_group


def metadata(run: Run, count: int) -> dict:
    timed_replay = any(
        f.get("stream_events") is not None or f.get("latency_ms") is not None
        for f in run.config.get("fixtures") or []
    )
    is_r2 = timed_replay or "judge_config" in run.config or run.config["adapter"] == "qa"
    return {
        "batch_id": run.id,
        "title": f"{'R2' if is_r2 else 'R1'} · {run.id[:8]}",
        "dataset_version": run.dataset_id,
        "index_version": run.config["index_version"],
        "ranking_stage": service.ranking_stage(run),
        "k": run.config["k"],
        "created_at": run.created_at,
        "case_count": count,
    }


async def list_batches() -> dict:
    runs = await service.runs_with_counts().filter(pending=0)
    return {"items": [metadata(run, run.case_count) for run in runs]}


def bundle(item: RunCase, run: Run) -> dict:
    attempt = service.selected_attempt(item)
    if not attempt or item.status in ("pending", "pending_check"):
        raise HTTPException(409, "run_in_progress")
    row = service.snapshot(item, run, attempt)
    data, scores = item.case.data, row["scores"]
    raw = service.outcome(attempt)[0] or {}
    # Keep the original failed attempt in /runs/.../cases/..., never present
    # a mismatched ranking as valid evidence or an empty (zero-score) list.
    if row["error"]:
        response = {
            "case_id": item.case.case_id,
            "request_id": attempt.request_id,
            "index_version": raw.get("index_version") or data["index_version"],
            "ranking_stage": raw.get("ranking_stage") or service.ranking_stage(run),
            "status": "unsupported_multi_turn" if row["status"] == "skipped" else "error",
            "ranked_chunk_ids": None,
            "generation_context": None,
            "answer": "",
            "citations": [],
        }
    else:
        response = {"ranked_chunk_ids": None, "generation_context": None, "citations": [], **raw}
    if run.config["adapter"] == "qa" and not row["error"]:
        response = {
            **response,
            "request_id": attempt.request_id,
            "index_version": data["index_version"],
            "ranking_stage": service.ranking_stage(run),
        }
    judge_status = "not_run"
    if row["judge"]:
        failed = any(scores[metric]["status"] == "failed" for metric in ("faithfulness", "relevancy"))
        judge_status = "failed" if failed else "completed"
    # The dashboard also compares batches locally. Keep the imported name in
    # /runs and present one canonical name on both sides of the comparison.
    scenario = scenario_group(data["scenario"])
    return {
        **row,
        "scenario": scenario,
        "version_confirmed": raw.get("index_version") == run.config["index_version"],
        "case": {**data, "scenario": scenario},
        "response": response,
        "expected": {
            "case_id": item.case.case_id,
            "k": run.config["k"],
            "judge_status": judge_status,
            **{key: score["value"] for key, score in scores.items()},
        },
    }


async def get_batch(batch_id: str) -> dict:
    run = await service.get_run(batch_id)
    cases = [bundle(item, run) for item in await service.items_for(run)]
    dataset = await DatasetVersion.get(id=run.dataset_id)
    chunks = await EvidenceMap.filter(dataset_id=run.dataset_id).order_by("id")
    # Older versions stored only per-block locations. Do not reconstruct a manual.
    manifest = dataset.report.get("manifest") or (chunks[0].location if chunks else {})
    locations = {chunk.chunk_id: chunk.location for chunk in chunks}
    for row in cases:
        row["attribution"] = attribution(row, locations, run.config["k"])
    return {
        **metadata(run, len(cases)),
        "config": configuration(run, manifest, cases),
        "cases": cases,
        **dashboard(cases),
        "chunks": {
            "index_version": dataset.index_version,
            "source": manifest.get("source", ""),
            **({"parent_id": manifest["parent_id"]} if manifest.get("parent_id") else {}),
            "children": [c.location for c in chunks],
        },
        "source_file": manifest.get("source"),
        "source_text": manifest.get("source_text"),
    }
