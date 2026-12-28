"""Read only checked-in fixtures. A case identifier selects a fixture locally."""

import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from backend.adapters.qa import Question

EXAMPLES = Path(__file__).resolve().parents[3] / "examples"
Identifier = Annotated[str, StringConstraints(min_length=1, max_length=128, pattern=r"^[^/\s]+$")]
ChunkID = Annotated[str, StringConstraints(min_length=1, max_length=255, pattern=r"^\S+$")]


class Fixture(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    request_id: Identifier
    case_id: Identifier
    index_version: Identifier
    ranking_stage: Identifier
    ranked_chunk_ids: list[ChunkID] | None = None
    generation_context: list[str] | None = None
    answer: str
    status: Literal["answered", "refused"]
    citations: list[ChunkID]


def example_inputs() -> tuple[dict, dict]:
    case = json.loads((EXAMPLES / "evaluation/case.json").read_text(encoding="utf-8"))
    chunks = json.loads((EXAMPLES / "knowledge/chunks.json").read_text(encoding="utf-8"))
    # Known locations in the versioned demo, not a full-text search by chunk text.
    lines = (EXAMPLES / "knowledge/manual.md").read_text(encoding="utf-8").splitlines()
    for child in chunks["children"]:
        line = {"A": 3, "B": 5, "C": 7}[child["id"]]
        if lines[line - 1] != child["text"]:
            raise ValueError("example_source_mismatch")
        child["line"] = line
    return case, chunks


def default_response() -> Fixture:
    return Fixture.model_validate_json((EXAMPLES / "qa/response.json").read_bytes())


def reply(query: Question, fixture: Fixture) -> dict:
    """The mock sees only the three outbound fields and its own reply fixture."""
    if not isinstance(query, Question):
        raise TypeError("expected a Question")
    return fixture.model_dump(exclude_unset=True)
