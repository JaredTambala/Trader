# Trader

Trader is a local quantitative research and algorithmic trading platform. Researchers can explore market data in Python, test how a strategy would have traded and operate it against an Alpaca paper account. Historical replay and paper trading share the event-driven decision cycle. Alpaca paper is the supported external brokerage connection.

- **Explore a question in code.** The [research notebooks](notebooks/research/README.md) show how to inspect observations, compare signals and retain the analysis, including a negative or inconclusive result.
- **Build a strategy and challenge it.** Combine signals with an allocation rule for the eligible assets. Replay the strategy on historical data to inspect the orders, fills and account exposure under stated costs and risk rules. Python services and role-scoped research tools support bounded parameter searches and sealed holdouts.
- **Operate a paper portfolio.** Market-data ingestion supplies observations to a separate executor. The maintained rebalance strategy compares target holdings with current positions. The engine checks risk before submission and uses broker reports to reconcile positions and fills.

Read the [Trader ecosystem](docs/manual/index.md) for an overview or follow a research decision in [Getting Started](docs/manual/getting-started.md). [Product State](docs/product_state.md) gives the evidence for each capability. [System Architecture](docs/system_architecture.md) traces a trading decision across processes. The product vision is in [Notion](https://app.notion.com/p/432e5fade83181db8348f4d6b556bbb5).

It is distributed as one project but organized into packages with explicit dependency and documentation ownership:

| Package | Responsibility | Start here |
| --- | --- | --- |
| `trader` | Core contracts, runtime, persistence, brokers, portfolios, backtesting, and predictions | [`src/trader/README.md`](src/trader/README.md) |
| `trader_standard` | Maintained indicators, signals, strategies, risk managers, and prediction mappings | [`src/trader_standard/README.md`](src/trader_standard/README.md) |
| `trader_research` | Deterministic research services and canonical evidence | [`src/trader_research/README.md`](src/trader_research/README.md) |
| `trader_mcp` | MCP transport, tool registration, policy gates, and envelopes | [`src/trader_mcp/README.md`](src/trader_mcp/README.md) |
| `trader_agents` | Model-backed coordinator/specialist graphs over role-scoped MCP | [`src/trader_agents/README.md`](src/trader_agents/README.md) |
| `trader_mlflow` | Optional MLflow pyfunc inference adapter | [`src/trader_mlflow/README.md`](src/trader_mlflow/README.md) |
| `trader_console_api` | Trader Console HTTP application boundary | [`src/trader_console_api/README.md`](src/trader_console_api/README.md) |

## Setup

Python 3.12 and `uv` are required.

<!-- verified: integration:postgres tests/cross_package/documentation/test_package_documentation.py tests/trader/event_store/test_postgres_event_store_schema.py -->
```bash
uv sync --dev --extra full --group docs
docker compose -f docker-compose.postgres.yml up -d
```

Copy `env.template` to ignored `local.env` for MCP/agent control-plane configuration. Runtime YAML may expand values
from a separate ignored `.env`. See [Environment and local services](docs/environment.md) before enabling provider or
mutation capabilities.

## Additional checkout material

- Core and backtesting: [`trader` tutorial](src/trader/docs/tutorial.md)
- Maintained strategy composition: [`trader_standard` tutorial](src/trader_standard/docs/tutorial.md)
- Research notebooks: [independent studies](notebooks/research/README.md)
- Research evidence: [`trader_research` tutorial](src/trader_research/docs/tutorial.md)
- MCP tool operation: [`trader_mcp` tutorial](src/trader_mcp/docs/tutorial.md)
- Multi-agent architecture and use: [`trader_agents` tutorial](src/trader_agents/docs/tutorial.md)
- MLflow prediction: [`trader_mlflow` tutorial](src/trader_mlflow/docs/tutorial.md)
- Console API setup: [`trader_console_api` tutorial](src/trader_console_api/docs/tutorial.md)
- Console first screen: [local demo](examples/console_demo/README.md) and [frontend](apps/trader-console/README.md)

The [documentation index](docs/README.md) owns cross-package architecture, current product state, environment, complete
workflows, contributor standards, and history.

## Safety

Live integration is Alpaca paper trading only. Research agents are outside the trading hot path and cannot submit
orders, mutate brokers, clear halts, or perform direct SQL writes. Backtests, optimisation results, citations, and model
recommendations are inspectable research evidence—not authorization to trade and not proof of future performance.

The model-backed agent slice is under development qualification. Its implementation is testable, but the pinned local
model has not passed the complete behavioral gate; see [Product State](docs/product_state.md).

## Quality gates

<!-- verified: integration:repository tests/cross_package/documentation/test_package_documentation.py -->
```bash
uv run ruff check src tests examples run_*.py external_strategy_demo.py
uv run mypy
uv run pytest -m 'not postgres'
```

Postgres, local-model, notebook, and controlled qualification requirements are declared by their owning docs and tests;
they run through explicit guarded commands rather than the offline default.

Backend contributors share the [runtime logging convention and executable usage example](docs/system_architecture.md#backend-runtime-logging-contract).
The standalone `trader_logging` module provides safe human/JSON diagnostics without importing the trading engine;
producer migration is tracked separately from this foundation.
