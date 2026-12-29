"""T7-1 export and independent retrieval. Never use these texts as QA context."""

import asyncio
import json
import os
from collections import Counter
from functools import cached_property
from pathlib import Path
from typing import Annotated, Literal

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from backend.adapters.mock import Identifier
from backend.storage.models import DatasetVersion, EvidenceMap

Hash = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
KB = Literal["it", "people", "travel"]
SNAPSHOT = (
    Path(__file__).resolve().parents[3]
    / "docs/collaboration/snapshots/t7-1-11docs-version-health-2026-12-28.json"
)


class Child(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    kb_id: Identifier
    doc_id: Identifier
    generation: Identifier
    chunk_id: Hash
    parent_id: Hash
    content: str = Field(pattern=r"\S")
    content_hash: Hash
    heading_path: str | list[str] | None = None
    page: int | None = Field(default=None, ge=1)
    source: str | None = None


class Export(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    index_version: Identifier
    rows: list[Child]

    # Freeze the same per-document baseline with the import, not at scoring time.
    @cached_property
    def baseline(self):
        # A rebuild needs a separately reviewed server snapshot, never a
        # manifest supplied alongside the caller's own child rows.
        path = Path(os.getenv("KNOWLEDGE_SNAPSHOT_FILE") or SNAPSHOT)
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
            aliases = {k["kb_id"]: k["kb_alias"] for k in info["kbs"]}
            docs = info["documents"]
            if (
                len(aliases) != 3
                or set(aliases.values()) != {"it", "people", "travel"}
                or info["health"]["status"] != "ok"
                or not docs
                or len({d["doc_id"] for d in docs}) != len(docs)
                or any(
                    d["kb_id"] not in aliases
                    or d["status"] != "ready"
                    or not d["name"]
                    or not d["active"]
                    or d["children"] < 1
                    for d in docs
                )
                or (
                    "chunk_size" in info
                    and (type(info["chunk_size"]) is not int or info["chunk_size"] < 1)
                )
            ):
                raise ValueError
            return info
        except (OSError, ValueError, KeyError, TypeError):
            raise ValueError("invalid_knowledge_snapshot") from None

    @model_validator(mode="after")
    def check_export(self):
        if self.baseline.get("index_version", self.index_version) != self.index_version:
            raise ValueError("snapshot_index_mismatch")
        expected = {
            (d["kb_id"], d["doc_id"], d["active"]): d["children"] for d in self.baseline["documents"]
        }
        if Counter((r.kb_id, r.doc_id, r.generation) for r in self.rows) != expected:
            raise ValueError("incomplete_or_stale_export")
        ids = {r.chunk_id for r in self.rows}
        if len(ids) != len(self.rows) or ids.intersection(r.parent_id for r in self.rows):
            raise ValueError("duplicate_or_parent_chunk")
        return self

    def locations(self):
        info = self.baseline
        aliases = {k["kb_id"]: k["kb_alias"] for k in info["kbs"]}
        names = {d["doc_id"]: d["name"] for d in info["documents"]}
        return {
            r.chunk_id: {
                **r.model_dump(exclude={"content"}),
                "id": r.chunk_id,
                "text": r.content,
                "source": names[r.doc_id],
                "kb": aliases[r.kb_id],
                "index_version": self.index_version,
            }
            for r in self.rows
        }


class Retrieve(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    dataset_version_id: Identifier
    kb: KB
    query: str = Field(pattern=r"\S")
    top_k: int = Field(default=3, ge=1, le=8)
    mode: Literal["hybrid", "bm25", "vector"] = "hybrid"


async def retrieve(body: Retrieve) -> dict:
    dataset = await DatasetVersion.get_or_none(id=body.dataset_version_id)
    if not dataset or not dataset.published_at or "snapshot" not in dataset.report.get("manifest", {}):
        raise HTTPException(409, "published_export_required")
    info = dataset.report["manifest"]["snapshot"]
    kb_id = next(k["kb_id"] for k in info["kbs"] if k["kb_alias"] == body.kb)
    base = os.getenv("KNOWLEDGE_BASE_URL")
    key = os.getenv(f"KNOWLEDGE_{body.kb.upper()}_API_KEY")
    if not base or not key:
        raise HTTPException(503, "knowledge_not_configured")
    payload = {
        "kb_id": kb_id,
        "query": body.query,
        "mode": body.mode,
        "threshold": None,
        "top_k": body.top_k,
    }
    codes = []
    async with httpx.AsyncClient(base_url=base, headers={"X-API-Key": key}, timeout=30) as client:
        for attempt in range(3):
            try:
                reply = await client.post("/api/v1/retrieve", json=payload)
            except httpx.RequestError:
                raise HTTPException(502, "knowledge_transport_error") from None
            codes.append(reply.status_code)
            if reply.status_code == 200:
                break
            # T7-1 Q7 only. T7-2 never retries non-200 QA calls.
            retryable = reply.status_code == 429 or (
                reply.status_code == 502 and b"EMBEDDING_FAILED" in reply.content
            )
            delay = reply.headers.get("Retry-After", str(attempt + 1))
            if attempt == 2 or not retryable or not delay.isdigit() or len(delay) > 2 or int(delay) > 30:
                raise HTTPException(502, {"upstream_statuses": codes})
            await asyncio.sleep(int(delay))
    try:
        results = reply.json()["results"]
        if not isinstance(results, list):
            raise TypeError
        ids = [r["chunk_id"] for r in results]
        if not all(isinstance(key, str) for key in ids):
            raise TypeError
        known = {
            c.chunk_id: c.location for c in await EvidenceMap.filter(dataset=dataset, chunk_id__in=ids)
        }
        for hit in results:
            loc = known[hit["chunk_id"]]
            if loc["kb_id"] != kb_id or any(
                hit[k] != loc[k]
                for k in ("kb_id", "doc_id", "generation", "parent_id", "content_hash")
                if k in hit
            ):
                raise ValueError
    except (KeyError, TypeError, ValueError):
        raise HTTPException(502, "invalid_or_stale_retrieval") from None
    return {
        "request_id": reply.headers.get("X-Request-ID"),
        "mode": body.mode,
        "ranking_stage": "t7_1_raw",
        "ranked_chunk_ids": ids,
        "index_version": dataset.index_version,
        "upstream_statuses": codes,
    }
