"""Append-only human decisions and idempotent failed-case retries."""

from typing import Annotated

from fastapi import BackgroundTasks, Body, HTTPException
from pydantic import Field
from tortoise.transactions import in_transaction

from backend.adapters import mock
from backend.datasets.service import Input, Text
from backend.storage.models import Retry, Review, Run, RunCase, Score

from .execution import execute, policy


class RetryRequest(Input):
    operation_id: mock.Identifier
    case_ids: list[mock.CaseID] | None = Field(default=None, min_length=1)


async def retry(run_id: str, body: Annotated[RetryRequest, Body()], background: BackgroundTasks) -> dict:
    selection = sorted(set(body.case_ids or []))
    async with in_transaction():
        run = await Run.filter(id=run_id).select_for_update().first()
        if not run:
            raise HTTPException(404, "unknown_run")
        previous = await Retry.get_or_none(run=run, operation_id=body.operation_id)
        if previous:
            if selection != previous.selected:
                raise HTTPException(409, "operation_id_conflict")
            return {"run_id": run.id, "groups": previous.groups}
        items = await RunCase.filter(run=run).select_related("case").prefetch_related("attempts")
        if any(i.status in ("pending", "pending_check") for i in items):
            raise HTTPException(409, "run_in_progress")
        failed = {i.case.case_id: i for i in items if i.status == "failed"}
        if not failed or set(selection) - failed.keys():
            raise HTTPException(409, "only_final_failures")
        cfg = run.config
        live = policy(cfg["adapter"], "judge_config" in cfg)
        if "policy" not in cfg or any(
            live.get(k) != cfg.get(k) for k in ("qa_endpoint_hash", "judge_config")
        ):
            raise HTTPException(409, "configuration_changed")
        frozen = cfg.get("default_fixtures", cfg["fixtures"]) or []
        fixtures = {v["case_id"]: mock.Fixture.model_validate(v) for v in frozen}
        groups = {}
        for key in selection or failed:
            item = failed[key]
            groups[key] = 1 + max(a.group_no for a in item.attempts)
            item.status = "pending"
            await item.save(update_fields=["status"])
        await Retry.create(run=run, operation_id=body.operation_id, selected=selection, groups=groups)
    background.add_task(execute, run, fixtures, groups)
    return {"run_id": run.id, "groups": groups}


class Opinion(Input):
    score_id: int = Field(gt=0)
    revision: int = Field(gt=0)
    conclusion: Text = Field(max_length=128)
    note: Text = Field(max_length=4000)


async def review(body: Annotated[Opinion, Body()]) -> dict:
    async with in_transaction():
        score = await Score.filter(id=body.score_id).select_for_update().first()
        if not score:
            raise HTTPException(404, "unknown_score")
        newer = await Score.filter(
            attempt_id=score.attempt_id, metric=score.metric, revision__gt=body.revision
        ).exists()
        if score.revision != body.revision or newer:
            raise HTTPException(409, "stale_revision")
        result = await Review.create(**body.model_dump())
    return {"review_id": result.id, **body.model_dump()}


async def reviews_for(score_ids: list[int]) -> list[dict]:
    if not score_ids:
        return []
    return (
        await Review.filter(score_id__in=score_ids)
        .order_by("id")
        .values("score_id", "revision", "conclusion", "note", "created_at", review_id="id")
    )


async def reviews(score_id: int) -> dict:
    if not await Score.filter(id=score_id).exists():
        raise HTTPException(404, "unknown_score")
    return {"items": await reviews_for([score_id])}
