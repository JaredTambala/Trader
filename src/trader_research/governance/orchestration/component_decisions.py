"""Exact human decisions and bounded authoring reservations for reusable components.

These are operational governance records. Immutable component meaning remains in
Methodology; implementation evidence remains in Experiments. A decision grants
neither scientific support, historical execution nor broker authority.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from trader_research.foundation import ArtifactReference, BookLink
from trader_research.foundation.artifacts import ResearchArtifactStore
from trader_research.governance.agentic.conversation import exact_reference


class ComponentDecisionError(RuntimeError):
    """Base failure at the component governance boundary."""


class ComponentDecisionConflict(ComponentDecisionError):
    """A stale working revision or changed retry needs explicit reconciliation."""


class ComponentDecisionNotFound(ComponentDecisionError):
    """A working record or exact receipt is absent from the authorized scope."""


class ComponentDecisionDenied(ComponentDecisionError):
    """The actor or exact evidence does not confer the required authority."""


class _Value(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AuthoringBudget(_Value):
    """Human-approved attempt count and aggregate deadline per attempt.

    Attributes:
        max_attempts: Total reservations permitted by this one authorization.
        max_wall_time_seconds: Aggregate deadline across an attempt's workers;
            Experiments also enforces its existing per-worker ExecutionLimits.
    """

    max_attempts: int = Field(strict=True, ge=1, le=32)
    max_wall_time_seconds: int = Field(strict=True, ge=1, le=3600)


class ComponentPins(_Value):
    """Exact immutable meaning, formal review and independent case manifest."""

    definition_ref: ArtifactReference
    formal_report_ref: ArtifactReference
    case_set_ref: ArtifactReference

    @field_validator("definition_ref", "formal_report_ref", "case_set_ref")
    @classmethod
    def validate_reference(cls, value: ArtifactReference) -> ArtifactReference:
        """Freeze the sole canonical URI/full-digest reference shape."""
        return exact_reference(value)

    @field_serializer("definition_ref", "formal_report_ref", "case_set_ref")
    def serialize_reference(self, value: ArtifactReference) -> dict:
        """Return detached JSON without exposing mutable reference metadata."""
        return value.to_dict()


DecisionAction = Literal["select_version", "accept_meaning", "authorize_work", "revoke_authority", "adopt", "reject"]


class ComponentDecisionCommand(_Value):
    """Closed human command; trusted actor and scope are deliberately absent.

    An operation key identifies one request, including its expected revision.
    Exact retries return the retained result before stale-revision validation.
    """

    operation_key: str = Field(min_length=1, max_length=200)
    expected_revision: int = Field(strict=True, ge=0)
    action: DecisionAction
    definition_ref: ArtifactReference
    rationale: str = Field(min_length=1, max_length=4000)
    formal_report_ref: ArtifactReference | None = None
    budget: AuthoringBudget | None = None
    implementation_ref: ArtifactReference | None = None
    report_ref: ArtifactReference | None = None

    @field_validator("operation_key", "rationale")
    @classmethod
    def nonempty_text(cls, value: str) -> str:
        """Reject blank commands rather than inventing rationale or identity."""
        if not value.strip():
            raise ValueError("command identity and rationale must be nonempty")
        return value.strip()

    @field_validator("definition_ref", "formal_report_ref", "implementation_ref", "report_ref")
    @classmethod
    def validate_reference(cls, value: ArtifactReference | None) -> ArtifactReference | None:
        """Validate every supplied pin before persistence or authority checks."""
        return exact_reference(value) if value is not None else None

    @field_serializer("definition_ref", "formal_report_ref", "implementation_ref", "report_ref")
    def serialize_reference(self, value: ArtifactReference | None) -> dict | None:
        """Serialize the existing artifact contract, not a second reference model."""
        return value.to_dict() if value is not None else None

    @model_validator(mode="after")
    def action_fields(self) -> Self:
        """Make missing and irrelevant authority fields explicit request errors."""
        if (self.formal_report_ref is not None) != (self.action == "accept_meaning"):
            raise ValueError("only meaning acceptance requires a formal report")
        if (self.budget is not None) != (self.action == "authorize_work"):
            raise ValueError("only work authorization requires a bounded budget")
        checked = self.action in {"adopt", "reject"}
        if (self.implementation_ref is not None) != checked or (self.report_ref is not None) != checked:
            raise ValueError("adoption/rejection require exact implementation and technical report")
        return self


class ComponentDecisionReceipt(_Value):
    """Append-only fact acknowledged only after its working-state transaction commits."""

    receipt_id: str
    working_id: str
    revision: int = Field(strict=True, ge=1)
    request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    requested_by: str
    scope_id: str
    actor: str
    command: ComponentDecisionCommand
    created_at: datetime
    pins: ComponentPins | None = None
    meaning_receipt_id: str | None = None


class AuthoringReservation(_Value):
    """Budget consumed before a possible worker effect, with exact recovery identity.

    Reserved or ambiguous outcomes never confer permission to relaunch on retry.
    Terminal implementation/report references describe actual independent checks.
    """

    reservation_id: str
    working_id: str
    revision: int = Field(strict=True, ge=1)
    operation_key: str = Field(min_length=1, max_length=200)
    command_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    authorization_receipt_id: str
    requested_by: str
    scope_id: str
    actor: str
    pins: ComponentPins
    timeout_seconds: int = Field(strict=True, ge=1, le=3600)
    created_at: datetime
    status: Literal["reserved", "completed", "failed", "ambiguous"] = "reserved"
    implementation_ref: ArtifactReference | None = None
    report_ref: ArtifactReference | None = None
    reason: str | None = Field(default=None, max_length=4000)

    @field_validator("implementation_ref", "report_ref")
    @classmethod
    def validate_reference(cls, value: ArtifactReference | None) -> ArtifactReference | None:
        """Retain exact terminal evidence rather than mutable implementation names."""
        return exact_reference(value) if value is not None else None

    @field_serializer("implementation_ref", "report_ref")
    def serialize_reference(self, value: ArtifactReference | None) -> dict | None:
        """Return canonical artifact JSON for durable recovery."""
        return value.to_dict() if value is not None else None

    @model_validator(mode="after")
    def outcome_evidence(self) -> Self:
        """Reject contradictory outcome shapes before they can be persisted."""
        if self.status == "reserved":
            if self.implementation_ref is not None or self.report_ref is not None or self.reason is not None:
                raise ValueError("a reserved attempt has no observed outcome")
        elif self.status == "completed":
            if self.implementation_ref is None or self.report_ref is None or self.reason is not None:
                raise ValueError("completion requires paired evidence and no failure reason")
        else:
            if not self.reason or not self.reason.strip():
                raise ValueError("failed or ambiguous outcomes require a public explanation")
            if self.report_ref is not None and self.implementation_ref is None:
                raise ValueError("report evidence requires its exact implementation")
            if self.status == "failed" and (self.implementation_ref is None) != (self.report_ref is None):
                raise ValueError("a checked failure requires paired implementation and report evidence")
        return self


class ReservationOutcome(_Value):
    """Freshness is an admission result, never a persisted permission to repeat work."""

    reservation: AuthoringReservation
    replayed: bool


class ComponentWorkingState(_Value):
    """Revisioned selection with immutable history, separate from component meaning.

    ``working_id`` is the initial definition ID. Selecting a successor advances
    the revision and clears applicability of old acceptance and authoring grants.
    Old attempts and receipts remain inspectable with their original pins.
    """

    working_id: str
    requested_by: str
    scope_id: str
    initial_definition_ref: ArtifactReference
    definition_ref: ArtifactReference
    revision: int = Field(default=0, strict=True, ge=0)
    meaning_receipt_id: str | None = None
    authorization_receipt_id: str | None = None
    adoption_receipt_id: str | None = None
    receipts: tuple[ComponentDecisionReceipt, ...] = ()
    attempts: tuple[AuthoringReservation, ...] = ()

    @field_validator("initial_definition_ref", "definition_ref")
    @classmethod
    def validate_reference(cls, value: ArtifactReference) -> ArtifactReference:
        """Freeze both the lineage root and selected exact definition."""
        return exact_reference(value)

    @field_serializer("initial_definition_ref", "definition_ref")
    def serialize_reference(self, value: ArtifactReference) -> dict:
        """Serialize definition pins independently of conversation selection."""
        return value.to_dict()


class ComponentMeaning(Protocol):
    """Read-only structural port implemented by the canonical Methodology definition."""

    @property
    def definition_id(self) -> str:
        """Identity of the retained definition."""
        ...

    @property
    def kind(self) -> str:
        """Component kind evaluated by the caller."""
        ...

    @property
    def book_links(self) -> tuple[BookLink, ...]:
        """Exact book locations bound to this revision, in selection order."""
        ...

    @property
    def configuration_digest(self) -> str:
        """Identity of the frozen parameter values."""
        ...

    @property
    def predecessor(self) -> ArtifactReference | None:
        """Prior definition in the revision chain, when present."""
        ...

    def to_dict(self) -> dict:
        """Return the canonical meaning, without creating another semantic model."""


@dataclass(frozen=True)
class ComponentBrief:
    """Resolved read projection over canonical meaning and independent case evidence."""

    definition: ComponentMeaning
    reference_cases: Mapping
    pins: ComponentPins


class ComponentEvidenceResolver(Protocol):
    """Trusted outer adapter joins canonical evidence without reversing context imports."""

    artifacts: ResearchArtifactStore
    requested_by: str
    scope_id: str

    def get_definition(self, reference: ArtifactReference) -> ComponentMeaning:
        """Resolve owned canonical meaning and exact predecessor identity."""

    def get_formal_report(self, reference: ArtifactReference) -> Mapping:
        """Read the retained formal verdict for this owner, scope and exact digest."""

    def get_brief(self, definition_ref: ArtifactReference, formal_report_ref: ArtifactReference) -> ComponentBrief:
        """Resolve a currently valid exact meaning/formal/case projection."""

    def check(self, state: ComponentWorkingState, implementation_ref: ArtifactReference,
              report_ref: ArtifactReference, *, passed: bool) -> AuthoringReservation:
        """Join actual scoped source, environment, reservation and independent report."""

    def implementation(self, state: ComponentWorkingState,
                       implementation_ref: ArtifactReference) -> AuthoringReservation:
        """Resolve retained source when report persistence is uncertain."""


ComponentMutation = Callable[[ComponentWorkingState], ComponentWorkingState]


class ComponentDecisionStore(Protocol):
    """Atomic operational boundary; adapters do not execute or grant authority."""

    def create(self, state: ComponentWorkingState) -> ComponentWorkingState:
        """Insert an empty exact lineage root or return its existing owned state."""

    def load(self, working_id: str) -> ComponentWorkingState:
        """Read a consistent projection, receipts and attempt outcomes."""

    def mutate(self, working_id: str, mutation: ComponentMutation) -> ComponentWorkingState:
        """Commit one locked state change and its immutable receipt together."""


def validate_component_transition(previous: ComponentWorkingState, proposed: ComponentWorkingState) -> None:
    """Enforce append-only human facts and immutable dispatched inputs at storage.

    Domain services own authority and evidence validation. This second boundary
    prevents an adapter caller from rewriting history or retargeting an attempt.
    """
    for key in ("working_id", "requested_by", "scope_id", "initial_definition_ref"):
        if getattr(previous, key) != getattr(proposed, key):
            raise ComponentDecisionConflict("working identity and ownership are immutable")
    if proposed.receipts[:len(previous.receipts)] != previous.receipts:
        raise ComponentDecisionConflict("human decision receipts are append-only")
    if len(proposed.receipts) - len(previous.receipts) not in {0, 1}:
        raise ComponentDecisionConflict("one command records at most one human receipt")
    if len(proposed.attempts) - len(previous.attempts) not in {0, 1}:
        raise ComponentDecisionConflict("authoring reservations cannot be removed or batch-created")
    for old, new in zip(previous.attempts, proposed.attempts):
        mutable = {"status", "implementation_ref", "report_ref", "reason"}
        if old.model_dump(exclude=mutable) != new.model_dump(exclude=mutable):
            raise ComponentDecisionConflict("dispatched authoring context is immutable")
        if old.status in {"completed", "failed"} and old != new:
            raise ComponentDecisionConflict("terminal authoring outcomes are immutable")
        if old.status == "ambiguous" and new.status == "reserved":
            raise ComponentDecisionConflict("ambiguous effects cannot return to dispatchable state")
        for name in ("implementation_ref", "report_ref"):
            if getattr(old, name) is not None and getattr(old, name) != getattr(new, name):
                raise ComponentDecisionConflict("known authoring evidence cannot be discarded or replaced")
    appended = (len(proposed.receipts) - len(previous.receipts)) + (len(proposed.attempts) - len(previous.attempts))
    if appended not in {0, 1} or proposed.revision != previous.revision + appended:
        raise ComponentDecisionConflict("each admitted command advances one working revision")
    if not appended:
        mutable = {"attempts"}
        if previous.model_dump(exclude=mutable) != proposed.model_dump(exclude=mutable):
            raise ComponentDecisionConflict("working selection requires a new command receipt")
    keys = [receipt.command.operation_key for receipt in proposed.receipts] + [attempt.operation_key for attempt in proposed.attempts]
    if len(keys) != len(set(keys)):
        raise ComponentDecisionConflict("operation keys cannot be reused across commands")
