"""Agent/MCP/research diagnostic lineage over a real subprocess.

Subject: per-call metadata and common stderr across the protocol seam.
Level: integration. Collaborators: real agent policy, stdio SDK, MCP server and
research inventory service; deliberately unavailable storage, no model/provider.
Guarantees: admitted failure is correlated end to end without polluting stdout.
Non-goals: successful database inventory, scientific results or model qualification.
"""
from dataclasses import replace
import asyncio
from io import StringIO
import json
import sys

from trader_agents import (
    AgentPhase, AgentRole, BudgetLedger, PolicyContext,
    build_delegation, composite_data_scope_from_session,
    first_slice_tool_catalogue,
    first_slice_programs,
    AgentEventEmitter, ConsoleObservabilityEventSink,
)
from trader_agents.mcp.client import open_stdio_role_session
from trader_agents.mcp.policy import ToolRequest
from trader_agents.mcp.runtime import load_role_tools, invoke_role_tool
from trader_logging import LogConfig, capture_context
from tests.trader_agents.support.runtime_contracts import _session, _task, _correlation


def test_agent_mcp_research_failure_joins_real_stdio(tmp_path, capfd):
    """A real admitted tool call carries identity into research and returns a safe failure."""
    script = tmp_path / 'server.py'
    diagnostics = tmp_path / 'diagnostics.jsonl'
    environment = tmp_path / 'mcp.env'
    environment.write_text(
        'TRADER_MCP_ENVIRONMENT=test\nTRADER_MCP_TRANSPORT=stdio\n'
        f'TRADER_MCP_ARTIFACT_ROOT={tmp_path / "artifacts"}\n'
        + ''.join(f'TRADER_MCP_ALLOW_{name}=false\n' for name in
                  ('BROKER_MUTATION', 'RAW_SQL', 'SYMBOL_PROVIDER_DISCOVERY', 'DATA_LOADING', 'BACKTESTS'))
    )
    script.write_text('''
from trader_mcp.runtime.server import create_server
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.observability.console import configure_sdk_logging, McpConsoleLogger
import sys
console = McpConsoleLogger(stream=open(sys.argv[1], "w"))
server = create_server(load_local_environment(sys.argv[2]), event_store_provider=lambda: None, console_logger=console)
configure_sdk_logging(server.console)
server.run(transport='stdio')
''')
    session = _session()
    program_id = first_slice_programs().for_role(AgentRole.DATA_RESEARCH).program_id
    ledger = BudgetLedger(session.budget)
    output = StringIO()
    emitter = AgentEventEmitter(sink=ConsoleObservabilityEventSink(LogConfig(format='json'), output))
    delegation = build_delegation(session_id=session.session_id, branch_id='data-branch',
        task=_task('data', 'data_research', mutation_requested=True), required_input_refs=[],
        permitted_side_effects=['read_only'], reserved_model_calls=4, reserved_tool_calls=8,
        reserved_tokens=4000, reserved_duration_ms=600_000, reserved_mutations=8, reserved_revisions=2, attempt=1)

    async def run():
        async with open_stdio_role_session(
                role=AgentRole.DATA_RESEARCH, command=sys.executable,
                args=[str(script), str(diagnostics), str(environment)], cwd=None,
                env={'TRADER_LOG_FORMAT': 'json'}, read_timeout_seconds=30) as binding:
            tools = await load_role_tools(binding, catalogue=first_slice_tool_catalogue(), ledger=ledger)
            context = PolicyContext(session=session, role=AgentRole.DATA_RESEARCH,
                phase=AgentPhase.INVESTIGATE, program_id=program_id, tool_catalogue=first_slice_tool_catalogue(),
                usage=ledger.usage, runtime_state={}, loop_fingerprints={}, delegation=delegation,
                data_scope=composite_data_scope_from_session(session))
            proposal = ToolRequest(call_id='inventory-call-1',
                tool_name='data_get_inventory', arguments={'symbols':['BTC/USD','ETH/USD'],
                'asset_class':'crypto','timeframe':'1h','start':'2024-01-01T00:00:00Z',
                'end':'2024-06-30T23:00:00Z'})
            result = await invoke_role_tool(tools, tool_name=proposal.tool_name,
                arguments=proposal.arguments, call_id=proposal.call_id, ledger=ledger, event_emitter=emitter,
                context=context, correlation=replace(_correlation(program_id), branch_id=delegation.branch_id,
                    delegation_id=delegation.delegation_id, attempt_id=delegation.attempt_id))
            assert not result.observation.ok
        assert capture_context() == {}
    asyncio.run(run())
    captured = capfd.readouterr()
    assert captured.out == ''
    rows = [json.loads(line) for line in (output.getvalue()+diagnostics.read_text()).splitlines()]
    joined = [r for r in rows if r['correlation'].get('call_id') == 'inventory-call-1']
    assert any(r['event'] == 'agent.tool.execution_started' for r in joined)
    assert any(r['event'] == 'trader.mcp.tool.started' for r in joined)
    assert any(r['event'] == 'research.data.inventory.failed' for r in joined)
    assert any(r['event'] == 'trader.mcp.tool.completed' and r['fields']['is_error'] for r in joined)
    assert all(r['correlation']['session_id'] == session.session_id for r in joined)
    assert all(r['schema_version'] == 1 for r in rows)
