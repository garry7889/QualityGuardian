"""T7-2 synchronous JSON boundary. No labels, history or retrieval side calls."""

from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, str_strip_whitespace=True)
    question: str = Field(min_length=1)
    kb: str = Field(min_length=1, max_length=128)
    top_k: int = Field(ge=1, le=8, default=3)


class EffectiveConfig(BaseModel):
    """Optional execution evidence. Never sent in a QA question."""

    model_config = ConfigDict(strict=True, extra="forbid")
    top_k: int | None = Field(default=None, ge=1, le=8)
    rerank: bool | None = None
    service_version: str | None = Field(default=None, min_length=1, max_length=128)


class QAResult(BaseModel):
    model_config = ConfigDict(strict=True)
    trace_id: str = Field(min_length=1, max_length=128)
    request_id: str | None = None
    decision: Literal["ANSWER", "INSUFFICIENT"]
    answer: str
    generation_context: list[str] | None = None
    index_version: str | None = None
    ranking_stage: str | None = None
    case_id: str | None = None
    citations: list
    retrieved_chunk_ids: list[str] | None = None
    cited_chunk_ids: list[str]
    latency_ms: float = Field(ge=0, allow_inf_nan=False)
    effective_config: EffectiveConfig | None = None

    @field_validator("citations")
    @classmethod
    def check_chunk_ids(cls, entries: list) -> list:
        # Reject malformed explicit IDs before filtering citation metadata.
        for entry in entries:
            if (
                isinstance(entry, dict)
                and "chunk_id" in entry
                and not isinstance(entry["chunk_id"], str)
            ):
                raise ValueError("invalid_chunk_id")
        return entries


class QAError(Exception):
    """Only a safe error code reaches the caller."""


async def answer(
    client: httpx.AsyncClient,
    query: Question,
    *,
    request_id: str | None = None,
    operation: str | None = None,
) -> dict:
    """Caller supplies the base URL and auth on a private client, never in the body."""
    try:
        headers = {"X-Request-ID": request_id} if request_id else {}
        if operation:
            headers["Idempotency-Key"] = operation
        outgoing = client.build_request(
            "POST", "/api/v1/qa/answer", json=query.model_dump(), headers=headers
        )
        # Keep connection pooling without passing one case's session to another.
        outgoing.headers.pop("cookie", None)
        response = await client.send(outgoing)
    except (httpx.ConnectTimeout, httpx.PoolTimeout):
        raise QAError("timeout") from None
    except httpx.ConnectError:
        raise QAError("transport_error") from None
    except httpx.TimeoutException:
        raise QAError("idempotent_timeout" if operation else "pending_check") from None
    except httpx.RequestError:
        # A write/read failure or truncated response cannot prove non-delivery.
        raise QAError("pending_check") from None
    if response.status_code != 200:
        raise QAError(f"http_{response.status_code}")
    try:
        result = QAResult.model_validate_json(response.content, strict=True)
    except ValidationError:
        raise QAError("invalid_response") from None
    return normalize(result, request_id)


def normalize(result: QAResult, request_id: str | None) -> dict:
    """Use the same allowlist for live and manually recovered receipts."""
    if request_id and result.request_id is not None and result.request_id != request_id:
        raise QAError("request_mismatch")
    return {
        "request_id": request_id or result.trace_id,
        "status": "answered" if result.decision == "ANSWER" else "refused",
        "answer": result.answer,
        "ranked_chunk_ids": result.retrieved_chunk_ids,
        "cited_chunk_ids": result.cited_chunk_ids,
        "citations": result.cited_chunk_ids,
        "citation_details": [
            {
                k: v
                for k, v in entry.items()
                if k in ("chunk_id", "id", "doc_id", "page", "source") and type(v) in (int, str)
            }
            for entry in result.citations
            if isinstance(entry, dict)
        ],
        "trace_id": result.trace_id,
        "case_id": result.case_id,
        "latency_ms": result.latency_ms,
        "generation_context": result.generation_context,
        "context_status": "provided" if result.generation_context else "pending_context",
        "index_version": result.index_version,
        "ranking_stage": result.ranking_stage,
        **({"effective_config": result.effective_config.model_dump()} if result.effective_config else {}),
    }
