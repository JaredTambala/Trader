# Configuration

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A replay starts with choices about data, time and account state. In the [local replay](tutorial.md#identify-the-strategy-you-will-run), the wrapper reads a fixture, builds the strategy and risk manager, and gives them to the runner. Reading the configuration tells you what should happen before you spend time diagnosing a result.

There are two boundaries here. `load_yaml_config` reads the YAML and recursively expands environment references. `build_config` turns the resulting mapping into typed settings, normalises symbols and timeframes and derives broker defaults. You can exercise the second boundary directly with a mapping, without opening a database connection.


## Minimal normalized mapping

<!-- verified: doctest -->
```pycon
>>> from trader.config import build_config
>>> value = build_config({
...     "strategy": {"id": "demo", "timeframe": "1h"},
...     "market_data": {"symbols": "spy, qqq", "asset_class": "stocks"},
... })
>>> value.strategy_timeframe
'1Hour'
>>> value.market_data_symbols
('SPY', 'QQQ')
```

Read the two outputs together. A caller may enter an hour in short form and symbols in lower case. Code that receives this `Config` sees one canonical timeframe and an ordered tuple of symbol names. An empty mapping also constructs a valid default configuration. For an actual replay or service, choose the database, universe, strategy, broker and recovery settings for that run.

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

## Environment and secrets

The local replay YAML uses five client settings for PostgreSQL. Export the host, port, database, user and password in the shell that launches the loader and runner. An unresolved port placeholder can fail during conversion, while a valid integer can still point to an unreachable server. The [connection exercise](tutorial.md#connect-the-client-and-load-the-bars) shows both checks.

For other deployments the database settings can use a DSN or component fields. Keep secrets outside versioned YAML. Paper-trading credentials belong at the provider adapter boundary and must stay out of research-agent inputs. The [environment guide](../../../docs/environment.md) gives the supported variables and Docker configuration.

## Failure behavior

Wrong root/section shapes, invalid symbol shapes, and invalid scalar conversions fail during loading or normalization.
Runtime code may therefore assume the `Config` fields have stable Python types. Provider availability and credentials
are separate startup checks; syntactically valid configuration does not prove an external dependency is reachable.

## Research cash financing is an explicit Python input

The replay example above uses wrapper settings. Economic research adds policies to the runner in Python. Start with the account you want to measure, choose its clock and rate evidence, then use the recorded policy when interpreting the result.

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


## Evidence writer budgets

Buffering remains opt-in (`database.buffering.enabled=false` by default). Existing group-count defaults are
`max_queue_size=10000`, `max_batch_size=500`, `flush_interval_ms=250` and `block_on_full=true`.
The additional fields below are normalized into `WriterLimits` before writer construction. Numeric strings are
accepted; booleans, fractional byte counts and invalid/nonfinite limits fail. All budgets except the optional delay
must be strictly positive. Require
`max_group_bytes <= max_batch_bytes <= max_bytes` and `max_age_seconds < stall_timeout_seconds`.
`batch_delay_seconds` alone may be zero; otherwise it must be finite, nonnegative and shorter than `max_age_seconds`.

| `database.buffering` field | Default | Meaning |
| --- | --- | --- |
| `max_bytes` | 67108864 (64 MiB) | Encoded pending/in-flight bytes plus reserved builder capacity |
| `max_group_bytes` | 8388608 (8 MiB) | Maximum indivisible group; reserved before encoding |
| `max_batch_bytes` | 8388608 (8 MiB) | Maximum whole-group transaction batch |
| `batch_delay_seconds` | 0.0 | Optional oldest-group gathering window; explicit receipts/close bypass it |
| `max_age_seconds` | 5.0 | Oldest uncommitted age that pauses new builders |
| `admission_timeout_seconds` | 30.0 | Maximum capacity/age wait before terminal failure |
| `stall_timeout_seconds` | 30.0 | Hard startup, builder or uncommitted-group age |
| `drain_timeout_seconds` | 30.0 | Barrier or close deadline, including writer teardown |

The matching normalized `Config` attributes use a `buffer_` prefix. Defaults now appear in configuration snapshots;
this is intentional metadata, not a change to strategy decisions or account economics. The factory applies the stall
budget to writer connection and statement timeouts. The synchronous reader retains its normal settings.

<!-- verified: doctest -->
```pycon
>>> from trader.config import build_config
>>> settings = build_config({"database": {"buffering": {
...     "max_bytes": "10485760", "max_age_seconds": "2.5"}}})
>>> (settings.buffer_max_bytes, settings.buffer_max_age_seconds, settings.buffer_drain_timeout_seconds)
(10485760, 2.5, 30.0)
```

For direct Python construction, pass `WriterLimits` to `BufferedEventStore(limits=...)`. Resource limits and shutdown
semantics are specified in [the event-store reference](event_store.md#resource-bounds-and-failed-shutdown). Enabling
buffering does not yet qualify the pending asynchronous account/replay and paper-intent integrations.


<!-- verified: doctest -->
```pycon
>>> from trader.config import build_config
>>> batching = build_config({"database": {"buffering": {"batch_delay_seconds": "0.002"}}})
>>> batching.buffer_batch_delay_seconds
0.002
```

Keep zero delay for immediate dispatch or select a small positive window to gather sparse bursts. Explicit receipt
requests, synchronous transactions, full capacity and shutdown bypass that delay. `flush_interval_ms` remains the
idle wakeup bound and does not become a batching timer. Pipelined statements preserve order inside the same real
transaction; pipeline flush is not COMMIT. See [statement batching](event_store.md#postgresql-statement-batching).


## Paper account recovery

External Alpaca `TraderService` startup requires `trader_service.paper_recovery` in the supplied configuration snapshot,
or an injected `PaperRecoverySettings` through `TraderService(..., paper_recovery=settings)`. Internal/no-op services and
backtests do not require remote account settings. Omitted external settings fail closed before strategy execution.

The remote `account_id` must exactly match the broker's actual account ID. `coverage_start` is an explicit
operator declaration of complete local account-history coverage; it is not inferred from the first available row.
Managers requiring an earlier start or longer window cannot run. Older unscoped trading rows are not silently adopted:
reconcile their provenance explicitly before using this scoped startup path.

<!-- verified: doctest -->
```pycon
>>> from trader.runtime.account_recovery import resolve_paper_recovery_settings
>>> recovery = resolve_paper_recovery_settings({"trader_service": {"paper_recovery": {
...     "account_id": "example-paper-account", "coverage_start": "2026-10-01T00:00:00Z",
...     "terminal_capacity": 2000, "active_capacity": 100, "max_order_events": 50000,
...     "max_open_orders": 100, "price_buffer_fraction": 0.05, "fee_bound": 1.0}}})
>>> (recovery.account_id, recovery.limits.active_capacity, recovery.max_order_events)
('example-paper-account', 100, 50000)
>>> recovery.scope_record()["broker"]
'alpaca'
```

| Setting | Default | Meaning |
| --- | --- | --- |
| `account_id`, `coverage_start` | Required | Remote ownership and declared complete historical coverage |
| `terminal_capacity`, `active_capacity` | 10,000 each | Risk-history retained memory; active exhaustion always blocks |
| `max_horizon_days` | 365 | Largest manager terminal-history horizon |
| `max_order_events` | 100,000 | Separate maximum raw lifecycle/fill rows; budget+1 probe blocks overflow |
| `max_open_orders` | 499 | Complete broker listing budget; accepted range 1–499, below Alpaca's 500-row page cap |
| `query_timeout_ms` | 5,000 | PostgreSQL execution deadline for each startup/reconciliation statement |
| `price_buffer_fraction` | 0.05 | Conservative price reserve above a fresh completed mark; also respects a larger limit price |
| `fee_bound` | 0.0 | Remaining fee reserve per active order; choose explicitly for the intended fee model |
| `capital`, `credit_limit` | `funded`, 0 | Funded cash or explicitly selected finite `credit`; pending sales never fund buys |
| `max_gross_notional` | None | Optional absolute worst-independent-fill gross limit |

Marks use the configured strategy timeframe and market-data maximum age. Missing/stale/incomplete bars block recovery.
Conditional short support requires a typed `ReservationPolicy(short_borrow=...)` in injected `PaperRecoverySettings`;
YAML does not fabricate borrow availability, collateral or loan rates. Known cash/quantity/collateral deficits block
readiness even if the broker accepted the existing orders. Budget failures are actionable configuration/evidence
problems, not permission to drop obligations. The current raw-history bound may need raising for a busy account;
no latest-order projection or unbounded historical fallback is supplied.
