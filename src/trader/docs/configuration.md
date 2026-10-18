# Configuration

Configuration crosses an untrusted text/environment boundary, so Trader parses and normalizes it before runtime
composition. `load_yaml_config` owns YAML loading and recursive environment expansion; `build_config` owns defaults,
coercion, symbol/timeframe normalization, and derived broker defaults.

## Sections

| Section | Controls |
| --- | --- |
| `runtime` | once, loop, or realtime execution mode |
| `strategy` | metadata, timeframe, and parameters consumed by wrappers |
| `market_data` | provider, asset class, feed, symbols, and staleness |
| `database` | Postgres connection, event-store selection, and buffering |
| `broker` | no-op, internal, or Alpaca adapter and execution options |
| `alpaca` | data/trading endpoint and credentials |
| `logging.persist` | optional high-volume event families |
| `metrics` | sample interval, window, and snapshot persistence |
| `trader_service` | recovery, portfolio truth, and reconciliation interval |

## Minimal normalized mapping

<!-- verified: doctest -->
```pycon
>>> from trader.config import build_config
>>> value = build_config({
...     "strategy": {"id": "demo", "timeframe": "1h"},
...     "market_data": {"symbols": "btc/usd, eth/usd", "asset_class": "crypto"},
... })
>>> value.strategy_timeframe
'1Hour'
>>> value.market_data_symbols
('BTC/USD', 'ETH/USD')
```

An empty mapping is valid and produces explicit defaults. That is useful for unit tests, but operators should provide
the database, universe, strategy, broker, and recovery choices rather than rely on implicit values.

## Environment and secrets

YAML may reference environment values; do not commit secrets. Paper-trading credentials belong only at the provider
adapter boundary. Research agents and their model context must never receive them. Postgres connection settings may be
provided as a DSN or component fields. See the root [environment guide](../../../docs/environment.md) for supported
variables and local Docker setup.

## Failure behavior

Wrong root/section shapes, invalid symbol shapes, and invalid scalar conversions fail during loading or normalization.
Runtime code may therefore assume the `Config` fields have stable Python types. Provider availability and credentials
are separate startup checks; syntactically valid configuration does not prove an external dependency is reachable.

## Research cash financing is an explicit Python input

`BacktestRunner(cash_financing=CashFinancingPolicy(...))` accepts explicit rate evidence, coverage, accrual and
settlement conventions. Supply both cash and borrowing rates, even for a zero-rate scenario, plus explicit initial
cash and chronological recorded-open execution. No YAML/environment default silently enables a zero-rate financed
account. The current policy uses effective annual rates over actual elapsed seconds with a 365-day year and
immediate settlement. Rate points need source references and availability no later than effectiveness. This input
is not yet exposed through Console/MCP specification adapters. See [Usage](usage.md) and
[Broker and Portfolio](broker_and_portfolio.md#explicit-cash-interest-and-financing).

## Conditional borrowing is explicit policy input

`BacktestRunner(short_borrow_policy=ShortBorrowPolicy(...))` requires raw retained inputs, an explicit cash-financing
policy and funded terminal policy. There is no implicit YAML/environment borrow availability, collateral ratio or
loan rate. Supply source/knowledge times, bounded available shares, explicit rates, reserve ratio and mark age.
Choose `simple_actual_365_continuous` fees and zero collateral interest explicitly. The current cash-secured model
rejects spending reserved short proceeds; see [the account convention](broker_and_portfolio.md#conditional-stock-borrowing-and-collateral).

## Shared diagnostic settings

`resolve_log_level` validates explicit YAML `logging.level`, then `TRADER_LOG_LEVEL`, then INFO using the common
resolver. Invalid settings fail before execution. `TRADER_LOG_FORMAT` selects human/JSON stderr. Legacy `LOG_LEVEL`
is ignored; `logging.persist` still controls durable event recording independently. Service/operator examples no
longer call `logging.basicConfig`. Verified by `tests/trader/runtime/test_operational_diagnostics.py`.


## Bounded risk-history capacity

`trader.risk.history.HistoryLimits` is an explicit Python value: `terminal_capacity=10_000`,
`active_capacity=10_000`, `max_horizon=timedelta(days=365)` by default. A manager declares
`HistoryRequirement(count=N, horizon=timedelta(...), strategy_id=...)`; defaults request no terminal rows.
The owner rejects unsupported declarations at construction. A time-window requirement that exceeds count capacity
during execution raises explicitly; it is never truncated. Terminal-only strategy filters never remove another
strategy's active account obligations. `required_since` can demand coverage before inception, which must fail when
that coverage is unavailable. These values configure the history owner, not an implicit YAML strategy loader.

`BacktestRunner(..., risk_history_limits=HistoryLimits(...))` configures the run-owned history. Manager declarations
and limits are persisted in `runs.config_snapshot.risk_history`; default terminal retention remains zero unless a
manager requests it. Direct multi-cycle backtest drivers supply one shared `risk_history` to `run_cycle`.


## Control freshness

`trader_service.control_refresh_interval_seconds` defaults to **1.0** and
`trader_service.control_max_age_seconds` defaults to **5.0**. Both must be positive and finite; refresh must be strictly
shorter than maximum age. `Config` validates these bounds even for direct Python construction. Age uses a monotonic
clock starting before the authoritative SQL read; a slow successful response cannot appear newly fresh.

<!-- verified: doctest -->
```pycon
>>> from trader.config import build_config
>>> settings = build_config({"trader_service": {
...     "control_refresh_interval_seconds": 0.5, "control_max_age_seconds": 3.0}})
>>> (settings.trader_service_control_refresh_interval_seconds, settings.trader_service_control_max_age_seconds)
(0.5, 3.0)
```

The service owns a separate read-only PostgreSQL connection in the event store's configured database/schema scope.
Connection establishment has a two-second timeout and statements have a one-second timeout. These bounds may exceed
an unusually short configured freshness budget; in that case admission blocks as stale, rather than extending the
budget. Periodic reads operate without notifications. A wakeup hint alone never renews authority.

Backtests use `ControlState(replay=True)` and do not consume paper control. An optional replay-local `control` can be
supplied to `BacktestRunner`; global authority is rejected. Standalone trading `run_cycle` calls without injected
control perform one startup load and expire after the configured maximum age. Long-running trading must use
`TraderService` or an explicitly owned global state/refresher lifecycle; no missing-store fallback authorizes orders.
