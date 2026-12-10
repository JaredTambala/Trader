# Trader

Trader is a local platform for quantitative researchers to explore market data, develop trading strategies and operate them in live markets. The researcher directs the work and judges what the evidence supports. Today the engine runs historical backtests and connects to Alpaca for paper trading. The product goal extends the same event-driven decision logic to a funded brokerage account after the user explicitly authorises the strategy.

- **Explore a question in code.** The [research notebooks](notebooks/research/README.md) show how to inspect retained observations, compare signals and keep a negative or inconclusive result. Trader’s intended workspace also lets a researcher start with a blank notebook, import their own data and finish with a plot or observation. A formal study can grow out of that exploration.
- **Build a strategy and challenge it.** A strategy defines its signals, how it allocates capital and which assets are eligible. Historical replay shows the orders, fills and portfolio that follow under the chosen costs and risk rules. Researchers can use Python directly or delegate bounded work to research agents. Parameter searches and sealed holdouts work in defined cases. General walk-forward evaluation and end-to-end model training are development targets.
- **Operate a portfolio.** The local ingestion process supplies market data to a separate executor. In the maintained rebalance path the strategy calculates the orders needed to reach its target, and the engine checks risk before sending them. In the intended funded workflow each strategy manages its own portfolio at one brokerage. After activation the engine handles individual orders automatically. The brokerage supplies the account’s positions and fills.

Read the [Trader ecosystem](docs/manual/index.md) for the product overview or use [Getting Started](docs/manual/getting-started.md) to follow a research decision. The [product state](docs/product_state.md) identifies the evidence and limits for each capability. The [system architecture](docs/system_architecture.md) follows research requests and trading decisions through their respective processes.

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
