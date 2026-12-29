"""Publish run snapshots and query whole selected attempts."""

from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import Field
from tortoise.exceptions import IntegrityError
from tortoise.expressions import Q
from tortoise.functions import Count
from tortoise.transactions import in_transaction

from backend.adapters import mock
from backend.datasets.service import Input
from backend.evaluation.business import observation
from backend.evaluation.judge import pair_scores, replay
from backend.evaluation.retrieval import evaluate_retrieval
from backend.storage.models import (
    Attempt,
    Case,
    DatasetVersion,
    EvidenceMap,
    Run,
    RunCase,
    new_id,
)

from .actions import reviews_for
from .execution import policy, validation_error
from .scoring import dashboard, evaluate, faithfulness_reason

DEFAULT_STAGE = "post_rerank"


def ranking_stage(run: Run) -> str:
    return run.config.get("ranking_stage", DEFAULT_STAGE)


class StartRun(Input):
    dataset_version_id: mock.Identifier
    operation_id: mock.Identifier = Field(default_factory=new_id)
    k: int = Field(default=3, ge=1, le=8)
    top_k: int | None = Field(default=None, ge=1, le=8)
    ranking_stage: mock.Identifier = DEFAULT_STAGE
    adapter: Literal["mock", "qa"] = "mock"
    judge: bool = False
    mock_timeouts: dict[mock.CaseID, Annotated[int, Field(ge=0, le=3)]] = Field(default_factory=dict)
    responses: list[mock.Fixture] | None = None


async def start(body: StartRun) -> tuple[Run, dict[str, mock.ExampleResponse] | None]:
    dataset = await DatasetVersion.get_or_none(id=body.dataset_version_id)
    if not dataset:
        raise HTTPException(404, "unknown_dataset")
    if not dataset.published_at:
        raise HTTPException(409, "not_published")
    if body.adapter == "qa":
        if (
            body.responses is not None
            or body.mock_timeouts
            or body.ranking_stage not in (DEFAULT_STAGE, "final")
        ):
            raise HTTPException(422, "invalid_qa_parameters")
        if "snapshot" not in dataset.report.get("manifest", {}):
            raise HTTPException(409, "published_export_required")
    config = {
        "k": body.k,
        "top_k": body.top_k or body.k,
        "ranking_stage": body.ranking_stage,
        "adapter": body.adapter,
        "judge_status": "enabled" if body.judge else "not_run",
        "mock_timeouts": body.mock_timeouts,
        "index_version": dataset.index_version,
        "fixtures": None
        if body.responses is None
        else [f.model_dump(exclude_unset=True) for f in body.responses],
    }
    previous = await Run.get_or_none(operation_id=body.operation_id)
    if not previous:
        cases = await Case.filter(dataset=dataset).order_by("row_number")
        config.update(policy(body.adapter, body.judge))
        if body.mock_timeouts.keys() - {c.case_id for c in cases}:
            raise HTTPException(422, "unknown_fixture_case")
        if body.adapter == "qa":
            fixtures = {}
        elif body.responses is None:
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
        if body.responses is None:
            config["default_fixtures"] = [v.model_dump(exclude_unset=True) for v in fixtures.values()]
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
    previous_config = {
        "ranking_stage": DEFAULT_STAGE,
        "mock_timeouts": {},
        "top_k": previous.config["k"],
        **previous.config,
    }
    if (
        "retest" in previous.config
        or previous.dataset_id != body.dataset_version_id
        or any(previous_config.get(k) != v for k, v in config.items())
    ):
        raise HTTPException(409, "operation_id_conflict")
    return previous, None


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
        "requested_top_k": run.config.get("top_k", run.config["k"]),
        "ranking_stage": ranking_stage(run),
        **{
            key: v
            for key, v in run.config.items()
            if key in {"k", "adapter", "index_version", "judge_status", "policy"}
        },
    }


def runs_with_counts():
    return Run.annotate(
        case_count=Count("items"),
        pending=Count("items", _filter=Q(items__status__in=["pending", "pending_check"])),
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


def outcome(attempt: Attempt) -> tuple[dict | None, str | None]:
    if attempt.resolution:
        if attempt.resolution.decision == "not_received":
            return None, "not_received"
        response = attempt.resolution.response
        if response["request_id"] != attempt.request_id:
            # Keep the raw receipt ID in history and the current request ID in both views.
            response = {
                **response,
                "receipt_request_id": response["request_id"],
                "request_id": attempt.request_id,
            }
        return response, None
    return attempt.response, attempt.error


def selected_attempt(item: RunCase) -> Attempt | None:
    # Select a whole attempt, never the most favorable score from each request.
    ordered = sorted(item.attempts, key=lambda a: (a.group_no, a.sequence), reverse=True)
    return next((a for a in ordered if not outcome(a)[1]), ordered[0] if ordered else None)


def snapshot(item: RunCase, run: Run, attempt: Attempt | None, recompute: bool = False) -> dict:
    record = {
        "case_id": item.case.case_id,
        "scenario": item.case.data["scenario"],
        "status": item.status,
        "business": None,
        "scores": {},
        "error": None,
    }
    if item.status == "pending":
        attempt = None
    info = attempt.judgment.data if attempt and attempt.judgment else {}
    response, error = outcome(attempt) if attempt else (None, "pending")
    exclusion = error or "judge_disabled"
    record.update(
        judge=info.get("judge", {}),
        score_refs={},
        ragas=info.get(
            "ragas",
            {
                "status": "not_run",
                "value": None,
                "custom": None,
                "delta": None,
                "exclusion": exclusion,
                "version": run.config.get("judge_config", {}).get("ragas_version"),
            },
        ),
    )
    if attempt:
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
        if record["status"] == "succeeded" and not error:
            review = max(attempt.business_reviews, key=lambda r: r.revision, default=None)
            record["business"] = observation(record["scenario"], response, review, run.config["adapter"])
        for score in sorted(attempt.scores, key=lambda s: s.revision):
            record["score_refs"][score.metric] = {"score_id": score.id, "revision": score.revision}
            missing_value = score.status == "valid" and score.value is None
            record["scores"][score.metric] = {
                "status": "failed" if missing_value else score.status,
                "value": score.value if score.status == "valid" else None,
                "reason": score.reason or ("missing_score_value" if missing_value else None),
            }
        if recompute:
            deterministic = evaluate(item.case.data, response, run.config["k"], error)
            if "judge_config" in run.config:
                for metric in ("faithfulness", "relevancy"):
                    deterministic[metric] = record["scores"][metric]
            record["scores"] = deterministic
            if info:
                replay(record, info["judge_trace"], initial_revision=info.get("initial_revision", 1))
        else:
            # Keep snapshots from before context_missing consistent with recomputation.
            faithfulness = record["scores"].get("faithfulness")
            if faithfulness and faithfulness["reason"] == "judge_disabled":
                faithfulness["reason"] = faithfulness_reason(response, error)
        if info:
            record["ragas"] = pair_scores(record["ragas"], record["scores"]["faithfulness"])
    return record


def items_for(run: Run):
    return (
        RunCase.filter(run=run)
        .select_related("case")
        .prefetch_related(
            "attempts__scores", "attempts__judgment", "attempts__resolution", "attempts__business_reviews"
        )
        .order_by("case__row_number")
    )


async def summary(run_id: str, recompute: bool = False) -> dict:
    run = await get_run(run_id)
    rows = [snapshot(item, run, selected_attempt(item), recompute) for item in await items_for(run)]
    progress = {
        s: sum(row["status"] == s for row in rows)
        for s in ("succeeded", "failed", "skipped", "pending", "pending_check")
    }
    progress["pending"] += progress["pending_check"]
    linked = {}
    if "retest" in run.config:
        from backend.experiments.retests import results

        linked["retest"] = await results(run.config["retest"], rows)
    return {
        **describe(run),
        **linked,
        "total": len(rows),
        **progress,
        "processed": len(rows) - progress["pending"],
        "refused": sum(row.get("answer_status") == "refused" for row in rows),
        "status": "running" if progress["pending"] else "completed",
        **dashboard(rows),
        "cases": rows,
    }


async def detail(run_id: str, case_id: str) -> dict:
    run = await get_run(run_id)
    item = await items_for(run).filter(case__case_id=case_id).first()
    if not item:
        raise HTTPException(404, "unknown_case")
    attempt = selected_attempt(item)
    record = {**describe(run), **snapshot(item, run, attempt), **item.case.data}
    record["judge_config"] = run.config.get("judge_config")
    record["judge_trace"] = attempt.judgment.data["judge_trace"] if attempt and attempt.judgment else []
    record["attempts"] = [
        {
            "attempt_id": a.id,
            "group_no": a.group_no,
            "sequence": a.sequence,
            "operation_id": f"{run.id}-{item.id}-{a.group_no}",
            "request_id": a.request_id,
            "request": a.request,
            "response": a.response,
            "error": a.error,
            "resolution": {
                "decision": a.resolution.decision,
                "evidence_ref": a.resolution.evidence_ref,
                "created_at": a.resolution.created_at,
                "response": a.resolution.response,
            }
            if a.resolution
            else None,
            "started_at": a.started_at,
            "finished_at": a.finished_at,
        }
        for a in sorted(item.attempts, key=lambda a: (a.group_no, a.sequence))
    ]
    record["reviews"] = await reviews_for([v["score_id"] for v in record["score_refs"].values()])
    history = attempt.business_reviews if attempt and record["business"] else []
    record["business_reviews"] = [
        {"revision": review.revision, "created_at": review.created_at, **review.data}
        for review in sorted(history, key=lambda r: r.revision)
    ]
    if item.status == "pending":
        attempt = None
    if attempt:
        response, _ = outcome(attempt)
        record.update(
            request=attempt.request,
            response=response,
            started_at=attempt.started_at,
            finished_at=attempt.finished_at,
        )
        if not record["error"]:
            ranking = response.get("ranked_chunk_ids")
            result = evaluate_retrieval(
                record["reference_chunk_ids"],
                ranking,
                run.config["k"],
                expected_refusal=record["scenario"] == "refusal",
            )
            if result.status == "valid":
                record.update(hits=result.hits, missed=result.missed)
    ids = set(item.case.data["reference_chunk_ids"])
    if attempt and response and not record["error"]:
        ids.update(response.get("ranked_chunk_ids") or [])
        ids.update(response.get("citations") or [])
        ids.update(e["chunk_id"] for e in response.get("citation_details", []) if "chunk_id" in e)
    chunks = await EvidenceMap.filter(dataset_id=run.dataset_id, chunk_id__in=ids) if ids else []
    record["evidence"] = {c.chunk_id: c.location for c in chunks}
    return record
