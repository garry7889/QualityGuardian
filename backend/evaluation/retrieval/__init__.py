"""Retrieval metrics have no IO, ORM or web dependencies."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Retrieval:
    status: str
    recall: float | None = None
    precision: float | None = None
    hits: tuple[str, ...] = ()
    missed: tuple[str, ...] = ()
    reason: str | None = None


def evaluate_retrieval(
    reference_chunk_ids: Sequence[str],
    ranked_chunk_ids: Sequence[str] | None,
    k: int,
    *,
    expected_refusal: bool = False,
) -> Retrieval:
    """Keep rank order and reference order, including case-sensitive IDs."""
    if type(k) is not int or k < 1:
        raise ValueError("k must be a positive integer")
    for ids in (reference_chunk_ids, ranked_chunk_ids if ranked_chunk_ids is not None else []):
        if not isinstance(ids, (list, tuple)) or not all(isinstance(x, str) and x.strip() for x in ids):
            raise ValueError("chunk ids must be a list of non-empty strings")
    refs = dict.fromkeys(reference_chunk_ids)
    if expected_refusal and refs:
        raise ValueError("expected refusal requires empty references")
    if not refs:
        if not expected_refusal:
            raise ValueError("empty references require explicit refusal intent")
        return Retrieval("not_applicable", reason="expected_no_evidence")
    if ranked_chunk_ids is None:
        return Retrieval("missing", reason="missing_ranking")

    top = dict.fromkeys(ranked_chunk_ids[:k])
    hits = tuple(x for x in top if x in refs)
    missed = tuple(x for x in refs if x not in top)
    return Retrieval("valid", len(hits) / len(refs), len(hits) / k, hits, missed)
