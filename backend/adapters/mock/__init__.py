"""Read only checked-in fixtures. A case identifier selects a fixture locally."""

import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)
from pydantic_core import PydanticCustomError

from backend.adapters.qa import EffectiveConfig, Question

EXAMPLES = Path(__file__).resolve().parents[3] / "examples"
Identifier = Annotated[str, StringConstraints(min_length=1, max_length=128, pattern=r"^[^/\s]+$")]
ChunkID = Annotated[str, StringConstraints(min_length=1, max_length=255, pattern=r"^\S+$")]


def reject_dot_segment(value: str) -> str:
    if value in (".", ".."):
        raise PydanticCustomError("dot_segment", "case_id cannot be a URL dot segment")
    return value


CaseID = Annotated[Identifier, AfterValidator(reject_dot_segment)]


class StreamEvent(BaseModel):
    """Synthetic client observation relative to sending this request."""

    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["handshake", "heartbeat", "body", "end"]
    elapsed_ms: int | None = Field(default=None, ge=0)
    text: str = ""


class ExampleResponse(BaseModel):
    """The checked-in Q1 contract requires an explicit citation list."""

    model_config = ConfigDict(extra="forbid", strict=True)
    request_id: Identifier
    case_id: CaseID
    index_version: Identifier
    ranking_stage: Identifier
    ranked_chunk_ids: list[ChunkID] | None = None
    generation_context: list[str] | None = None
    answer: str
    status: Literal["answered", "refused"]
    citations: list[ChunkID]
    effective_config: EffectiveConfig | None = None


def example_inputs() -> tuple[dict, dict]:
    case = json.loads((EXAMPLES / "evaluation/case.json").read_text(encoding="utf-8"))
    chunks = json.loads((EXAMPLES / "knowledge/chunks.json").read_text(encoding="utf-8"))
    # Known locations in the versioned demo, not a full-text search by chunk text.
    chunks["source_text"] = (EXAMPLES / "knowledge/manual.md").read_text(encoding="utf-8")
    lines = chunks["source_text"].splitlines()
    for child in chunks["children"]:
        line = {"A": 3, "B": 5, "C": 7}[child["id"]]
        if lines[line - 1] != child["text"]:
            raise ValueError("example_source_mismatch")
        child["line"] = line
    return case, chunks


class Fixture(ExampleResponse):
    """Custom replays may simulate missing records or timed stream events."""

    # exclude_unset keeps an absent citation record distinct from [].
    citations: list[ChunkID] = Field(default_factory=list)
    stream_events: list[StreamEvent] | None = None
    latency_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def chronological(self):
        last = 0
        ended = False
        for event in self.stream_events or []:
            if ended and event.kind != "end":
                raise ValueError("event_after_end")
            ended = event.kind == "end"
            if event.elapsed_ms is not None:
                if event.elapsed_ms < last:
                    raise ValueError("invalid_event_order")
                if self.latency_ms is not None and event.elapsed_ms > self.latency_ms:
                    raise ValueError("event_after_total_latency")
                last = event.elapsed_ms
        return self


def default_response() -> ExampleResponse:
    return ExampleResponse.model_validate_json((EXAMPLES / "qa/response.json").read_bytes())


def reply(query: Question, fixture: ExampleResponse) -> dict:
    """The mock sees only the three outbound fields and its own reply fixture."""
    if not isinstance(query, Question):
        raise TypeError("expected a Question")
    response = fixture.model_dump(exclude_unset=True)
    # Limit the actual replay before scoring, attribution or common-k recuts.
    # Keep the original fixture frozen and preserve missing versus empty ranks.
    if fixture.ranked_chunk_ids is not None:
        observed = fixture.effective_config.top_k if fixture.effective_config else None
        limit = observed or query.top_k
        response["ranked_chunk_ids"] = fixture.ranked_chunk_ids[:limit]
    return response
