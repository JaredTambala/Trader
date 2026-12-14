"""Public conversation values, separate from bounded research execution.

Only deliberate public text and exact evidence references cross this boundary.
Provider messages, tool payloads and hidden reasoning have no storage field.
Conversation turns and admission receipts are immutable; dispatch and attempt
projections describe what happened after admission without rewriting a turn.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
import re
from types import MappingProxyType
from typing import Protocol, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from trader_research.foundation import BookLink
from trader_research.foundation.artifacts.domain import ArtifactReference


class ConversationError(RuntimeError):
    """Base failure for a public conversation operation."""


class ConversationNotFound(ConversationError):
    """The conversation does not exist or is outside the authenticated scope."""


class ConversationConflict(ConversationError):
    """A stale revision, conflicting retry or competing writer needs review."""


class ConversationBusy(ConversationConflict):
    """An existing attempt still owns execution, including ambiguous recovery."""


class PublicIntent(StrEnum):
    """Explicit human intent; it is never inferred from a phrase matcher."""

    EXPLAIN = "explain"
    PROPOSE = "propose"
    AUTHORIZE = "authorize"
    EXECUTE = "execute"
    CHECK_RETAINED = "check_retained"
    ANSWER = "answer"
    REVISE = "revise"
    STOP = "stop"
    EXPLORE = "explore"
    DEFER = "defer"
    DECLINE = "decline"


class DispatchStatus(StrEnum):
    """Operational disposition separate from the immutable submitted turn."""

    READY = "ready"
    QUEUED = "queued"
    DISPATCHED = "dispatched"
    CANCELLED = "cancelled"
    STALE = "stale"


class AttemptStatus(StrEnum):
    """Observed attempt lifecycle, including an unresolved recovery outcome."""

    RESERVED = "reserved"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    AMBIGUOUS = "ambiguous"


class _PublicValue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def public_text(value: str) -> str:
    """Bound public text and redact recognizable secrets and hidden blocks.

    This is defense in depth, not a provider-transcript sanitizer. Adapters must
    pass deliberate public summaries only. Hidden blocks are removed as a
    whole, and credential-like values are replaced before receipt hashing.
    """
    if not isinstance(value, str) or not value.strip() or len(value) > 12_000:
        raise ValueError("public text must contain 1–12000 characters")
    value = re.sub(
        r"(?is)<(think|analysis|reasoning)>.*?(?:</\1>|$)", "[redacted]", value
    )
    value = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+", "Bearer [redacted]", value)
    value = re.sub(
        r"(?i)\b(api[_-]?key|password|secret|access[_-]?token|authorization)\s*[:=]\s*[^\s,;]+",
        r"\1=[redacted]",
        value,
    )
    value = re.sub(r"\bsk-[A-Za-z0-9_-]{12,}\b", "[redacted]", value)
    return value.strip()


def exact_reference(value: ArtifactReference) -> ArtifactReference:
    """Retain only a canonical URI and pinned digest, never arbitrary metadata."""
    allowed = {"payload_sha256"}
    if (
        value.path is not None
        or not value.uri
        or not value.uri.startswith("research://postgres/")
    ):
        raise ValueError("conversation references require a canonical research URI")
    metadata = dict(value.metadata)
    if set(metadata) - allowed:
        raise ValueError(
            "reference metadata contains non-public or unrecognized fields"
        )
    uri_parts = value.uri.removeprefix("research://postgres/").split("/")
    if len(uri_parts) != 2 or uri_parts[0] != value.artifact_type:
        raise ValueError("artifact type and canonical URI disagree")
    artifact_id = uri_parts[1]
    digest = metadata.get("payload_sha256")
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", artifact_id):
        raise ValueError("canonical URI requires a bounded artifact identity")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("exact reference requires a full payload_sha256")
    return ArtifactReference(
        artifact_type=value.artifact_type,
        uri=value.uri,
        metadata=MappingProxyType(metadata),
    )


class DocumentEdition(_PublicValue):
    """Exact uploaded edition selected by the researcher, subject to host authorisation."""

    source_id: str = Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9_.:-]+$")
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ConversationContext(_PublicValue):
    """Exact selection and evidence captured at submission, independent of panes."""

    selected_ref: ArtifactReference | None = None
    result_turn_id: str | None = Field(default=None, min_length=1, max_length=200, exclude_if=lambda value: value is None)
    evidence_refs: tuple[ArtifactReference, ...] = Field(default=(), max_length=24)

    document_editions: tuple[DocumentEdition, ...] | None = Field(
        default=None, max_length=16, exclude_if=lambda value: value is None,
        description="Explore exact saved PDFs. Omit to continue, or use [] to clear the selection.",
    )

    @field_validator("document_editions")
    @classmethod
    def unique_editions(cls, values: tuple[DocumentEdition, ...] | None) -> tuple[DocumentEdition, ...] | None:
        """Reject ambiguous or duplicate source pins."""
        if values and len({item.source_id for item in values}) != len(values):
            raise ValueError("Select distinct document editions.")
        return values

    @field_validator("selected_ref")
    @classmethod
    def validate_selection(
        cls, value: ArtifactReference | None
    ) -> ArtifactReference | None:
        """Freeze and validate selected canonical identity."""
        return exact_reference(value) if value is not None else None

    @field_validator("evidence_refs")
    @classmethod
    def validate_evidence(
        cls, values: tuple[ArtifactReference, ...]
    ) -> tuple[ArtifactReference, ...]:
        """Freeze each public evidence identity."""
        return tuple(exact_reference(value) for value in values)

    @field_serializer("selected_ref")
    def serialize_selection(self, value: ArtifactReference | None) -> dict | None:
        """Serialize the existing artifact contract without mutable metadata."""
        return value.to_dict() if value is not None else None

    @field_serializer("evidence_refs")
    def serialize_evidence(self, values: tuple[ArtifactReference, ...]) -> list[dict]:
        """Serialize bounded evidence using the existing reference contract."""
        return [value.to_dict() for value in values]


class QuestionReference(_PublicValue):
    """Identity of an actual specialist question, not authority to answer it.

    Attributes:
        asked_against_revision: Conversation revision observed by its specialist.
        owner_role: Actual delegated role, kept separate from the Coordinator.
    """

    question_id: str = Field(min_length=1, max_length=200)
    owner_role: str = Field(min_length=1, max_length=100)
    delegation_id: str = Field(min_length=1, max_length=200)
    asked_against_revision: int = Field(ge=0)
    unresolved_field: str = Field(min_length=1, max_length=200)
    alternatives: tuple[str, ...] = Field(default=(), max_length=12)

    @field_validator("alternatives")
    @classmethod
    def validate_alternatives(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        """Retain only bounded public alternatives and their consequences."""
        if any(len(value) > 1000 for value in values):
            raise ValueError("question alternatives exceed the public bound")
        return tuple(public_text(value) for value in values)


class TurnCommand(_PublicValue):
    """Authenticated human turn input, supplied by an application adapter."""

    operation_key: str = Field(min_length=1, max_length=200)
    expected_revision: int = Field(ge=0)
    intent: PublicIntent
    text: str
    context: ConversationContext = Field(default_factory=ConversationContext)
    question: QuestionReference | None = None

    _public_text = field_validator("text")(public_text)

    @model_validator(mode="after")
    def validate_answer(self) -> Self:
        """An answer names the exact question; other human intents do not."""
        if (self.intent is PublicIntent.ANSWER) != (self.question is not None):
            raise ValueError("only answer turns require a question reference")
        return self


class PublicSnapshot(_PublicValue):
    """Bounded explanation basis, labelled with the revision actually observed."""

    revision: int
    active_attempt_id: str | None
    attempt_status: AttemptStatus | None
    selected: ConversationContext
    last_turn_sequence: int


class PublicTurn(_PublicValue):
    """Immutable public history, including genuine role and attempt attribution."""

    turn_id: str
    sequence: int = Field(ge=1)
    revision: int = Field(ge=1)
    operation_key: str
    actor: str
    role: str
    intent: PublicIntent | None
    text: str
    context: ConversationContext
    created_at: datetime
    attempt_id: str | None = None
    delegation_id: str | None = None
    question: QuestionReference | None = None
    snapshot: PublicSnapshot | None = None
    book_links: tuple[BookLink, ...] = Field(default_factory=tuple, max_length=16)
    in_reply_to_turn_id: str | None = None

    _public_text = field_validator("text")(public_text)


class TurnReceipt(_PublicValue):
    """Immutable acknowledgement returned for the exact retried operation."""

    operation_key: str
    request_sha256: str
    turn_id: str
    revision: int
    disposition: str


class TurnDispatch(_PublicValue):
    """Mutable execution projection which never alters an admitted public turn."""

    turn_id: str
    status: DispatchStatus
    reason: str | None = None


class ConversationAttempt(_PublicValue):
    """One fenced bounded attempt, linked before any external work begins."""

    attempt_id: str
    turn_id: str
    writer_id: str
    context: ConversationContext
    status: AttemptStatus = AttemptStatus.RESERVED
    session_id: str | None = None
    job_ids: tuple[str, ...] = ()
    stop_requested: bool = False
    outcome: str | None = None

    @field_validator("outcome")
    @classmethod
    def validate_outcome(cls, value: str | None) -> str | None:
        """Never retain unbounded provider failures as public outcomes."""
        return public_text(value) if value is not None else None


class PublicConversation(_PublicValue):
    """Durable owned investigation with immutable history and current projections."""

    conversation_id: str
    scope_id: str
    requested_by: str
    revision: int = 0
    context: ConversationContext = Field(default_factory=ConversationContext)
    turns: tuple[PublicTurn, ...] = ()
    receipts: tuple[TurnReceipt, ...] = ()
    dispatches: tuple[TurnDispatch, ...] = ()
    attempts: tuple[ConversationAttempt, ...] = ()
    active_attempt_id: str | None = None

    def snapshot(self) -> PublicSnapshot:
        """Return bounded public facts usable while the active writer continues."""
        attempt = next(
            (
                item
                for item in self.attempts
                if item.attempt_id == self.active_attempt_id
            ),
            None,
        )
        return PublicSnapshot(
            revision=self.revision,
            active_attempt_id=self.active_attempt_id,
            attempt_status=attempt.status if attempt else None,
            selected=self.context,
            last_turn_sequence=len(self.turns),
        )


ConversationMutation = Callable[[PublicConversation], PublicConversation]


class ConversationStore(Protocol):
    """Atomic operational store; mutations run under one conversation write lock."""

    def create(self, conversation: PublicConversation) -> PublicConversation:
        """Insert an empty owner-bound conversation or return its existing state."""
        ...

    def load(self, conversation_id: str) -> PublicConversation:
        """Reload committed public state, never replay an execution."""
        ...

    def owner(self, conversation_id: str) -> tuple[str, str]:
        """Read immutable scope/requester without loading a growing history."""
        ...

    def mutate(
        self, conversation_id: str, mutation: ConversationMutation
    ) -> PublicConversation:
        """Commit one validated mutation, its immutable turns and its receipts."""
        ...

    def history(
        self, conversation_id: str, after_sequence: int, limit: int
    ) -> tuple[PublicTurn, ...]:
        """Read an ordered bounded history page using a stable sequence cursor."""
        ...


def validate_conversation_transition(
    previous: PublicConversation, proposed: PublicConversation
) -> None:
    """Enforce append-only public history at every store implementation."""
    if proposed == previous:
        return
    identity = ("conversation_id", "scope_id", "requested_by")
    if any(getattr(previous, name) != getattr(proposed, name) for name in identity):
        raise ConversationConflict("conversation ownership and identity are immutable")
    if proposed.revision != previous.revision + 1:
        raise ConversationConflict("a mutation must advance exactly one revision")
    if proposed.turns[: len(previous.turns)] != previous.turns:
        raise ConversationConflict("public turns are immutable")
    if proposed.receipts[: len(previous.receipts)] != previous.receipts:
        raise ConversationConflict("operation receipts are immutable")
    if len(proposed.turns) - len(previous.turns) not in {0, 1}:
        raise ConversationConflict("a mutation may append at most one turn")
    if len(proposed.receipts) != len(proposed.turns):
        raise ConversationConflict("every public turn requires its receipt")
    if len({item.operation_key for item in proposed.receipts}) != len(
        proposed.receipts
    ):
        raise ConversationConflict("operation keys must be unique")
    for sequence, turn in enumerate(proposed.turns, 1):
        if turn.sequence != sequence:
            raise ConversationConflict("public turn sequence cannot have gaps")
        receipt = proposed.receipts[sequence - 1]
        if (receipt.turn_id, receipt.operation_key, receipt.revision) != (
            turn.turn_id,
            turn.operation_key,
            turn.revision,
        ):
            raise ConversationConflict("receipt must bind its exact public turn")
    if len(proposed.attempts) < len(previous.attempts):
        raise ConversationConflict("attempt history cannot be removed")
    identity_fields = ("attempt_id", "turn_id", "writer_id", "context")
    unresolved = {
        AttemptStatus.RESERVED,
        AttemptStatus.RUNNING,
        AttemptStatus.AMBIGUOUS,
    }
    for prior, current in zip(previous.attempts, proposed.attempts):
        if any(
            getattr(prior, name) != getattr(current, name) for name in identity_fields
        ):
            raise ConversationConflict("attempt identity and context are immutable")
        if prior.status not in unresolved and current != prior:
            raise ConversationConflict("terminal attempt is immutable")
        if prior.session_id and current.session_id != prior.session_id:
            raise ConversationConflict("attempt session is immutable")
        if current.job_ids[: len(prior.job_ids)] != prior.job_ids:
            raise ConversationConflict("attempt jobs are append-only")
        if prior.stop_requested and not current.stop_requested:
            raise ConversationConflict("a stop request cannot be forgotten")
    active = [
        item.attempt_id for item in proposed.attempts if item.status in unresolved
    ]
    expected = [proposed.active_attempt_id] if proposed.active_attempt_id else []
    if active != expected:
        raise ConversationConflict(
            "exactly one unresolved attempt owns the writer fence"
        )
