# Reference

Use this index to look up a field, configuration option, signature or schema. If you are writing a strategy, the
[strategy concepts](concepts.md) follow one bar into a decision. The first row below takes you from that decision
to the host behaviour and the Python interface you implement.

## Contract lookup

Choose a question, then follow the behavioural explanation or open the exact contract.

| Question | Reference destination |
| --- | --- |
| What does a strategy receive and return? | [Strategy evaluation and risk](_packages/trader/strategy_and_risk.md) explains what the host supplies and checks. The [Strategy API](https://trader.readthedocs.io/en/latest/packages/trader/api/#strategy-and-prediction) gives the signatures. |
| Which fields can a backtest specification contain? | [Backtest API](https://trader.readthedocs.io/en/latest/packages/trader/api/#historical-replay-and-result-inspection) and [backtesting journey](journeys.md) |
| How are risk decisions represented? | [Risk API](https://trader.readthedocs.io/en/latest/packages/trader/api/#risk-brokerage-and-accounts) and [risk concepts](_packages/trader/strategy_and_risk.md) |
| Which events and payloads are persisted? | [Core data model](_packages/trader/data_model.md) and [event store](_packages/trader/event_store.md) |
| Which MCP tool envelope should a client send? | [MCP contracts](_packages/trader_mcp/contracts.md) |
| Which Console endpoint or schema is available? | [Console usage](_packages/trader_console_api/usage.md) |

## Generated Python API

The published [core API](https://trader.readthedocs.io/en/latest/packages/trader/api/) and [research API](https://trader.readthedocs.io/en/latest/packages/trader_research/api/) render selected signatures and docstrings from the package source. In an offline checkout, use the [strategy](../src/trader/strategies/__init__.py), [risk](../src/trader/risk/__init__.py), [backtest](../src/trader/backtest/__init__.py) and [research foundation](../src/trader_research/foundation/__init__.py) exports to inspect the available objects.

## Package-owned reference

Package documentation stays beside the code that owns the behavior. The links
below are the canonical package pages; the root site provides the entry point.

| Boundary | Exact reference | Use it for |
| --- | --- | --- |
| `trader` | [Usage](_packages/trader/usage.md), [Configuration](_packages/trader/configuration.md), [Data model](_packages/trader/data_model.md), [Schema](_packages/trader/schema.md) | Core configuration, value shapes, persistence schema, and public runtime ports |
| `trader_standard` | [Usage](_packages/trader_standard/usage.md), [Catalogue](_packages/trader_standard/catalogue.md) | Maintained strategy, signal, indicator, and risk names and parameters |
| `trader_research` | [Usage](_packages/trader_research/usage.md), [Artifacts and persistence](_packages/trader_research/artifacts_and_persistence.md), [Data](_packages/trader_research/data.md) | Deterministic research service inputs, artifacts, and data-quality contracts |
| `trader_mcp` | [Contracts](_packages/trader_mcp/contracts.md), [Tools](_packages/trader_mcp/tools.md), [Configuration](_packages/trader_mcp/configuration.md) | Tool envelopes, registration, side effects, and transport configuration |
| `trader_agents` | [Contracts](_packages/trader_agents/contracts.md), [Usage](_packages/trader_agents/usage.md) | Agent state, tool permissions, and invocation contracts |
| `trader_mlflow` | [Usage](_packages/trader_mlflow/usage.md) | Optional model loading and prediction normalization |
| `trader_console_api` | [Usage](_packages/trader_console_api/usage.md) | HTTP request, response, and API operation contracts |
