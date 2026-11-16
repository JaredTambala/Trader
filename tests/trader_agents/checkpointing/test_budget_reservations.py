"""Durable external-work accounting across graph interruption and delegation.

Subject: Saved reserve/execute transitions and accumulated parallel time.
Level: In-process graph integration.
Collaborators: Real LangGraph and in-memory saver, controlled operation bodies.
Guarantees: Work starts after its charge; reopening cannot refund uncertain use.
Non-goals: PostgreSQL durability, real providers, or permission to replay mutations.
"""

from __future__ import annotations

import asyncio
from typing import Any, TypedDict

import anyio
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
import pytest

from trader_agents.checkpointing.budget import (
    ReservedNode, delegation_allowance, initial_budget_checkpoint,
    settle_delegation, validate_budget_checkpoint,
)
from trader_agents.contracts.domain import BudgetUsage, CoordinatorAgenda, build_delegation
from trader_agents.coordination.scheduler import compute_ready_set
from trader_agents.mcp.policy import BudgetLedger
from tests.trader_agents.support.runtime_contracts import _budget, _task


class State(TypedDict):
    """Minimal explicit state under the shared accounting contract."""

    budget_schema_version: int
    budget_usage: dict[str, Any]
    budget_reservation: dict[str, Any]
    budget_retry: bool
    budget_failure: dict[str, Any]


def test_crash_keeps_reserved_time_and_new_graph_cannot_reuse_allowance() -> None:
    """Uncertain work remains charged across a fresh graph and an idle wait."""
    async def run():
        saver = InMemorySaver()
        config = {"configurable": {"thread_id": "budget-recovery"}}
        calls = []

        def build(crash):
            async def execute(state):
                saved = await saver.aget(config)
                charged = saved["channel_values"]["budget_usage"]
                assert charged["duration_ms"] >= 1000
                calls.append(crash)
                if crash:
                    raise asyncio.CancelledError()
                ledger = BudgetLedger(_budget(), BudgetUsage.model_validate(state["budget_usage"]))
                ledger.record_model_call(input_tokens=2, output_tokens=3, duration_ms=7)
                return {"budget_usage": ledger.usage.model_dump()}

            node = ReservedNode("model", _budget(), execute, model_calls=2, tool_calls=0,
                                token_ceiling=8192, duration_ms=1000)
            graph = StateGraph(State)
            graph.add_node("reserve", node.reserve)
            graph.add_node("execute", node.execute)
            graph.add_edge(START, "reserve")
            graph.add_edge("reserve", "execute")
            graph.add_conditional_edges("execute", lambda state: "reserve" if state["budget_retry"] else END)
            return graph.compile(checkpointer=saver)

        first = build(True)
        initial = {**initial_budget_checkpoint(), "budget_usage": BudgetUsage().model_dump()}
        with pytest.raises(asyncio.CancelledError):
            await first.ainvoke(initial, config, durability="sync")
        interrupted = (await first.aget_state(config)).values
        assert interrupted["budget_usage"]["duration_ms"] == 1000
        await asyncio.sleep(.01)
        result = await build(False).ainvoke(None, config, durability="sync")
        assert calls == [True, False]
        assert result["budget_usage"]["duration_ms"] == 1007
        assert result["budget_usage"]["model_calls"] == 3
        assert result["budget_reservation"] == {}
    anyio.run(run)


def test_parallel_allowances_partition_and_settle_actual_work_once() -> None:
    """Concurrent elapsed work is summed while unspent reserved time is released."""
    budget = _budget()
    parent = BudgetLedger(budget, BudgetUsage(duration_ms=100_001))
    tasks = [_task("data", "data_research"), _task("engineering", "strategy_engineering")]
    ready = compute_ready_set(CoordinatorAgenda(objective_summary="Two independent investigations", tasks=tasks),
        completed_task_ids=[], eligible_dependency_ids=[], budget=budget, usage=parent.usage)
    assert sum(item.reservation.duration_ms for item in ready) == 499_998
    delegations = []
    for item in ready:
        grant = item.reservation
        delegation = build_delegation(session_id="session", branch_id=item.task.task_id, task=item.task,
            required_input_refs=[], permitted_side_effects=["read_only"], reserved_model_calls=grant.model_calls,
            reserved_tool_calls=grant.tool_calls, reserved_tokens=grant.tokens,
            reserved_duration_ms=grant.duration_ms, reserved_mutations=grant.mutations, reserved_revisions=grant.revisions, attempt=1)
        delegations.append(delegation)
        parent.merge(delegation_allowance(delegation))
    assert parent.remaining_duration_ms == 1
    settle_delegation(parent, delegations[0], BudgetUsage(model_calls=1, duration_ms=30_000))
    settle_delegation(parent, delegations[1], BudgetUsage(model_calls=1, duration_ms=40_000))
    assert parent.usage.duration_ms == 170_001
    assert parent.remaining_duration_ms == 429_999


def test_old_checkpoint_cannot_silently_acquire_fresh_time() -> None:
    """Old persisted state requires the explicit new contract instead of defaults."""
    with pytest.raises(ValueError, match="budget schema"):
        validate_budget_checkpoint({"budget_usage": BudgetUsage().model_dump()})


def test_parallel_mutation_and_revision_grants_cannot_duplicate_authority() -> None:
    """Read-only tasks receive no mutation budget; scarce effects are partitioned."""
    from dataclasses import replace
    budget = replace(_budget(), concurrency_limit=3, max_mutations=1, max_revisions=2)
    tasks = [_task("inspect", "data_research"), _task("capture", "data_research", mutation_requested=True),
             _task("build", "strategy_engineering", mutation_requested=True)]
    ready = compute_ready_set(CoordinatorAgenda(objective_summary="Inspect and prepare evidence", tasks=tasks),
        completed_task_ids=[], eligible_dependency_ids=[], budget=budget, usage=BudgetUsage(),
        mutation_keys_by_task={"capture": ["data"], "build": ["source"]})
    assert [item.reservation.mutations for item in ready] == [0, 1, 0]
    assert sum(item.reservation.revisions for item in ready) == 2
