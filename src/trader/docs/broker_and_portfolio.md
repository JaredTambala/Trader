# Broker, Execution, And Portfolio

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

An approved order is a commitment. A fill is an account change. To see the difference, follow a funded buy with 1,000 cash and an accepted commitment of 700. Before execution, cash is still 1,000, while only 300 is available for another order. When the broker confirms a fill worth 200, cash falls to 800 and the remaining commitment falls to 500. Spendable cash is still 300, assuming no fees. In this example the broker confirms cancellation, releasing the remaining 500. Confirmed expiry or rejection also releases the unfilled commitment. A further fill consumes capacity by changing the actual account. An uncertain outcome keeps the outstanding amount reserved. The [account commitment examples](#reservation-account-arithmetic) also follow fees and short collateral.

## Component responsibilities

`trader.broker` turns order requests into internal, no-op or Alpaca paper responses and normalises their statuses. Deterministic IDs tie the request to later updates. `trader.portfolio` updates cash and positions from confirmed executions. In a backtest, the internal broker supplies those fills under declared price, fee and latency rules. In a paper service, startup and periodic reconciliation align local open orders and account state with the external broker. The service can refresh portfolio truth from that broker when configured.

These are different sources of evidence. The simulator demonstrates the declared bar-based model. Paper execution gives evidence about the paper account. Conditional financing and borrowing also require explicit inputs before their costs can be interpreted.

## Backtest operation

Backtests always use a deterministic `InternalPaperBroker` constructed by `BacktestRunner`, even if the base YAML says
`broker.type: alpaca`.

Backtest fill model:

- Defaults preserve historical behavior: full fills, zero fees, zero slippage, no effective latency.
- `raw_fill_price` is the submitted order's unadjusted price reference, normally the bar close in the standard path.
- `fill_price` is the adjusted accounting price after slippage.
- Buy slippage: `adjusted_price = raw_price * (1 + bps / 10000)`.
- Sell slippage: `adjusted_price = raw_price * (1 - bps / 10000)`.
- Slippage amount: `abs(adjusted_price - raw_price) * fill_qty`.
- Fee amount: `max(minimum_fee, fixed_per_order + abs(fill_qty * adjusted_price) * bps / 10000)`.
- The internal broker shell owns clocks, random draws, optional latency sleeps, logging, and response IDs; normalized
  requests, fee math, and fill/rejection response construction are pure value-object helpers.

Portfolio snapshots use `Portfolio.snapshot` or the explicit `PortfolioSnapshotState` builder, retaining cash and
run/cycle lineage. There is no separate helper that silently supplies zero cash.

Portfolio accounting:

- Buys reduce cash by notional plus fees.
- Sells increase cash by proceeds minus fees.
- Average prices update across multiple buys.
- Realized PnL uses adjusted fill prices and fees.
- The legacy price-only benchmark remains frictionless. Matched benchmark accounts use the declared execution, fee,
  financing and terminal-position policies, making their net performance comparable with the strategy account.
- The accounting decision logic lives in pure portfolio state-transition helpers; the mutable `Portfolio` object is the
  imperative shell that applies those returned values and handles logging/persistence.

Nonzero timestamp-only backtest latency is rejected. Select an explicit recorded-open policy to measure later prices.
Without that policy the internal simulation uses the submitted completed-close reference with no execution delay.

Backtest fills are written with enough fields to reconstruct modeled execution: `raw_fill_price`, `fill_price`,
`slippage_amount`, and `fee_amount`. The accounting is deterministic and cost-aware, but it remains bar-based rather
than exchange-microstructure simulation.

## Live operation

Live paper trading uses the broker selected by the wrapper/config. Alpaca-backed operation is the main live path.

Live broker flow:

1. Risk-approved orders are submitted to the broker adapter.
2. Broker-specific statuses are normalized into canonical states.
3. `order_events` records lifecycle transitions.
4. `fill_events` records observed fills.
5. The recovered Alpaca service applies confirmed cumulative execution deltas to its account owner.
6. Complete account snapshots retain resulting cash and holdings atomically with each fill.

Startup recovery:

- External `resume` establishes a bounded, account-scoped actual balance/history/reservation baseline; unresolved local orders block rather than becoming guessed cancellations.
- `fail_closed` aborts if any active obligations remain after resolution; both modes block unresolved broker outcomes.
- `run_order_recovery.py clean-start` closes local open order records only and does not cancel broker orders.
- `run_operator.py CONFIG reconcile` runs resume-style reconciliation from the unified operator CLI.
- `TraderService` repeats scoped bounded recovery at configured `trader_service.order_reconciliation_interval_seconds` boundaries and for human-requested reconciliation; failure stops dispatch.

Broker-backed live portfolio truth:

- Scoped recovery establishes broker-authoritative cash, positions and commitments; confirmed execution events
  advance that account between reconciliation boundaries.
- Local snapshots are audit records and runtime context, not the source of current broker truth.
- Positions outside the configured universe cause startup failure.
- Both portfolio-source settings use the recovered account in an Alpaca service, without cycle-entry or per-fill
  broad balance reads. Direct external cycles require that recovered execution owner and its scoped history.
- Metrics sampling defaults to local snapshots to avoid duplicate broker account reads.

Live order history is append-only. Broker responses are normalized into local `order_events`; observed fills are
recorded in `fill_events`; refreshed cash and holdings are recorded in `position_snapshots`. Reconciliation appends new
order/fill facts; it never edits or deletes prior lifecycle records. Alpaca paper state is the best available live
account truth in this system, but paper fills are not proof of live venue fill quality.

Alpaca reconciliation builds order/fill event records through immutable payload helpers before writing to the event
store. The broker adapter shell owns provider calls, event IDs, fallback timestamps, logging, and persistence.
Failed Alpaca submissions are likewise converted into deterministic error response payloads before the cycle persists
the terminal order event.
Alpaca request-field normalization is also separated from provider request-class construction, so symbol spelling,
quantity coercion, deterministic client-order IDs, time-in-force promotion, order type, and limit-price selection are
deterministic data transforms.

Broker contracts:

- Required capability: `submit_orders`.
- Optional account capability: `get_account`, `get_positions`.
- Optional order lookup capability: `list_orders`, `get_order_by_id`.
- Optional order action capability: `cancel_order`.
- Optional reconciliation capability: `reconcile_orders`.

Canonical broker response fields are `client_order_id`, `status`, `broker_order_id`, `symbol`, `asset_class`, `side`,
`qty`, `order_type`, `created_at`, `fill_qty`, `fill_price`, `fill_ts`, and `rejection_reason`.

## Configurability

Broker config:

<!-- verified: config -->
```yaml
broker:
  type: alpaca
  time_in_force: gtc
  internal:
    reject_probability: 0.0
    fill_delay_ms_mean: 0
    fill_delay_ms_stddev: 0
    fill_qty_fraction_mean: 1.0
    fill_qty_fraction_stddev: 0.0
    rng_seed: null
```

Alpaca config:

<!-- verified: config -->
```yaml
alpaca:
  api_key: ${ALPACA_API_KEY}
  secret_key: ${ALPACA_SECRET_KEY}
  base_url: ${ALPACA_BASE_URL}
  data_base_url: https://data.alpaca.markets
```

Live portfolio config:

<!-- verified: config -->
```yaml
trader_service:
  startup_recovery_mode: resume
  portfolio_source: alpaca
  order_reconciliation_interval_seconds: 60
  initial_cash: 100000
  initial_positions:
    - symbol: SPY
      qty: 0
```

Paper operation must consume a validated human `paper_candidate_admission` reference before a future startup command
constructs a live broker service. The admission record is read-only runtime input: it does not place orders, clear
halts, reconcile brokers, or grant any agent authority. Expiry, revocation, rejected decisions, missing evidence, and
changed evidence versions must fail closed before broker construction.

Backtest execution-cost config:

<!-- verified: config -->
```yaml
backtest:
  assumptions:
    fill_model: full_fill
    latency_ms: 0
    fees:
      fixed_per_order: 0.10
      bps: 0
      minimum_fee: 0.10
    slippage:
      bps: 10
```

`TraderService` keeps one persistent broker instance. Startup, configured periodic reconciliation and human-requested
reconciliation establish broker-authoritative account baselines. Between them, confirmed cumulative execution events
advance the reservation book and mutable portfolio. Accepted intent alone does not change holdings. Useful order/fill
logs remain; the obsolete post-fill REST refresh and its refresh-only logs are removed with that path.

`TraderService.apply_paper_execution_update(order=..., response=...)` accepts a delivered execution update using the
original approved current-session order and normalized broker observation. Cumulative quantity, average price and
optional fees are converted to unseen deltas. Stable execution IDs (or a broker-order/cumulative-economics identity)
deduplicate arrivals; older partial observations cannot reverse newer fills. Confirmed cancellation releases only
unfilled exposure. Pending/unknown states retain exposure and require recovery. Identity retention is bounded;
exhaustion blocks updates until recovery. An account-version change during strategy computation rejects its stale
proposal before submission. The [usage example](usage.md#composition-entry-points) describes the handoff.

This is an explicit adapter entry, not a newly installed broker streaming subscription. Existing periodic reconciliation
remains necessary for updates not delivered to the service. Its cadence/merge policy and durable pre-submit intent
remain separate work. Execution updates and their SQL publication run synchronously on the account owner.

## Current limits

- Broker interactions are synchronous in the cycle path.
- No multi-broker router.
- No order management service separated from the strategy process.
- Paper Alpaca behavior is not a substitute for production venue execution.
- Backtests do not simulate queue position, intrabar liquidity, stochastic slippage, borrow costs, or exchange
  microstructure.
- Signed positions and short-sale cash arithmetic do not establish historical borrow availability, segregated short
  proceeds, margin, financing or cash-interest treatment.
- Raw-price retained equity replay supports explicit split/share adjustments and signed distribution cash at effectiveness.
  Payable-date receivables, tax, settlement lags and dividend reinvestment remain unsupported.
- Shared portfolio state alone does not define targets. Use the explicit target strategy for netting; it does not
  guarantee that all rebalance legs are accepted together. Select the explicit complete-basket policy for whole-book research execution.

## Complete account snapshots and recovery

`PortfolioSnapshot.persist` and `persist_portfolio_snapshot` assign a new snapshot identity, write its position rows,
and publish one `portfolio_snapshots` header last. The header carries cash, position count, correlation IDs and a
monotonic database sequence. Recovery selects one account ordered by `(asof_ts, snapshot_sequence)`, validates its
membership count, and loads cash and holdings together. A later empty account replaces all earlier holdings; a
same-time split/distribution sequence has deterministic ordering. Runtime status uses the same account grouping.

Old rows without snapshot identity remain audit history. They cannot establish a complete account and recovery
raises an actionable error until a new complete snapshot is explicitly published. No rows are guessed into groups.
Broker resynchronization clears both snapshot relations as one transaction before recording broker truth. This is
an existing operator recovery action, not a research-agent permission.

## Equity account actions

`EquityAccountActions.for_snapshot` binds complete action evidence to a retained raw USD capture and requires an
explicit `distribution_cash_timing="effective_at"`. Splits multiply signed shares and divide average cost; cash
dividends credit longs and debit shorts using shares after any same-time split. Cash stays cash. The runner applies
these events before the next eligible decision and waits for a completed post-action raw price; it never values
split-adjusted holdings against a pre-split mark. Actions inside a retained bar require finer input and fail preflight.

`persist_equity_account_action` writes the action journal and resulting complete account snapshot in a synchronous
transaction, then changes memory. Its run/action key prevents double application; conflicting evidence fails.
Filtered stores must retain every journal/snapshot relation. Buffered and nonpersistent stores cannot establish this
atomicity and are rejected. PostgreSQL supports nested snapshot transactions through savepoints. Recovery restores
account state; it does not itself resume an interrupted strategy or its pending orders.

Long/short account oracles live in `tests/trader/portfolio/test_account_corporate_actions.py`; real PostgreSQL restart
and rollback evidence is in `tests/trader/portfolio/test_corporate_actions_postgres.py`. These support funded E2 and
E4–E8 policies without claiming research efficacy, borrow availability, financing, or matched benchmark qualification.

## Pending recorded-open research broker

`backtest.execution` separates immutable open-selection policy from the pending broker's queue and persistence.
The adapter reuses internal fee/slippage arithmetic only after replay reaches the selected raw open. It atomically
persists the actual fill and complete account snapshot, then mutates memory. The synchronous transaction requirement
rejects buffered/no-op stores or filtered-out order/fill/account streams. Positions and cash never anticipate fills.
Pending intents crossing a corporate action are explicitly cancelled, not silently reinterpreted in new share units.
Replay-end cancellation leaves the account as actually filled; it is not terminal liquidation or strategy resumption.

## Net targets before execution

A target book is desired account holdings, not a stream of independent pair-leg orders. The target planner nets by
stable security, subtracts actual holdings once, and retains desired/surviving/internal-offset exposure per contributor.
Thus shared legs consume cash and incur costs through one net security trade. A pending account order blocks a new
delta for that security, preventing repeated rebalance decisions from doubling exposure during a delayed fill.
Holdings may drift between decisions; the next delta is always measured from actual holdings.

`rebalance_plans` is immutable pre-risk intent evidence. It is not a holdings ledger or proof that every target filled.
The normal risk, order, fill and complete account records remain authoritative for execution. The executable pairs
oracle uses four supplied legs, nets them to A6/B-5/C3 and charges three $1 fees; PostgreSQL restart recovers both
that account and its target attribution. Short borrowing/financing remain separate; complete-basket execution is an explicit optional policy described below.

## Explicit cash interest and financing

`portfolio.financing.CashFinancingPolicy` requires a covered schedule of `CashRatePoint` records, each with effective
and available timestamps, effective annual cash/borrowing rates and a source reference. Select
`effective_annual_actual_365` accrual and `immediate` settlement explicitly. An annual rate r grows a constant cash
balance by `(1+r) ** (elapsed_seconds / (365*86400))`; rate changes split the interval. This includes weekends and
is independent of how many decision timestamps divide the period. Positive cash uses the cash rate (which may be
negative but must exceed -1); negative cash uses a nonnegative borrowing rate. Both rates must be supplied, including
explicit zero-rate scenarios. Missing coverage, duplicate effective times, late-known rates and unsupported
settlement conventions fail rather than substituting zero. Source references distinguish declared scenario rates
from supplied historical rate evidence; the engine does not procure or certify those rates.

Pass `cash_financing=policy` with declared `initial_cash` and a `RecordedOpenPolicy` to `BacktestRunner`. Accrue on the
preceding cash balance before a corporate action or due fill changes it. Add UTC midnight observations across idle
periods, and accrue to the bounded replay end. A truncated run accrues only to its actual cutoff. Interest settles
into cash immediately under this convention; no receivable or settlement-lag subledger is implied.

The policy is retained once in `cash_financing_policies`; each contiguous interval writes `cash_accrual_events` and
a complete account snapshot in one transaction before updating memory. Committed interval retries cannot charge
twice. Policy conflicts within a run fail. This is single-writer bounded replay/recovery evidence, not automatic
strategy resumption. The initial slice admits long-only holdings with positive or negative cash. A resulting short
position is rejected before its fill commits: short proceeds, segregated collateral, borrow availability and stock
loan charges require the separate short-account policy.

Independent annual/rate-change/frequency oracles, idle-day and actual-fill timing tests are in
`tests/trader/portfolio/test_cash_financing.py`; PostgreSQL rollback/restart is in `test_cash_financing_postgres.py`
in that directory. This supplies cash economics for funded E1–E8 policies; pure descriptive E3 has no funded account.

## Mandate denominator and complete target book

Whole-account mandate validation uses signed cash plus all marked holdings, including unmanaged holdings, as NAV.
It subtracts the declared cost reserve from both NAV and projected cash. Short-sale cash is not additional capital:
for cash -1000 and long holdings worth 2000, NAV is 1000 and gross exposure is 2. Portfolio targets are netted before
limits are checked. A failed mandate assessment retains all original targets and emits no leg orders. See
[the strategy reference](strategy_and_risk.md#validate-the-aggregate-mandate) for supplied model coverage, timing and
complete-basket limitations. This establishes intended exposure checks, not borrow approval or execution atomicity.

## Predeclared terminal liquidation

A funded replay can retain final holdings or close them at the exact end open with `TerminalPositionPolicy`.
All remaining securities need eligible recorded references before any closing fill. Missing references follow the
predeclared fail/retain-all policy. The terminal transaction includes all fills, costs, complete snapshots and its
account boundary; failure cannot publish a partly closed terminal account. This bounded end-of-run operation does
not supply complete-basket admission for ordinary strategy rebalances. See [backtesting](backtesting.md#funded-capital-and-declared-terminal-positions).

## Actual-price basket feasibility

Complete research baskets assess one final shared account before committing any leg. NAV and signed cash include
actual execution fees/slippage; supplied decision-time cost reserves are replaced by these actual costs for the
execution check. A book passing a 1.4 gross limit at NAV 1000 can fail after three dollars of fees reduce NAV to 997.
The whole proposal then remains unfilled. Publication is atomic across all fills, snapshots and execution outcome;
the latest complete snapshot is the final basket account. See [basket policy](backtesting.md#complete-research-rebalance-baskets).

## Conditional stock borrowing and collateral

`portfolio.financing.ShortBorrowPolicy` supplies bounded stock-loan evidence and an explicit cash-secured margin
convention. `BorrowRatePoint` identifies a stable security, effective/available timestamps, available share quantity,
simple annual loan rate and source reference. Missing evidence never means zero-cost unlimited borrowing; available
quantity zero explicitly rejects a proposed short. Borrow quantities refer to current share units: supply revised
availability at a split when the limit needs to change. Source/knowledge clocks and security mappings are validated.

Declare `availability_assumption="assumed_available"` or `"supplied_evidence"`, collateral ratio at least 1, maximum
mark age, `fee_convention="simple_actual_365_continuous"` and `collateral_interest="zero"`. Both availability modes
remain **conditional research, not historical deployability**. A supplied historical source is evidence, not proof
that a specific broker would have lent those shares to this account. No hidden borrow procurement or zero-rate
fallback occurs.

Reserve `collateral_ratio * marked_short_liability` from account cash. With 1000 funded capital and a 1000 short,
cash becomes 2000; a 1.5 ratio reserves 1500 and leaves only 500 spendable. A 600 long purchase is rejected. Cash
below the reserve cannot support an admitted short; this is an explicit cash-secured research model, not a generic
broker margin/portfolio-margin implementation. Only cash above the reserve earns the declared cash rate; collateral
earns zero. Without a short liability, the ordinary signed-cash credit/debit convention applies.

Stock-loan fees are simple annual rate times marked liability times elapsed seconds/(365*86400), including weekends.
They settle continuously. Cash interest and fee deductions are integrated together, so adding strategy decisions
cannot alter cash growth through fee timing. Marks and rates are held constant only between their explicit boundaries.
The runner advances at every completed price, loan/cash-rate boundary, actual fill and UTC day boundary, independently
of strategy decision frequency. Eligible positive-activity completed marks and actual filled raw opens supply loan
valuation; age is bounded. Known splits adjust an older mark's share units for collateral/fee arithmetic only, without
inventing an execution price. Dividends remain signed account cash liabilities under the declared action policy.

Pass `short_borrow_policy=...` with explicit `cash_financing`, funded terminal policy and raw capture. Proposed
unavailable or insufficiently collateralized fills are rejected before any account mutation. Complete baskets validate
the final aggregate account; terminal closure also validates its final state. Existing loans losing availability or
collateral cause an explicit failed continuation unless a due closing action resolves the position at that boundary;
no unrequested margin call/forced liquidation is invented.

`short_borrow_policies` freezes assumptions for the run. Each interval atomically publishes cash interest,
`borrow_charge_events` with prices/mark provenance/reserve/fee, and the complete account. Failure changes no balance;
a committed interval cannot charge twice. Source/rate/policy and cash/holdings survive a fresh PostgreSQL process.
This remains single-writer replay, not interrupted-strategy resumption.

Pure finance oracles are `tests/trader/portfolio/test_short_financing.py`; actual loan admission, buying power,
holding/closing costs and corporate actions are in `tests/trader/backtest/test_short_account_execution.py`;
PostgreSQL rollback/retry/reopen is in `tests/trader/portfolio/test_short_financing_postgres.py`. This directly supports
E4/E5 and short E6/E8 mandates, conditionally short E1/E3/E7 extensions, and is unnecessary for long-only variants.

### Order clocks crossing managed boundaries

The internal broker accepts timezone-aware `created_at` values as datetimes or ISO strings. It normalizes them
to UTC before fill calculation; a supplied malformed or naive clock fails rather than falling back to wall time.
Managed risk responses restore this typed clock before either immediate or pending recorded-open execution.
The broker's ordinary small lifecycle offset remains on immediate fills; pending fills use their exact selected
historical open. This prevents JSON transport from changing a backtest's date. Missing clocks retain ordinary
broker wall-clock behavior outside a replay context.


## Reservation account arithmetic

The pure [reservation book](strategy_and_risk.md#pure-account-reservation-transitions) separates actual holdings from
commitments. The replay execution loop owns it through `AccountAdmissionState`, alongside the actual execution portfolio. A 700 buy against 1000 cash leaves
cash/holdings unchanged and reserves 700. A confirmed 200 fill leaves cash 800, holdings 200 and reserve 500: available
cash is still 300. A cancellation request changes none of these amounts; confirmed cancellation releases the 500.
Fees are additional, and all remaining fee budget stays reserved until charged or terminal acknowledgement.

With `ShortBorrowPolicy(collateral_ratio=1.5, ...)`, a pending sale of 500 shares at a bound of 1 against empty holdings
reserves 750 collateral from 1000 cash, leaving 250 available. After a confirmed 200 sale, actual cash is 1200, actual
short liability 200 and remaining short commitment 300; total collateral is still 750 and free cash is 450. After full
fill, cash is 1500, collateral 750 and free cash 750. This intentionally conservative independent-order admission does
not anticipate sale proceeds. It is distinct from the existing complete-basket actual-final-account check, which can
assess simultaneous legs under its explicit research execution policy.

A pending cover reserves its buy cost without releasing current short collateral; a confirmed cover reduces the
liability. Existing short availability, source coverage, price age and collateral conventions are reused, with no
implicit broker margin model. Explicit finite credit supports long-only negative-cash commitments; interest and stock
loan accrual remain separate services. Reconciliation here means applying cumulative known order facts, not overwriting
balances from a lagging broker snapshot. Broker adoption and snapshot/delta reconciliation require their separate
service integration.


## Scoped paper recovery and cumulative fills

The [runtime recovery boundary](runtime_hot_path_and_reconciliation.md#bounded-external-paper-account-recovery)
verifies an explicit actual broker account ID, universe and declared local-history coverage before a strategy runs.
Alpaca open orders are requested explicitly with one overflow row; a saturated page cannot claim complete coverage.
Provider `pending_cancel` and `done_for_day` normalize to uncertain `error`, with raw status retained, rather than
false terminal acknowledgments. Reconciliation must resolve them before startup becomes ready.
SDK UUID identities normalize to persisted text, and asset-class/status/side enums normalize by value. Invalid or
missing position quantities and entry prices raise explicitly instead of becoming an invented zero holding.

A partially filled buy for five shares with two already held installs the two-share cumulative fill over the actual
broker portfolio and reserves only three unfilled shares plus remaining fees. It does not buy the first two shares
again. Fresh-service restarts use the same client IDs and cumulative evidence; changed local lifecycle facts, newly
observed fill deltas and the full actual portfolio are committed together. Existing fills and actual balances are not
recharged or credited twice. Broker snapshot changes during recovery, missing marks and unknown order outcomes stop
startup explicitly.

`TraderService.recovered_account` exposes the last immutable recovery baseline and the history shared with subsequent
risk decisions. The service's execution owner advances reservations and actual holdings after that baseline; inspecting
`recovered_account.reservations` alone does not expose the latest working book. Both portfolio-source settings use the
same owner. Direct external cycles require the recovered owner, portfolio and history before broker submission.
This does not promise atomic external basket execution, install an event subscription or qualify sustained paper
operation. Historical research needs none of these remote-account settings.
