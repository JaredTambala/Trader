"""Exact human candidate execution commands and bounded durable job receipts."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from .contracts import NextDecisionArtifactReference

Identity = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class CandidateExecutionRequest(BaseModel):
    """Pins displayed candidate and the explicitly approved prospective design."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    candidate_sha256: Digest
    proposal_id: Identity
    proposal_sha256: Digest
    approved_protocol_id: Identity
    approved_protocol_sha256: Digest


class CandidateJobIssue(BaseModel):
    """Bounded canonical warning or blocker without hidden execution traces."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    code: str
    message: str
    details: dict[str, JsonValue] = Field(default_factory=dict)


class CandidateExecutionResponse(BaseModel):
    """The existing ResearchJob lifecycle, bound to the human-reviewed candidate."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    candidate_id: str
    candidate_sha256: Digest
    proposal_id: str
    job_id: str
    request_ref: str
    request_digest: Digest
    status: Literal["queued", "running", "partial", "succeeded", "failed", "cancelled", "ambiguous", "reconciliation_required"]
    attempt: int
    lease_expires_at: datetime | None = None
    requested_by: str
    actor: str
    code_identity: str
    environment_identity: str
    produced_artifact_refs: tuple[NextDecisionArtifactReference, ...] = ()
    warnings: tuple[CandidateJobIssue, ...] = ()
    blockers: tuple[CandidateJobIssue, ...] = ()
    retryable: bool
    idempotent_replay: bool = False


class BacktestExecutionConflict(RuntimeError):
    """A scoped key changed its definition, revision, experiment or source intent."""


class BacktestExecutionStorageUnavailable(RuntimeError):
    """Execution storage is absent or incompatible; install it explicitly."""
