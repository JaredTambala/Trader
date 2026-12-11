# Data Model

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

## Overview

Start with a `run_id`. It identifies a replay or trading run and gives you a common key for the account, decisions and events. Within that run, a `cycle_id` narrows the question to one decision. For example, a rejected target can leave a retained rebalance plan at that key while producing no order or fill. The [plan record](#rebalance-targets-and-contributor-attribution) explains which absence you can interpret.

Four related lifecycle records supply the surrounding context.

- `runs`: backtest and trading run records
- `trading_sessions`: trading-only session records keyed by `session_id`
- `experiments`: published group records keyed by `experiment_id`
- `experiment_runs`: published membership records keyed by `experiment_run_id`, linked to the group by `experiment_id` and to runtime evidence by `run_id`

Most runtime event tables carry both `run_id` and `session_id` so trading activity can be grouped either by the
generic run lifecycle or by a long-lived trading session.

## Core Relationships

```text
runs (run_id PK)
  ├─< run_events.run_id
  ├─< signal_events.run_id
  ├─< indicator_events.run_id
  ├─< order_events.run_id
  ├─< fill_events.run_id
  ├─< position_snapshots.run_id
  └─< metrics_snapshots.run_id

experiments (experiment_id PK)
  └─< experiment_runs.experiment_id
        └─ experiment_runs.run_id → runs.run_id

trading_sessions (session_id PK)
  ├─< run_events.session_id
  ├─< signal_events.session_id
  ├─< indicator_events.session_id
  ├─< order_events.session_id
  ├─< fill_events.session_id
  ├─< position_snapshots.session_id
  └─< metrics_snapshots.session_id
```

## Notes

- `run_events` represents per-cycle execution state and is upserted by `cycle_id`.
- `order_events` is append-only application history for order lifecycle transitions.
- `fill_events` allows multiple rows per `client_order_id` and records effective fill price plus optional raw
  price, fee, and slippage fields.
- Stock bar writes to `stock_bar_events` are idempotent on `(symbol, timeframe, ts, source)`.
- A [named Console execution](event_store.md#when-a-run-belongs-to-an-experiment) publishes its experiment UUID. A standalone replay can be inspected by run ID without a membership row.
- `experiment_runs` stores queryable comparison fields plus JSON parameters, assumptions, provenance, data-quality
  summary, result summary, and artifact path.
- `config_kv` stores operational flags such as the global halt flag, halt reason, and halt update timestamp.
- `paper_operator_commands` stores human-authorized Console requests and their runtime outcome, keyed by scope and
  idempotency key. It is a request/audit ledger, not a broker order table.

For current column definitions and query examples, use [schema.md](schema.md).

## Retained equity inputs

An `EquitySnapshot` owns a normalized, sorted tuple of `BarRecord` observations and explicit `EquitySnapshotSource` provenance. Prices must be positive and finite, volume nonnegative, OHLC consistent, and symbol/timeframe/provider/window membership exact. Duplicate symbol/timestamp rows are rejected. The declared security mapping supports up to 64 securities; it is an observed identity mapping, not a point-in-time universe claim. Capture identity binds provenance and observations.

## Session observations

`ExchangeCalendar` records an explicit complete calendar range and immutable `ExchangeSession` boundaries. `SessionObservationGrid` binds it to an equity capture and contains `SessionObservation` values: symbol, local date, UTC interval boundaries/availability, normal-session and partial-interval flags, exact missing-minute timestamps and nullable OHLCV. Missing constituents make all OHLCV fields unavailable. Grid identity hashes both observations and calendar/source evidence.

## Corporate-action evidence and statistical index

`CorporateActionEvidence` contains immutable source/version, effective coverage, stable security IDs and typed `EquityCorporateAction` records. Split values mean new shares per old share; dividend values mean cash per share after a same-instant split. The derived series pins capture/grid/action identities and carries raw close, statistical index, interval total return, share multiplier, cash per initial share and applied action IDs. The initial observation is a base level with no interval return; prior actions are not applied twice to its already observed price.

## Candidate equity quality evidence

`EquityQualityPolicy` pins decision clock, trailing-history requirement, age threshold, normal-session requirement and zero-volume policy. Assessment outputs retain candidate-input identity, declared source/calendar/policy, per-session counts and row-level findings, and separate retrospective sample versus completed-window data-readiness exclusions. Candidate quality identity is not an accepted replay snapshot ID. Strict retention remains responsible for rejecting malformed bars.

## Runtime information clocks

`BarTiming` retains aware UTC `interval_start < interval_end <= available_at` on normalized replay `Bar` values and
in-memory market events; `ts` remains the original source label. These clocks are included in the replay data identity.
Retained snapshot rows plus their source convention reconstruct the same clocks after restart. Explicit timing can
represent delayed arrival for an injected runtime input; it is not evidence of historical provider delay by itself.
Mutable ingestion tables still store interval-start labels. Their event writer rejects nonstandard explicit timing
rather than silently discarding it; use retained replay inputs for end-labelled data. No new bar-table columns are
introduced by this change. Exchange-calendar session observations keep their separate persisted grid representation.

## Account action and complete snapshot identities

`EquityAccountActions` binds effective-date action evidence to an exact raw capture, stable security-to-symbol mapping
and explicit effective-time distribution cash policy. Statistical total-return series remain modelling observations;
`account_action_events` records signed share, cost-basis and cash transitions without adding fictitious trades.
`portfolio_snapshots` identifies a complete resulting account, counts its holdings and orders same-time writes using a
database sequence. Position rows carry this snapshot ID. Recovery joins one group, including cash-only state, and
rejects unidentified legacy history or incomplete membership. See [Schema](schema.md) and
[Broker and Portfolio](broker_and_portfolio.md) for persistence and supported action conventions.

## Typed signal evidence

`Signal.evaluate(bars)` returns one `SignalEvaluation(value, observations)`; its observation tuple contains only
`IndicatorObservation` objects computed from the same series as the scalar. Maintained signals declare display pane,
scale group, unit and series kind in each observation's payload; names are identifiers, not chart-type heuristics.
SMA stretch is a dimensionless ratio on a secondary pane, while its accompanying SMA remains a price series.
The event writer rejects tuple observations before any write. Custom observations without display metadata are
retained with explicit unknown display semantics. Existing persisted payloads remain readable; no historical
indicator rows are rewritten. Numeric signal calculations and event/series identities are unchanged.

## Rebalance targets and contributor attribution

`TargetContribution` identifies an idea, stable security, absolute signed share target and optional source reference.
`RebalancePlan` records a decision cutoff, named netting policy, canonically ordered security targets/current holdings/
deltas and desired/contributed/netted exposure per idea. Its content ID is independent of input order. It retains
pending-order blockers and zero targets, so absence of an order does not erase the decision. Persisted identity is
scoped by `(run_id, cycle_id)`; the content ID may be shared by identical plans in different runs. Each derived order
links back through its existing decision-evidence field. Target attribution must not be presented as realised P&L.

The `rebalance_plans.plan` JSON includes nullable `mandate_assessment`. A supplied mandate retains complete limits,
point-in-time price/sector/beta inputs, cost reserve, source identity, calculated measures and explicit rejection
codes. Rejected plans remain inspectable even when they produce no order. The requested book, applied target-risk policy, sparse share replacements and final assessment enter plan identity. Reopening the decision reconstructs the permitted holdings and the order delta from actual holdings.

Target intent (`rebalance_plans`) and actual complete-basket outcome (`rebalance_executions`) are distinct records.
The latter binds the real execution clock/prices/costs and assessed final account; rejected outcomes contain no
fills. The rebalance execution policy participates in review-scope identity so independent-leg and complete-basket
runs are not silently treated as equivalent.

For a rejected target, follow the host's handoff. The strategy constructs a plan, the host takes it from the adapter, and the cycle's evidence writer records it under the run and cycle. Its presence tells you what the strategy considered. The [schema](schema.md#retained-rebalance-plans) identifies the fields to inspect and distinguishes rejection before risk, risk rejection and an actual broker outcome.

## Cash rate and charge semantics

`CashRatePoint` keeps annual credit/debit rates separate from effective and available timestamps and a source ref.
`CashFinancingPolicy` names covered bounds, effective-annual ACT/365 compounding and immediate settlement.
`CashAccrual` contains the interval, cash principal, final balance, signed amount and interest/financing kind.
Rate changes split accrual; absent coverage is an error. The state is posted into the existing complete cash/holdings
account rather than a parallel model portfolio. Short-sale cash treatment remains separately gated.

## Funded capital and daily account observations

Funded replay boundaries are separate from trade P&L: `backtest_account_boundaries` identifies capital before entry
and the actual terminal policy outcome. Complete account snapshots still own restart holdings/cash; boundary evidence
owns the denominator and declared handling. Terminal policy also participates in backtest review-scope identity.

Daily account evidence is distinct from the event-time equity curve and descriptive event labels. A series retains
original funded capital, actual terminal outcome, source capture, calendar/rate/mark/flow conventions, complete
account snapshot references, accepted marks, excluded sessions, adjacent net returns and separately labelled partial
periods. Missing marks produce null NAV/returns rather than fabricated zero observations.

## Conditional short accounts

Conditional short accounts keep trading cash in the ordinary portfolio while explicitly retaining a collateral
reserve and stock-loan expense ledger. Reserve is not an external cash flow or separate capital contribution. Daily
short evidence requires an exact charged snapshot and preserves the loan policy's conditional-research classification.

## Matched economic comparisons

Matched economic comparisons retain actual counterfactual execution/account streams in `matched_account_comparisons`.
The identity covers every policy result, daily observation, scope constraint and pairing. Runtime ledgers remain the
underlying execution authority; the comparison is immutable derived evidence, not a replacement account state.

## Ordered evidence identities

A writer lifetime has a unique stream and owner identity. Each accepted whole group receives a contiguous positive
sequence. `evidence_streams` stores ownership and the confirmed durable prefix; `evidence_groups` stores each group's
canonical content digest and operation count. Both change in the same transaction as the domain rows. These identities
support exact retry after an ambiguous acknowledgment without changing order/fill/account semantics.

A `GroupTicket` acknowledges admission to the writer. A `CommitReceipt` confirms the committed prefix. A stream can serve multiple run lifecycles, so a watermark by itself cannot identify the completed work of this run. Replay binds the run to its writer and records its required prefix and final lifecycle status. Use `read_backtest_persistence(store, run_id)` to inspect a partial run and `require_backtest_completion` to establish the publication precondition for a successful result. The [run-bound contract](event_store.md#run-bound-completion-receipts) gives the ordering. Domain run and cycle IDs remain the event lineage. A commit receipt supplies neither a broker guarantee nor a restart checkpoint for Python strategy state.
