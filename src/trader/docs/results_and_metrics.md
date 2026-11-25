# Results And Metrics

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A completed replay can report a nonzero return with no closed trades. For example, if the account still holds an asset whose mark has risen, its equity has increased, while there is no closing fill from which to calculate realised profit. Start with the question you are trying to answer before choosing a result field.

## Component responsibilities

Core assembles the strategy equity curve from account observations, calculates a separate frictionless buy-and-hold benchmark, and builds the `BacktestResult`. JSON and the API serializer carry the result, while the equity-curve and trades CSVs let you examine its constituents. Runtime metrics snapshots also record backtest and live-service observations.

To assess a replay, start with its fill ledger, opening and closing account values, and declared assumptions. To compare published runs in the Console, follow their [experiment memberships](event_store.md#when-a-run-belongs-to-an-experiment) and check that their scopes are comparable. Historical research commands also used stored run IDs to bundle outputs, compare results, produce recommendations and assemble dry-run paper-promotion packets linked to both recommendation and run IDs. Those records describe subsequent research decisions.

## Backtest operation

Backtest outputs are centered on `BacktestResult`. `duration_seconds` is measured with a monotonic stopwatch,
including replay setup, accounting and summary calculation. It is not `finished_at - started_at`: callers may inject
a historical `started_at` for reproducible run identity. Empty results retain their existing timestamp convention
and report actual elapsed work. JSON/CSV/API serialization preserves this measured duration without recomputing it.
Historical fill and equity timestamps retain their economic meaning; this timing correction does not change returns.

Included result fields:

- assumptions
- warnings
- positions
- strategy performance metrics
- benchmark performance metrics
- relative metrics
- equity curve
- benchmark curve
- trade records
- realized PnL
- total fees
- total slippage

## Accounting definitions

The result separates execution events from completed trading outcomes.

- A **fill** is one broker execution event. `total_fees`, `total_slippage` and the exported trade rows count and
  describe fills.
- A **closed trade** is the quantity reduced or closed by a fill against an existing position. A fill that opens or
  adds to a position has `realized_pnl = null`; a partial close, full close or reversal records the P&L for the
  quantity that was closed.
- **Realized P&L** is the sum of those closed-quantity outcomes. The calculation uses the execution-adjusted fill
  price and allocates the fill fee to the closed quantity. Open-position mark-to-market P&L is excluded.
- **Hit rate** is profitable closed trades divided by closed trades. **Profit factor** is gross winning P&L divided by
  absolute gross losing P&L. **Expectancy** is the average closed-trade P&L. These metrics are unavailable when no
  position quantity has closed; a fill count must not be presented as a trade count.
- **Total return** uses the marked account equity curve, so it includes open and unrealized P&L, fees and slippage.

The benchmark is a frictionless equal-weight buy-and-hold account. It allocates the configured initial cash across
symbols using each symbol's first eligible replay price, then marks those holdings at the replay valuation timestamps.
It is independent of strategy fills, pending orders and execution costs. A matched-cost or matched-delay comparison
uses the dedicated matched-account workflow.

The Console run-review projection reads these persisted metrics from the latest `metrics_snapshots` document. Its
`realized_pnl` is the run-level sum of closed-quantity outcomes, while `strategy_trade_count` and `strategy_hit_rate`
refer to closed trades. The per-fill `backtest_trades.realized_pnl` column remains null for fills that only open or add
to a position, so a fill count must not be substituted for the closed-trade count in review screens.

Export helpers:

Call `serialize_backtest_result(result)` for a plain-data payload. Use `export_backtest_result_json`,
`export_backtest_equity_curve_csv`, and `export_backtest_trades_csv` with a result and destination path for reviewable
files.

Canonical research results are stored as Postgres `research_artifacts` with typed backtest, optimization, tracking,
Evaluation, and Adversarial projections. MCP returns `research://postgres/...` refs; a filesystem path is not canonical
research identity or authority.

Reproducible sample output:

<!-- verified: integration:postgres tests/trader/backtest/test_backtest.py tests/trader/runtime/test_runtime_metrics.py -->
```bash
uv run python examples/run_reproducible_backtest.py
```

Exports:

- `artifacts/reproducible_backtest/result.json`
- `artifacts/reproducible_backtest/equity_curve.csv`
- `artifacts/reproducible_backtest/trades.csv`

## Live operation

Live service metrics are optional and controlled by the metrics config. When enabled, the service writes JSON payloads
to `metrics_snapshots`.

Metrics snapshots are review artifacts. They do not replace the durable order/fill/position audit trail.

## Configurability

Metrics config:

<!-- verified: config -->
```yaml
metrics:
  enable_snapshots: true
  interval_seconds: 30
  window_seconds: null
```

Backtest logging/export behavior is wrapper-owned. The reproducible example writes exports under
`artifacts/reproducible_backtest/` by default and accepts `--output-dir`.

The API/UI backtest path uses the shared serializer, but its request shape does not expose the complete backtest
assumptions surface yet. Wrapper-driven backtests remain the primary research path.

Backtest result payloads include enough context to review:

- assumptions used for execution modeling
- run and provenance fields when produced by the research workflow
- warnings from data/execution fallback
- per-trade prices, fees, slippage, and realized PnL
- portfolio state and performance metrics
- benchmark comparison

Persisted metrics snapshots include:

- timestamp
- `run_id`
- optional `session_id`
- optional `cycle_id`
- JSON payload

For legal or operational review, metrics should be used together with raw event tables. The result payload is a
summary; `order_events`, `fill_events`, and `position_snapshots` are the detailed audit trail.

JSON/CSV exports are simple local files. Metrics snapshots are schema-less JSON payloads in Postgres. Serialization is
shared between API and wrapper export paths, which keeps result shape consistent without building a separate warehouse
model yet.

Canonical comparison and optimization result tools resolve immutable Postgres refs and preserve mismatched-scope
warnings, complete trial ledgers, and selected-specification lineage. Evaluation and Adversarial reports remain
independent interpretations rather than recommendation or promotion mutations.

Backtest metrics are computed from the strategy equity curve and the frictionless buy-and-hold benchmark. Realized PnL
and trade stats use adjusted fill prices and fees. Live metrics are operational observations, not independent
reconciliation against a broker statement.

## Current limits

- No warehouse table model for normalized performance metrics.
- No distributed artifact store beyond the configured Postgres authority.
- Benchmark remains costless.
- Metrics are only as accurate as stored market data and modeled execution assumptions.
- Runs without the explicit funded terminal policy still begin their legacy curve after the first cycle. Use the
  funded boundary and daily account producer below for programme capital/return evidence.
- Current observation-interval annualisation and zero-risk-free-rate Sharpe are not the programme's common daily
  funded-account evidence. The explicit daily series below supplies account observations; it does not automatically
  replace event-time summary statistics or their annualisation.
- The frictionless benchmark does not establish a passive comparison with matched execution timing, costs, exposure
  and account conventions. Research inference must use compatible observations, not merely two exported curves.

## Retained cash economics

Financed replay includes posted interest/financing in account cash and therefore its equity observations.
`review_scope.cash_financing_policy` retains the explicit source/rate schedule, coverage and conventions; it also
changes comparison identity. `cash_accrual_events` separately records signed cash changes, principal before/after,
interval and policy identity. Interest is not a broker commission or a trade's realised price P&L, so do not fold it
into `total_fees` or interpret trade P&L alone as the full account return. UTC midnight observations cover idle days,
while the producer below supplies programme session-calendar observations; cash-rate-adjusted Sharpe remains a separate research calculation.

The default frictionless benchmark is present for recorded-open runs and remains independent of the strategy broker.
It is an equal-weight buy-and-hold account initialized from the first eligible price for each configured symbol and
marked at the replay valuation timestamps. It excludes strategy fees, slippage, pending orders and financing. The
result is suitable for a passive reference, while matched execution timing, costs, exposure and account conventions
require `run_matched_accounts`. Funded-capital denominators, terminal liquidation, stock borrow/collateral and
external-cash-flow adjustment are not established by accrual alone. A rate source reference is evidence of the
caller's declared input, not proof that a historical borrowing rate was available to this account.

## Funded return denominator and terminal costs

With an explicit `TerminalPositionPolicy`, the first curve observation is pre-entry account NAV. A 1000 cash account
buying and later selling at the same price with a 2 fee each way ends at 996 and returns -0.4%, not -0.2% or zero.
When entry happens at the first decision clock, the curve retains the funded point before the post-entry point at
that same timestamp. Consumers must preserve this ordering and use the funded boundary as the initial denominator.
Session-aligned daily evidence is published under the separate contract below; event-time volatility is not qualified as daily volatility.

The final curve includes the actual closing costs for declared liquidation; retained/missing-exit outcomes leave
actual positions intact and are explicitly recorded in `backtest_account_boundaries`. A previously flat account
pays no terminal fee. Failed exits do not produce a successful liquidated result. Review scope includes the terminal
policy, so retained-position and liquidated runs are not silently treated as comparable. Initial positions contribute
marked capital, not their historical purchase cost. No external cash-flow/subscription/redemption model is implied.

## Common exchange-session account observations

The event-time curve answers what the account was worth at successive events. For a daily series, two runs need observations at comparable times, even when their strategies made decisions at different times. This is a second calculation with its own retained inputs.

`trader.backtest.accounts.publish_daily_account_series` derives durable account evidence after a successful funded
replay. Supply the run ID, its exact retained raw `EquitySnapshot`, a complete `ExchangeCalendar` and
`DailyAccountPolicy(local_clock, max_mark_age, external_flows="none")`. The run must retain funded/terminal boundaries
and a cash-financing policy; explicit zero rates are valid, absent rates are not silently zero. The producer supports long-only holdings with signed cash and conditional short holdings under the exact charged-
boundary requirements below. External subscriptions/redemptions are unsupported and must be declared absent.

Each calendar session is observed at the same New York wall clock. Holidays produce no session row. If an early
close places that clock outside the session, retain an excluded row rather than move its clock. For each held security,
select the latest completed raw bar available by that timestamp. The declared maximum age controls stale marks;
zero-activity latest bars, missing marks and marks predating an effective account action are excluded without falling
back to an older favorable bar. Every accepted mark retains price, quantity, availability and age.

Read the latest complete snapshot for that **run** at/before the observation, then extend signed cash using its
retained rate schedule to that exact clock. All fills/actions/cash changes already appear in complete snapshots;
this projection posts no new charge and changes no account. Retain the snapshot ID/time and interpolated cash
accrual separately. NAV is signed cash plus raw marked holdings. Negative cash reduces NAV; it is not additional
funding. This makes weekend/holiday and DST elapsed-time interest explicit.

Net simple return is `NAV_t / NAV_previous - 1` only between adjacent eligible observations with a positive prior
NAV. An excluded session breaks adjacency; the next valid NAV must not masquerade as a one-day return across the
gap. The initial denominator is independently retained funded NAV before entry costs. The first partial interval
is labelled `inception`; a replay end after the last daily clock is a separate `terminal_stub`, which retains final
exit costs without assigning them to an earlier daily observation. Cumulative return continues to reference original
funded NAV. Do not mix inception/terminal stubs with `daily` rows when estimating daily statistics.

`daily_account_series` retains the full calendar, source/series identities, rate policy, account boundaries, marks,
returns and exclusions. `load_daily_account_series` validates content identity when reopening it. Repeating the same
publication reuses its identity; changing a clock or stale-mark policy creates a distinct series. This is account
observation evidence for funded E1–E8. E3 descriptive event returns are a different observation type. This service
does not overwrite legacy event-time summary statistics or qualify a Sharpe estimate, matched benchmark or model.

Direct account/calendar/DST/cost/source/run-scope oracles are in `tests/trader/backtest/test_daily_account_evidence.py`;
fresh-process PostgreSQL evidence is in `tests/trader/backtest/test_daily_account_postgres.py`.

## Conditional short-account evidence

Stock-loan fees are separate from trade commissions and price P&L. Reconcile `borrow_charge_events.borrow_fee`
(positive expense), `cash_accrual_events.amount` (signed interest/financing), split/dividend cash, trade costs and
complete account NAV. Short proceeds and reserved collateral are not contributed capital. Both source-supplied and
assumed availability retain a conditional-research classification; neither establishes historical deployability.

The daily producer accepts short holdings only with retained conditional borrowing policy and an exact charged
account snapshot at the observation clock. If that boundary is missing, retain `short_cash_boundary_missing` and
null NAV/return; never accrue interest on the whole short-sale cash balance as though it were unrestricted. At an
exact boundary, actual cash already includes loan fees and collateral-aware interest. The series retains the complete
loan policy and conditional classification. Non-short holdings continue to use the ordinary bounded cash projection.

## Charged baseline evidence

Matched-account reports retain the actual reference and counterfactual `BacktestResult` streams and daily account
artifacts. The comparison uses identical costs/rates, initial funding, raw source, delay, terminal policy, mandate,
risk composition and per-decision exposure inputs; differing holdings/turnover are the policies' outcomes. Paired
return differences are emitted only for admissible policies and jointly eligible identical intervals. Missing or
infeasible observations do not become zero excess returns. These results establish an economic comparison, not
statistical significance, historical borrow availability or fitted causal controls.

## Completion evidence and publication

SQL-backed `BacktestResult.completion` identifies the required committed replay evidence. It is serialized with the
result and retained with the successful run lifecycle. `persist_backtest_result` rejects a missing, mismatched or
uncommitted receipt and waits for the metrics write before returning. Empty/no-store execution does not establish
durable result evidence. Older records without the receipt are not silently upgraded or rerun by publication.

Daily account series retain the verified completion alongside their source/account/calendar identity. Both daily
series and matched-account comparisons support a buffered store, but return only after their own synchronous
transaction barrier. The result is immediately readable through an independent connection. Their account mathematics,
execution prices, fees and return denominators are unchanged. The publication tests in
`tests/trader/backtest/test_completion_postgres.py` cover these boundaries and independent known-answer NAVs.
