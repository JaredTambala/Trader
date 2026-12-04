"""Source-free HTTP projections over canonical component and conversation services."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from trader_research.foundation import ArtifactReference
from trader_research.governance import AuthoringReservation, ComponentDecisionReceipt
from trader_research.governance.agentic import (
    AttemptStatus, ConversationAttempt, ConversationContext, PublicSnapshot, PublicTurn, TurnDispatch, TurnReceipt,
)


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ComponentCreateRequest(_Closed):
    """Canonical Methodology proposal; domain validation owns its semantic fields."""

    definition: dict[str, Any]


class ComponentOpenRequest(_Closed):
    """Open an existing canonical lineage root without implying acceptance."""

    definition_ref: ArtifactReference


class ComponentRevisionRequest(_Closed):
    """Manual meaning successor and working selection admitted in one transaction."""

    operation_key: str = Field(min_length=1, max_length=200)
    expected_revision: int = Field(strict=True, ge=0)
    base_ref: ArtifactReference
    rationale: str = Field(min_length=1, max_length=4000)
    definition: dict[str, Any]


class SignalDraftRequest(_Closed):
    """Operate on an owned editor draft without supplying paths, source or expected answers."""

    action: Literal["open", "preview", "check", "prepare"]
    working_id: str = Field(min_length=1, max_length=200)
    base_ref: ArtifactReference
    fingerprint: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class DraftComparison(_Closed):
    """One worked or independent case and its separate container output."""

    name: str
    example: bool
    expected: dict[str, Any]
    actual: dict[str, Any]
    passed: bool


class SignalDraftView(_Closed):
    """Preview of exact saved files, separate from a retained review and admission."""

    folder: str
    fingerprint: str
    source_sha256: str
    definition: dict[str, Any]
    examples: list[dict[str, Any]]
    changed: bool
    edited_code: bool
    comparisons: list[DraftComparison] | None = None


class ComponentCheckRequest(_Closed):
    """Check one exact retained meaning; no implementation or worker is invented."""

    definition_ref: ArtifactReference


class ComponentWorkingView(_Closed):
    """Current owned meaning and separate human facts, without growing history arrays."""

    working_id: str
    revision: int
    definition_ref: ArtifactReference
    definition: dict[str, Any]
    meaning_receipt_id: str | None
    accepted_formal_report_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    authorization_receipt_id: str | None
    remaining_checks: int | None = Field(default=None, ge=0, le=32)
    adoption_receipt_id: str | None
    latest_attempt: AuthoringReservation | None

    @field_serializer("definition_ref")
    def serialize_reference(self, value: ArtifactReference) -> dict:
        """Expose the canonical reference without its internal immutable mapping wrapper."""
        return value.to_dict()


class ComponentDecisionResponse(_Closed):
    """Original immutable acknowledgement plus the currently observed working selection."""

    receipt: ComponentDecisionReceipt
    working: ComponentWorkingView


class ComponentCheckResponse(_Closed):
    """Actual formal blockers/case references; this says nothing about generated code."""

    definition_ref: ArtifactReference
    formal_report_ref: ArtifactReference
    reference_cases_ref: ArtifactReference | None
    report: dict[str, Any]
    working: ComponentWorkingView

    @field_serializer("definition_ref", "formal_report_ref", "reference_cases_ref")
    def serialize_reference(self, value: ArtifactReference | None) -> dict | None:
        """Keep every returned evidence pin in its existing canonical JSON shape."""
        return value.to_dict() if value is not None else None


class ComponentReceiptPage(_Closed):
    """Bounded receipt page ordered by immutable working revision."""

    items: tuple[ComponentDecisionReceipt, ...]
    next_after_revision: int | None


class ComponentAttemptPage(_Closed):
    """Bounded original attempts with their current observed outcomes."""

    items: tuple[AuthoringReservation, ...]
    next_after_revision: int | None


ActivityStage = Literal["working", "model_failed", "tool_started", "tool_completed", "tool_failed", "returned"]


class ConversationActivity(_Closed):
    """Latest observed activity from the currently admitted research session."""

    role: str = Field(min_length=1, max_length=100, pattern=r"^[a-z][a-z0-9_]*$")
    stage: ActivityStage
    tool_name: str | None = Field(default=None, min_length=1, max_length=150)


class ObservedAgentActivity(ConversationActivity):
    """Latest public event for one runtime role in this exact active session."""

    observed_at: datetime


class ConversationView(_Closed):
    """Bounded current public context; history and statuses have separate pages."""

    conversation_id: str
    revision: int
    context: ConversationContext
    snapshot: PublicSnapshot
    active_attempt: ConversationAttempt | None
    activity: ConversationActivity | None = None
    agent_activities: tuple[ObservedAgentActivity, ...] = ()
    editor_port: int | None = Field(default=None, ge=1024, le=65535)
    editable_workspace: bool | None = None


class ConversationCommandResponse(_Closed):
    """A retained public intent receipt, not a claim that a model has executed it."""

    receipt: TurnReceipt
    conversation: ConversationView


class ConversationHistoryItem(_Closed):
    """Public turn with server-derived dispatch and question disposition across all pages."""

    turn: PublicTurn
    dispatch: TurnDispatch | None
    attempt_status: AttemptStatus | None = None
    question_status: Literal["open", "answered", "stale"] | None


class ConversationHistoryPage(_Closed):
    """Bounded ordered history; no raw provider transcript or hidden reasoning."""

    items: tuple[ConversationHistoryItem, ...]
    next_after_sequence: int | None
