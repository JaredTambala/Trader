"""Checkpoint-before-execution budget reservations for existing agent graphs.

Only counters and an operation identity are retained. The reserve and execute
functions are separate graph nodes so the existing saver commits the charge
before any external work. A new process cannot reuse an unobserved reservation.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from pydantic import Field, model_validator

from trader_research.governance import AgentBudget

from trader_agents.contracts.domain import BudgetUsage, SpecialistDelegation, StrictPublicModel
from trader_agents.mcp.policy import BudgetLedger, PolicyViolation, execution_budget_limit


class ExecutionReservation(StrictPublicModel):
    """One already charged allowance awaiting its own measured completion."""

    reservation_id: str = Field(min_length=1, max_length=200)
    operation: str = Field(min_length=1, max_length=200)
    base_usage: BudgetUsage
    allowance: BudgetUsage

    @model_validator(mode="after")
    def positive_time(self) -> "ExecutionReservation":
        """An external-work grant must retain a finite positive time ceiling."""
        if self.allowance.duration_ms <= 0:
            raise ValueError("execution reservation requires positive duration")
        return self


def add_usage(left: BudgetUsage, right: BudgetUsage) -> BudgetUsage:
    """Add external work, including durations of concurrent independent branches."""
    return BudgetUsage(**{key: left.model_dump()[key] + value for key, value in right.model_dump().items()})


def validate_budget_checkpoint(state: Mapping[str, Any]) -> None:
    """Reject old or incoherent reservation state instead of resetting its usage."""
    if type(state.get("budget_schema_version")) is not int or state["budget_schema_version"] != 1:
        raise ValueError("checkpoint requires accumulated-work budget schema version 1")
    if type(state.get("budget_retry")) is not bool or not isinstance(state.get("budget_reservation"), dict):
        raise ValueError("checkpoint requires explicit budget reservation/retry fields")
    failure = state.get("budget_failure")
    if not isinstance(failure, dict) or (failure and (set(failure) != {"operation", "message"} or
            any(not isinstance(value, str) or not value or len(value) > 1000 for value in failure.values()))):
        raise ValueError("checkpoint requires an explicit bounded budget failure")
    pending = state["budget_reservation"]
    if pending and (state["budget_retry"] or failure):
        raise ValueError("pending reservation cannot also be retired or failed")
    if pending:
        reservation = ExecutionReservation.model_validate(pending)
        charged = add_usage(reservation.base_usage, reservation.allowance)
        if charged != BudgetUsage.model_validate(state["budget_usage"]):
            raise ValueError("pending execution allowance is not fully charged")


@dataclass
class ReservedNode:
    """Reusable reserve/execute pair under one graph's existing writer.

    Args:
        operation: Stable graph operation name.
        budget: Exact session or delegated operating ceiling.
        execute_node: Existing operation body, which returns measured usage.
        model_calls: Maximum physical model calls, including structural repair.
        tool_calls: Maximum MCP operations executed by this node.
        token_ceiling: Maximum declared context/output exposure for this node.
        duration_ms: Aggregate external time admitted for this node.
        duration_limit_ms: Exact millisecond delegation ceiling, if applicable.
    """

    operation: str
    budget: AgentBudget
    execute_node: Callable[[dict[str, Any]], Awaitable[Mapping[str, Any]]]
    model_calls: int | Callable[[Mapping[str, Any]], int]
    tool_calls: int | Callable[[Mapping[str, Any]], int]
    token_ceiling: int | Callable[[Mapping[str, Any]], int]
    duration_ms: int | Callable[[Mapping[str, Any]], int]
    duration_limit_ms: int | None = None
    recoverable_error: type[Exception] | None = None
    _issued: set[str] = field(default_factory=set, init=False)

    def reserve(self, state: Mapping[str, Any]) -> dict[str, Any]:
        """Charge the complete allowance in a graph transition before dispatch."""
        validate_budget_checkpoint(state)
        if state["budget_reservation"]:
            raise ValueError("cannot replace an unresolved execution reservation")
        usage = BudgetUsage.model_validate(state["budget_usage"])
        ledger = BudgetLedger(self.budget, usage, duration_limit_ms=self.duration_limit_ms)
        remaining_models = self.budget.max_model_calls - usage.model_calls
        remaining_tools = self.budget.max_tool_calls - usage.tool_calls
        remaining_tokens = self.budget.max_tokens - usage.total_tokens
        model_calls = self.model_calls(state) if callable(self.model_calls) else self.model_calls
        tool_calls = self.tool_calls(state) if callable(self.tool_calls) else self.tool_calls
        token_ceiling = self.token_ceiling(state) if callable(self.token_ceiling) else self.token_ceiling
        duration_ms = self.duration_ms(state) if callable(self.duration_ms) else self.duration_ms
        if (ledger.remaining_duration_ms <= 0 or
                (model_calls and min(remaining_models, remaining_tokens) <= 0) or
                (tool_calls and remaining_tools <= 0)):
            raise PolicyViolation("execution_budget_exhausted", "no remaining authority for this external operation")
        allowance = BudgetUsage(
            model_calls=min(model_calls, remaining_models),
            tool_calls=min(tool_calls, remaining_tools),
            input_tokens=min(token_ceiling, remaining_tokens),
            duration_ms=min(duration_ms, ledger.remaining_duration_ms),
            mutations=min(tool_calls, max(0, self.budget.max_mutations - usage.mutations)),
            revisions=min(int(model_calls > 0), max(0, self.budget.max_revisions - usage.revisions)),
        )
        reservation = ExecutionReservation(reservation_id=uuid4().hex, operation=self.operation,
                                           base_usage=usage, allowance=allowance)
        self._issued.add(reservation.reservation_id)
        return {"budget_usage": add_usage(usage, allowance).model_dump(mode="json"),
                "budget_reservation": reservation.model_dump(mode="json"), "budget_retry": False}

    async def execute(self, state: Mapping[str, Any]) -> dict[str, Any]:
        """Settle measured work once; an uncertain old allowance stays charged."""
        validate_budget_checkpoint(state)
        reservation = ExecutionReservation.model_validate(state["budget_reservation"])
        if reservation.operation != self.operation:
            raise ValueError("execution reservation belongs to another graph operation")
        if reservation.reservation_id not in self._issued:
            # This is a checkpoint recovered by a new graph invocation. No work
            # is replayed here. The owner must pass its existing effect-recovery
            # checks and reserve again before proceeding.
            return {"budget_reservation": {}, "budget_retry": True}
        self._issued.remove(reservation.reservation_id)
        working = {**state, "budget_usage": reservation.base_usage.model_dump(mode="json"),
                   "budget_reservation": {}, "budget_retry": False}
        ceiling = add_usage(reservation.base_usage, reservation.allowance)
        with execution_budget_limit(ceiling) as execution:
            try:
                output = dict(await self.execute_node(working))
            except Exception as exc:
                if self.recoverable_error is None or not isinstance(exc, self.recoverable_error):
                    raise
                # The owning graph checkpoints this measured failure, then its
                # separate raise node signals the existing recovery boundary.
                output = {"budget_usage": (execution.usage or reservation.base_usage).model_dump(mode="json"),
                          "budget_failure": {"operation": self.operation, "message": str(exc)[:1000]}}
        output.setdefault("budget_usage", working["budget_usage"])
        output["budget_reservation"] = {}
        output["budget_retry"] = False
        return output


def initial_budget_checkpoint() -> dict[str, Any]:
    """Return the explicit initial state required by the current budget contract."""
    return {"budget_schema_version": 1, "budget_reservation": {}, "budget_retry": False, "budget_failure": {}}


def delegation_allowance(delegation: SpecialistDelegation) -> BudgetUsage:
    """Project the exact resources transferred to an isolated specialist."""
    return BudgetUsage(model_calls=delegation.reserved_model_calls, tool_calls=delegation.reserved_tool_calls,
                       input_tokens=delegation.reserved_tokens, duration_ms=delegation.reserved_duration_ms,
                       mutations=delegation.reserved_mutations, revisions=delegation.reserved_revisions)


def settle_delegation(ledger: BudgetLedger, delegation: SpecialistDelegation, actual: BudgetUsage) -> None:
    """Replace one retained delegation charge with its measured terminal usage."""
    reserved = delegation_allowance(delegation)
    remaining = {key: value - reserved.model_dump()[key] for key, value in ledger.usage.model_dump().items()}
    if min(remaining.values()) < 0:
        raise ValueError("specialist allowance is not present in the parent ledger")
    ledger.usage = BudgetUsage(**remaining)
    ledger.merge(actual)
