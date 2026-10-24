# Getting Started Workflow

This is one route for running a complete local example from the repository. It
assumes the goal is to execute code and inspect its evidence. The package
tutorials can also be read independently when the goal is to understand a
contract or implementation.

1. Install the repository and start local Postgres using [Environment](../environment.md).
2. Learn core configuration and assumptions in the [`trader` tutorial](../_packages/trader/tutorial.md).
3. Compose a maintained strategy and risk pipeline in the
   [`trader_standard` tutorial](../_packages/trader_standard/tutorial.md).
4. Load the checked-in sample data and run the Postgres-backed reproducible backtest.
5. Inspect the exported result and the canonical event evidence before changing assumptions.
6. Learn the research artifact vocabulary in the
   [`trader_research` tutorial](../_packages/trader_research/tutorial.md).
7. If tool integration is required, configure the read-only MCP server and follow the
   [`trader_mcp` tutorial](../_packages/trader_mcp/tutorial.md).
8. If evaluating model-backed orchestration, read the qualification status before following the
   [`trader_agents` tutorial](../_packages/trader_agents/tutorial.md).

Paper trading is an operational path with separate controls and evidence
requirements. The documentation does not treat a successful historical run as
evidence that those requirements have been met; the current boundary is in
[Product State](../product_state.md).
