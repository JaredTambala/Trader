"""Deterministic dependency, concurrency, mutation, and budget scheduling."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from trader_research.governance import AgentBudget

from trader_agents.contracts.domain import (
    AgendaTaskProposal,
    BudgetUsage,
    CoordinatorAgenda,
)


@dataclass(frozen=True)
class BudgetReservation:
    """Hard specialist budget reserved before concurrent dispatch."""

    model_calls: int
    tool_calls: int
    tokens: int
    duration_ms: int
    mutations: int
    revisions: int

    def __post_init__(self) -> None:
        """Require usable positive reservations."""
        if min(self.model_calls, self.tool_calls, self.tokens, self.duration_ms) <= 0:
            raise ValueError("specialist budget reservations must be positive")
        if min(self.mutations, self.revisions) < 0:
            raise ValueError("specialist mutation and revision reservations cannot be negative")


@dataclass(frozen=True)
class ScheduledTask:
    """One agenda task admitted to the current deterministic ready set."""

    task: AgendaTaskProposal
    mutation_keys: tuple[str, ...]
    reservation: BudgetReservation


class SchedulingError(ValueError):
    """Raised when no safe legal ready set can be constructed."""


def compute_ready_set(
    agenda: CoordinatorAgenda,
    *,
    completed_task_ids: Sequence[str],
    eligible_dependency_ids: Sequence[str],
    active_task_ids: Sequence[str] = (),
    active_mutation_keys: Sequence[str] = (),
    mutation_keys_by_task: Mapping[str, Sequence[str]] | None = None,
    budget: AgentBudget,
    usage: BudgetUsage,
    max_tokens_per_task: int = 60_000,
) -> tuple[ScheduledTask, ...]:
    """Compute the legal bounded ready set without performing work.

    Tasks are considered in agenda order. A terminal specialist return prevents
    redispatch, but only a ready return satisfies a downstream dependency.
    Active tasks cannot be dispatched twice, and overlapping mutation keys serialize.
    Read-only tasks may run concurrently up to the session limit.

    Args:
        agenda: Validated visible task DAG.
        completed_task_ids: Tasks with accepted specialist returns.
        eligible_dependency_ids: Tasks whose latest accepted return is ready.
        active_task_ids: Tasks already dispatched and not yet accepted.
        active_mutation_keys: Mutation resources held by active work.
        mutation_keys_by_task: Exact deterministic resource keys per task.
        budget: Immutable session budget.
        usage: Cumulative accepted session usage.

    Returns:
        Ordered tasks with hard budget reservations.

    Raises:
        SchedulingError: If identities are unknown or remaining resources
            cannot fund any otherwise-ready work.
    """
    known = {task.task_id for task in agenda.tasks}
    completed = set(completed_task_ids)
    eligible = set(eligible_dependency_ids)
    active = set(active_task_ids)
    unknown = (completed | active | eligible) - known
    if unknown:
        raise SchedulingError(
            "task state contains unknown IDs: " + ", ".join(sorted(unknown))
        )
    if completed & active:
        raise SchedulingError("a task cannot be both active and completed")
    if not eligible.issubset(completed):
        raise SchedulingError("eligible dependencies must have completed returns")
    remaining_slots = budget.concurrency_limit - len(active)
    if remaining_slots <= 0:
        return ()

    mutation_map = mutation_keys_by_task or {}
    held_keys = set(active_mutation_keys)
    candidates: list[tuple[AgendaTaskProposal, tuple[str, ...]]] = []
    for task in agenda.tasks:
        if task.task_id in completed or task.task_id in active:
            continue
        if not set(task.dependencies).issubset(eligible):
            continue
        keys = tuple(sorted(set(mutation_map.get(task.task_id, ()))))
        if task.mutation_requested and not keys:
            raise SchedulingError(
                f"mutating task {task.task_id} has no deterministic mutation key"
            )
        if held_keys.intersection(keys):
            continue
        candidates.append((task, keys))
        held_keys.update(keys)
        if len(candidates) >= remaining_slots:
            break
    if not candidates:
        return ()

    reservations = _reserve_budgets(
        count=len(candidates),
        mutating=[task.mutation_requested for task, _ in candidates],
        budget=budget,
        usage=usage,
        max_tokens_per_task=max_tokens_per_task,
    )
    return tuple(
        ScheduledTask(task=task, mutation_keys=keys, reservation=reservation)
        for (task, keys), reservation in zip(candidates, reservations, strict=True)
    )


def _reserve_budgets(
    *,
    count: int,
    mutating: Sequence[bool],
    budget: AgentBudget,
    usage: BudgetUsage,
    max_tokens_per_task: int,
) -> tuple[BudgetReservation, ...]:
    """Split remaining model/tool/token ceilings across a ready set."""
    remaining_models = budget.max_model_calls - usage.model_calls
    remaining_tools = budget.max_tool_calls - usage.tool_calls
    remaining_tokens = budget.max_tokens - usage.total_tokens
    remaining_duration = budget.max_duration_seconds * 1_000 - usage.duration_ms
    if min(remaining_models, remaining_tools, remaining_tokens, remaining_duration) < count:
        raise SchedulingError("remaining session budget cannot fund the ready set")
    per_models = min(20, remaining_models // count)
    per_tools = min(20, remaining_tools // count)
    per_tokens = min(max_tokens_per_task, remaining_tokens // count)
    remaining_mutations = max(0, budget.max_mutations - usage.mutations)
    remaining_revisions = max(0, budget.max_revisions - usage.revisions)
    mutation_slots = sum(mutating)
    grants = []
    for eligible in mutating:
        grant = min(per_tools, (remaining_mutations + mutation_slots - 1) // mutation_slots) if eligible else 0
        grants.append(grant)
        remaining_mutations -= grant
        mutation_slots -= int(eligible)
    return tuple(
        BudgetReservation(
            model_calls=per_models,
            tool_calls=per_tools,
            tokens=per_tokens,
            duration_ms=remaining_duration // count,
            mutations=grants[index],
            revisions=remaining_revisions // count + int(index < remaining_revisions % count),
        )
        for index in range(count)
    )
