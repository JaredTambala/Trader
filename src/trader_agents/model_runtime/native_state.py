"""Bounded operational state shared by native research agents."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import json
from typing import Any, Literal

from langchain.agents.middleware import AgentState
from pydantic import Field, model_validator

from trader_agents.contracts.domain import AgentRole, BudgetUsage, StrictPublicModel
from trader_research.foundation import json_payload_hash
from trader_research.governance import AgentBudget


_PRIVATE_FIELDS = frozenset({
    "additional_kwargs", "api_key", "artifact", "authorization_header", "credential", "credentials",
    "hidden_reasoning", "password", "prompt", "raw_message", "raw_response", "raw_tool", "reasoning_content",
    "response_metadata", "scratchpad", "secret", "source_code", "stderr", "stdout", "tool_transcript",
})
_CHECKPOINT_EXCLUDED_FIELDS = frozenset({"content", "excerpt", "public_rationale", "raw_tool_payload"})
_CHECKPOINT_EXCLUDED_FIELD_PARTS = ("api_key", "credential", "password", "scratchpad", "secret")
NATIVE_CHECKPOINT_VERSION: Literal[3] = 3
SchemaRepairReason = Literal["tool_schema", "final_schema"]


def native_agent_step_limit(budget: AgentBudget) -> int:
    """Keep the graph recursion guard above the role's admitted execution limits."""
    # A turn can traverse before/model/after for preparation and again for
    # inference, then run the proposed tool. Required reads and recovered
    # commands can add a before/tools pair without any model call.
    return 7 * budget.max_model_calls + 2 * budget.max_tool_calls + 10


def bounded_payload(
    value: Mapping[str, Any], *, max_bytes: int = 96_000, persisted: bool = True,
) -> dict[str, Any]:
    """Copy and bound public JSON, checking stricter exclusions when retained."""
    def validate(item: Any) -> None:
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise ValueError("native agent public projection includes an inadmissible field")
                normalized = key.casefold()
                checkpoint_excluded = persisted and (
                    normalized in _CHECKPOINT_EXCLUDED_FIELDS
                    or any(part in normalized for part in _CHECKPOINT_EXCLUDED_FIELD_PARTS)
                )
                if normalized in _PRIVATE_FIELDS or checkpoint_excluded:
                    raise ValueError("native agent public projection includes an inadmissible field")
                validate(child)
        elif isinstance(item, list):
            for child in item:
                validate(child)
        elif item is not None and type(item) not in {str, int, float, bool}:
            raise ValueError("native agent public projection must contain JSON values")

    copy = dict(value)
    validate(copy)
    encoded = json.dumps(copy, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if len(encoded.encode()) > max_bytes:
        raise ValueError("native agent public projection exceeds its byte limit")
    return json.loads(encoded)


class AgentInvocationPins(StrictPublicModel):
    """Immutable authority and program identity required to reopen one role."""

    session_id: str = Field(min_length=1, max_length=200)
    session_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    invocation_id: str = Field(min_length=1, max_length=200)
    role: AgentRole
    program_id: str = Field(min_length=1, max_length=200)
    program_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_profile_id: str = Field(min_length=1, max_length=200)
    model_profile_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    tool_catalog_id: str = Field(min_length=1, max_length=200)


class PendingCommand(StrictPublicModel):
    """Validated, source-free native tool command eligible for exact recovery."""

    tool_name: str = Field(min_length=1, max_length=150)
    call_id: str = Field(min_length=1, max_length=200)
    arguments: dict[str, Any]
    argument_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    recovery: Literal["replay", "reconcile"]
    recovering: bool = False
    model_arguments_match: bool = False

    @model_validator(mode="after")
    def validate_payload(self) -> PendingCommand:
        """Verify command content against its durable hash on every load."""
        arguments = bounded_payload(self.arguments, max_bytes=32_000)
        if json_payload_hash(arguments) != self.argument_hash:
            raise ValueError("native agent pending command arguments changed")
        return self

    @classmethod
    def seal(cls, tool_name: str, call_id: str, arguments: Mapping[str, Any], *,
             recovery: Literal["replay", "reconcile"]) -> PendingCommand:
        """Seal already policy-approved public arguments under a host call ID."""
        public = bounded_payload(arguments, max_bytes=32_000)
        return cls(tool_name=tool_name, call_id=call_id, arguments=public,
                   argument_hash=json_payload_hash(public), recovery=recovery)


class ResearchAgentState(AgentState):
    """Native graph channels containing only bounded role state and control data."""

    checkpoint_version: Literal[3]
    pins: dict[str, Any]
    role_state: dict[str, Any]
    pending_command: dict[str, Any] | None
    budget_usage: dict[str, Any]
    budget_reservation: dict[str, Any] | None
    renew: Literal["model", "tool"] | None
    schema_repairs_used: int
    schema_repair_reason: SchemaRepairReason | None
    failure: dict[str, Any] | None


def initial_agent_state(
    pins: AgentInvocationPins, role_state: Mapping[str, Any], *, usage: BudgetUsage | None = None,
) -> ResearchAgentState:
    """Create the only supported initial input for a new native invocation."""
    return ResearchAgentState(
        messages=[], checkpoint_version=NATIVE_CHECKPOINT_VERSION, pins=pins.model_dump(mode="json"),
        role_state=bounded_payload(role_state), pending_command=None,
        budget_usage=(usage or BudgetUsage()).model_dump(mode="json"),
        budget_reservation=None, renew=None, schema_repairs_used=0, schema_repair_reason=None, failure=None,
    )


@dataclass(frozen=True)
class ToolOutcome:
    """One tool's explicit public model projection and next role state.

    Args:
        value: Safe fields selected from the acknowledged tool result.
        role_state: Complete next public role state.
        ok: Whether the projected tool observation represents success.
        share_interaction: Whether this acknowledged role observation and its
            original model-facing arguments can be presented as native messages.
    """

    value: Mapping[str, Any]
    role_state: Mapping[str, Any]
    ok: bool = True
    share_interaction: bool = False
