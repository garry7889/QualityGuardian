"""Append-only human decisions and idempotent failed-case retries."""

from contextlib import AsyncExitStack
from typing import Annotated, Literal

from fastapi import BackgroundTasks, Body, HTTPException
from pydantic import Field, model_validator
from tortoise.transactions import in_transaction

from backend.adapters import mock, qa
from backend.datasets.service import Input, Text
from backend.evaluation import judge
from backend.storage.models import (
    Attempt,
    ReceiptResolution,
    Retry,
    Review,
    Run,
    RunCase,
    Score,
)

from .execution import (
    check_live,
    execute,
    manifest_locations,
    open_judge,
    policy,
    save_scores,
    score_answer,
)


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
        if any(i.status == "pending" for i in items):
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


class Resolution(Input):
    request_id: mock.Identifier
    decision: Literal["processed", "not_received"]
    evidence_ref: mock.Identifier
    receipt: qa.QAResult | None = None

    @model_validator(mode="after")
    def require_receipt_if_processed(self):
        if (self.decision == "processed") != (self.receipt is not None):
            raise ValueError("receipt_decision_mismatch")
        return self


async def normalize_receipt(run: Run, attempt: Attempt, receipt: qa.QAResult) -> dict:
    """Only manual verification may use a cached reply for an earlier send."""
    expected = attempt.request_id
    if (
        receipt.request_id is not None
        and receipt.request_id != expected
        and run.config["adapter"] == "qa"
        and run.config.get("policy", {}).get("idempotent") is True
    ):
        # RunCase fixes the run and case. Together with group_no this is
        # exactly the Idempotency-Key used by execute, even after a restart.
        earlier = await Attempt.filter(
            item_id=attempt.item_id,
            group_no=attempt.group_no,
            sequence__lt=attempt.sequence,
            request_id=receipt.request_id,
        ).first()
        if earlier and earlier.request == attempt.request:
            expected = earlier.request_id
    try:
        return qa.normalize(receipt, expected)
    except qa.QAError as exc:
        raise HTTPException(422, str(exc)) from None


async def resolve(run_id: str, case_id: str, body: Annotated[Resolution, Body()]) -> dict:
    """Attach a verified outcome without replaying QA or changing the original attempt."""
    async with in_transaction():
        run = await Run.filter(id=run_id).select_for_update().first()
        if not run:
            raise HTTPException(404, "unknown_run")
        item = await RunCase.filter(run=run, case__case_id=case_id).select_related("case").first()
        if not item:
            raise HTTPException(404, "unknown_case")
        attempt = await Attempt.filter(item=item).order_by("-group_no", "-sequence").first()
        if item.status != "pending_check" or not attempt or attempt.request_id != body.request_id:
            raise HTTPException(409, "stale_pending_request")
        cfg = run.config
        data = item.case.data
        response = None
        judge_cfg = cfg.get("judge_config")
        if body.receipt:
            response = await normalize_receipt(run, attempt, body.receipt)
            error = check_live(data, response, cfg["ranking_stage"], await manifest_locations(run))
            if error:
                raise HTTPException(422, error)
            if judge_cfg:
                try:
                    current = judge.snapshot()
                except ValueError:
                    raise HTTPException(503, "check_runner_configuration") from None
                if current != judge_cfg:
                    raise HTTPException(409, "configuration_changed")
                if await RunCase.filter(run=run, status="pending").exists():
                    raise HTTPException(409, "run_in_progress")
        # Claim this request before any billable call. Retry uses the same run lock.
        item.status = "pending"
        await item.save(update_fields=["status"])

    try:
        error = None if response else "not_received"
        async with AsyncExitStack() as stack:
            batch = await open_judge(stack, judge_cfg) if response and judge_cfg else None
            scores, evidence = await score_answer(data, response, cfg["k"], error, batch)
        async with in_transaction():
            await ReceiptResolution.create(
                attempt=attempt,
                decision=body.decision,
                evidence_ref=body.evidence_ref,
                response=response,
            )
            last = await Score.filter(attempt=attempt).order_by("-revision").first()
            await save_scores(attempt, scores, evidence, revision=last.revision + 1)
            item.status = "succeeded" if response else "failed"
            await item.save(update_fields=["status"])
    except BaseException:
        await RunCase.filter(id=item.id, status="pending").update(status="pending_check")
        raise
    return {"request_id": attempt.request_id, "status": item.status, "decision": body.decision}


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
