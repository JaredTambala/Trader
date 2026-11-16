# Trader Core Tutorial

## Start with a reusable signal or allocator

When authoring a reusable research component, begin with the
[pure score and allocation values](usage.md#pure-score-and-allocation-values). Declare the exact universe, session
calendar, availability and research horizon; calculate a complete signed score; then pass that score into an
allocation policy. Inspect the raw/ranked stages and allocation's selection, cap reductions and cash before composing
any execution strategy. Missing or invalid inputs stop this handoff with an explicit result, without a target book.

The [maintained momentum/reversal walkthrough](../../trader_standard/docs/tutorial.md#compose-momentum-and-reversal-before-allocation)
executes that entire calculation offline. It produces desired equity fractions; this tutorial's runtime journey
below separately explains how admitted strategy intent reaches risk, simulated execution and account evidence.

## What this tutorial is for

Trader is the execution and evidence layer for a trading strategy. It supplies
market-data boundaries, strategy evaluation, risk checks, broker adapters,
portfolio accounting, and durable run records. It does not choose a trading
idea or claim that a profitable backtest will remain profitable.

This tutorial produces one inspectable historical run. The run starts with
declared bars, a strategy, risk rules, costs, and starting cash. It ends with
orders, fills, portfolio state, metrics, and warnings that can be reviewed
together. The tutorial uses the deterministic backtest broker and does not
connect to a venue.

## What happens in one run

The core path is:

```text
normalized bars -> strategy intent -> risk decision -> broker fill -> portfolio transition -> append-only evidence
```

The strategy proposes candidate orders. Risk can approve, change, or reject
them. The broker produces fills under the configured assumptions. The
portfolio applies those fills, and the event store records the facts needed to
inspect the result. The [concepts page](../../../docs/concepts.md) explains the same
objects across the repository.

## Before running the example

For the configuration-only sections below, the repository and Python
environment are sufficient. The first persisted result requires local
PostgreSQL and the checked-in sample data; the command block in section 5
starts those services. No venue credentials are required.

## Core path

### 1. Normalize configuration at the boundary

`build_config` turns nested, external data into the typed `Config` consumed by runtime code. Symbols and timeframes are
normalized here rather than throughout the engine.

<!-- verified: doctest -->
```pycon
>>> from trader import build_config
>>> config = build_config({
...     "runtime": {"mode": "once"},
...     "strategy": {"id": "tutorial", "timeframe": "1min"},
...     "market_data": {"symbols": [" aapl ", "MSFT"]},
...     "broker": {"type": "noop"},
...     "database": {"event_store": "noop"},
... })
>>> config.strategy_timeframe
'1Min'
>>> config.market_data_symbols
('AAPL', 'MSFT')
>>> config.broker_type
'noop'
```

For file and environment expansion, use `load_yaml_config` before `build_config`; see
[Configuration](configuration.md).

### 2. Create auditable simulation assumptions

Backtest assumptions are immutable values recorded with the result. They make costs and missing-data behavior visible
to downstream comparison code.

<!-- verified: doctest -->
```pycon
>>> from trader import build_backtest_assumptions
>>> assumptions = build_backtest_assumptions({
...     "fees": {"fixed_per_order": 0.25, "bps": 1.0},
...     "slippage": {"bps": 2.0},
...     "data": {
...         "allow_latest_prior_bar": False,
...         "performance_clock": "elapsed_time",
...     },
... })
>>> assumptions.fees.fixed_per_order
0.25
>>> assumptions.slippage.bps
2.0
>>> assumptions.data.allow_latest_prior_bar
False
>>> assumptions.data.performance_clock
'elapsed_time'
```

### 3. Choose the implementation layer

Use `trader_standard` when a maintained implementation fits. Define your own `Strategy`, `RiskManager`, `Signal`, or
`Indicator` against the core abstractions when it does not. Do not place provider calls inside a strategy: market data,
the clock, persistence, and brokers are runtime-owned effects.

The smallest safe dry-run strategy is the maintained `NoOpStrategy`:

<!-- verified: doctest -->
```pycon
>>> from trader_standard import NoOpStrategy, NoOpRiskManager
>>> strategy = NoOpStrategy()
>>> risk_manager = NoOpRiskManager()
>>> strategy.strategy_id
'noop'
```

That example proves composition only; it does not run a backtest.

### 4. Reach the first Postgres-backed result

The canonical sample loads deterministic CSV bars, composes a maintained strategy, runs historical replay, and exports
JSON plus CSV. It requires the repository checkout and local Postgres.

<!-- verified: integration:postgres tests/cross_package/workflows/test_sample_data.py tests/trader/backtest/test_backtest.py -->
```bash
docker compose -f docker-compose.postgres.yml up -d
uv run python examples/load_sample_market_data.py
uv run python examples/run_reproducible_backtest.py --output-dir /tmp/trader-tutorial-result
```

Inspect `result.json`, `equity_curve.csv`, and `trades.csv`. The result reports the run window, execution assumptions,
trade accounting, strategy and benchmark performance, warnings, and provenance. Review warnings before comparing
metrics; unequal scopes or assumptions are not silently treated as equivalent evidence.

### 5. Compose, extend, and handle failure

- Compose maintained strategies and risk managers using the
  [`trader_standard` tutorial](../../trader_standard/docs/tutorial.md).
- Add a custom implementation by subclassing the relevant core abstraction and inject the instance; there is no
  general-purpose dynamic strategy loader in the runtime.
- Treat missing/stale data, ambiguous broker state, failed recovery, and portfolio mismatch as stop conditions. The
  paper runtime is intentionally fail-closed.
- Never interpret a successful simulation as authorization to submit orders. Live paper startup has separate
  configuration, reconciliation, and operator responsibilities.

Continue with [Backtesting](backtesting.md), [Runtime](runtime.md), and
[Runtime hot path and reconciliation](runtime_hot_path_and_reconciliation.md).

## Where to go after the first result

Choose the reference that matches the next question:

- [Backtesting](backtesting.md) explains replay inputs, scheduling, fills, account
  accounting, metrics, persistence, and the supported research extension
  profiles.
- [Usage](usage.md) gives executable examples for configuration, immutable
  captures, completed-information reads, account policies, and prediction
  inputs.
- [Strategy and risk](strategy_and_risk.md) explains the strategy context,
  output validation, risk admission, and bounded history contracts.
- [Runtime](runtime.md) explains service lifecycle, paper operation, recovery,
  and control authority.
- [Runtime hot path and reconciliation](runtime_hot_path_and_reconciliation.md)
  traces one cycle and its persistence boundary.
- [Operations](operations.md) explains diagnostics, evidence durability, and
  failure handling.

These pages describe the behavior available in the current package. Product
qualification and delivery status are maintained separately in the [Product
State](../../../docs/product_state.md); they do not change the steps needed to
run the core tutorial above.
