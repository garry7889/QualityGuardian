"""R3 endpoints. The downloaded document is a view of the saved JSON."""

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response
from tortoise.transactions import in_transaction

from backend.runner import batches, execution, service

from .comparison import Metric, Scenario, changes, round_info
from .retests import Pair, Retest, build_report, freeze, saved_report, start_retest
from .word import render

router = APIRouter(prefix="/experiments", tags=["R3"])


class Binding(Pair):
    factor: Literal["top_k", "chunk_size", "rerank"] | None = None
    scenario: Scenario = "all"


@router.get("/trends")
async def trends(scenario: Scenario = "all"):
    rounds = []
    for run in await service.runs_with_counts().filter(pending=0).order_by("created_at", "id"):
        rounds.append(round_info(await batches.get_batch(run.id), scenario))
    return {"scenario": scenario, "items": rounds}


@router.get("/runs/{run_id}/config")
async def config(run_id: str):
    return round_info(await batches.get_batch(run_id))


@router.post("", status_code=201)
async def bind(body: Binding):
    async with in_transaction():
        report = await build_report(body, body.factor, body.scenario)
        await freeze(report)
    return report


@router.post("/retests", status_code=202)
async def retest(body: Retest, background: BackgroundTasks):
    run, fixtures = await start_retest(body)
    if fixtures is not None:
        background.add_task(execution.execute, run, fixtures)
    return {"run_id": run.id, "experiment_id": run.config["retest"]["experiment_id"]}


@router.get("/retests/{run_id}")
async def retest_results(run_id: str):
    result = await service.summary(run_id)
    if "retest" not in result:
        raise HTTPException(404, "unknown_retest")
    return {"run_id": run_id, "status": result["status"], **result["retest"]}


@router.get("/{experiment_id}/regressions")
async def regressions(experiment_id: str, metric: Metric = "all"):
    return {"metric": metric, "items": changes(await saved_report(experiment_id), metric)}


@router.get("/{experiment_id}/report")
async def report(experiment_id: str):
    return await saved_report(experiment_id)


@router.get("/{experiment_id}/report.docx", response_class=Response)
async def download(experiment_id: str):
    data = await saved_report(experiment_id)
    return Response(
        render(data),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="report-{data["experiment_id"]}.docx"'},
    )
