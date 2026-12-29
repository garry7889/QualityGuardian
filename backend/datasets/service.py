"""Validate every row before publication; never infer a refusal from an empty list."""

from collections import Counter
from typing import Annotated, Literal

from fastapi import Body, HTTPException
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)
from tortoise.timezone import now
from tortoise.transactions import in_transaction

from backend.adapters.knowledge import Export
from backend.adapters.mock import CaseID, ChunkID, Identifier, example_inputs
from backend.storage.models import Case, DatasetVersion, EvidenceMap

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Chunk(Input):
    id: ChunkID
    text: Text
    line: int | None = Field(default=None, ge=1)


class Manifest(Input):
    index_version: Identifier
    chunk_size: int | None = Field(default=None, ge=1)
    source: Text
    source_text: str | None = None
    parent_id: ChunkID
    children: list[Chunk]

    @model_validator(mode="after")
    def unique_ids(self):
        ids = [c.id for c in self.children]
        if len(set(ids)) != len(ids) or self.parent_id in ids:
            raise ValueError("child ids must be unique and distinct from parent")
        return self


class ImportBody(Input):
    cases: list = Field(min_length=1)
    chunks: Manifest | Export


class Row(Input):
    case_id: CaseID
    index_version: Identifier
    scenario: Literal["direct", "single_hop", "multi_hop", "refusal", "coreference"]
    question: Text
    ground_truth: Text
    reference_chunk_ids: list[ChunkID]
    kb: Text = Field(default="it", max_length=128)
    history: list[Text] = Field(default_factory=list)
    point_evidence: dict[Text, list[ChunkID]] | None = None
    source_anchor: Text | None = Field(default=None, max_length=512)


def validate_rows(body: ImportBody) -> tuple[list, dict]:
    export = body.chunks.locations() if isinstance(body.chunks, Export) else None
    chunks = set(export) if export else {c.id for c in body.chunks.children}
    counts = Counter(
        r["case_id"] for r in body.cases if isinstance(r, dict) and isinstance(r.get("case_id"), str)
    )
    valid, errors = [], []
    for number, raw in enumerate(body.cases, 1):
        problems = []
        case_id = raw.get("case_id") if isinstance(raw, dict) else None
        if isinstance(case_id, str) and counts[case_id] > 1:
            problems.append("duplicate_case_id")
        try:
            row = Row.model_validate(raw)
        except ValidationError as exc:
            for error in exc.errors(include_input=False):
                loc = error["loc"]
                key = loc[0] if loc and loc[0] in Row.model_fields else "row"
                problems.append(f"{key}:{error['type']}")
        else:
            refs = list(dict.fromkeys(row.reference_chunk_ids))
            row.reference_chunk_ids = refs
            if row.index_version != body.chunks.index_version:
                problems.append("index_version_mismatch")
            if not refs and row.scenario != "refusal":
                problems.append("empty_references")
            if refs and row.scenario == "refusal":
                problems.append("refusal_with_references")
            if set(refs) - chunks:
                problems.append("unknown_child_chunk")
            elif export and (
                row.kb not in ("it", "people", "travel") or any(export[c]["kb"] != row.kb for c in refs)
            ):
                problems.append("wrong_kb")
            if row.scenario == "coreference" and not row.history:
                problems.append("missing_history")
            if row.scenario == "multi_hop":
                if len(refs) < 2:
                    problems.append("insufficient_multi_hop_evidence")
                if row.point_evidence is not None:
                    groups = list(row.point_evidence.values())
                    if len(groups) < 2 or not all(groups) or set().union(*groups) != set(refs):
                        problems.append("invalid_point_evidence")
            if not problems:
                valid.append((number, row))
        if problems:
            errors.append(
                {
                    "row": number,
                    "case_id": case_id if isinstance(case_id, str) else None,
                    "errors": problems,
                }
            )
    return valid, {
        "total": len(body.cases),
        "valid": len(valid),
        "errors": errors,
        "scenario_counts": dict(Counter(row.scenario for _, row in valid)),
        "requires_review": [
            row.case_id for _, row in valid if row.scenario == "multi_hop" and row.point_evidence is None
        ],
    }


async def import_cases(body: Annotated[ImportBody | list, Body()]) -> dict:
    if isinstance(body, list):
        _, chunks = example_inputs()
        if not body:
            raise HTTPException(422, "empty_dataset")
        body = ImportBody(cases=body, chunks=chunks)
    valid, report = validate_rows(body)
    async with in_transaction():
        # Snapshot the source alongside the version. Never open a user-supplied path.
        if isinstance(body.chunks, Export):
            manifest = {
                "snapshot": body.chunks.baseline,
                "source": "T7-1",
                "chunk_size": body.chunks.baseline.get("chunk_size"),
            }
            locations = body.chunks.locations()
        else:
            manifest = body.chunks.model_dump(exclude={"children"})
            locations = {
                c.id: {**body.chunks.model_dump(exclude={"children", "source_text"}), **c.model_dump()}
                for c in body.chunks.children
            }
        draft = await DatasetVersion.create(
            index_version=body.chunks.index_version, report={**report, "manifest": manifest}
        )
        for n, row in valid:
            await Case.create(dataset=draft, case_id=row.case_id, row_number=n, data=row.model_dump())
        if locations:
            await EvidenceMap.bulk_create(
                [
                    EvidenceMap(dataset_id=draft.id, chunk_id=key, location=location)
                    for key, location in locations.items()
                ]
            )
    return {"draft_id": draft.id, **report}


class Publish(Input):
    exclude_invalid: bool = False
    confirm_multi_hop: bool = False


async def publish(draft_id: str, approval: Annotated[Publish, Body()]) -> dict:
    async with in_transaction():
        draft = await DatasetVersion.filter(id=draft_id).select_for_update().first()
        if not draft:
            raise HTTPException(404, "unknown_draft")
        report = draft.report
        if not draft.published_at:
            if not report["valid"]:
                raise HTTPException(409, "no_valid_cases")
            if report["errors"] and not approval.exclude_invalid:
                raise HTTPException(409, "confirm_exclusion_required")
            if report["requires_review"] and not approval.confirm_multi_hop:
                raise HTTPException(409, "confirm_multi_hop_required")
            draft.excluded_rows = [e["row"] for e in report["errors"]]
            draft.published_at = now()
            await draft.save(update_fields=["excluded_rows", "published_at"])
    return {
        "dataset_version_id": draft.id,
        "count": report["valid"],
        "index_version": draft.index_version,
        "excluded_rows": draft.excluded_rows,
    }
