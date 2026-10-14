"""Closed human review commands and prospective experiment projections."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue


class ProtocolReviewPins(BaseModel):
    """Exact proposal and optional canonical session identity seen by the human."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    proposal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    design_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    session_id: str | None = None
    session_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class ProtocolDecisionRequest(ProtocolReviewPins):
    """An explicit owner decision; revision requests never carry replacement design."""

    idempotency_key: str = Field(min_length=1, max_length=200, pattern=r"\S")
    decision: Literal["approve", "deny", "revise"]
    rationale: str = Field(min_length=1, max_length=4000, pattern=r"\S")


class ProtocolDecisionReceipt(BaseModel):
    """Durable decision on exactly one proposal without execution authority."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    decision_id: str
    proposal_id: str
    pins: ProtocolReviewPins
    decision: Literal["approve", "deny", "revise"]
    rationale: str
    operator_id: str
    decided_at: datetime
    protocol_id: str | None
    protocol_sha256: str | None


class ProtocolReviewResponse(BaseModel):
    """Prospective design and immutable decision; referenced artifact bodies stay sealed."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    proposal_id: str
    objective_id: str
    owner_id: str
    pins: ProtocolReviewPins
    protocol_id: str
    design: dict[str, JsonValue]
    decision: ProtocolDecisionReceipt | None = None
    permitted_decisions: tuple[Literal["approve", "deny", "revise"], ...] = ()
    limitations: tuple[str, ...] = (
        "Approval does not execute an experiment or establish scientific validity.",
        "A revision request requires a new proposal and a separate human approval.",
    )
