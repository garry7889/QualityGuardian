"""Bounded, per-question execution. No network call runs inside a transaction."""

import asyncio
import os
from contextlib import AsyncExitStack

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field
from tortoise.timezone import now
from tortoise.transactions import in_transaction

from backend.adapters import mock, qa
from backend.evaluation import judge
from backend.evaluation.judge.client import BatchJudge, digest
from backend.storage.models import (
    Attempt,
    EvidenceMap,
    JudgeRecord,
    Run,
    RunCase,
    Score,
    new_id,
)

from .scoring import evaluate


class Policy(BaseModel):
    concurrency: int = Field(ge=1, le=3)
    retries: int = Field(ge=0, le=2)
    timeout: float = Field(gt=0, le=300)
    idempotent: bool = False


def policy(adapter: str, enabled: bool) -> dict:
    env = os.environ
    try:
        limits = Policy(
            concurrency=env.get("RUN_CONCURRENCY", "3"),
            retries=env.get("QA_RETRIES", "2"),
            timeout=env.get("QA_TIMEOUT", "30"),
            idempotent=env.get("QA_IDEMPOTENT", "false"),
        )
        result = {"policy": limits.model_dump()}
        if enabled:
            result["judge_config"] = judge.snapshot()
        if adapter == "qa":
            url = httpx.URL(env.get("QA_BASE_URL", ""))
            if (
                not env.get("QA_API_KEY")
                or not url.is_absolute_url
                or url.scheme not in ("https", "http")
                or url.userinfo
                or url.query
            ):
                raise ValueError
            result["qa_endpoint_hash"] = digest(env["QA_BASE_URL"])
        return result
    except (ValueError, httpx.InvalidURL):
        raise HTTPException(503, "check_runner_configuration") from None


def validation_error(data: dict, response: dict | None, stage: str) -> str | None:
    if data["scenario"] == "refusal" and data["reference_chunk_ids"]:
        return "refusal_with_references"
    if not response:
        return "missing_fixture"
    if response["case_id"] != data["case_id"]:
        return "case_mismatch"
    if response["index_version"] != data["index_version"]:
        return "index_version_mismatch"
    if response["ranking_stage"] != stage:
        return "ranking_stage_mismatch"
    events = response.get("stream_events")
    if events is not None and (not events or events[-1]["kind"] != "end"):
        return "stream_incomplete"
    return None


def check_live(data, response, stage, locations):
    # Scheme A returns filtered QA candidates. An omitted version is never
    # attributed to the provider. Check every returned ID against the frozen KB.
    if response["case_id"] is not None and response["case_id"] != data["case_id"]:
        return "case_mismatch"
    if response["ranking_stage"] != stage and (
        response["ranking_stage"] is not None or stage == "final"
    ):
        return "ranking_stage_mismatch"
    if response["index_version"] not in (None, data["index_version"]):
        return "index_version_mismatch"
    ids = (response["ranked_chunk_ids"] or []) + response["citations"]
    ids.extend(entry["chunk_id"] for entry in response["citation_details"] if "chunk_id" in entry)
    if any(locations.get(key) != data["kb"] for key in ids):
        return "unknown_or_stale_chunk"
    response["case_id"] = data["case_id"]
    response["index_check"] = "manifest_ids" if ids else "no_ids"
    return None


async def manifest_locations(run: Run) -> dict:
    return {c.chunk_id: c.location["kb"] for c in await EvidenceMap.filter(dataset_id=run.dataset_id)}


async def open_judge(stack: AsyncExitStack, cfg: dict) -> BatchJudge:
    client = await stack.enter_async_context(
        httpx.AsyncClient(
            base_url=os.environ["DEEPSEEK_BASE_URL"],
            timeout=cfg["timeout"],
            headers={"Authorization": "Bearer " + os.environ["DEEPSEEK_API_KEY"]},
        )
    )
    return BatchJudge(cfg, client)


async def score_answer(data, response, k, error, batch):
    scores = evaluate(data, response, k, error)
    evidence = None
    if batch and not error:
        evidence = await judge.assess(batch, data, response, scores)
    elif batch:
        for key in ("faithfulness", "relevancy"):
            scores[key]["reason"] = error
    return scores, evidence


async def save_scores(attempt, scores, evidence, revision=1):
    if evidence:
        await JudgeRecord.create(attempt=attempt, data={**evidence, "initial_revision": revision})
    for metric, values in scores.items():
        await Score.create(attempt=attempt, metric=metric, revision=revision, **values)


async def execute(run: Run, fixtures: dict, groups: dict | None = None) -> None:
    cfg = run.config
    limits = cfg["policy"]
    slots = asyncio.Semaphore(limits["concurrency"])
    items = await RunCase.filter(run=run, status="pending").select_related("case")
    locations = {}
    async with AsyncExitStack() as stack:
        upstream = batch = None
        if cfg["adapter"] == "qa":
            locations = await manifest_locations(run)
            upstream = await stack.enter_async_context(
                httpx.AsyncClient(
                    base_url=os.environ["QA_BASE_URL"],
                    timeout=limits["timeout"],
                    headers={"Authorization": "Bearer " + os.environ["QA_API_KEY"]},
                )
            )
        if "judge_config" in cfg:
            batch = await open_judge(stack, cfg["judge_config"])

        async def process(item):
            case_id = item.case.case_id
            group = groups[case_id] if groups else 1
            data = item.case.data
            fixture = fixtures.get(case_id)
            operation = f"{run.id}-{item.id}-{group}"
            uncertain = False
            for seq in range(1, limits["retries"] + 2):
                if seq > 1:
                    await asyncio.sleep(seq - 1)
                async with slots:
                    started = now()
                    request_id = new_id()
                    request = response = None
                    if data["scenario"] == "coreference" or data["history"]:
                        error = "multi_turn_unsupported"
                    else:
                        query = qa.Question(
                            question=data["question"], kb=data["kb"], top_k=cfg.get("top_k", cfg["k"])
                        )
                        request = query.model_dump()
                        try:
                            if upstream:
                                response = await qa.answer(
                                    upstream,
                                    query,
                                    request_id=request_id,
                                    operation=operation if limits["idempotent"] else None,
                                )
                                error = check_live(data, response, cfg["ranking_stage"], locations)
                            else:
                                if group == 1 and seq <= cfg.get("mock_timeouts", {}).get(case_id, 0):
                                    raise qa.QAError("timeout")
                                response = mock.reply(query, fixture) if fixture else None
                                if response and group == 1 and seq == 1:
                                    request_id = response["request_id"]
                                elif response:
                                    response["request_id"] = request_id
                                error = validation_error(data, response, cfg["ranking_stage"])
                        except qa.QAError as exc:
                            error = str(exc)

                    # Only this group reuses the same idempotency key. A new
                    # manual retry must not silently bypass an unresolved send.
                    uncertain = uncertain or error == "idempotent_timeout"
                    retry = error in ("timeout", "idempotent_timeout") and seq <= limits["retries"]
                    if uncertain and error and not retry:
                        error = "pending_check"
                    scores, evidence = await score_answer(data, response, cfg["k"], error, batch)
                    async with in_transaction():
                        attempt = await Attempt.create(
                            item=item,
                            group_no=group,
                            sequence=seq,
                            request_id=request_id,
                            request=request,
                            response=response,
                            error=error,
                            started_at=started,
                        )
                        await save_scores(attempt, scores, evidence)
                        if not retry:
                            if error == "multi_turn_unsupported":
                                item.status = "skipped"
                            elif error == "pending_check":
                                item.status = "pending_check"
                            else:
                                item.status = "failed" if error else "succeeded"
                            await item.save(update_fields=["status"])
                if not retry:
                    return

        await asyncio.gather(
            *(process(item) for item in items if not groups or item.case.case_id in groups)
        )
