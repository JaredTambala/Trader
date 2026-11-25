# Backtesting

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A successful replay has two histories to explain. The decision history tells you which strategy calls ran and what became of their proposals. The account history tells you when the model actually exchanged cash and holdings. Start with the input clock and fill model, then read the two histories together before interpreting returns.

## What a backtest does

A backtest replays the trading cycle over historical bar timestamps that already exist in the event store. It does
not call Alpaca during the run and it does not write new bar data. Backtests force the internal broker path, even if
the input YAML references Alpaca. Bars are loaded once into memory and treated as immutable inputs for the strategy
and signal generator. The host materializes a bounded `StrategyContext` over those loaded bars, so strategy history
does not issue a database query for every decision or receive replay authority. Core market-data `queries.runtime` owns the initial stored
window, warmup and valuation reads; the backtest package owns replay selection and scheduling.

## Preconditions

- For a configuration-driven replay, load historical equity bars into PostgreSQL and provide `backtest.start`, `backtest.end` and `backtest.timeframe`. Choose the same symbols and asset class that you loaded. Older stores may also contain historical `crypto_bar_events` rows. Current market-data acquisition is equities-only.
- For an injected retained-equity replay, select the exact [capture](#replay-an-immutable-equity-capture). Its bars supply the run and warmup windows.

## Config basics

<!-- verified: config -->
```yaml
backtest:
  start: "2026-01-21T15:00:00Z"
  end: "2026-01-21T15:30:00Z"
  timeframe: 1Min
  symbols:
    - SPY
  asset_class: stocks
  max_runs: null
  log_cycle_details: false
  initial_cash: 100000
  initial_positions:
    - symbol: SPY
      qty: 0.5
      avg_price: 500
  assumptions:
    fill_model: full_fill
    latency_ms: 0
    fees:
      fixed_per_order: 0.10
      bps: 0
      minimum_fee: 0.10
    slippage:
      bps: 10
    data:
      allow_latest_prior_bar: true
      allow_price_carry_forward: true
      latest_prior_max_age_seconds: 86400
      decision_clock: completed_bar
      valuation_clock: observed_or_carry
      indicator_window: observed_bars
      fill_eligibility: priced_observed_bar
      zero_activity_bar_policy: signal_eligible
      performance_clock: elapsed_time
```
Timeframes are normalized, so `1h`, `1Hour`, and `1H` are treated the same.
If `avg_price` is omitted, the backtest uses the first bar close in the window for that symbol.
`initial_cash` seeds the portfolio cash balance for the backtest.
If `backtest.assumptions` is omitted, the defaults use full fills, zero fees, zero slippage, no effective latency,
latest-prior-bar fallback up to 24 hours, and last-known-price carry-forward enabled. These defaults are recorded in
the run assumptions and review scope so a comparison cannot silently mix data-clock or execution policies.

The data policy is explicit. Decisions and indicator windows use observed provider bars; a missing exact bar may use a
prior bar only within `latest_prior_max_age_seconds`; valuation may carry a known price when enabled; and a priced
observed bar is required for a fill. Provider-emitted zero-volume or zero-trade bars remain observations and are
signal-eligible. An absent provider bar is not synthesized from a wall-clock interval.

Data-quality evidence carries the same distinction into replay qualification: exchange closures and asset lifecycle
bounds are expected scope boundaries, provider-omitted illiquid minutes are sparse-activity evidence, and provider
coverage gaps remain provider warnings. A missing bar is actionable as local ingestion loss only when provider evidence
states that the interval was available. The raw classification and provider facts remain attached to the quality report
so a backtest review can explain why an interval was accepted, excluded, or repaired.

## Execution flow

1) Load YAML config and connect to the Postgres event store.
2) Load bars for the requested symbols/timeframe into memory (including lookback bars for indicators).
3) Optionally seed `initial_positions` and `initial_cash` into `position_snapshots` at `backtest.start`.
4) Build an in-memory market data source and signal generator, and own one cycle coordinator for the replay.
5) For each timestamp in the backtest window:
   - In `per_symbol` scope, run a cycle **per symbol with a bar becoming available at that timestamp**.
   - In `universe_snapshot` scope, run one strategy decision for the configured universe only at timestamps with
     complete aligned symbol coverage. The account is shared across symbols.
   - Each cycle uses `decision_ts=ts` and `ingest_market_data=false`.
   - Fetch the bars needed for the selected decision scope from the in-memory bar set.
   - Fully gather strategy output for that scope, admit in order, and execute through a deterministic internal paper broker on the shared account owner.
   - Apply adjusted fill prices, slippage, and fees to the shared in-memory portfolio.
   - Persist `runs` (session), `run_events` (cycles), `signal_events`, `order_events`,
     `fill_events`, `position_snapshots`, the ordered `risk_compositions` snapshot, and
     per-manager `risk_decisions` when order evidence is enabled.
6) Close run-owned compute and drain required evidence before final SQL trade/account reads and performance calculation.
   Record completion metadata and terminal status, await that write, and close owned storage before successful return.
   The working portfolio supplies final holdings/marks; persisted fills/account facts supply final accounting statistics.

## Replay bar-read boundary

`BacktestRunner` normalizes each source-labelled bar to `BarTiming(interval_start, interval_end, available_at)`.
Stored provider bars are interval-start labelled; a retained snapshot supplies its declared start/end convention.
The source `Bar.ts` remains unchanged. Fixed minute/hour intervals become usable at their end; explicit timing can
represent later publication. Daily inference is a conservative 24-hour source interval, not an exchange-session daily
clock. Calendar-dependent intervals require explicit timing and cannot be guessed from a duration.

The runner schedules only availability times within the inclusive decision window. A 10:00-start minute contributes
its close at 10:01, never at 10:00. Warmup is selected by availability. Each cycle receives a cutoff-bound history
reader: requesting a later as-of time raises `ValueError`. Predictions and maintained bar strategies consume that same
reader. Latest-first reads return completed information only. Custom research strategies must use the injected reader;
arbitrary Python with direct database access is not sandboxed by this contract. Future labels belong to offline
research outputs, never to a runtime reader or strategy input.

Valuation advances separately through available closes and applies its declared carry-forward policy. Carrying a mark
does not create a new observation or decision. Opening positions require explicit cost bases or completed pre-start
prices; a future close cannot silently supply a missing initial average price. The data review identity hashes timing
alongside OHLCV, and `decision_clock` is now `completed_bar`; the obsolete `observed_bar` option is rejected.

Ordinary maintained SQL history reads likewise subtract the interval duration from their decision cutoff. Cycle
admission excludes incomplete batch events; streaming admission rejects future availability. These rules establish
completed information, not historical provider publication latency: without supplied delay evidence the simulation
assumes immediate availability at interval end. Actual later-open execution remains a separate capability.

## Output summary fields

The backtest returns and logs a summary with portfolio context:

- `total_runs`: Number of cycle executions.
- `success_runs` / `failed_runs`: Cycle outcomes.
- `duration_seconds`: Monotonic elapsed execution time, independent of the historical `started_at` metadata.
- `position_count`: Number of open positions at the end.
- `long_positions` / `short_positions`: Count of long and short positions.
- `net_qty`: Sum of position quantities (long minus short).
- `gross_qty`: Sum of absolute position quantities.
- `net_notional`: Sum of `qty * last_price` (or `avg_price` if no last price).
- `gross_notional`: Sum of `abs(qty * last_price)` (or `avg_price` fallback).
- `assumptions`: The explicit fill, fee, slippage, latency, and data assumptions used.
- `warnings`: Non-fatal data/execution warnings gathered during the run.
- `trades`: Per-fill trade records with effective fill price, raw fill price, fees, slippage, and realized PnL.
- `realized_pnl`: Net realized PnL from closed trades.
- `total_fees` / `total_slippage`: Aggregate execution-cost totals across the run.
- `evidence_coverage`: Whether signal, order, fill, and position evidence was `recorded`, `not_recorded`, or
  `not_applicable`. A recorded stream may legitimately contain zero rows.
- `review_scope`: Producer-owned comparison identity covering the replay bars, benchmark construction, initial
  portfolio state, and execution/data assumptions.
- `variant`: Explicit strategy and parameter identity that may vary inside a matching review scope.

## Run-local risk history

`BacktestRunner` creates one bounded `RiskHistory` owner per run, with account identity equal to the run identity.
Both decision scopes share it across symbols and cycles. Manager declarations determine terminal retention; all
active/uncertain orders remain visible. Immediate execution and recorded-open execution update the same owner
before subsequent risk checks. Partial fills accumulate confirmed quantity; terminal summaries retain that quantity.
The lifecycle observer wraps optional evidence filters, so logging flags cannot remove risk facts.
Basket/write admission failures restore history with the owning transaction or replay admission boundary.

Risk order-history construction performs no SQL reads. The previous cross-run SQL scan is no longer reachable from
backtest risk evaluation; order lifecycle timestamp ordering also uses memory. Control uses explicit run-local state and also performs zero SQL reads; a global paper halt cannot change
replay risk decisions. History clocks use replay time, independent of audit timestamp offsets. Capacity or
coverage errors propagate through the existing failed-cycle/run logging; no empty-history fallback is used.

Pass `risk_history_limits=HistoryLimits(...)` to `BacktestRunner` to set explicit capacities. The limits and declared
requirements are retained in `runs.config_snapshot.risk_history`. Every trial starts fresh from explicit inputs;
existing rows never seed another trial, and this creates no resume/checkpoint feature. Callers driving several
standalone `run_cycle(run_type="backtest", ...)` calls must supply the same `risk_history` owner themselves.
See the [manager declaration example](strategy_and_risk.md#bounded-risk-history-values).

## Risk evidence

Each run publishes the ordered risk-manager composition with stable manager IDs, manager types, catalogue version,
typed parameters, and a deterministic composition fingerprint. For every candidate order, the runtime records one
decision row per manager that actually evaluated it. Rows preserve run/session/cycle/order identity, decision time,
manager position, an allowlisted reason code, the outcome (`approved`, `transformed`, or `rejected`), and normalized
before/after order fields when an approved order is changed. A rejected row keeps the candidate in `before_order` and
leaves `after_order` absent while recording the manager's block reason. Later managers are absent when an earlier
manager short-circuits an order, preserving the actual chain semantics.

The Console summary counts evaluations, approvals, transformations, rejections, and risk blocks, and the review page
renders the composition and a bounded ordered trace. A broker rejection is represented by broker/order lifecycle
evidence rather than a risk decision. A no-signal or zero-trade run can still show its composition with zero decision
rows. Legacy runs without these tables are labelled `risk_evidence_status=unavailable`; the Console never infers a
risk block from a missing fill.

Per-position details:

- `qty`: Final position quantity.
- `avg_price`: Average entry price (if known).
- `last_price`: Latest bar close for the symbol/timeframe (if available).
- `last_ts`: Timestamp of the latest bar used for the price.
- `market_value`: `qty * last_price`.
- `unrealized_pnl`:
  - Long: `(last_price - avg_price) * qty`
  - Short: `(avg_price - last_price) * abs(qty)`

If a `last_price` is missing, `market_value` and `unrealized_pnl` will show as `<unset>`.

## Performance metric definitions

These metrics are computed from an **equity curve** built at each backtest timestamp:

```
equity = cash_balance + sum(position_qty * last_price)
```

If a symbol has no bar at a given timestamp, the last known price is carried forward.

### Buy-and-hold baseline

The buy-and-hold benchmark is constructed at `backtest.start`:

- Start with any `initial_positions`.
- Invest `initial_cash` equally across configured symbols using the first available bar at or after `start`.
- Hold those quantities for the full window (no trades).

### Return series

Per-period return series:

```
r_t = (equity_t / equity_{t-1}) - 1
```

Annualization uses the observed equity timestamps. CAGR uses the full elapsed replay window; volatility, Sharpe,
Sortino, and relative metrics use the median positive observation interval. The configured `timeframe` remains part of
data identity and query selection, but it is not treated as proof of a regular observation cadence.

### Portfolio-level metrics

- **Total return**: `(end_equity / start_equity) - 1`
- **CAGR**: `(end_equity / start_equity)^(1/years) - 1`
- **Volatility**: `std(r_t) * sqrt(periods_per_year)`
- **Sharpe**: `mean(r_t) / vol * sqrt(periods_per_year)` (risk-free rate = 0)
- **Sortino**: `mean(r_t) / downside_vol * sqrt(periods_per_year)`
- **Max drawdown**: `max((peak - equity)/peak)`
- **Drawdown duration**: longest consecutive periods below the prior peak
- **Calmar**: `CAGR / max_drawdown`
- **Ulcer index**: `sqrt(mean(drawdown^2))`
- **Avg net exposure**: mean of `sum(qty * price)` across timestamps
- **Avg gross exposure**: mean of `sum(abs(qty * price))` across timestamps
- **Avg invested %**: mean of `gross_exposure / equity`

### Relative metrics vs buy-and-hold

- **Tracking error**: `std(r_strategy - r_benchmark) * sqrt(periods_per_year)`
- **Information ratio**: `mean(excess) / tracking_error * sqrt(periods_per_year)`
- **Beta**: `cov(r_strategy, r_benchmark) / var(r_benchmark)`
- **Alpha**: `(mean(r_strategy) - beta * mean(r_benchmark)) * periods_per_year`

## How to interpret the results

Count decisions using `total_runs`. A per-symbol strategy can evaluate two symbols separately at the same time. A universe strategy evaluates one complete snapshot at that time. In the [three-bar fixture](../../../tests/trader/backtest/test_backtest.py), AAPL has a bar on its own and later AAPL and MSFT both have bars. The first timestamp is incomplete. The second produces one aligned decision: three stored bars, one skipped timestamp and one cycle. The [recorded-open fixture](../../../tests/trader/backtest/test_universe_account_clock.py) also shows that the execution clock can advance while a missing constituent prevents a universe decision. To count observations, inspect the source bars and eligibility window.

Now read the account fields against that decision history.

- A non-zero `failed_runs` means at least one cycle raised an exception.
- `net_qty` and `gross_qty` help you understand exposure and position sizing.
- `net_notional` is directional exposure; `gross_notional` is total exposure.
- `unrealized_pnl` reflects mark-to-market based on the latest bar close, not fills.

## Important limitations

- Backtests use the internal broker, not live venue execution.
- The benchmark remains frictionless even when strategy fills include fees or slippage.
- Delayed execution requires an explicit `RecordedOpenPolicy`. Timestamp-only latency and the unsupported `next_bar`
  label are rejected; see [broker and portfolio](broker_and_portfolio.md#backtest-operation).
- Synchronized decisions use explicit target composition when supplied; they do not establish complete-basket
  rejection or programme-qualified financing. Explicit raw-price corporate-action accounting is a separate input.
- Current summary returns use the first recorded equity point as their denominator. The programme's funded-capital,
  daily-account and terminal-position conventions require separate qualification; see
  [results and metrics](results_and_metrics.md#current-limits).
- Fill behavior is deterministic and audit-friendly; stochastic slippage remains out of scope.
- Results depend on the stored bars, their provider semantics, and the declared data policy; mismatched timeframes
  yield sparse signals.
- Sparse observations, provider-wide gaps, and zero-activity bars remain distinguishable in warnings and provenance;
  a backtest must not describe every absent wall-clock minute as ingestion loss.
- Bar data is read-only during a backtest; only trading events are persisted.
- Lifecycle IDs and signal-to-order links are deterministic when the relevant evidence exists. Historical rows created
  before those fields were added remain unlinked and are surfaced as unknown by the Console read contract.
- `review_scope.scope_fingerprint` is the admission key for cross-run comparison. It excludes strategy and parameter
  variants, which are represented separately. Legacy persisted results without this scope are readable but unavailable
  for compatibility-gated cohorts.

## Running a backtest

Backtest execution produces Trader domain results and event-store evidence. It has no Superset dependency, dashboard
callback, or publication step. External database consumers may inspect the persisted tables and producer-owned typed
views when those surfaces have been explicitly populated; any consumer-specific connection, dataset registration, or
visualisation setup belongs outside the backtest runtime.

<!-- verified: integration:postgres tests/trader/backtest/test_backtest.py -->
```bash
uv run python examples/run_injected_backtest.py
uv run python examples/run_library_backtest.py
```

To exercise the checked-in deterministic sample workflow:

<!-- verified: integration:postgres tests/trader/backtest/test_backtest.py -->
```bash
docker compose -f docker-compose.postgres.yml up -d
uv run python examples/load_sample_market_data.py
uv run python examples/run_reproducible_backtest.py
```

The reproducible runner exports:

- `artifacts/reproducible_backtest/result.json`
- `artifacts/reproducible_backtest/equity_curve.csv`
- `artifacts/reproducible_backtest/trades.csv`

The reproducible runner also persists one aggregate `metrics_snapshots` record for the completed run. The snapshot
contains the serialized result, including the declared review scope, variant, assumptions, evidence coverage, summary
metrics, and curve/trade exports. Per-cycle execution evidence remains in the dedicated event tables; the aggregate
snapshot is the producer-owned summary used by the Console read contract.

Backtest cycle identifiers include the owning run ID and the decision symbol universe. This keeps overlapping replays
isolated while preserving deterministic retry IDs within one run. Ordinary trading cycle identifiers retain their
existing strategy-and-timestamp identity.

## Canonical research backtests

The research layer uses the same `BacktestRunner`, but admission and evidence are Postgres-first. A canonical run starts
from validated implementation and strategy/risk specifications, binds one Data Agent manifest through an immutable
backtest specification, and writes a `backtest_run` research artifact plus typed Postgres projection. Parameter studies
use the provider-neutral optimization ledger rather than event-store experiment tables or filesystem bundles.

See [Research Workflows](../../../docs/workflows/research.md) for the MCP execution graph.

To see per-cycle logs, set:

<!-- verified: config -->
```yaml
backtest:
  log_cycle_details: true
```
Timeframes are normalized, so `1h`, `1Hour`, and `1H` are treated the same.

## Runtime contract

- `python -m trader.backtest configs/example.yaml` is not a supported strategy-bearing entrypoint.
- Use an injected wrapper such as `examples/run_injected_backtest.py`.
- Use `examples/run_library_backtest.py` if you want the maintained `trader_standard` trend-following,
  mean-reversion, or Bollinger Band compositions.
- To run a saved Console definition, submit its execution command. The worker translates its frozen inputs and assumptions into the Core replay request. When the owner selects a named experiment, the executor also [publishes the run membership](event_store.md#when-a-run-belongs-to-an-experiment).

## Console workflow qualification

The maintained Console backtest campaign in
`tests/cross_package/workflows/test_console_backtest_qualification.py` joins actual browser definition/submission,
API, separate worker, runtime and PostgreSQL review. Its synthetic eight-cycle cases reconcile definition fingerprint,
execution ID, deterministic run ID, unique cycle timestamps and unique per-manager decisions after restart. Real core
risk-pipeline fixtures distinguish transformation and early rejection from the actual internal broker's rejection;
explicit partial/failed adapter cases require absence of a fabricated run. These tests do not establish full-window
historical crypto comparability, external Alpaca execution or strategy efficacy.

## Replay an immutable equity capture

Supply `data_snapshot` to `BacktestRunner` to replay retained equity inputs through the ordinary strategy/risk/runtime path. The runner bypasses mutable ingestion bar reads, uses retained warmup observations and rejects incompatible scope. `review_scope.data_snapshot_id` identifies the capture, and `data_scope_id` incorporates it alongside actual replay bars. Equal-valued SIP and IEX captures therefore have different comparison fingerprints. Existing unpinned runs retain their ordinary ingestion-data behavior; a requested retained capture never falls back to it.

## Session grids and runtime availability

The market-data session-grid producer exposes interval start/end, availability, normal-session status, partial intervals and missing minutes. Use its exact completed-boundary lookup to establish an E1/E2 observation clock; use complete full-hour bins for E3. The runner now enforces completed-bar availability independently of the grid producer. The grid still supplies session eligibility and exact boundary evidence; consumers must apply study exclusions. Neither component establishes later-open fills.

## Do not execute on the statistical total-return index

Action-aware `equity_return_series` observations retain raw close separately from the statistical index. Continue to supply the raw capture to the runner; the index is for feature/return relationships. Its theoretical observation-time reinvestment must not also be booked as portfolio cash. The statistical producer does not mutate holdings. Account actions are a separate explicit runner input; payable-date cash remains unsupported.

## Account-aware equity replay

Pass `account_actions=EquityAccountActions.for_snapshot(data_snapshot, action_evidence,
distribution_cash_timing="effective_at")` alongside the same `data_snapshot` to `BacktestRunner`.
Evidence must completely cover the replay window and retained securities, with knowledge no later than effectiveness.
Only raw USD split and cash-dividend accounting is supported. The review scope retains the entire policy and includes
it in comparison identity. The store must retain `account_action_events`, `position_snapshots` and
`portfolio_snapshots` in one atomic transition. Synchronous stores commit before publication; buffered replay
uses the [working-state admission boundary](#deferred-evidence-and-successful-results). This Python extension is not yet exposed as a Console or MCP command.

The account waits for completed post-action raw prices before evaluating again. Pre-action decisions and final
valuation use only prices already consumed at their decision cutoff, including when `max_runs` stops replay early.
Final holdings cannot acquire an unfinished bar's close merely because that bar was loaded as input.

Trade P&L adjusts cost basis for splits; distributions are separate signed account cash and are not counted twice as
trade profit. The ordinary frictionless buy-and-hold comparison is omitted with an explicit warning for action-aware
runs; use the matched-account workflow below for charged baselines. Nonzero timestamp-only latency is rejected; select a `RecordedOpenPolicy` for chronological delayed execution. Explicit immediate-settlement cash interest and financing are described below; conditional short borrowing uses the explicit short-account policy below. See [Broker and Portfolio](broker_and_portfolio.md) for account/recovery semantics and oracle tests.

## Execute pending orders at recorded opens

`BacktestRunner(execution_policy=RecordedOpenPolicy(...))` keeps risk-approved market orders pending until their
exact declared price boundary. Use `full_minute_delay` with a positive `delay_intervals` count for minute data,
`intervening_hour_delay` for complete intervening hours, or explicitly select `optimistic_next_open` with zero
intervals. An hourly signal may use minute history and a minute delay; a strategy using that grid still owns its
hourly decision eligibility. The policy selects elapsed boundaries, not the next observed row or next trading session.
A missing exact open, invalid price, zero volume or nonpositive supplied trade count rejects execution. A prior close,
carried mark or later available row never substitutes. Session/study eligibility remains the caller's responsibility.

This is a bar-reference research convention, not proof of a quoted opening price or opening liquidity. Bar activity
qualifies the reference retrospectively. Costs apply to the chosen raw open through the existing deterministic fee
and slippage model. Pending orders do not change holdings or cash before execution. Due fills precede subsequent
strategy decisions; optimistic same-boundary fills follow the decision that created them. Completed-bar history stays
bounded independently. Fill/account persistence is atomic and requires complete order, fill and snapshot logging. Buffered replay
publishes working account/history after admission of that entire transition; successful return still waits for commit.
A recorded fill can supply a valuation mark before its interval closes, without exposing that interval's future close.

`RecordedOpenIndex.select` is the shared public selector for offline executable labels. It returns the exact target,
raw price or exclusion reason under the same policy used by the broker. The policy is included in
`review_scope.execution_policy` and comparison identity; persist the result normally to retain it with fill evidence.
The aggregate result exposes rejected/cancelled execution reasons as warnings. The ordinary benchmark remains
available for these runs. It is a frictionless, equal-weight buy-and-hold portfolio initialized from the first
eligible price for each configured symbol and marked on the same replay timestamps. It does not consume strategy
fills, pending orders, fees or slippage. This provides a stable passive comparison; use `run_matched_accounts` when
the comparison must share the recorded-open or financing policy.

At normal replay end or `max_runs` truncation, pending intents are cancelled with `replay_boundary`. Corporate actions
cancel pre-action pending share intents with `corporate_action_discontinuity`; automatic split adjustment of pending
orders is not assumed. Interrupted-strategy resumption is not implemented by this queue. Non-market orders are
rejected. Nonzero `latency_ms` now fails before replay; changing only a timestamp no longer represents backtest delay.
Calls without an execution policy retain the explicit immediate completed-close simulation and cannot establish the
E1–E8 delayed execution requirement. No Console editor or MCP policy argument is added by this Python capability.

Acceptance oracles: `tests/trader/backtest/test_recorded_open_execution.py` and
`tests/trader/backtest/test_recorded_open_postgres.py`. They compare genuinely different entry prices, test missing and
zero-activity opens, early-stop cancellation, action discontinuities, rollback, final-open valuation and fresh-process
retention. They do not establish a profitable strategy or a fully financed account.

## Accrue explicit cash economics across replay

An optional `cash_financing` policy requires explicit starting cash and the chronological recorded-open broker.
The runner integrates elapsed-time rates before every cash-changing action/fill, adds idle UTC daily observations
and retains rate-policy/charge/account evidence. Actual fill time determines how long cash remains invested or
borrowed; decision cadence cannot change the rate's compounding. Initial and resulting short positions fail under
this long-only cash baseline before fill publication. See [Broker and Portfolio](broker_and_portfolio.md).

When a corporate action changes share units before a usable post-action mark exists, accrual evidence is retained
but a valuation point is omitted with a warning. No stale pre-split close is multiplied by post-split shares. This
keeps unpriced account state explicit until eligible raw-price information arrives.

## Funded capital and declared terminal positions

Pass `terminal_position_policy=TerminalPositionPolicy(mode, missing_exit)` alongside explicit `initial_cash` and a
`RecordedOpenPolicy`. Initial account NAV is valued from eligible completed marks before the first strategy cycle
or entry cost. It must be positive and cover every initial holding; unknown holdings cannot silently disappear from
the denominator. The funded observation begins the equity curve, even when an optimistic same-clock trade follows
it. Therefore the first entry cost remains in total return. `backtest_account_boundaries` retains initial cash,
holdings, marks, NAV and the declared policy independently of subsequent strategy decisions.

`mode="retain"` leaves final positions marked. `mode="liquidate_at_end_open"` schedules liquidation at the exact
replay-end recorded open, independent of a last-minute strategy signal. It closes actual remaining quantities only,
using the same fee/slippage broker arithmetic and recorded-open eligibility as normal fills. The predeclared
scheduled exit does not add the ordinary signal-to-order delay a second time. It is a bar execution assumption,
not a venue auction/quote guarantee. Already-flat accounts create no terminal trade or additional cost.

For missing or zero-activity end references, `missing_exit="fail"` fails explicitly; `"retain_all"` leaves all
terminal holdings untouched and records exclusions. Neither substitutes a carried close or next available open.
Closing fills, complete snapshots and the terminal boundary commit together; publication failure restores memory
and rolls back every closing fill. Outstanding strategy orders are cancelled before terminal handling. A `max_runs`
cutoff before the declared end records `truncated_policy_not_applied` and retains the actual account rather than
using a future exit. Terminal-policy settings enter review-scope identity.

The actual-runner oracles in `tests/trader/backtest/test_funded_terminal_policy.py` prove pre-entry capital, both
entry/exit fees, scheduled exit prices, already-flat handling and missing/truncated exits. The adjacent
`test_funded_terminal_postgres.py` verifies fresh-process recovery and rollback. This supports funded E1–E8 policies;
descriptive E3 is exempt. The daily-account and matched-counterfactual services below compose with this funded boundary.

## Publish daily account evidence after replay

Run with a retained raw capture, explicit cash-financing rates (including explicit zero), initial funding and a
terminal position policy. Then call the public `backtest.accounts` producer with the run ID, same capture, calendar
and same-clock observation policy. It reads actual run-scoped snapshots, never another run's latest account, and
binds source identity to the funded boundary. Failed/truncated runs, missing boundaries/rates and changed source
captures cannot pass. It adds no fills or charges. See [daily account semantics](results_and_metrics.md#common-exchange-session-account-observations).

## Complete research rebalance baskets

Set `rebalance_execution_policy="complete_basket"` with retained raw inputs, recorded-open execution and target-plan
logging. Use a target strategy with a supplied accepted aggregate mandate. The independent-leg default remains a
different declared simulation policy. This feature is a complete-fill research assumption, not live broker atomicity.

The broker groups queued orders by run/cycle and verifies that every original net target leg survived ordinary risk
unchanged. A dropped or resized leg rejects the entire submitted group. At the declared delayed open, every held or
targeted security needs an exact eligible recorded reference; missing or zero-activity references reject all legs.
There is no previous-price or next-observation substitution. The aggregate mandate is reassessed using actual raw
open marks and actual fee/slippage costs, while retaining the supplied model's knowledge time and maximum age.
The final account must also satisfy its declared account guard. No sequential resizing repairs a failed mandate.

All lifecycle/fill/complete-account writes and one `rebalance_executions` outcome enter one atomic transition.
The writer commits the whole group together. Rejected admission restores the in-memory account and queue; the caller still owns explicit run recovery. A corporate-action cancellation
of one leg cancels its whole pending basket. Already rejected risk legs retain their ordinary risk evidence; if every
leg fails risk, no basket reaches the broker. Successful/rejected submitted groups retain actual reference/model
assessment evidence and an explicit reason. Strategy intent remains in `rebalance_plans`.

This supports E4–E8 portfolios whose economic interpretation depends on all proposed legs. Long/short examples prove
basket mechanics, not stock-loan availability or financed short returns. Acceptance oracles are
`tests/trader/backtest/test_complete_baskets.py`; real PostgreSQL restart/rollback is in
`tests/trader/backtest/test_complete_baskets_postgres.py`.

Universe-snapshot strategies run only at complete synchronized decision cuts. Pending fills, cash/rate boundaries
and incomplete market timestamps may advance the account clock without invoking per-symbol strategy methods.
`tests/trader/backtest/test_universe_account_clock.py` verifies this separation through actual replay.

## Financed conditional short replay

An explicit `ShortBorrowPolicy` extends the funded cash account with source-labelled loan availability, collateral
and borrow charges. It adds all known market/rate boundaries to the account timeline while universe strategies still
run only at complete synchronized decisions. Borrow-unavailable/insufficient-reserve candidates are rejected; an
unresolved ongoing loan or collateral breach fails the replay explicitly. Review scope retains the complete short
policy. The [account reference](broker_and_portfolio.md#conditional-stock-borrowing-and-collateral) defines the cash-
secured convention, zero collateral interest, continuous simple fees and historical-deployability limitation.

The shared `RecordedOpenReference` also exposes `eligibility_available_at`, the completion clock of its activity
proxy bar. Research executable labels use this to retain outcome maturity independently of the actual open reference
time. They share raw-open selection and account-action arithmetic with replay; a gross label is not net account P&L.

## Matched economic counterfactuals

`MatchedAccountSetup` freezes the common funded state, exact raw capture, window, costs, recorded-open delay,
cash/short/action policies, terminal treatment, portfolio mandate, calendar and daily valuation convention.
`run_matched_accounts` takes named `AccountPolicyCase` factories and a fresh risk factory. Each case executes the
canonical `BacktestRunner` with complete-basket admission. It must declare and retain the same mandate, risk composition,
decision schedule and exposure-model inputs. Differing source/window/cost/funding scope or model evidence rejects
comparison publication. Completed individual runs remain inspectable on a later failure.

The caller supplies exactly one reference plus cash, passive or supplied-exposure policy cases. Maintained
`trader_standard.strategies.cash_targets` requests a flat book; `PassiveTargets` offers one long allocation sized from
completed decision prices, then holds actual shares (including split changes) without reinvesting distributions or
retrying a rejected initial offer. All fills pay ordinary costs and use actual delayed raw opens. A supplied exposure
policy uses the same target producer seam; causal matching/estimation remains the experiment author's responsibility.

The report retains actual trades/equity curves, target plans, basket outcomes, risk/model evidence and daily account
series for every case. Positive minimum exposure can make cash inadmissible: this is explicit, and comparative returns
remain absent. Pending-target blocks are normal chronology; substantive mandate violations disqualify comparative
excess returns. Daily comparisons use only jointly eligible, same-start intervals; there is no stale-price substitution.
A role label does not establish a statistical control or equal realised exposure. `load_matched_accounts` rechecks the
complete retained report identity. Legacy frictionless benchmark curves are not used by this workflow.


The independent account campaign checks eleven manual scenarios against actual runtime journals, then reconstructs
and reruns them after PostgreSQL process restart. See [testing](testing.md#independent-equity-account-qualification).
Its economic digest excludes generated run/order identities, preserving deterministic business evidence across replay.
This qualification covers bounded mechanics; programme data coverage and each model's scientific acceptance remain separate.

## Qualified E1–E8 public extension profiles

The engineering campaign `tests/cross_package/qualification/test_equity_programme_extension_points.py` exercises
canonical core/Standard/Research services with checked known-answer inputs. Its input definitions are
`equity_extension_inputs.profile_inputs` and `supplied_sequence` in the same qualification directory; its composition
is `equity_extension_campaign.run_profile`. The marked PostgreSQL campaign retains raw captures, actual run results,
labels/return/forecast artifacts and daily accounts, then reloads and reexecutes every profile in a fresh interpreter.
This is the platform gate. It is **not** implementation or scientific acceptance of the eight research models.

| Profile | Documented public entrypoint | Exact fixture and observed outcome | Negative case | Data availability and remaining programme work |
| --- | --- | --- | --- | --- |
| E1 session momentum | `Strategy` cutoff-bound reader; `RecordedOpenPolicy`; Research executable labels | `profile_inputs("E1")`: prior-session close and completed 10:00/15:30 features; 15:31 entry 461, 15:59 exit 489; gross label 489/461−1, funded NAV 1026 after two fees | Missing 15:31 open excludes the label and leaves no trade | Two explicit synthetic sessions; real bounded SPY/QQQ minute checks exist separately. Qualify full source/actions, fit prior-close-based regression and frozen forecast/null evaluation. |
| E2 continuation | `TargetRebalanceStrategy`; cash policy; daily accounts | `profile_inputs("E2")`: 11:30 long/cash decisions, two shares held overnight from 100 to 110; funded NAV 1018 after two fees | Zero-activity entry remains flat; future history request rejects | Sparse known-answer decision/fill observations. Qualify full same-clock history; implement continuation model, exposure-matched control and inference. |
| E3 shock response | Session grids; `create_equity_return_series`; ordinary no-trade replay | `profile_inputs("E3")`: six full hours plus a flagged half-hour; event indices 1/2 have complete prior and three-hour response windows; descriptive artifact remains distinct, no invented trading | Missing constituent blocks statistical-series production; terminal partial hour cannot complete a three-hour response | One full synthetic session. Qualify aligned hourly inputs; implement shocks, activity groups, non-event matching and date-clustered evaluation. |
| E4 pairs | Absolute `TargetContribution`; aggregate mandate; complete baskets; conditional short account | `profile_inputs("E4")`: overlapping 10/−4 A contributions net to A6/B−5/C3; one funded account, three fees, NAV1997 from2000 | Missing B rejects all legs; future input request rejects | Three-symbol fixture with explicit assumed zero-rate borrowing. Qualify historical pairs/action/loan evidence; implement formation/cointegration and fixed-entry hedge policies. |
| E5 residual forecasts | `SuppliedForecastSequence.read` → core prediction batch → target strategy | `supplied_sequence("E5", ...)`: supplied +1%/+2% gives A1/B2, one constrained account, NAV998 after two fees | Forecast available after decision rejects | Two-symbol supplied fixture, no calibrated model. Implement factor exposures/residual calibration, shrinkage and frozen forecast diagnostics. |
| E6 allocation | Exact forecast replay; actual-book target deltas; same account constraints | `supplied_sequence("E6", ...)`: two policies consume identical batches; drifted A2/B1 marked120/90 becomes target4/2 versus2/2; NAV1026 versus1027 reflects different trade costs | Missing requested forecast coverage rejects; future history request rejects | Two-date fixture with original A1 holding. Implement covariance/optimizer mathematics and estimation/calibration evaluation. |
| E7 cross-sectional momentum | Retained total returns; scheduled target producer; action-aware account | `profile_inputs("E7")`: scheduled supplied ranks, A2 becomes A4 on split and receives4 cash; statistical indices122/90; subsequent rebalance finishes NAV1030 | Incomplete action coverage rejects; statistical inputs are filtered to the decision cutoff | Two full synthetic sessions. Qualify cohort and point-in-time membership; implement daily momentum features, weekly schedule, ranking and holding-period tests. |
| E8 dynamic allocation | Stateful target producer through existing Strategy interface | `ScheduledTargets("E8", ...)`: two decisions use only each plan's first action; final NAV1026; changing unused future actions leaves identical economic digest | Poisoned future plan entries cannot create orders; future history request rejects | Supplied finite plans only. Implement signal-decay estimation, dynamic optimizer and paired static-policy research evaluation. |

The independent [account campaign](testing.md#independent-equity-account-qualification) supplies separate manual
ledger evidence. The [matched-account workflow](#matched-economic-counterfactuals) supplies charged cash/passive/
exposure controls. The campaign uses ordinary `NoOpRiskManager` plus explicit aggregate mandates where applicable;
it does not qualify every custom risk manager, optimiser, provider dataset or instrument type. E7 demonstrates the
scheduled target seam at two fixture dates, not a fitted weekly momentum study. E8 demonstrates first-action/state
consumption, not a receding-horizon solver.

Actual local campaign output is `artifacts/qualification/equity_programme_extension_evidence.json`; independent
account output is `artifacts/qualification/independent_account_qualification.json`. Both are reproducible evidence
exports, not live planning trackers. They include source IDs, real run IDs and fresh-process economic identities.
Full-cohort historical/action/borrow suitability remains a per-study gate; fixture completeness cannot satisfy it.

## Resolved application invocation

Saved Console definitions and validated Research specifications resolve their own admitted strategy/risk objects,
then call `trader.backtest.invocation.execute_resolved_backtest` with a frozen `ResolvedBacktest`. This core boundary
owns runner construction, exact policy propagation and invocation. It accepts the retained snapshot, corporate-action,
financing, recorded-open, basket, terminal and short-borrow policies already supported by the engine; it grants no
research approval and performs no catalogue loading. Application receipt persistence stays with its caller.

Construction errors remain ordinary failures. `BacktestExecutionInterrupted` means execution began without a
trustworthy returned result; workers must reconcile possible durable effects rather than automatically replay.
`tests/trader/backtest/test_resolved_invocation.py` verifies the funded account through this path against direct replay
and an independent 1018 terminal-NAV expectation, plus the failure-phase distinction. Direct Python `BacktestRunner`
composition remains supported; the ordinary tutorial does not require application admission machinery.

## Follow a backtest while it runs

`BacktestRunner.run()` now emits the common structured narrative to stderr by default. `TRADER_LOG_LEVEL`
(default INFO) and `TRADER_LOG_FORMAT` (default human, optional json) configure its default sink. An application may
instead pass `runtime_logger=RuntimeLogger(...)`. The injected backtest example passes explicit YAML `logging.level`
and `logging.format` ahead of the environment. `logging.persist` still controls evidence, not console verbosity.

Read the events in causal order:

1. `backtest.started`, `backtest.assumptions` and `backtest.prepared` identify the historical window, costs and scope.
2. `strategy.proposed` reports a real candidate; `risk.approved`, `risk.transformed` and `risk.rejected` report each
   ordered manager's actual input/output quantity and public reason code.
3. `execution.pending` and `execution.eligible` distinguish decision time from the later recorded-open boundary.
   Pending is tentative local broker state; response admission can still fail and restore that queue.
4. `execution.filled`, `execution.rejected` or `execution.cancelled` describe accepted recorded-open outcomes;
   inspect `persistence_state` to distinguish synchronous commitment from buffered admission.
   Fills include adjusted/raw price, fees/slippage and resulting cash/position count. Basket legs publish only after
   the outer transition is accepted; `execution.basket_committed` is retained for synchronous commitment, while
   `execution.basket_admitted` describes buffered admission and carries accepted/committed stream sequences.
5. `backtest.progress` reports completed cycles and no-trade counts at most once per five seconds plus a final update.
   Performance, benchmark, relative metrics and portfolio summaries retain the earlier useful summary information.

Immediate-close simulation reports `execution.fill_recorded` after its complete response/account transition is
accepted, with explicit persistence state. `account.recorded` reports snapshot submission inside that scope and does
not itself certify queue admission or commitment. A failed enclosing scope can discard that tentative submission. Historical timestamps are fields; envelope timestamps are wall time. `operation_id`,
`run_id`, `cycle_id` and `order_id` connect the stages. Universe decisions retain one cycle identity across legs.

For a bounded diagnosis, combine DEBUG with `log_cycle_details=True` to see individual decision starts/completions,
readiness and final positions. Admitted custom strategy numeric diagnostics appear as `strategy.diagnostic` events;
no-order outcomes never invent a reason. Non-public reason/name prose is replaced by `reason_unavailable`;
non-finite summary metrics are null with `nonfinite_metrics_omitted`, without changing retained numerical results.
Unchanged runtime/module warnings remain visible while their owning backend migrations proceed.

A caller can construct the sink below and pass it to `runner.run(runtime_logger=sink, log_cycle_details=True)`.
The actual run path is verified by `tests/trader/backtest/test_runtime_diagnostics.py`.

<!-- verified: doctest -->
```pycon
>>> import io
>>> from trader_logging import RuntimeLogger, LogConfig
>>> stream = io.StringIO()
>>> sink = RuntimeLogger("research.backtest", LogConfig("DEBUG", "json"), stream)
>>> sink.failure_count
0
```

Diagnostics do not control orders or replace retained evidence. A broken output sink cannot fail the backtest.
Per-run ContextVars replace process-global logger-level suppression, so concurrent runs keep independent correlation
and verbosity. The [research-service narrative](../../trader_research/docs/experiments.md#runtime-research-narrative)
adds preparation, persistence, reuse and reopen events using the same operation identity and sink. Managed-worker
lifecycle and bounded waiting are described in the research reference; waiting is not proof of useful computation.

## Elapsed time and reproducible results

`BacktestRunner.run` starts a `perf_counter` stopwatch before replay setup and samples it after accounting,
summary calculation, completion persistence and owned resource cleanup. Empty results report actual elapsed work; exceptions report elapsed seconds in `backtest.failed`.
The success log and serialized result use the same `duration_seconds`. Clock adjustments and injected historical
start timestamps cannot inflate or reverse that duration. Market clocks, deterministic IDs and economic timestamps
are unchanged. This runner duration excludes the caller's subsequent export, external persistence and fresh-process
readback; the [performance campaign](testing.md#hot-path-performance-and-equivalence) measures those separately.

The maintained signal path evaluates each finite bar window once and persists the returned observations. It retains
window-seeded SMA/EMA/RSI and other indicator mathematics; it introduces no shared state, lifetime EMA accumulator,
concurrency or buffered writes. See the [signal interface](../../trader_standard/docs/tutorial.md#evaluate-a-signal-once).


The optional `BacktestRunner(control=ControlState(replay=True, halted=...))` input supplies replay-local host control;
otherwise every run starts locally unhalted. Global paper authority is rejected. Local halt prevents new admission,
not settlement of already-pending simulated orders, and is distinct from research job cancellation. This gives
repeated E1–E8 trials independent control without granting researcher workers operator authority.

## Deferred evidence and successful results

The accepted [durability contract](event_store.md#asynchronous-durability-contract) is now implemented for
fresh `BacktestRunner` replays with `BufferedEventStore`. The default synchronous store remains available. The runner
owns bounded `ReplayRetention` facts and the existing risk history; a normal cycle no longer flushes the writer at
entry. Strategy decisions see the working portfolio and pending exposure, even while independent SQL readers still
see an earlier committed prefix. No strategy callback or broker invocation executes inside an evidence group.

Immediate response/fill/complete-account writes enter one group. Recorded-open fills, complete baskets, actions,
cash/borrow charges and terminal liquidation each retain their entire transition. Failed admission restores tentative
account/history/retention facts; delayed broker acknowledgements also restore their local pending intents. Once
admitted, a later writer failure invalidates the attempt rather than rolling the simulation back to a durable prefix.

Run-local policy identities, contiguous accrual cursors, current-clock action/decision identities and outstanding
basket plans replace queries of lagging writes. Identity capacity uses `risk_history_limits.active_capacity`; old plan
payloads are discarded once no pending basket needs them. This is bounded working state, not arbitrary Python strategy
resume. Every SQL-backed replay rejects an already-existing run ID before changing its lifecycle. A failed/interrupted attempt
requires a fresh run of pinned inputs under a new identity.

Before simulation, the started session is flushed. After simulation, all evidence is drained before final SQL
accounting reads and result construction. Only then is the successful session marker written and flushed. The runner
returns and emits `backtest.completed` only after those barriers; an owned store is closed before return. Failure
attempts to retain a failed marker through the same writer. If that is impossible, the attempt remains incomplete and
`backtest.failure_not_persisted` explains the missing confirmation. The original failure propagates.

For E1–E8 this shortens the decision→backtest→inspect loop without removing its audit trail. Compute reaching 100%
is still simulation progress, not permission to consume a research artifact. `persistence_state=admitted` and
`stream_id`, `accepted_sequence`, `committed_sequence` distinguish working outcomes from durability in execution logs.
Complete baskets use `execution.basket_admitted` with buffering; synchronous `execution.basket_committed` remains.
Existing signal, risk, fill and account diagnostics remain available. External broker execution keeps its own policy.

The [qualification protocol and measured evidence](testing.md#asynchronous-replay-development-qualification) cover
actual PostgreSQL and exact economic/evidence comparison. A returned SQL-backed result now carries
`BacktestCompletion`: run identity, retention mode, stream identity, exclusive `after_sequence` and inclusive
`required_sequence`. The required sequence covers all replay evidence before final accounting. The later success
record and its completion metadata must also commit before return. `runs.config_snapshot.evidence_binding` is retained
before replay; `evidence_completion` is retained with final status. Synchronous SQL retention has no stream sequence.
Replay and completion verification require an idle autocommit PostgreSQL connection: an enclosing caller transaction
cannot establish committed success by reading its own uncommitted writes.
Empty/non-SQL results carry no completion receipt and cannot be published as a durable successful research run.

`backtest.progress` preserves `processed` and adds `computed_cycles`, `phase` (`computing`, `draining`, `committed`),
accepted/committed **group sequences**, pending groups/bytes, oldest age, writer state/reason and cumulative admission/
barrier wait. Group counts are not cycle counts. Facts are sampled only when the existing five-second log budget emits,
plus the explicit drain/commit boundaries. The lease callback remains a computation callback. Core duration includes
final evidence drain, lifecycle commitment and owned-store shutdown; research operation duration also includes artifact
publication. An external store remains caller-owned.

Use `load_backtest_completion(store, run_id)` to validate success and the required prefix; use
`require_backtest_completion(store, run_id, result.completion)` before publishing derived evidence. The PostgreSQL
`read_backtest_persistence(store, run_id)` inspector reads status, binding, completion and the durable stream watermark
in one statement snapshot without flushing. It reports no invented accepted/computed counts after process loss.
A stream range is conservative when a writer serves multiple runs: it can include other runs' groups.

Research publication and reuse verify the core receipt. Core metrics publication does the same before the Console
worker can finish. Daily account and matched-comparison publication use synchronous transaction barriers even with
a buffered store. A failed artifact save can leave complete core evidence without a research result; reuse cannot
rerun that identity automatically. A deadline can leave a late commit uncertain: inspect the retained status/prefix,
never infer rollback from the missing acknowledgment. No mid-run strategy resume or full release-scale performance
qualification is implied. These boundaries are exercised by `tests/trader/backtest/test_completion_postgres.py` and
`tests/cross_package/workflows/test_python_research_journey_postgres.py`.

## Gathered admission policy

`reservation_policy` on `BacktestRunner` and `ResolvedBacktest` selects the explicit independent-order capacity
contract. The default preserves the historical unconstrained cash/unborrowed-short research convention and names it
in evidence. Supplying funded, finite-credit or conditional-short policy never falls back to that convention on
failure. Policy values contribute to `BacktestReviewScope.scope_fingerprint`; economically different admission
assumptions therefore cannot masquerade as the same comparison scope.

Every decision gathers completely before risk. Final approvals reserve against earlier approvals, while manager
positions remain immutable actual holdings. Required computation or malformed manager output submits no prefix.
Actual delayed fill prices are checked again, including whole complete-basket final accounts. Existing financed,
conditional-short and mandate checks remain in force. See [the executable admission example](usage.md#select-account-admission-explicitly)
and [the canonical contract](strategy_and_risk.md#gathered-strategy-admission-in-actual-replay).

The retained research specification API also accepts this policy through its top-level `reservation_policy` argument,
then supplies the same core value through `ResolvedBacktest`. See the [research account-policy journey](../../trader_research/docs/tutorial.md#choose-and-observe-account-admission-policy)
for actual managed Python/PostgreSQL funded and finite-credit trials. The research boundary explicitly rejects conditional
short financing until its required inputs can be retained; core borrowing and financing composition remain available.

The coordinator reuses one async loop across replay decisions, preserving custom async strategy overrides, stateful
strategy order, scope scheduling and immediate/delayed fills. It caches only stable strategy identities, risk
composition and execution-plan settings; symbol subsets, cutoff readers, marks, account/history and logging context
remain per-cycle values. It does not change persistence batching, delayed-broker queues, reservation policy, snapshot
cadence or managed Python transport. See [coordinator ownership](execution.md#coordinator-ownership-and-complete-compute)
and [bounded qualification](testing.md#cycle-coordinator-qualification).


The [integrated research release qualification](testing.md#integrated-research-release-qualification) compares full completion against the original synchronous runtime. It checks financial results exactly while authenticating new account-policy, risk-identity and durability evidence separately. A buffered speed claim includes final drain and fresh-process readback; enqueue speed alone is insufficient. Current development evidence shows about 30% lower full runtime for 100,000 order-heavy decisions and 40% for admitted Python, with exact compared economics. See [indicative integrated results](testing.md#indicative-integrated-development-evidence). Full release qualification is deferred.

Before each decision, refreshed cash/holdings and marks use the validated account-refresh transition.
Completed reservations are retained unchanged for lifecycle evidence and duplicate handling without being
revalidated every cycle. No retention limit, risk policy, fill economics or diagnostic cadence changes.
