"""Validate canonical session association at experiment producer boundaries.

Session lineage is explicit evidence, not execution authority. The workflow
requester identifies its session; approval still belongs to that session's
operator and the existing protocol approval contract.
"""

from collections.abc import Mapping
import re
from typing import Any

from trader_research.foundation import ResearchArtifactStore, json_payload_hash
from ..agentic.domain import ResearchSession
from ..artifacts import RESEARCH_SESSION
from ..handoffs import ArtifactReportRef


def parse_session_ref(value: Any) -> ArtifactReportRef | None:
    """Parse an optional closed reference; reject malformed or unpinned links."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValueError("session_ref must be a canonical reference or null")
    reference = ArtifactReportRef.from_dict(value)
    validate_session_ref_shape(reference)
    return reference


def validate_session_ref_shape(reference: ArtifactReportRef | None) -> None:
    """Require both the canonical payload hash and immutable session digest."""
    if reference is None:
        return
    if reference.artifact_type != RESEARCH_SESSION:
        raise ValueError("session_ref must identify a research_session")
    for key in ("payload_sha256", "session_digest"):
        value = reference.metadata.get(key)
        if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
            raise ValueError(f"session_ref requires a SHA-256 {key}")


def resolve_session_lineage(
    reference: ArtifactReportRef | None,
    *,
    requested_by: str,
    artifact_store: ResearchArtifactStore,
    approvers: tuple[str, ...] = (),
) -> ResearchSession | None:
    """Re-read exact session identity and its workflow/operator association.

    Args:
        reference: Optional canonical session ref with both immutable digests.
        requested_by: Session ID for a session-associated workflow.
        artifact_store: Canonical session reader.
        approvers: Protocol approvers, each required to be the session operator.

    Returns:
        Verified immutable session, or None for explicitly sessionless work.

    Raises:
        ValueError: Identity, producer, digest, requester or approver mismatch.
    """
    validate_session_ref_shape(reference)
    if reference is None:
        return None
    record = artifact_store.load_artifact_record(reference.artifact_type, reference.artifact_id)
    session = ResearchSession.from_dict(record.payload)
    if (record.artifact_type != RESEARCH_SESSION
            or record.uri != reference.uri or record.domain_owner != reference.domain_owner
            or record.producer_tool != "research_create_agent_session"
            or record.requested_by != session.operator_id or record.actor != "Research Coordinator"
            or record.status != "active" or record.artifact_id != session.session_id):
        raise ValueError("canonical session identity or producer does not match")
    if (json_payload_hash(record.payload) != reference.metadata["payload_sha256"]
            or session.session_digest != reference.metadata["session_digest"]
            or record.source_hash != session.session_digest):
        raise ValueError("canonical session digest has changed")
    if requested_by != session.session_id:
        raise ValueError("session-linked workflow requester must identify its session")
    if any(approver != session.operator_id for approver in approvers):
        raise ValueError("session-linked protocol approvals require the session operator")
    return session


def session_lineage_metadata(reference: ArtifactReportRef | None) -> dict[str, Any]:
    """Project canonical session identity for existing artifact read surfaces."""
    return {
        "session_id": reference.artifact_id if reference else None,
        "session_digest": reference.metadata["session_digest"] if reference else None,
    }
