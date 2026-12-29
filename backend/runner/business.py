"""Bind local US26 evidence to the exact attempt shown to the reviewer."""

from typing import Annotated

from fastapi import Body, HTTPException
from pydantic import Field, StringConstraints
from tortoise.exceptions import IntegrityError
from tortoise.transactions import in_transaction

from backend.adapters.mock import CaseID, ChunkID, Identifier
from backend.datasets.service import Input
from backend.evaluation.business import cited_ids
from backend.storage.models import BusinessReview, EvidenceMap, Run

from . import service

Reference = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[\w.-]+$")]


class Answer(Input):
    all_points_correct: bool
    conflict: bool


class Refusal(Input):
    explicit_insufficiency: bool
    fabricated: bool


class Pair(Input):
    claim_id: Reference
    chunk_id: ChunkID
    supported: bool


class Assessment(Input):
    case_id: CaseID
    attempt_id: Identifier
    revision: int = Field(ge=0)
    evidence_ref: Reference
    answer: Answer | None = None
    refusal: Refusal | None = None
    pairs: list[Pair] | None = Field(default=None, min_length=1)


def validate(
    review: Assessment, case: dict, response: dict, locations: dict, previous: dict
) -> dict:
    refused = response["status"] == "refused"
    expected = case["scenario"] == "refusal"
    if review.answer and (refused or expected):
        raise HTTPException(422, "unexpected_answer_review")
    if review.refusal and not (refused and expected):
        raise HTTPException(422, "unexpected_refusal_review")
    if not (review.answer or review.refusal or review.pairs):
        raise HTTPException(422, "empty_review")
    pairs = {}
    if review.pairs:
        # Check actual cited IDs, not candidates or reference answers. The
        # reviewer supplies the claim mapping, never the validity of a chunk.
        if {p.chunk_id for p in review.pairs} != cited_ids(response):
            raise HTTPException(422, "citation_set_mismatch")
        for p in review.pairs:
            key = (p.claim_id, p.chunk_id)
            if key in pairs and pairs[key]["supported"] != p.supported:
                raise HTTPException(422, "conflicting_citation")
            location = locations.get(p.chunk_id)
            valid = bool(
                location
                and location.get("index_version") == case["index_version"]
                and location.get("kb", case["kb"]) == case["kb"]
                and location.get("text", "").strip()
            )
            pairs[key] = {**p.model_dump(), "valid_id": valid}
    # A cited chunk can support one claim but contradict another. Preserve the
    # identities of all reviewed pairs even when the set of chunk IDs is unchanged.
    if (
        (previous.get("answer") and not review.answer)
        or (previous.get("refusal") and not review.refusal)
        or any((p["claim_id"], p["chunk_id"]) not in pairs for p in previous.get("pairs", []))
    ):
        raise HTTPException(422, "incomplete_business_revision")
    return {
        **review.model_dump(exclude={"revision", "pairs"}, exclude_none=True),
        "pairs": list(pairs.values()),
    }


async def record_reviews(
    run_id: str, body: Annotated[list[Assessment], Body(min_length=1)]
) -> dict:
    if len({r.case_id for r in body}) != len(body):
        raise HTTPException(422, "duplicate_case_review")
    try:
        async with in_transaction():
            run = await Run.filter(id=run_id).select_for_update().first()
            if not run:
                raise HTTPException(404, "unknown_run")
            items = {i.case.case_id: i for i in await service.items_for(run)}
            locations = {
                c.chunk_id: c.location for c in await EvidenceMap.filter(dataset_id=run.dataset_id)
            }
            records = []
            for review in body:
                item = items.get(review.case_id)
                if not item:
                    raise HTTPException(404, "unknown_case")
                attempt = service.selected_attempt(item)
                if not attempt or attempt.id != review.attempt_id:
                    raise HTTPException(409, "stale_attempt")
                row = service.snapshot(item, run, attempt)
                if row["business"] is None:
                    raise HTTPException(409, "successful_attempt_required")
                if review.revision != row["business"]["revision"]:
                    raise HTTPException(409, "stale_business_revision")
                response, _ = service.outcome(attempt)
                previous = max(attempt.business_reviews, key=lambda r: r.revision, default=None)
                data = validate(
                    review, item.case.data, response, locations, previous.data if previous else {}
                )
                records.append(
                    BusinessReview(attempt_id=attempt.id, revision=review.revision + 1, data=data)
                )
            await BusinessReview.bulk_create(records)
    except IntegrityError:
        raise HTTPException(409, "stale_business_revision") from None
    return {"run_id": run_id, "recorded": len(records)}
