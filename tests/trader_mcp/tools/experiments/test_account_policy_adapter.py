"""Public account policy selection through the MCP adapter.

Subject: Discoverable input schema and exact forwarding to canonical research.
Level: Adapter integration with real MCP server and in-memory artifacts.
Collaborators: Actual create service; no backtest, provider or broker execution.
Guarantees: Finite-credit selection appears in the saved specification; invalid policy fails.
Non-goals: Financial accounting and managed-worker isolation.
"""

import anyio

from tests.trader_research.experiments.optimization_fixtures import _base_validations
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.runtime.server import create_server
from trader_research.experiments.specifications import load_passed_backtest_specification
from trader_research.foundation import InMemoryResearchArtifactStore


def test_mcp_schema_exposes_and_retains_account_policy():
    """The discoverable adapter transports policy and does not bypass core validation."""
    store = InMemoryResearchArtifactStore()
    validation, _ = _base_validations(store)
    base, _ = load_passed_backtest_specification(store, validation)
    server = create_server(load_local_environment('env.template'), research_artifact_store_provider=lambda:store)
    async def check():
        tools = await server.list_tools()
        tool = next(item for item in tools if item.name == 'research_create_backtest_specification')
        assert 'reservation_policy' in tool.inputSchema['properties']
        args = {'strategy_specification_validation_ref':base['strategy_specification_validation_id'],
                'dataset_manifest':base['dataset']['payload'], 'data_quality_report':base['data_quality']['payload'],
                'reservation_policy':{'capital':'credit','credit_limit':60}}
        result = await server.call_tool(tool.name, args)
        assert result.structuredContent['ok']
        assert result.structuredContent['data']['backtest_specification']['reservation_policy']['credit_limit'] == 60
        for invalid in ({'capital':'funded','credit_limit':60}, {'capital':[]}):
            args['reservation_policy'] = invalid
            rejected = await server.call_tool(tool.name, args)
            assert not rejected.structuredContent['ok']
    anyio.run(check)
