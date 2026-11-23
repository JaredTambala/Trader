"""Attributed semantic requests and strict public actions for Methods.

These values carry a bounded research question, provenance and exact references.
The editable mathematical proposal is the existing MCP/Methodology definition
request, not another persisted meaning or implementation contract.
"""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Annotated, Literal

from pydantic import Field, GetJsonSchemaHandler, JsonValue, model_validator
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema

from trader_mcp.protocol.authoring import DefinitionPayload
from trader_research.foundation import json_payload_hash

from .domain import (
    CanonicalEvidenceRef, SpecialistConclusion, SpecialistDelegation,
    StrictPublicModel, ToolCallProposal,
)


SEMANTIC_FIELDS = frozenset({
    "name", "purpose", "operation", "parameters", "input_contract", "output_contract",
    "numeric_policy", "missing_policy", "children", "constraints",
})
METHODS_ARTIFACT_TYPES = frozenset({
    "component_definition", "component_formal_report", "component_reference_cases",
})


def semantic_field(path: str) -> str:
    """Admit bounded semantic field paths, never arbitrary private resource paths."""
    if path.split(".", 1)[0] not in SEMANTIC_FIELDS or any(
        not part or not part.replace("_", "").isalnum() for part in path.split(".")
    ):
        raise ValueError("field path is outside the semantic request contract")
    return path


class MethodsRule(StrictPublicModel):
    """One attributed known rule; source support requires an exact admitted claim."""

    field_path: str = Field(min_length=1, max_length=160)
    value: JsonValue
    origin: Literal["operator_specified", "source_supported", "trader_proposed"]
    public_event_id: str | None = Field(default=None, min_length=1, max_length=200)
    claim_ref: CanonicalEvidenceRef | None = None

    @model_validator(mode="after")
    def validate_origin(self) -> "MethodsRule":
        """Require concrete provenance while keeping proposals distinct from acceptance."""
        semantic_field(self.field_path)
        if len(json.dumps(self.value).encode()) > 4000:
            raise ValueError("one known rule exceeds its public byte budget")
        if self.origin == "source_supported":
            if self.claim_ref is None or self.public_event_id is not None:
                raise ValueError("source-supported rules require exactly an admitted claim ref")
        elif self.claim_ref is not None or self.public_event_id is None:
            raise ValueError("original rules require their attributed public event, not a source badge")
        return self


class OperatorDefinedEntry(StrictPublicModel):
    """Idea-first original rules with explicit material gaps and pinned ingredients."""

    kind: Literal["operator_defined"] = "operator_defined"
    public_event_id: str = Field(min_length=1, max_length=200)
    known_rules: tuple[MethodsRule, ...] = Field(default=(), max_length=32)
    constraints: tuple[str, ...] = Field(default=(), max_length=16)
    unresolved_fields: tuple[str, ...] = Field(default=(), max_length=24)
    ingredient_refs: tuple[CanonicalEvidenceRef, ...] = Field(default=(), max_length=16)
    require_accepted_ingredients: bool = False
    example_scope_id: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_rules(self) -> "OperatorDefinedEntry":
        """Reject duplicate fields, unbounded text and outcome-shaped ingredient refs."""
        fields = [rule.field_path for rule in self.known_rules]
        if len(set(fields)) != len(fields) or len(set(self.unresolved_fields)) != len(self.unresolved_fields):
            raise ValueError("known rules and unresolved fields must be individually unique")
        for name in self.unresolved_fields:
            semantic_field(name)
        if any(len(value) > 800 for value in self.constraints):
            raise ValueError("semantic constraints must be bounded public text")
        if any(ref.artifact_type != "component_definition" for ref in self.ingredient_refs):
            raise ValueError("Methods ingredients must be exact component definitions, never outcomes")
        if any(rule.origin == "source_supported" for rule in self.known_rules):
            raise ValueError("source-supported claims require the sourced entry and verified dossier")
        return self


class SourcedMethodsEntry(StrictPublicModel):
    """Explicit source-backed route; unavailable dossier resolution stays a blocker."""

    kind: Literal["sourced"] = "sourced"
    dossier_ref: CanonicalEvidenceRef
    validator_ref: CanonicalEvidenceRef
    claim_refs: tuple[CanonicalEvidenceRef, ...] = Field(min_length=1, max_length=16)
    adaptations: tuple[MethodsRule, ...] = Field(default=(), max_length=16)


class MethodsInterface(StrictPublicModel):
    """Trusted supported core type and numerical bounds, never an editable equation."""

    input_kind: Literal["session_total_return_index", "signed_score_snapshot"]
    output_kind: Literal["signed_score_snapshot", "target_weights"]
    numerical_profile: Literal["decimal34_half_even_12"] = "decimal34_half_even_12"
    contract_version: Literal["1"] = "1"
    validator_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class MethodsQuestionAnswer(StrictPublicModel):
    """A human answer explicitly bound to one question and successor request."""

    question_id: str = Field(min_length=1, max_length=200)
    field_path: str = Field(min_length=1, max_length=160)
    asked_against_revision: int = Field(strict=True, ge=0)
    answer_event_id: str = Field(min_length=1, max_length=200)
    resulting_revision: int = Field(strict=True, gt=0)
    answer: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def validate_successor(self) -> "MethodsQuestionAnswer":
        """A reply cannot silently become an answer to the old immutable request."""
        semantic_field(self.field_path)
        if self.resulting_revision <= self.asked_against_revision:
            raise ValueError("an attributed answer requires a successor request revision")
        return self


class MethodsAuthority(StrictPublicModel):
    """Trusted host authority inspected again by the required invocation guard."""

    requested_by: str = Field(min_length=1, max_length=200)
    scope_id: str = Field(min_length=1, max_length=200)
    conversation_id: str = Field(min_length=1, max_length=200)
    working_id: str | None = Field(default=None, min_length=1, max_length=200)
    definition_work_authorized: bool
    meaning_receipt_id: str | None = Field(default=None, min_length=1, max_length=200)


class MethodsLimits(StrictPublicModel):
    """Additional bounded role limits intersected with session/delegation ceilings."""

    max_duration_seconds: int = Field(strict=True, ge=1, le=600)
    max_revisions: int = Field(strict=True, ge=0, le=8)
    max_artifact_bytes: int = Field(strict=True, ge=1000, le=64_000)


class MethodsRequest(StrictPublicModel):
    """One exact attributed request, including valid idea-first incomplete entries."""

    delegation: SpecialistDelegation
    working_revision: int = Field(strict=True, ge=0)
    component_kind: Literal["signal", "composite", "allocation"]
    purpose: str = Field(min_length=1, max_length=2000)
    entry: Annotated[OperatorDefinedEntry | SourcedMethodsEntry, Field(discriminator="kind")]
    interface_contract: MethodsInterface
    question_answers: tuple[MethodsQuestionAnswer, ...] = Field(default=(), max_length=24)
    authority: MethodsAuthority
    budget: MethodsLimits
    predecessor_ref: CanonicalEvidenceRef | None = None

    @property
    def request_id(self) -> str:
        """Derive the exact invocation request identity without a mutable display alias."""
        return "methods_request_" + json_payload_hash(self.model_dump(mode="json"))

    @model_validator(mode="after")
    def validate_context(self) -> "MethodsRequest":
        """Reject cross-role, incompatible typed interfaces and stale answer reuse."""
        if self.delegation.task.role != "quant_methods_agent":
            raise ValueError("Methods requires its own exact specialist delegation")
        expected = ("session_total_return_index", "signed_score_snapshot") if self.component_kind == "signal" else (
            "signed_score_snapshot", "target_weights" if self.component_kind == "allocation" else "signed_score_snapshot")
        if (self.interface_contract.input_kind, self.interface_contract.output_kind) != expected:
            raise ValueError("pinned interface is incompatible with the requested component kind")
        if self.predecessor_ref is not None and self.predecessor_ref.artifact_type != "component_definition":
            raise ValueError("a semantic predecessor must be a component definition")
        for answer in self.question_answers:
            if answer.resulting_revision != self.working_revision:
                raise ValueError("answer does not belong to this exact successor request revision")
        if len(json.dumps(self.model_dump(mode="json")).encode()) > 24_000:
            raise ValueError("Methods request exceeds its bounded public context")
        return self


class MethodsOption(StrictPublicModel):
    """One explicitly proposed option; model text can never set acceptance."""

    label: str = Field(min_length=1, max_length=100)
    proposal: str = Field(min_length=1, max_length=800)
    origin: Literal["trader_proposed"] = "trader_proposed"


class MethodsQuestionContent(StrictPublicModel):
    """Model-proposed question content, without runtime-owned request attribution."""

    question_id: str = Field(min_length=1, max_length=200)
    field_path: str = Field(min_length=1, max_length=160)
    question: str = Field(min_length=1, max_length=1000)
    reason: str = Field(min_length=1, max_length=600)
    options: tuple[MethodsOption, ...] = Field(default=(), max_length=3)

    @model_validator(mode="after")
    def validate_field(self) -> "MethodsQuestionContent":
        """Only a known semantic field may be resolved by this answer contract."""
        semantic_field(self.field_path)
        return self


class MethodsQuestion(MethodsQuestionContent):
    """A public question attributed by Trader to the admitted request and revision."""

    request_id: str = Field(min_length=1, max_length=200)
    delegation_id: str = Field(min_length=1, max_length=200)
    asked_against_revision: int = Field(strict=True, ge=0)


class MethodsTurn(StrictPublicModel):
    """Exactly one model-chosen public action with immutable request attribution."""

    request_id: str = Field(min_length=1, max_length=200)
    delegation_id: str = Field(min_length=1, max_length=200)
    working_revision: int = Field(strict=True, ge=0)
    explanation: str = Field(min_length=1, max_length=600)
    action: Literal["call_tool", "ask_question", "propose_definition", "return_result"]
    tool_call: ToolCallProposal | None = None
    question: MethodsQuestionContent | None = None
    definition: DefinitionPayload | None = None
    conclusion: SpecialistConclusion | None = None

    @classmethod
    def __get_pydantic_json_schema__(cls, core_schema: CoreSchema, handler: GetJsonSchemaHandler) -> JsonSchemaValue:
        """Publish complete action alternatives, including identity and payload exclusivity."""
        base = handler.resolve_ref_schema(handler(core_schema))
        payloads = {"call_tool": "tool_call", "ask_question": "question",
                    "propose_definition": "definition", "return_result": "conclusion"}
        alternatives = []
        for action, selected in payloads.items():
            branch = deepcopy(base)
            branch["properties"]["action"] = {"type": "string", "const": action}
            for name in payloads.values():
                if name == selected:
                    choices = branch["properties"][name]["anyOf"]
                    branch["properties"][name] = next(choice for choice in choices if choice.get("type") != "null")
                else:
                    branch["properties"][name] = {"type": "null"}
            branch["required"] = [*base.get("required", []), selected]
            alternatives.append(branch)
        return {"title": base.get("title", cls.__name__), "description": base.get("description", ""), "oneOf": alternatives}

    @model_validator(mode="after")
    def validate_action(self) -> "MethodsTurn":
        """Reject omitted or mixed action payloads instead of repairing semantic choices."""
        fields = {"call_tool": "tool_call", "ask_question": "question",
                  "propose_definition": "definition", "return_result": "conclusion"}
        for action, name in fields.items():
            if (getattr(self, name) is not None) != (self.action == action):
                raise ValueError("Methods action requires exactly its corresponding payload")
        if self.definition is not None and len(json.dumps(self.definition).encode()) > 16_000:
            raise ValueError("semantic proposal exceeds its bounded argument budget")
        return self
