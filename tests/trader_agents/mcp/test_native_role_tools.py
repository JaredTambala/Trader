"""Native LangChain and SDK MCP contract for role-owned tool dispatch.

Subject: Actual discovery, role schema exposure, trusted dispatch, and public results.
Level: In-process SDK integration with one independent stdio transport case.
Collaborators: Native ToolNode, released MCP adapter, policy, SDK, and envelope codec.
Guarantees: Exact role tools, runtime attribution, evidence pins, and dispatched-effect accounting.
Non-goals: Provider judgment, production PostgreSQL persistence, or service validation.
"""

import asyncio
from dataclasses import replace
import json
import sys

import anyio
from jsonschema import Draft202012Validator
from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from mcp.server.fastmcp import Context, FastMCP
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import CallToolResult, TextContent
import pytest

from trader_agents.contracts.domain import AgentPhase, AgentRole, build_delegation
from trader_agents.contracts.inputs import composite_data_scope_from_session
from trader_agents.mcp.catalogue import ToolCatalogue, ToolDefinition
from trader_agents.mcp.client import McpSessionBinding, open_stdio_role_session
from trader_agents.mcp.policy import BudgetLedger, PolicyContext, PolicyViolation
from trader_agents.mcp.runtime import (
    MUTATION_REASON_FIELD,
    McpDispatchError,
    authorize_tool_call,
    invoke_role_tool,
    load_role_tools,
)
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.tracing import TraceCorrelation
from trader_mcp.protocol.adapters import result_to_mcp_result
from trader_mcp.protocol.contracts import SideEffect, ToolEnvelope
from trader_mcp.protocol.diagnostics import CORRELATION_META_KEY
from tests.trader_agents.support.native_model import ScriptedChatModel, native_tool_call
from tests.trader_agents.support.runtime_contracts import _evidence_payload, _mcp_artifacts, _session, _task


_SNAPSHOT = "data_create_research_snapshot"
_PROGRAM = "native-mcp-fixture"
_PIN = _evidence_payload("dataset_manifest", "manifest")


def _context(
    command: str = _SNAPSHOT, *, role: AgentRole = AgentRole.DATA_RESEARCH,
    effect: SideEffect = SideEffect.LOCAL_MUTATING, owner: str = "Data Research Agent",
) -> tuple[PolicyContext, BudgetLedger, TraceCorrelation]:
    """Admit a minimal catalogue backed by the complete real session and delegation contracts."""
    catalogue = ToolCatalogue([
        ToolDefinition(command, role, owner, "Return bounded test evidence.", effect, (AgentPhase.REVIEW,)),
    ])
    session = replace(_session(), tool_catalog_id=catalogue.catalogue_id, agent_program_ids=(_PROGRAM,))
    ledger = BudgetLedger(session.budget)
    delegation = None
    if role is AgentRole.DATA_RESEARCH:
        delegation = build_delegation(
            session_id=session.session_id,
            branch_id="fixture-branch",
            task=_task("snapshot", role.value, mutation_requested=True),
            required_input_refs=[],
            permitted_side_effects=["read_only", "local_mutating"],
            reserved_model_calls=2,
            reserved_tool_calls=4,
            reserved_tokens=4_000,
            reserved_duration_ms=600_000,
            reserved_mutations=4,
            reserved_revisions=1,
            attempt=1,
        )
    context = PolicyContext(
        session=session,
        role=role,
        phase=AgentPhase.REVIEW,
        program_id=_PROGRAM,
        tool_catalogue=catalogue,
        usage=ledger.usage,
        runtime_state={},
        loop_fingerprints={},
        delegation=delegation,
        data_scope=composite_data_scope_from_session(session) if delegation else None,
    )
    correlation = TraceCorrelation(
        session_id=session.session_id,
        branch_id="fixture-branch",
        program_id=_PROGRAM,
        model_profile_id=session.model_profile_id,
        tool_catalog_id=session.tool_catalog_id,
        delegation_id=delegation.delegation_id if delegation else None,
        attempt_id=delegation.attempt_id if delegation else None,
    )
    return context, ledger, correlation


def _snapshot_server(*, result_kind="success", on_effect=None):
    """Serve a real registered snapshot schema and controllable domain envelope."""
    server = FastMCP("native-role-fixture")
    received = []

    @server.tool(name=_SNAPSHOT)
    async def snapshot(symbols: list[str], requested_by: str, actor: str, ctx: Context) -> CallToolResult:
        """Record the exact actor, scope, and diagnostic metadata received by SDK."""
        received.append((symbols, requested_by, actor, ctx.request_context.meta.model_dump(exclude_none=True)))
        if on_effect is not None:
            await on_effect()
        ok = result_kind != "error"
        result = ToolEnvelope(
            ok=ok,
            command=_SNAPSHOT,
            agent_owner="Data Research Agent" if result_kind != "owner_mismatch" else "Other Role",
            side_effect=SideEffect.LOCAL_MUTATING,
            data={"row_count": 1, "source_code": "RAW_SOURCE_SENTINEL"},
            artifacts=_mcp_artifacts({"manifest": _PIN}),
            errors=() if ok else ({"code": "fixture_failure", "message": "RAW_ERROR_SENTINEL"},),
        )
        response = CallToolResult(**result_to_mcp_result(result))
        response.content = [TextContent(type="text", text="RAW_WIRE_SENTINEL")]
        return response

    @server.tool()
    async def ungranted() -> str:
        """Expose a real but ungranted operation to discover and filter."""
        pytest.fail("An ungranted tool crossed the MCP boundary.")

    return server, received


async def _invoke(role_tools, context, ledger, correlation, arguments=None, *, command=_SNAPSHOT, emitter=None):
    """Exercise exactly the same native tool wrapper used by role agents."""
    return await invoke_role_tool(
        role_tools,
        tool_name=command,
        arguments=arguments if arguments is not None else {
            "symbols": ["BTC/USD"], MUTATION_REASON_FIELD: "Retain bounded snapshot evidence.",
        },
        call_id="tool-fixture-1",
        context=context,
        ledger=ledger,
        correlation=correlation,
        event_emitter=emitter,
    )


@pytest.mark.parametrize("kind", ["success", "error"])
def test_discovered_tool_binds_trusted_actor_and_preserves_evidence_on_application_error(kind):
    """Real MCP success and error envelopes yield sanitized native messages with exact pins."""
    async def exercise():
        server, received = _snapshot_server(result_kind=kind)
        context, ledger, correlation = _context()
        guarded = []

        async def guard():
            guarded.append("checked")

        async with create_connected_server_and_client_session(server) as session:
            binding = McpSessionBinding(session, context.role, 5, guard=guard)
            tools = await load_role_tools(binding, catalogue=context.tool_catalogue, ledger=ledger)
            assert tools.registered_names == {_SNAPSHOT, "ungranted"}
            native_tool, = tools.for_context(context)
            assert native_tool.name == _SNAPSHOT
            assert set(native_tool.args_schema["properties"]) == {"symbols", MUTATION_REASON_FIELD}
            assert set(native_tool.args_schema["required"]) == {"symbols", MUTATION_REASON_FIELD}
            assert Draft202012Validator(native_tool.args_schema).is_valid({
                "symbols": ["BTC/USD"], MUTATION_REASON_FIELD: "Record bounded evidence.",
            })
            result = await _invoke(tools, context, ledger, correlation, emitter=AgentEventEmitter())
        assert guarded == ["checked", "checked"]
        assert len(received) == 1
        symbols, requested_by, actor, meta = received[0]
        assert (symbols, requested_by, actor) == (["BTC/USD"], context.session.session_id, "Data Research Agent")
        assert meta[CORRELATION_META_KEY] == {
            "operation_id": "tool-fixture-1",
            "call_id": "tool-fixture-1",
            "session_id": context.session.session_id,
            "branch_id": correlation.branch_id,
            "delegation_id": correlation.delegation_id,
            "attempt_id": correlation.attempt_id,
        }
        assert ledger.usage.tool_calls == ledger.usage.mutations == 1
        assert result.observation.ok is (kind == "success")
        assert result.message is not None
        assert result.message.status == kind
        assert result.message.artifact is None
        assert "RAW_" not in result.message.content
        assert json.loads(result.message.content)["evidence_refs"] == [_PIN]

    anyio.run(exercise)


def test_native_agent_checkpoints_the_public_tool_message_and_not_the_raw_mcp_result():
    """The compiled agent sees actual admitted schemas and persists the projected result before the next model turn."""
    async def exercise():
        server, received = _snapshot_server()
        context, ledger, correlation = _context()
        async with create_connected_server_and_client_session(server) as session:
            tools = await load_role_tools(McpSessionBinding(session, context.role, 5), catalogue=context.tool_catalogue)

            class GovernedTools(AgentMiddleware):
                async def awrap_model_call(self, request, handler):
                    return await handler(request.override(tools=list(tools.for_context(context))))

                async def awrap_tool_call(self, request, handler):
                    result = await authorize_tool_call(
                        request, handler, context=context, ledger=ledger, correlation=correlation, role_tools=tools,
                    )
                    return result.message

            def choose(request):
                assert request.tool_names == (_SNAPSHOT,)
                schema = request.tools[0]["function"]["parameters"]
                assert set(schema["properties"]) == {"symbols", MUTATION_REASON_FIELD}
                return native_tool_call(_SNAPSHOT, {
                    "symbols": ["BTC/USD"], MUTATION_REASON_FIELD: "Retain approved evidence.",
                }, call_id="agent-fixture-call")

            def consume(request):
                observations = [message for message in request.messages if isinstance(message, ToolMessage)]
                observation, = observations
                assert json.loads(observation.content)["evidence_refs"] == [_PIN]
                return AIMessage(content="Evidence retained.")

            saver = InMemorySaver()
            config = {"configurable": {"thread_id": "native-mcp-fixture"}}
            agent = create_agent(
                ScriptedChatModel(steps=[choose, consume], model_name="scripted"),
                tools=tools.tools, middleware=[GovernedTools()], checkpointer=saver,
            )
            result = await agent.ainvoke({"messages": [{"role": "user", "content": "{}"}]}, config)
            assert result["messages"][-1].content == "Evidence retained."
            assert "RAW_" not in repr(list(saver.list(config)))
        assert len(received) == 1

    anyio.run(exercise)


def test_role_phase_scope_and_forged_custody_do_not_dispatch():
    """Unregistered authority, wrong phase, out-of-scope selection, and forged actor reach no SDK call."""
    async def exercise():
        server, received = _snapshot_server()
        context, ledger, correlation = _context()
        reason = {MUTATION_REASON_FIELD: "Retain approved evidence."}
        async with create_connected_server_and_client_session(server) as session:
            tools = await load_role_tools(McpSessionBinding(session, context.role, 5), catalogue=context.tool_catalogue)
            cases = (
                (context, correlation, "ungranted", {}, "tool_not_available"),
                (replace(context, phase=AgentPhase.INVESTIGATE), correlation, _SNAPSHOT,
                 {"symbols": ["BTC/USD"], **reason}, "tool_not_available"),
                (replace(context, role=AgentRole.RESEARCH_COORDINATOR), correlation, _SNAPSHOT,
                 {"symbols": ["BTC/USD"], **reason}, "mcp_binding_mismatch"),
                (context, replace(correlation, session_id="other"), _SNAPSHOT,
                 {"symbols": ["BTC/USD"], **reason}, "mcp_correlation_mismatch"),
                (context, correlation, _SNAPSHOT,
                 {"symbols": ["BTC/USD"], "actor": "Data Research Agent", **reason}, "runtime_owned_attribution"),
                (context, correlation, _SNAPSHOT,
                 {"symbols": ["SPY"], **reason}, "data_scope_expansion"),
                (context, correlation, _SNAPSHOT,
                 {"symbols": ["BTC/USD"]}, "mutation_reason_required"),
            )
            for active, parent, command, arguments, code in cases:
                with pytest.raises(PolicyViolation) as caught:
                    await _invoke(tools, active, ledger, parent, arguments, command=command)
                assert caught.value.code == code
        assert received == [] and ledger.usage.tool_calls == 0

    anyio.run(exercise)


def test_mismatched_result_owner_is_a_charged_uncertain_effect_without_public_success():
    """A dispatched mutation with contradictory provenance cannot masquerade as accepted evidence."""
    async def exercise():
        server, received = _snapshot_server(result_kind="owner_mismatch")
        context, ledger, correlation = _context()
        async with create_connected_server_and_client_session(server) as session:
            tools = await load_role_tools(McpSessionBinding(session, context.role, 5), catalogue=context.tool_catalogue)
            with pytest.raises(McpDispatchError) as caught:
                await _invoke(tools, context, ledger, correlation)
        assert len(received) == 1
        assert caught.value.code == "mcp_envelope_invalid"
        assert caught.value.dispatched and caught.value.uncertain_effect
        assert ledger.usage.tool_calls == ledger.usage.mutations == 1

    anyio.run(exercise)


def test_cancellation_after_dispatch_charges_the_possible_mutation():
    """Cancellation propagates while an effect whose response was lost still consumes its reservation."""
    async def exercise():
        entered = asyncio.Event()

        async def hold():
            entered.set()
            await asyncio.Event().wait()

        server, received = _snapshot_server(on_effect=hold)
        context, ledger, correlation = _context()
        async with create_connected_server_and_client_session(server) as session:
            tools = await load_role_tools(McpSessionBinding(session, context.role, 5), catalogue=context.tool_catalogue)
            task = asyncio.create_task(_invoke(tools, context, ledger, correlation))
            await asyncio.wait_for(entered.wait(), timeout=3)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert len(received) == 1
        assert ledger.usage.tool_calls == ledger.usage.mutations == 1

    anyio.run(exercise)


def test_stdio_uses_literal_role_environment_and_normal_adapter_dispatch():
    """The SDK subprocess retains exact host environment values and responds through native ToolNode."""
    async def exercise():
        program = """
import os
from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult
from trader_mcp.protocol.adapters import result_to_mcp_result
from trader_mcp.protocol.contracts import SideEffect, ToolEnvelope

server = FastMCP("native-stdio-fixture")

@server.tool()
def mcp_health() -> CallToolResult:
    return CallToolResult(**result_to_mcp_result(ToolEnvelope(
        ok=True, command="mcp_health", agent_owner="MCP Server", side_effect=SideEffect.READ_ONLY,
        data={"literal": os.environ["TRADER_FIXTURE_LITERAL"], "role": os.environ["TRADER_MCP_SERVER_ROLE"]},
    )))

server.run(transport="stdio")
"""
        context, ledger, correlation = _context(
            "mcp_health", role=AgentRole.RESEARCH_COORDINATOR, effect=SideEffect.READ_ONLY, owner="MCP Server",
        )
        async with open_stdio_role_session(
            role=context.role,
            command=sys.executable,
            args=("-c", program),
            cwd=None,
            env={"TRADER_FIXTURE_LITERAL": "${TRADER_MCP_SERVER_ROLE}", "TRADER_MCP_SERVER_ROLE": "spoofed"},
            read_timeout_seconds=5,
        ) as binding:
            tools = await load_role_tools(binding, catalogue=context.tool_catalogue)
            result = await _invoke(tools, context, ledger, correlation, {}, command="mcp_health")
        assert result.observation.summary == {
            "literal": "${TRADER_MCP_SERVER_ROLE}", "role": AgentRole.RESEARCH_COORDINATOR.value,
        }
        assert ledger.usage.tool_calls == 1 and ledger.usage.mutations == 0

    anyio.run(exercise)
