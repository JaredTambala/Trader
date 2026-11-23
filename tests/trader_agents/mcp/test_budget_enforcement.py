"""Live budget fences at the MCP effect boundary.

Subject: Exhaustion during discovery, writer fencing and stale policy contexts.
Level: Runtime integration with controlled transport and clocks.
Collaborators: Real policy/runtime and deterministic MCP doubles; no external service.
Guarantees: A depleted live allowance prevents actual client dispatch.
Non-goals: Model judgment, PostgreSQL lifetime and remote rollback.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace

import anyio
import pytest

from trader_agents import (
    AgentPhase, AgentRole, BudgetLedger, BudgetUsage, PolicyContext, RoleScopedMcpRuntime,
    ToolCallProposal, first_slice_tool_catalogue,
)
from trader_agents.mcp.policy import PolicyViolation
from tests.trader_agents.support.coordinator_runtime import _CoordinatorMcpClient
from tests.trader_agents.support.runtime_contracts import _correlation, _evidence_payload, _session


def _context(ledger):
    """Prepare a real Coordinator operation whose effect is observable."""
    session = _session()
    class Client(_CoordinatorMcpClient):
        entered = 0
        async def call_tool(self, name, args):
            self.entered += 1
            return await super().call_tool(name, args)
    client = Client(_evidence_payload("research_session", session.session_id, domain_owner="Orchestration"), {})
    runtime = RoleScopedMcpRuntime(client, first_slice_tool_catalogue(), ledger)
    context = PolicyContext(session=session, role=AgentRole.RESEARCH_COORDINATOR, phase=AgentPhase.INTERPRET,
        program_id="research-coordinator-v14", tool_catalogue=runtime.catalogue, usage=BudgetUsage(),
        runtime_state={}, loop_fingerprints={})
    proposal = ToolCallProposal(call_id="create", tool_name="research_create_agent_session",
        arguments={"session": session.to_dict()}, purpose="Retain the approved session",
        expected_evidence=["canonical session"], mutation_reason="Persist the exact approved boundary")
    return runtime, context, proposal, client


def test_discovery_spending_final_millisecond_prevents_client_entry(monkeypatch) -> None:
    """Exactly exhausted discovery cannot enter even a synchronously returning effect."""
    ledger = BudgetLedger(_session().budget, BudgetUsage(duration_ms=599_999))
    runtime, context, proposal, client = _context(ledger)
    times = iter((0, .001))
    monkeypatch.setattr("trader_agents.mcp.runtime.time.perf_counter", lambda: next(times))
    async def run():
        with pytest.raises(PolicyViolation, match="duration"):
            await runtime.execute(proposal, context=context, correlation=_correlation(context.program_id))
    anyio.run(run)
    assert client.entered == 0
    assert ledger.usage.duration_ms == 600_000 and ledger.usage.tool_calls == 0


def test_reused_policy_context_cannot_reuse_spent_mutation_authority() -> None:
    """A stale context with zero usage cannot authorize a second live mutation."""
    ledger = BudgetLedger(replace(_session().budget, max_mutations=1))
    runtime, context, proposal, client = _context(ledger)
    async def run():
        await runtime.execute(proposal, context=context, correlation=_correlation(context.program_id))
        with pytest.raises(PolicyViolation, match="mutating-call"):
            await runtime.execute(proposal.model_copy(update={"call_id": "second"}),
                                  context=context, correlation=_correlation(context.program_id))
    anyio.run(run)
    assert client.entered == 1
    assert ledger.usage.mutations == 1


def test_writer_fence_consumes_same_deadline_as_tool(monkeypatch) -> None:
    """Awaiting ownership cannot consume the remainder and then grant it again."""
    ledger = BudgetLedger(_session().budget, BudgetUsage(duration_ms=599_970))
    runtime, context, proposal, client = _context(ledger)
    async def delayed_fence(*args):
        await asyncio.sleep(.06)
    monkeypatch.setattr("trader_agents.mcp.runtime.check_session_writer", delayed_fence)
    async def run():
        with pytest.raises((TimeoutError, PolicyViolation)):
            await runtime.execute(proposal, context=context, correlation=_correlation(context.program_id))
    anyio.run(run)
    assert client.entered == 0
    assert ledger.usage.duration_ms >= 599_995
