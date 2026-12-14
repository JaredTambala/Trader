"""Public Coordinator choices and trusted context for component-authoring turns.

A conversation is durable human history; these values bind one bounded attempt.
They reuse the existing delegation, tool, decision and evidence contracts rather
than treating free text as authority or introducing another Coordinator identity.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Generic, Literal

from typing_extensions import TypeVar
from pydantic import Field, model_validator

from trader_research.foundation import BookLink, json_payload_hash
from trader_research.governance import AgentBudget, ConversationContext, PublicIntent, QuestionReference

from .domain import AssignmentResult, CanonicalEvidenceRef, ComponentAuthoringTask, CoordinatorAction, CoordinatorDecision, PublicIssue, ResearchQuestionTask, ResearchTaskFields, StrictPublicModel, ToolObservation
from .responsibilities import EngineeringWork, MethodsWork
from .methods import MethodsQuestionAnswer, MethodsRule, SEMANTIC_FIELDS, semantic_field


@dataclass(frozen=True)
class AuthoringHostPolicy:
    """Explicit host limits and frozen runtime identities, never model authority."""

    model_profile_id: str
    validator_sha256: str
    budget: AgentBudget
    python_quality_guide: str

    def __post_init__(self) -> None:
        """Reject missing deployment identities instead of supplying implicit grants."""
        import re
        if (not self.model_profile_id.strip() or not self.python_quality_guide.strip()
                or not re.fullmatch(r"[0-9a-f]{64}", self.validator_sha256)):
            raise ValueError("authoring policy requires exact model/validator/quality-guide identities")


class PriorClarification(StrictPublicModel):
    """An earlier public question and attributed human reply on this idea."""

    question_text: str = Field(min_length=1, max_length=2000)
    reply: MethodsQuestionAnswer


class PriorExplorationTurn(StrictPublicModel):
    """One relevant earlier public turn, projected from the same conversation."""

    turn_id: str = Field(min_length=1, max_length=200)
    speaker: Literal["human", "research_coordinator"]
    text: str = Field(min_length=1, max_length=1500)
    intent: PublicIntent | None


class AuthoringInvocation(StrictPublicModel):
    """Host-bound public turn, immutable selection and actual authority facts.

    Component decisions are resolved again by the host guard. The model cannot
    populate or change this contract; its choices only use the narrower turn
    contract below. Actual receipts—not intent labels—authorize source work.
    """

    conversation_id: str = Field(min_length=1, max_length=200)
    scope_id: str = Field(min_length=1, max_length=200)
    turn_id: str = Field(min_length=1, max_length=200)
    turn_revision: int = Field(strict=True, ge=1)
    attempt_id: str = Field(min_length=1, max_length=200)
    writer_id: str = Field(min_length=1, max_length=200)
    intent: PublicIntent
    text: str = Field(min_length=1, max_length=12_000)
    context: ConversationContext
    question: QuestionReference | None = None
    answer: MethodsQuestionAnswer | None = None
    question_text: str | None = Field(default=None, max_length=2000)
    previous_result: AssignmentResult | None = Field(default=None, exclude_if=lambda value: value is None)
    prior_books: tuple[BookLink, ...] = Field(default=(), max_length=32)
    prior_exploration: tuple[PriorExplorationTurn, ...] = Field(default=(), max_length=6, exclude_if=lambda value: not value)
    prior_clarifications: tuple[PriorClarification, ...] = Field(default=(), max_length=24)
    original_idea: str | None = Field(default=None, max_length=12_000)
    working_id: str | None = Field(default=None, min_length=1, max_length=200)
    working_revision: int | None = Field(default=None, strict=True, ge=0)
    selected_kind: Literal["signal", "composite", "allocation"] | None = None
    meaning_receipt_id: str | None = Field(default=None, min_length=1, max_length=200)
    authorization_receipt_id: str | None = Field(default=None, min_length=1, max_length=200)
    definition_work_authorized: bool
    validator_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    snapshot_revision: int | None = Field(default=None, strict=True, ge=0)

    @property
    def invocation_id(self) -> str:
        """Pin every actual turn/context fact carried by this bounded attempt."""
        return "authoring_invocation_" + json_payload_hash(self.model_dump(mode="json"))

    @property
    def selected_revision(self) -> int:
        """Require a pinned working revision before comparing decisions or attempts."""
        if self.working_id is None or self.working_revision is None:
            raise ValueError("Select a working record and its exact revision.")
        return self.working_revision

    @model_validator(mode="after")
    def validate_context(self) -> "AuthoringInvocation":
        """Reject mixed working identities and unbounded public request copies."""
        if (self.working_id is None) != (self.working_revision is None):
            raise ValueError("working identity and exact revision must be supplied together")
        if self.answer is not None and (self.intent is not PublicIntent.ANSWER or self.question is None):
            raise ValueError("Methods answer requires the actual attributed answer turn")
        if self.intent is PublicIntent.EXPLAIN and self.snapshot_revision is None:
            raise ValueError("explanation requires its actual retained snapshot revision")
        if len(json.dumps(self.model_dump(mode="json")).encode()) > 28_000:
            raise ValueError("authoring invocation exceeds its public context budget")
        return self


class EngineeringAuthoringTask(ResearchTaskFields):
    """Implement or inspect the accepted component under the existing work grant."""

    role: Literal["strategy_engineering"]
    work_kind: EngineeringWork = Field(description=(
        "Choose catalogue for read-only inspection, or construct or complete for implementation and "
        "independent checking under the user's current work grant."
    ))

    @property
    def mutation_requested(self) -> bool:
        """Bind build effects to the explicitly selected Engineering work."""
        return self.work_kind in {"complete", "construct"}


class MethodsDiscussionTask(ResearchQuestionTask):
    """Clarify or define the component and its supporting evidence."""

    role: Literal["quant_methods_agent"]
    work_kind: MethodsWork = "complete"
    question: str = Field(min_length=1, max_length=800, description=(
        "Ask Methods one focused research question. Trader separately supplies the complete human request, "
        "clarifications and selected evidence. Do not repeat them here."
    ))
    component_kind: Literal["signal", "composite", "allocation"]
    signal_interface: Literal["named_observations", "ohlcv_bars", "session_total_return_index"] | None = Field(default=None, description="A new signal defaults to ohlcv_bars. Named observations and ranked session returns are research-only interfaces. Omit for composites and allocations.")
    evidence_notes: tuple[str, ...] = Field(default=(), max_length=16,
        description="Bounded source conflicts, limits or gaps to preserve with this component proposal.")
    unresolved_fields: tuple[str, ...] = Field(
        default=(), max_length=16,
        description="Decisions still needed to define the component. Exclude values the researcher supplied and defaults they asked Methods to propose. Use evidence_notes for source gaps. For example, use parameters.lookback_sessions or missing_policy, and use an empty list when no specific decision is missing. Dot-separated paths rooted at: " + ", ".join(sorted(SEMANTIC_FIELDS)) + ".",
    )

    @model_validator(mode="after")
    def validate_semantics(self) -> "MethodsDiscussionTask":
        """Admit only documented semantic paths and bounded source-supported rules."""
        if self.signal_interface is not None and self.component_kind != "signal":
            raise ValueError("Named observations belong to signal definitions.")
        for path in self.unresolved_fields:
            semantic_field(path)
        if any(len(note) > 800 for note in self.evidence_notes):
            raise ValueError("Source evidence notes must be bounded")
        return self


class ExplorationTask(MethodsDiscussionTask):
    """Ask Methods to investigate without granting any write authority."""

    work_kind: Literal["investigate"] = "investigate"
    mutation_requested: Literal[False] = False


class ExplorationChoice(StrictPublicModel):
    """The only new assignment available while exploring an idea."""

    task: ExplorationTask


class ObservedMethodsRule(MethodsRule):
    """An exact sourced value, with its provenance fixed by Trader."""

    origin: Literal["source_supported"] = "source_supported"
    source_binding: str = Field(min_length=1, max_length=2048)
    public_event_id: None = None


class MethodsAuthoringTask(MethodsDiscussionTask):
    """Include external rules only after a verified evidence read."""

    book_links: tuple[BookLink, ...] = Field(default=(), max_length=16)
    source_rules: tuple[ObservedMethodsRule, ...] = Field(default=(), max_length=16,
        description="Exact values and bindings from the observed component evidence.")


def _inline_role_schema(schema: dict) -> None:
    # LangChain inlines the oneOf branches and removes $defs before sending the tool.
    # The role constants remain sufficient; a discriminator mapping would point at deleted definitions.
    schema.pop("discriminator", None)
    schema["type"] = "object"


_MethodsTask = TypeVar("_MethodsTask", bound=MethodsDiscussionTask, default=MethodsAuthoringTask)


class AuthoringDelegationChoice(StrictPublicModel, Generic[_MethodsTask]):
    """Select one closed task shape using its specialist role."""

    task: _MethodsTask | EngineeringAuthoringTask = Field(discriminator="role", json_schema_extra=_inline_role_schema)

    def agenda_task(self) -> ComponentAuthoringTask:
        """Bind the shared agenda fields and Trader-owned scope and join defaults."""
        fields = self.task.model_dump(include=set(ComponentAuthoringTask.model_fields))
        if isinstance(self.task, EngineeringAuthoringTask):
            # The agenda needs a short description. Engineering resolves the actual brief from its grant.
            fields["mutation_requested"] = self.task.mutation_requested
            fields["question"] = "Carry out the selected Engineering work on the accepted component."
        return ComponentAuthoringTask.model_validate(fields)


class UnsourcedDelegationChoice(AuthoringDelegationChoice[MethodsDiscussionTask]):
    """Delegate before any external component field is available to cite."""


class SourceSelectionTask(MethodsDiscussionTask):
    """Select fields from the passages Methods actually read."""

    source_fields: tuple[str, ...] = Field(default=(), max_length=16,
        description="Names of supported fields to carry into Methods, for example parameters. "
                    "Trader binds their exact values and citations. Leave disputed fields unresolved.")


class SourceSelectionChoice(AuthoringDelegationChoice[SourceSelectionTask]):
    """Model-facing choice when read passages contain verifiable field assertions."""


class SnapshotExplanation(StrictPublicModel):
    """Public explanation tied to a retained conversation revision, not new evidence."""

    snapshot_revision: int = Field(strict=True, ge=0)
    text: str = Field(min_length=1, max_length=1500)


class AuthoringDecision(CoordinatorDecision):
    """Final public review of the exact admitted component-authoring turn."""

    action: Literal[CoordinatorAction.REPLY, CoordinatorAction.CONCLUDE, CoordinatorAction.ASK_OPERATOR, CoordinatorAction.STOP_FAIL_CLOSED] = Field(
        description="Use reply for an ordinary answer or a verified read-only investigation. Include reviewed delegation IDs for returned work. "
        "Use ask_operator to return a specialist question or present a formally validated proposal "
        "awaiting human meaning acceptance. Use conclude only when all required specialist work is ready. "
        "Use stop_fail_closed when a blocker prevents further work or review.",
    )

    operator_question: str | None = Field(default=None, max_length=800,
        description="Set only for ask_operator when work is waiting on a human answer. For conclude, reply, "
                    "or stop_fail_closed, omit this field or send JSON null. State any later adoption step in summary.")


class DefinitionReviewPin(StrictPublicModel):
    """Version and exact content identity of the selected reviewed guide."""

    version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class MethodsStopReview(StrictPublicModel):
    """Verified public finding for one stopped Methods definition assignment."""

    delegation_id: str
    finding: str = Field(min_length=1, max_length=1050)
    evidence_refs: tuple[CanonicalEvidenceRef, ...] = Field(max_length=24)

    def summary_for(self, blocker: PublicIssue) -> str:
        """Combine the verified artifact finding with the specialist's actual stop reason."""
        action = " Open the saved definition to review or revise it." if self.evidence_refs else ""
        available = 1500 - len(self.finding) - len(action) - 1
        return f"{self.finding} {blocker.message[:available]}{action}"


class AuthoringCheckpoint(StrictPublicModel):
    """Bounded public control state for the existing Coordinator purpose branch."""

    invocation: AuthoringInvocation
    observations: tuple[ToolObservation, ...] = Field(default=(), max_length=8)
    verified_delegation_ids: tuple[str, ...] = Field(default=(), max_length=16)
    verification_issue: PublicIssue | None = None
    methods_stop_review: MethodsStopReview | None = None
    review_request_tokens: int | None = Field(default=None, gt=0)
    definition_review_skill: DefinitionReviewPin | None = None

    @property
    def invocation_id(self) -> str:
        """Recover the exact admitted facts rather than rebinding current state."""
        return self.invocation.invocation_id
