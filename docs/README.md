# Using Trader

Start with the [Trader manual](manual/index.md). [Getting Started](manual/getting-started.md) follows a quantitative research question through a reproducible study. For setup from source, use the [installation instructions](../README.md#setup) and [local configuration reference](environment.md).

| What you want to do | Where to start |
| --- | --- |
| Explore market data and evaluate a hypothesis in Python | [Research notebooks](../notebooks/research/README.md) and [research manual](manual/packages/trader_research/index.md) |
| Define signals and allocation rules and replay a strategy | [Maintained strategy components](manual/packages/trader_standard/index.md) and [backtesting and execution](manual/packages/trader/index.md) |
| Load a trained model for prediction | [MLflow adapter](manual/packages/trader_mlflow/index.md) |
| Use a research tool or inspect what an agent can do | [MCP tool interface](manual/packages/trader_mcp/index.md) and [research agent manual](manual/packages/trader_agents/index.md) |
| Connect the browser to a local environment | [Console demo](../examples/console_demo/README.md), [browser manual](manual/packages/trader_console/index.md) and [HTTP API manual](manual/packages/trader_console_api/index.md) |
| Trace a decision from market data to the broker or recover a paper session | [System architecture](system_architecture.md) and [operator procedures](../src/trader/docs/operations.md) |

The package manuals link to source-generated API references. To assess a particular capability, consult the [qualification evidence and capability state](https://app.notion.com/p/3d0e5fade831812ab92cf6bfa1675418). A backtest, a controlled qualification and an Alpaca paper fill each answer a different question about the system.
