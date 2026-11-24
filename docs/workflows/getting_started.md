# Getting Started Workflow

For a first Python run, follow [Run and inspect a local Python replay](../_packages/trader/docs/tutorial.md).
You will load twelve sample bars, run the configured strategy and use the stored signals to explain why the example produced no orders. The tutorial gives the local database settings at the point you need them. For a customised setup, see [Environment](../environment.md#runtime-env).

After the result, choose the question you want to explore:

- How do the platform components fit together? Start with the [core concepts](../concepts.md).
- How do I compose a different strategy or risk pipeline? Follow the [maintained strategy tutorial](../_packages/trader_standard/docs/tutorial.md). Its examples are independent of the replay configuration.
- How do I interpret research artifacts? Follow the [research tutorial](../_packages/trader_research/tutorial.md).
- How do I configure the tool server for a read-only call? Follow the [MCP tutorial](../_packages/trader_mcp/tutorial.md).
- What can a model-backed agent do? Review current qualification before following the [agents tutorial](../_packages/trader_agents/tutorial.md).

Paper trading is an operational path with separate controls and evidence
requirements. The documentation does not treat a successful historical run as
evidence that those requirements have been met; the current boundary is in
[Product State](../product_state.md).
