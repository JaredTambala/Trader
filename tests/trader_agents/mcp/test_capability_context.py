"""Research purpose, discovered capabilities and actual MCP execution.

Subject: The model-visible connection between Trader's research domain and tools.
Level: Agent/MCP integration and capability-projection contract.
Collaborators: Real LangGraph, initialized SDK MCP connections, scoped research
    services and in-memory canonical stores; scripted model choices. One discovery
    double isolates registration absence and failure.
Guarantees: Planning describes purpose-appropriate MCP capabilities without adding
    authority; specialist choices execute real tools and their results reach the
    next model request and Supervisor review.
Non-goals: Real model judgment, PostgreSQL durability or trading performance.
"""

from dataclasses import replace

import anyio
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session
import pytest

from trader_agents import (
    AgentRole, BudgetLedger, first_slice_programs,
    first_slice_tool_catalogue,
)
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.mcp.runtime import load_role_tools
from trader_mcp.catalogue.definitions import COMPONENT_TOOL_DESCRIPTIONS, DATA_TOOL_DESCRIPTIONS
from tests.trader_agents.application_runtime.support.conversation import proposal_sequence, setup, start
from tests.trader_agents.support.runtime_contracts import _session


def test_discovered_capabilities_separate_registration_approval_and_workflow():
    """A known tool may be absent or unapproved; unrelated registrations grant no role."""
    server = FastMCP("planning-capability-fixture")

    def available() -> str:
        """A real registration does not confer role authority."""
        pytest.fail("planning must not execute a discovered tool")

    for name in ("data_get_inventory", "data_ensure_loaded", "unassigned_tool"):
        server.add_tool(available, name=name)

    session = replace(_session(), approval_policy={})
    ledger = BudgetLedger(session.budget)

    async def describe():
        async with create_connected_server_and_client_session(server) as sdk:
            tools = await load_role_tools(
                McpSessionBinding(sdk, AgentRole.RESEARCH_COORDINATOR, 5),
                catalogue=first_slice_tool_catalogue(), ledger=ledger,
            )
            return tools.specialist_capabilities(purpose=session.purpose, approval_policy=session.approval_policy)

    groups = anyio.run(describe)
    assert {group["role"] for group in groups} == {"data_research", "strategy_engineering"}
    data = next(group for group in groups if group["role"] == "data_research")
    entries = {tool["name"]: tool for tool in data["tools"]}
    assert entries["data_get_inventory"]["registered"]
    assert entries["data_get_inventory"]["description"] == DATA_TOOL_DESCRIPTIONS["data_get_inventory"]
    assert not entries["data_create_research_snapshot"]["registered"]
    assert entries["data_ensure_loaded"]["registered"]
    assert entries["data_ensure_loaded"]["approval_key"] == "data_loading"
    assert not entries["data_ensure_loaded"]["session_approval_satisfied"]
    names = {tool["name"] for group in groups for tool in group["tools"]}
    assert "unassigned_tool" not in names and "research_define_component" not in names
    assert "coding_get_candidate_write_status" not in names
    assert ledger.usage.tool_calls == 0


def test_discovery_failure_does_not_fabricate_an_operational_catalogue():
    """A disconnected server cannot silently become a static list of available tools."""
    server = FastMCP("unavailable-planning-fixture")

    async def reject():
        raise RuntimeError("private host connection details must not escape")

    async def describe():
        async with create_connected_server_and_client_session(server) as sdk:
            binding = McpSessionBinding(sdk, AgentRole.RESEARCH_COORDINATOR, 5, guard=reject)
            with pytest.raises(RuntimeError, match="MCP tool discovery failed or timed out") as caught:
                await load_role_tools(binding, catalogue=first_slice_tool_catalogue())
            assert "private host" not in str(caught.value)

    anyio.run(describe)


def test_supervisor_delegation_executes_real_mcp_and_returns_its_evidence():
    """LangGraph delegates Methods; actual define/check/read results inform subsequent choices."""
    _, service, worker, script, _, calls = setup(proposal_sequence())
    state = start(service, text="Define a reusable momentum signal for systematic portfolio research.")
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert result.turns[-1].role == "research_coordinator"
    supervisor = script.contexts[0]
    groups = {group["role"]: group for group in supervisor["specialist_capabilities"]}
    assert set(groups) == {"quant_methods_agent", "strategy_engineering"}
    methods = {tool["name"]: tool for tool in groups["quant_methods_agent"]["tools"]}
    assert methods["research_define_component"]["registered"]
    assert methods["research_define_component"]["session_approval_satisfied"]
    assert methods["research_define_component"]["description"] == COMPONENT_TOOL_DESCRIPTIONS["research_define_component"]
    assert "research_register_strategy_implementation" not in {
        tool["name"] for tool in groups["strategy_engineering"]["tools"]}
    assert "research_define_component" not in set(script.requests[0].tool_names)
    assert {name for role, name, _ in calls if role == "quant_methods_agent"} >= {
        "research_define_component", "research_validate_component", "research_get_component_brief"}
    observed = [item for context in script.contexts for item in context.get("observations", ())]
    assert any(item["tool_name"] == "research_define_component" and item["ok"] for item in observed)
    assert any(item["tool_name"] == "research_validate_component" and item["ok"] for item in observed)
    assert script.contexts[-1]["specialist_returns"]
    programs = first_slice_programs()
    for request, context in zip(script.requests, script.contexts, strict=True):
        if "delegation_id" in context:
            instruction = programs.for_role(AgentRole.QUANTITATIVE_METHODS).system_instruction_for("methods_turn")
        elif "pending_proposal" in context:
            assert request.tool_names == ("AuthoringDecision",)
            assert request.messages[0].content.startswith(
                programs.for_role(AgentRole.RESEARCH_COORDINATOR).instruction_for("component_review"))
            continue
        else:
            assert context["allowed_responsibilities"]
            instruction = programs.for_role(AgentRole.RESEARCH_COORDINATOR).system_instruction_for("component_turn")
        assert request.messages[0].content.startswith(instruction)
        assert "systematic trading" in instruction
    for role in AgentRole:
        program = programs.for_role(role)
        changed = replace(program, system_instruction=program.system_instruction.replace(
            "systematic trading", "systematic investing", 1))
        assert changed.program_digest != program.program_digest
