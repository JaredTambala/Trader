"""Resolve exact methodology candidates and expand their local evidence windows.

Source authority and evidence-role selection remain with the calling services.
This module owns only shared selector validation and deterministic neighbour order.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from trader_research.foundation.artifacts import ResearchArtifactStore, load_artifact_ref
from trader_research.governance.artifacts import METHODOLOGY_CANDIDATE
from .domain import KnowledgeChunk, MethodologyCandidate


def resolve_candidate(
    artifact_store: ResearchArtifactStore,
    *,
    methodology_candidate_id: str | None,
    methodology_candidate_uri: str | None,
    methodology_candidate: Mapping[str, Any] | None,
) -> MethodologyCandidate:
    """Resolve exactly one inline, ID or URI candidate and verify its artifact type."""
    supplied = [
        bool(methodology_candidate_id),
        bool(methodology_candidate_uri),
        methodology_candidate is not None,
    ]
    if sum(supplied) != 1:
        raise ValueError(
            "exactly one of methodology_candidate_id, methodology_candidate_uri, or methodology_candidate is required"
        )
    if methodology_candidate is not None:
        payload = methodology_candidate
    elif methodology_candidate_uri:
        payload = load_artifact_ref(artifact_store, METHODOLOGY_CANDIDATE, methodology_candidate_uri)
    else:
        payload = artifact_store.load_artifact(METHODOLOGY_CANDIDATE, str(methodology_candidate_id))
    if payload.get("artifact_type") != METHODOLOGY_CANDIDATE:
        raise ValueError("methodology candidate artifact_type must be methodology_candidate")
    return MethodologyCandidate.from_dict(payload)


def expand_neighbors(
    chunk: KnowledgeChunk,
    source_chunks: Sequence[KnowledgeChunk],
    neighbor_radius: int,
) -> tuple[KnowledgeChunk, ...]:
    """Return ordinal-bounded neighbours in stable order, or the original chunk."""
    lower = chunk.ordinal - neighbor_radius
    upper = chunk.ordinal + neighbor_radius
    return tuple(
        item
        for item in sorted(source_chunks, key=lambda candidate: (candidate.ordinal, candidate.chunk_id))
        if lower <= item.ordinal <= upper
    ) or (chunk,)
