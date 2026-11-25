# Run and inspect a local Python replay

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

You can finish a backtest successfully and have an empty trades file. In this lesson you will run Trader against twelve historical price bars, then use the run's stored signals to explain whether it had any reason to order. You need a repository checkout, Python 3.12, `uv`, Docker with Compose, and a POSIX shell. Run the commands from the repository root in the same shell. The sample uses local data and a simulated broker. It requires no market-data or broker credentials.

Read the sample configuration first, then [connect the client and load the bars](#connect-the-client-and-load-the-bars).

## Identify the strategy you will run

The loader and the replay command both default to `configs/reproducible_backtest.yaml`. Open that file first. Its `backtest` section selects one-minute stock bars for `DEMO` from 12:00 to 12:11 UTC on 20 January 2026. The account starts flat with 1,000 in cash. The maintained `trend_following` strategy uses a 2/4-period EMA crossover and a 3/6/3 MACD crossover. Either can trigger a long entry for one unit. The EMA is the primary signal written to the signal row. The empty `risk: {}` selects the no-op risk manager.

The wrapper constructs fresh components from that configuration. These two lines from `examples/run_reproducible_backtest.py` are the handoff:

<!-- verified: source-excerpt ../../../examples/run_reproducible_backtest.py -->
```python
    strategy = build_library_strategy(config_data, config)
    risk_manager = build_library_risk_manager(risk_cfg)
```

The runner receives those instances. Components constructed in another Python session belong to that separate exercise. During a replay the host evaluates available observations. Risk can approve, change or reject a proposed order. The simulated broker fills admitted orders under the declared assumptions, the portfolio applies the fills, and the event store keeps the execution history. A cycle can finish with the account exactly as it was. The [behaviour atlas](behavior_atlas.md) follows the same decision through both replay and paper operation.

## Connect the client and load the bars

Use a local development database for this exercise. The checked-in Compose file publishes PostgreSQL on port 5432. On a clean checkout, the exports below give both the server and the Python commands the local demo connection values. If you have customised this Compose service, use its actual published host port and database credentials throughout. The two `docker compose exec` checks in this lesson run inside that same service. The scripts also read the repository-root `.env`. Starting a container by itself leaves the five client placeholders in the YAML unresolved.

<!-- verified: integration:postgres tests/cross_package/workflows/test_sample_data.py tests/trader/backtest/test_backtest.py::test_backtest_runner_replays_timestamps -->
```bash
export PG_HOST=127.0.0.1 PG_PORT=5432 PG_DB=trader PG_USER=trader PG_PASSWORD=traderpass
docker compose -f docker-compose.postgres.yml up -d --wait
docker compose -f docker-compose.postgres.yml exec -T postgres pg_isready -h 127.0.0.1 -U "$PG_USER" -d "$PG_DB"
```

On first startup the container can be running while PostgreSQL is still initialising. Repeat the `pg_isready` command until it reports `accepting connections` over TCP, then run the loader. If the loader reports a literal `${PG_PORT}`, check the exports in the shell that runs it. If it reports a connection or authentication error, check the published port and the credentials of the existing database before proceeding.

<!-- verified: integration:postgres tests/cross_package/workflows/test_sample_data.py tests/trader/backtest/test_backtest.py::test_backtest_runner_replays_timestamps -->
```bash
uv run python examples/load_sample_market_data.py
```

The loader reports `Loaded 12 sample rows` from `examples/data/demo_stock_1min.csv`. It has loaded observations for a future replay. The example counts below assume a fresh database containing only this fixture's `DEMO` bars. Other run records can coexist, but additional price history for the same symbol can change the indicator warmup and decisions.

## Run the replay and read its exports

Use a fresh output directory so files from an earlier attempt cannot be mistaken for this result. Continue once the command completes successfully.

<!-- verified: integration:postgres tests/cross_package/workflows/test_sample_data.py tests/trader/backtest/test_backtest.py::test_backtest_runner_replays_timestamps -->
```bash
replay_dir=$(mktemp -d)
uv run python examples/run_reproducible_backtest.py --output-dir "$replay_dir"
head -n 2 "$replay_dir/equity_curve.csv"
cat "$replay_dir/trades.csv"
```

For the unchanged fixture the wrapper reports `total_runs=11` and `trade_count=0`. A bar dated 12:00 first becomes usable when its minute closes at 12:01. The twelfth bar closes at 12:12, beyond the configured end. That leaves eleven decisions, from 12:01 through 12:11. The equity file follows those cycles. The trades file contains only a header. An empty ledger tells you there were no fills. To discover whether the strategy proposed any orders, look at its decisions.

## Explain the result from the stored decisions

The wrapper persists the result and exports `result.json` for the same run. Extract its identifier so that every database query below selects your run, even if the database contains other replays.

<!-- verified: integration:postgres tests/cross_package/workflows/test_sample_data.py tests/trader/backtest/test_backtest.py::test_backtest_runner_replays_timestamps -->
```bash
run_id=$(uv run python -c 'import json, sys; print(json.load(open(sys.argv[1]))["run_id"])' "$replay_dir/result.json")
docker compose -f docker-compose.postgres.yml exec -T postgres psql \
  -X -v ON_ERROR_STOP=1 -U "$PG_USER" -d "$PG_DB" -v run_id="$run_id" <<'SQL'
SELECT run_id, status FROM runs WHERE run_id = :'run_id';
SELECT c.decision_ts, c.status, s.symbol, s.signal_name, s.signal_value, s.target_qty
FROM run_events AS c
LEFT JOIN signal_events AS s ON s.run_id = c.run_id AND s.cycle_id = c.cycle_id
WHERE c.run_id = :'run_id'
ORDER BY c.decision_ts;
SELECT count(*) AS orders FROM order_events WHERE run_id = :'run_id';
SQL
```

Start with the run row. Its identifier should match the export and its status should be `success`. A missing row calls for checking that the query is connected to the wrapper's database. Next read **all eleven** cycle rows. The left join keeps a completed cycle visible even when it has no signal. For the first eight minutes the strategy is collecting the nine completed bars its indicators require. The signal columns are blank.

At 12:09, 12:10 and 12:11 UTC the primary EMA values are 0, −1 and 0. Read the adjoining `target_qty` column to see what the strategy actually proposed after considering both signals. For this strategy that field records the proposed order quantity, or zero when there is no order. All three values are zero. The account started flat, neither entry signal triggered a buy, and the final query confirms zero orders. This explains the empty trades file. A negative EMA value alone would have been insufficient to reach that conclusion.

This concludes the replay. To compare it with another run, inspect `assumptions`, strategy and benchmark performance, trade accounting and `warnings` in `result.json`. Check `review_scope.scope_fingerprint` for matching comparison conditions such as window, starting account and simulation assumptions. `variant` separately identifies the strategy and its parameters. Matching scope does not establish which immutable dataset supplied the bars. In this fixture both `review_scope.data_snapshot_id` and `provenance` are null. A successful simulation describes the declared data and costs and supplies no guarantee of future profitability.

For the meaning of the stored rows or their visibility, continue with the [schema table descriptions](schema.md#tables) and [event store](event_store.md). When you are finished with a database you started solely for this exercise, `docker compose -f docker-compose.postgres.yml stop postgres` stops the service and retains its data.

## Explore the Python interfaces after the replay

Choose one of the offline examples below if you want to change how a future run is constructed. You can also go straight to the [reference for your next question](#where-to-go-after-the-first-result).

### Normalize configuration at the boundary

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

### Create auditable simulation assumptions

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

### Choose the implementation layer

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

The objects above demonstrate composition in memory. To run them, pass the instances into a runner that accepts them.

### Author a reusable signal or allocator

When authoring a reusable research component, begin with the
[pure score and allocation values](usage.md#pure-score-and-allocation-values). Declare the exact universe, session
calendar, availability and research horizon; calculate a complete signed score; then pass that score into an
allocation policy. Inspect the raw/ranked stages and allocation's selection, cap reductions and cash before composing
any execution strategy. Missing or invalid inputs stop this handoff with an explicit result, without a target book.

The [maintained momentum/reversal walkthrough](../../trader_standard/docs/tutorial.md#compose-momentum-and-reversal-before-allocation)
executes that entire calculation offline. It produces desired equity fractions; this tutorial's runtime journey
above explains how admitted strategy intent reaches risk, simulated execution and account evidence.

### Compose, extend, and handle failure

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

For paper-operation prerequisites, follow the core guide's [status and safety boundary](../README.md#status-and-safety-boundary). The [Product State source](https://github.com/JaredTambala/Trader/blob/main/docs/product_state.md) records current qualification. Getting Started also links the published Product State page.
