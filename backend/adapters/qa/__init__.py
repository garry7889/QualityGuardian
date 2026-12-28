"""T7-2 synchronous JSON boundary. No network access from the offline runner."""

from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, str_strip_whitespace=True)
    question: str = Field(min_length=1)
    kb: str = Field(min_length=1, max_length=128)
    top_k: int = Field(ge=1, le=8, default=3)


class QAResult(BaseModel):
    trace_id: str = Field(min_length=1)
    decision: Literal["ANSWER", "INSUFFICIENT"]
    answer: str
    citations: list
    retrieved_chunk_ids: list[str] | None = None
    cited_chunk_ids: list[str]
    latency_ms: float = Field(ge=0, allow_inf_nan=False)


class QAError(Exception):
    """Only a safe error code reaches the caller."""


async def answer(client: httpx.AsyncClient, query: Question) -> dict:
    """Caller supplies the base URL and auth on a private client, never in the body."""
    try:
        response = await client.post("/api/v1/qa/answer", json=query.model_dump())
    except httpx.RequestError:
        raise QAError("transport_error") from None
    if response.status_code != 200:
        raise QAError(f"http_{response.status_code}")
    try:
        result = QAResult.model_validate_json(response.content, strict=True)
    except ValidationError:
        raise QAError("invalid_response") from None
    return {
        "request_id": result.trace_id,
        "status": "answered" if result.decision == "ANSWER" else "refused",
        "answer": result.answer,
        "ranked_chunk_ids": result.retrieved_chunk_ids,
        "cited_chunk_ids": result.cited_chunk_ids,
        "citations": result.citations,
        "latency_ms": result.latency_ms,
        "generation_context": None,
        "context_status": "pending_context",
        "index_version": None,
        "ranking_stage": None,
    }
