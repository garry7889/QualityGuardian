"""Create an immutable run and execute a single offline attempt per case."""

from fastapi import HTTPException
from pydantic import Field
from tortoise.exceptions import IntegrityError
from tortoise.expressions import Q
from tortoise.functions import Count
from tortoise.timezone import now
from tortoise.transactions import in_transaction

from backend.adapters import mock
from backend.adapters.qa import Question
from backend.datasets.service import Input
from backend.evaluation.retrieval import evaluate_retrieval
from backend.storage.models import (
    Attempt,
    Case,
    DatasetVersion,
    EvidenceMap,
    Run,
    RunCase,
    Score,
    new_id,
)

from .scoring import evaluate, faithfulness_reason, summarize

DEFAULT_STAGE = "post_rerank"


def ranking_stage(run: Run) -> str:
    return run.config.get("ranking_stage", DEFAULT_STAGE)


class StartRun(Input):
    dataset_version_id: mock.Identifier
    operation_id: mock.Identifier = Field(default_factory=new_id)
    k: int = Field(default=3, ge=1, le=8)
    ranking_stage: mock.Identifier = DEFAULT_STAGE
    responses: list[mock.Fixture] | None = None


async def start(body: StartRun) -> tuple[Run, dict[str, mock.Fixture] | None]:
    dataset = await DatasetVersion.get_or_none(id=body.dataset_version_id)
    if not dataset:
        raise HTTPException(404, "unknown_dataset")
    if not dataset.published_at:
        raise HTTPException(409, "not_published")
    config = {
        "k": body.k,
        "ranking_stage": body.ranking_stage,
        "adapter": "mock",
        "judge_status": "not_run",
        "index_version": dataset.index_version,
        "fixtures": None
        if body.responses is None
        else [f.model_dump(exclude_unset=True) for f in body.responses],
    }
    previous = await Run.get_or_none(operation_id=body.operation_id)
    if not previous:
        cases = await Case.filter(dataset=dataset).order_by("row_number")
        if body.responses is None:
            baseline, _ = mock.example_inputs()
            fixtures = {baseline["case_id"]: mock.default_response()}
            # Never attach Q1's answer to another question reusing its ID.
            for case in cases:
                if case.case_id == baseline["case_id"] and (
                    case.data["question"] != baseline["question"] or case.data["kb"] != "it"
                ):
                    fixtures.clear()
        else:
            fixtures = {f.case_id: f for f in body.responses}
            if len(fixtures) != len(body.responses) or len(
                {f.request_id for f in body.responses}
            ) != len(fixtures):
                raise HTTPException(422, "duplicate_fixture_or_request")
            if fixtures.keys() - {c.case_id for c in cases}:
                raise HTTPException(422, "unknown_fixture_case")
        try:
            async with in_transaction():
                run = await Run.create(dataset=dataset, config=config, operation_id=body.operation_id)
                for case in cases:
                    await RunCase.create(run=run, case=case)
            return run, fixtures
        except IntegrityError:
            previous = await Run.get_or_none(operation_id=body.operation_id)
            if not previous:
                raise
    previous_config = {"ranking_stage": DEFAULT_STAGE, **previous.config}
    if previous.dataset_id != body.dataset_version_id or previous_config != config:
        raise HTTPException(409, "operation_id_conflict")
    return previous, None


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
    return None


async def execute(run: Run, fixtures: dict[str, mock.Fixture]) -> None:
    items = await RunCase.filter(run=run).select_related("case")
    for item in items:
        started = now()
        case = item.case
        data = case.data
        fixture = fixtures.get(case.case_id)
        request = response = None
        if data["scenario"] == "coreference" or data["history"]:
            error = "multi_turn_unsupported"
        else:
            query = Question(question=data["question"], kb=data["kb"], top_k=run.config["k"])
            request = query.model_dump()
            response = mock.reply(query, fixture) if fixture else None
            error = validation_error(data, response, ranking_stage(run))

        scores = evaluate(data, response, run.config["k"], error)
        async with in_transaction():
            attempt = await Attempt.create(
                item=item,
                request_id=response["request_id"] if response else new_id(),
                request=request,
                response=response,
                error=error,
                started_at=started,
            )
            for metric, values in scores.items():
                await Score.create(attempt=attempt, metric=metric, **values)
            if error == "multi_turn_unsupported":
                item.status = "skipped"
            else:
                item.status = "failed" if error else "succeeded"
            await item.save(update_fields=["status"])


async def get_run(run_id: str) -> Run:
    run = await Run.get_or_none(id=run_id)
    if not run:
        raise HTTPException(404, "unknown_run")
    return run


def describe(run: Run) -> dict:
    return {
        "run_id": run.id,
        "dataset_version_id": run.dataset_id,
        "operation_id": run.operation_id,
        "ranking_stage": ranking_stage(run),
        **{key: v for key, v in run.config.items() if key != "fixtures"},
    }


def runs_with_counts():
    return Run.annotate(
        case_count=Count("items"),
        pending=Count("items", _filter=Q(items__status="pending")),
    ).order_by("-created_at", "-id")


async def list_runs() -> dict:
    return {
        "items": [
            {
                **describe(run),
                "created_at": run.created_at,
                "total": run.case_count,
                "pending": run.pending,
                "processed": run.case_count - run.pending,
                "status": "running" if run.pending else "completed",
            }
            for run in await runs_with_counts()
        ]
    }


def selected_attempt(item: RunCase) -> Attempt | None:
    # Select a whole attempt, never the most favorable score from each request.
    ordered = sorted(item.attempts, key=lambda a: (a.group_no, a.sequence), reverse=True)
    return next((a for a in ordered if not a.error), ordered[0] if ordered else None)


def snapshot(item: RunCase, run: Run, attempt: Attempt | None, recompute: bool = False) -> dict:
    record = {
        "case_id": item.case.case_id,
        "scenario": item.case.data["scenario"],
        "status": item.status,
        "scores": {},
        "error": None,
    }
    if attempt:
        response = attempt.response
        error = attempt.error
        # Pre-stage R1 snapshots used the Q1 default and may contain mixed
        # rankings or incorrect judge states. Revalidate without rewriting them.
        if "ranking_stage" not in run.config:
            recompute = True
            error = error or validation_error(item.case.data, response, DEFAULT_STAGE)
            if error and item.status == "succeeded":
                record["status"] = "failed"
        record.update(
            attempt_id=attempt.id,
            request_id=attempt.request_id,
            answer_status=response["status"] if response and not error else None,
            error=error,
        )
        if recompute:
            record["scores"] = evaluate(item.case.data, response, run.config["k"], error)
        else:
            for score in sorted(attempt.scores, key=lambda s: s.revision):
                record["scores"][score.metric] = {
                    "status": score.status,
                    "value": score.value,
                    "reason": score.reason,
                }
            # Keep snapshots from before context_missing consistent with recomputation.
            faithfulness = record["scores"].get("faithfulness")
            if faithfulness and faithfulness["reason"] == "judge_disabled":
                faithfulness["reason"] = faithfulness_reason(response, error)
    return record


def items_for(run: Run):
    return (
        RunCase.filter(run=run)
        .select_related("case")
        .prefetch_related("attempts__scores")
        .order_by("case__row_number")
    )


async def summary(run_id: str, recompute: bool = False) -> dict:
    run = await get_run(run_id)
    rows = [snapshot(item, run, selected_attempt(item), recompute) for item in await items_for(run)]
    progress = {
        s: sum(row["status"] == s for row in rows) for s in ("succeeded", "failed", "skipped", "pending")
    }
    return {
        **describe(run),
        "total": len(rows),
        **progress,
        "processed": len(rows) - progress["pending"],
        "refused": sum(row.get("answer_status") == "refused" for row in rows),
        "status": "running" if progress["pending"] else "completed",
        "metrics": summarize(rows),
        "cases": rows,
    }


async def detail(run_id: str, case_id: str) -> dict:
    run = await get_run(run_id)
    item = await items_for(run).filter(case__case_id=case_id).first()
    if not item:
        raise HTTPException(404, "unknown_case")
    attempt = selected_attempt(item)
    record = {**describe(run), **snapshot(item, run, attempt), **item.case.data}
    if attempt:
        record.update(
            request=attempt.request,
            response=attempt.response,
            started_at=attempt.started_at,
            finished_at=attempt.finished_at,
        )
        if not record["error"]:
            ranking = attempt.response.get("ranked_chunk_ids")
            result = evaluate_retrieval(
                record["reference_chunk_ids"],
                ranking,
                run.config["k"],
                expected_refusal=record["scenario"] == "refusal",
            )
            if result.status == "valid":
                record.update(hits=result.hits, missed=result.missed)
    ids = set(item.case.data["reference_chunk_ids"])
    if attempt and attempt.response and not record["error"]:
        ids.update(attempt.response.get("ranked_chunk_ids") or [])
        ids.update(attempt.response["citations"])
    chunks = await EvidenceMap.filter(dataset_id=run.dataset_id, chunk_id__in=ids) if ids else []
    record["evidence"] = {c.chunk_id: c.location for c in chunks}
    return record
