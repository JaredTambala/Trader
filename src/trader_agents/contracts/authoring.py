"""Public Coordinator choices and trusted context for component-authoring turns.

A conversation is durable human history; these values bind one bounded attempt.
They reuse the existing delegation, tool, decision and evidence contracts rather
than treating free text as authority or introducing another Coordinator identity.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
from typing import Literal

from pydantic import Field, GetJsonSchemaHandler, model_validator
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema

from trader_research.foundation import json_payload_hash
from trader_research.governance import AgentBudget, ConversationContext, PublicIntent, QuestionReference

from .domain import ComponentAuthoringTask, CoordinatorDecision, StrictPublicModel, ToolCallProposal, ToolObservation
from .methods import MethodsQuestionAnswer, semantic_field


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


class AuthoringDelegationChoice(StrictPublicModel):
    """One model-selected responsibility, with the question still owned by its role."""

    task: ComponentAuthoringTask
    component_kind: Literal["signal", "composite", "allocation"] | None = None
    unresolved_fields: tuple[str, ...] = Field(default=(), max_length=16)

    @classmethod
    def __get_pydantic_json_schema__(cls, core_schema: CoreSchema, handler: GetJsonSchemaHandler) -> JsonSchemaValue:
        """Publish complete role branches with the same semantic inputs as admission."""
        base = handler.resolve_ref_schema(handler(core_schema))
        task_schema = handler.resolve_ref_schema(base["properties"]["task"])
        alternatives = []
        for task in task_schema["oneOf"]:
            branch = deepcopy(base)
            branch["properties"]["task"] = deepcopy(task)
            if task["properties"]["role"]["const"] == "quant_methods_agent":
                branch["properties"]["component_kind"] = next(
                    option for option in branch["properties"]["component_kind"]["anyOf"]
                    if option.get("type") != "null")
                branch["required"] = [*base.get("required", []), "component_kind"]
            else:
                branch["properties"]["component_kind"] = {"type": "null"}
                branch["properties"]["unresolved_fields"]["maxItems"] = 0
            alternatives.append(branch)
        return {"title": cls.__name__, "description": base.get("description", ""), "oneOf": alternatives}

    @model_validator(mode="after")
    def validate_role_input(self) -> "AuthoringDelegationChoice":
        """Only Methods selects semantic gaps; Engineering consumes actual accepted pins."""
        if self.task.role == "quant_methods_agent":
            if self.component_kind is None:
                raise ValueError("Methods delegation requires an explicit component kind")
            for path in self.unresolved_fields:
                semantic_field(path)
        elif self.component_kind is not None or self.unresolved_fields:
            raise ValueError("semantic request fields belong only to a Methods delegation")
        return self


class SnapshotExplanation(StrictPublicModel):
    """Public explanation tied to a retained conversation revision, not new evidence."""

    snapshot_revision: int = Field(strict=True, ge=0)
    text: str = Field(min_length=1, max_length=1500)


class AuthoringCoordinatorTurn(StrictPublicModel):
    """One public choice by the existing Coordinator for this exact admitted turn."""

    invocation_id: str = Field(min_length=1, max_length=200)
    explanation: str = Field(min_length=1, max_length=800)
    action: Literal["call_tool", "delegate", "return_result", "explain_snapshot"]
    tool_call: ToolCallProposal | None = None
    delegation: AuthoringDelegationChoice | None = None
    decision: CoordinatorDecision | None = None
    snapshot_explanation: SnapshotExplanation | None = None

    @classmethod
    def __get_pydantic_json_schema__(cls, core_schema: CoreSchema, handler: GetJsonSchemaHandler) -> JsonSchemaValue:
        """Expose complete mutually exclusive actions to structured-output providers."""
        base = handler.resolve_ref_schema(handler(core_schema))
        payloads = {"call_tool": "tool_call", "delegate": "delegation", "return_result": "decision",
                    "explain_snapshot": "snapshot_explanation"}
        alternatives = []
        for action, selected in payloads.items():
            branch = deepcopy(base)
            branch["properties"]["action"] = {"type": "string", "const": action}
            for name in payloads.values():
                branch["properties"][name] = (next(choice for choice in branch["properties"][name]["anyOf"]
                    if choice.get("type") != "null") if name == selected else {"type": "null"})
            branch["required"] = [*base.get("required", []), selected]
            alternatives.append(branch)
        return {"title": cls.__name__, "description": base.get("description", ""), "oneOf": alternatives}

    @model_validator(mode="after")
    def validate_action(self) -> "AuthoringCoordinatorTurn":
        """Reject mixed choices; no runtime repair chooses an action for the model."""
        fields = {"call_tool": self.tool_call, "delegate": self.delegation, "return_result": self.decision,
                  "explain_snapshot": self.snapshot_explanation}
        if fields[self.action] is None or sum(value is not None for value in fields.values()) != 1:
            raise ValueError("authoring turn requires exactly its matching action payload")
        if self.decision is not None and self.decision.action.value not in {"conclude", "ask_operator", "stop_fail_closed"}:
            raise ValueError("a follow-up or semantic revision requires a new admitted public turn")
        return self


class AuthoringCheckpoint(StrictPublicModel):
    """Bounded public control state for the existing Coordinator purpose branch."""

    invocation: AuthoringInvocation
    pending: AuthoringCoordinatorTurn | None = None
    observations: tuple[ToolObservation, ...] = Field(default=(), max_length=8)
    verified_delegation_ids: tuple[str, ...] = Field(default=(), max_length=16)

    @property
    def invocation_id(self) -> str:
        """Recover the exact admitted facts rather than rebinding current state."""
        return self.invocation.invocation_id
