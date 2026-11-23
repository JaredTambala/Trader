"""Live budget fences around native calls over an actual MCP SDK connection.

Subject: Exhaustion during discovery, writer fencing and stale policy contexts.
Level: SDK memory integration with bounded clock and ownership fault injection.
Collaborators: Real policy, adapter, SDK connection and registered tool.
Guarantees: A depleted live allowance prevents actual wire dispatch.
Non-goals: Model judgment, PostgreSQL lifetime and remote rollback.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace

import anyio
from mcp.shared.memory import create_connected_server_and_client_session
import pytest

from trader_agents.contracts.domain import BudgetUsage
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.mcp.policy import BudgetLedger, PolicyViolation
from trader_agents.mcp.runtime import McpDispatchError, invoke_role_tool, load_role_tools
from tests.trader_agents.mcp.test_native_role_tools import _context, _invoke, _snapshot_server


def test_discovery_spending_final_allowance_prevents_sdk_dispatch(monkeypatch) -> None:
    """Exactly exhausted discovery prevents the next effect without charging a tool call."""
    async def exercise():
        server, received = _snapshot_server()
        context, initial, correlation = _context()
        deadline = initial.budget.max_duration_seconds * 1000
        ledger = BudgetLedger(initial.budget, BudgetUsage(duration_ms=deadline - 100))
        monkeypatch.setattr("trader_agents.mcp.runtime._elapsed_ms", lambda _: 100)
        async with create_connected_server_and_client_session(server) as session:
            binding = McpSessionBinding(session, context.role, 5)
            tools = await load_role_tools(binding, catalogue=context.tool_catalogue, ledger=ledger)
            with pytest.raises(PolicyViolation) as caught:
                await _invoke(tools, context, ledger, correlation)
        assert caught.value.code == "duration_budget_exhausted"
        assert received == []
        assert ledger.usage.duration_ms == deadline and ledger.usage.tool_calls == 0

    anyio.run(exercise)


def test_reused_policy_context_cannot_reuse_spent_mutation_authority() -> None:
    """A stale context with zero usage cannot authorize a second native mutation."""
    async def exercise():
        server, received = _snapshot_server()
        context, initial, correlation = _context()
        ledger = BudgetLedger(replace(initial.budget, max_mutations=1))
        async with create_connected_server_and_client_session(server) as session:
            binding = McpSessionBinding(session, context.role, 5)
            tools = await load_role_tools(binding, catalogue=context.tool_catalogue)
            await _invoke(tools, context, ledger, correlation)
            with pytest.raises(PolicyViolation) as caught:
                await invoke_role_tool(
                    tools, tool_name="data_create_research_snapshot", arguments={"symbols": ["BTC/USD"]},
                    call_id="second-tool-fixture", context=context, ledger=ledger, correlation=correlation,
                    mutation_reason="Attempt a second effect.",
                )
        assert caught.value.code == "mutation_budget_exhausted"
        assert len(received) == ledger.usage.mutations == 1

    anyio.run(exercise)


def test_writer_fence_consumes_same_deadline_as_tool(monkeypatch) -> None:
    """A delayed writer check cannot refresh the deadline before MCP dispatch."""
    async def delayed_fence(*_):
        await asyncio.sleep(0.06)

    async def exercise():
        server, received = _snapshot_server()
        context, initial, correlation = _context()
        deadline = initial.budget.max_duration_seconds * 1000
        ledger = BudgetLedger(initial.budget, BudgetUsage(duration_ms=deadline - 30))
        monkeypatch.setattr("trader_agents.mcp.runtime.check_session_writer", delayed_fence)
        async with create_connected_server_and_client_session(server) as session:
            binding = McpSessionBinding(session, context.role, 5)
            tools = await load_role_tools(binding, catalogue=context.tool_catalogue)
            with pytest.raises(McpDispatchError) as caught:
                await _invoke(tools, context, ledger, correlation)
        assert caught.value.code == "mcp_dispatch_unavailable"
        assert not caught.value.dispatched and not caught.value.uncertain_effect
        assert received == [] and ledger.usage.tool_calls == 0
        assert ledger.usage.duration_ms >= deadline - 5

    anyio.run(exercise)
