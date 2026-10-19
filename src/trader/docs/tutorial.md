# Trader Core Tutorial

This tutorial starts with the package's mental model, exercises its pure boundaries offline, then points to the exact
integration path for a Postgres-backed backtest. It deliberately avoids a broker connection.

## 1. Think in contracts and injected implementations

The core runtime does not select a trading idea. A caller supplies an object implementing `Strategy` and an object
implementing `RiskManager`. The same objects can be used by historical replay or the paper runtime. This keeps strategy
choice outside the engine and makes the execution context explicit.

The key flow is:

```text
normalized bars -> strategy intent -> risk decision -> broker fill -> portfolio transition -> append-only evidence
```

## 2. Normalize configuration at the boundary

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

## 3. Create auditable simulation assumptions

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

## 4. Choose the implementation layer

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

## 5. Reach the first Postgres-backed result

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

## 6. Compose, extend, and handle failure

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

## Keep an experiment's original inputs

After acquiring bars with explicit source facts, construct an `EquitySnapshot` using the example in [Usage](usage.md#immutable-equity-inputs). Retain it with `PostgresEquitySnapshotStore` on an explicitly configured connection. Reopen the connection, load the returned ID and pass that capture as `data_snapshot` to the normal backtest runner. A later provider correction belongs in a new capture. Compare strategy variants using one pinned capture; do not treat two capture IDs as an unchanged-data comparison. Retention alone does not qualify the experiment's sessions or economics.

## Establish the research clock

After retaining minute inputs, normalize a complete provider calendar response with `ExchangeCalendar.from_local_records`. Build a session grid and inspect missing/partial intervals before selecting observations. Ask `completed_price_at` for 11:30 to require an exact completed reference. Keep the final partial hour out of a full-hour E3 sample, and keep early-close coverage separate for normal-session E1. Persist the derived output through the Research Data service described in its [data reference](../../trader_research/docs/data.md). This constructs observations, not a model or trading result.

## Separate research returns from executable prices

After constructing complete session observations, supply versioned action evidence with stable security identities and a justified effective-date coverage assertion. Build the statistical total-return series and retain its knowledge mode. Inspect raw closes alongside the index around a split/dividend; a mechanically explained price drop must not become alpha. Keep using the raw capture for execution. If action availability is only retrospective, explicitly select that mode and retain the limitation; do not label it point-in-time evidence.

## Inspect exclusions before accepting inputs

Run `assess_equity_observations` on the source-labelled candidate records with a calendar bounded to the intended assessment range. Inspect counts and exact findings before creating a strict capture. Select the experiment's declared clock/history/normal-session policy explicitly. Read whole-session sample suitability separately from the completed decision-window finding; neither report field authorizes orders or supplies a missing fill. Persist the assessment through Research Data so exclusions remain reviewable.

## Set decision windows from information availability

When constructing a replay, interpret `BacktestSpec.start` and `end` as decision cutoffs. A source minute labelled
10:00 is usable at 10:01. To include its completed close, the replay must extend through 10:01. Retained snapshots
carry their source convention; ordinary stored bars use interval-start labels. Use the
[completed-information example](usage.md#completed-information-reads) to inspect the three clocks before writing
features. Keep future labels in offline research artifacts. This is the shared timing foundation for E1–E8; later
execution prices, funded-account economics and statistical acceptance still require their own platform gates.

## Hold an equity position across a corporate action

After retaining raw equity inputs, supply complete `CorporateActionEvidence` and construct `EquityAccountActions`
with the explicit effective-time distribution cash convention described in [Usage](usage.md). Pass it with the same
capture to the runner. Inspect the action journal alongside fills: share/cost-basis changes and dividend cash explain
account value without pretending they are trades. Reopen the persisted account to confirm cash and holdings survive
restart. Use the long/short public-runner example in `tests/trader/portfolio/test_account_corporate_actions.py`, verified
by that test and its PostgreSQL companion. Complete-snapshot recovery is checked independently in
`tests/trader/portfolio/test_complete_snapshot_recovery.py`. This is a Python workflow; Console authoring and the
remaining financed/matched-baseline programme gates are not delivered by these examples.

## Test the cost of waiting before entry

Choose an execution policy before scoring. Run the same strategy with `RecordedOpenPolicy("full_minute_delay")`,
then with two intervals, keeping the data and costs fixed. Inspect actual fill timestamps/raw prices and rejection
warnings, not just the delay field. Use the separately labelled optimistic policy only as a sensitivity. In the
maintained runner oracle, these three cases buy at 120, 130 and 110 respectively; cash stays unchanged until each
fill. Reopen the PostgreSQL result/account using the companion test to check that policy and economics persist.
See [Usage](usage.md) for the executed policy example and [Backtesting](backtesting.md) for normal-session,
terminal-order and account limitations. Experiment forecasts, financing and matched baselines are later steps.

## Rebalance supplied signals without duplicate security trades

Follow the maintained [target strategy tutorial](../../trader_standard/docs/tutorial.md#combine-overlapping-ideas-in-one-account)
to supply complete absolute target contributions. Review each plan's desired and surviving exposures, then verify the
aggregate trades and actual cash/holdings. The first-party adapter uses the ordinary universe Strategy/risk/broker
path, including the recorded-open broker when configured. The four-leg known-answer example and PostgreSQL restart
check are `tests/trader/portfolio/test_target_netting.py` and `test_target_netting_postgres.py` in that directory.

## Include the economics of cash

Create an explicitly sourced rate schedule and choose the supported compounding/settlement conventions, then pass
it as `cash_financing` alongside a recorded-open execution policy and declared starting cash. Run a no-trade case
first: its account growth should equal the independently calculated cash benchmark for the supplied rates. Next
inspect a trade: cash must earn interest until its actual entry, and the remaining balance accrues afterwards.

The maintained example in `tests/trader/portfolio/test_cash_financing.py` exercises idle days, borrowed cash, a
delayed purchase and distribution timing. Its PostgreSQL companion reopens policy, charges and the complete account
and injects a transaction failure. These engineering oracles precede strategy development; they do not qualify
historical rates, financing limits, short borrowing, settlement lags or a matched daily performance report.

### Check the whole account before requesting a rebalance

After supplying target contributions, declare a `PortfolioMandate` and a point-in-time `ExposureInputs` provider.
Use the [executable mandate example](usage.md#assess-a-supplied-portfolio-mandate), then inspect the retained
`mandate_assessment` for the actual account. Missing holdings/model coverage and nonpositive NAV are rejections.
Choose limits and estimate betas in your programme; the platform checks those supplied assumptions. Do not interpret
a passed target check as evidence that every leg filled or the executed account remained neutral.

### Preserve capital and choose the final account state

Before running a funded experiment, choose the [terminal position policy](usage.md#declare-funded-terminal-handling).
Inspect the initial funded boundary and final terminal outcome alongside fills. A no-price-change round trip should
still lose both transaction costs; an already-flat intraday strategy should not pay another exit fee. If the required
end reference is unavailable, inspect the declared fail/retain outcome instead of interpreting a carried mark as a fill.

### Use a common daily account series for later research

After replay, publish [daily account evidence](usage.md#choose-the-daily-account-clock). Inspect exclusions and input
identity before comparing returns. Use adjacent eligible `daily` observations for daily research; retain inception
and terminal stubs separately so both entry and exit costs still reconcile to original capital. A missing observation
is not a zero return, and a return spanning an excluded session is not a one-day observation.

### Preserve the proposed portfolio through execution

For multi-leg research, enable [complete baskets](usage.md#require-complete-research-baskets) after supplying a
mandate. Check that accepted intent became a filled basket at the expected clock. A missing quote proxy, changed
risk leg or execution-cost constraint must produce a rejected basket with no partial holdings. This makes the
portfolio you evaluate match the stated research assumption, while remaining explicitly a simulation convention.

### Make a short strategy economically interpretable

Before testing a short extension, supply [conditional loan evidence](usage.md#declare-a-conditional-short-account)
and inspect reserved cash, rejected availability, fee ledger and funded NAV. Verify a hand-calculated holding period
before estimating alpha. A same-price one-day 1000 short costing 1 should reduce funded NAV from 1000 to 999, whether
retained or closed. Keep assumed availability labelled conditional and do not interpret it as broker deployability.

## Compare against a baseline that pays the same costs

Construct one `MatchedAccountSetup`, then independent strategy factories for the reference and cash/passive/exposure
policies. Use `TargetRebalanceStrategy` with the common mandate and exposure provider. Run `run_matched_accounts`, inspect
each policy's actual fills, daily NAV, admissibility and paired intervals, and reload its comparison ID. A cash case can
be economically informative yet fail a positive minimum-exposure mandate; do not describe that case as admissible.
The executable known-answer workflow in `tests/trader/backtest/test_matched_accounts.py` buys at delayed 110 and exits
at 120 with one-dollar fees: two shares finish at 1018, passive five shares at 1048, one share at 1008 and cash at 1000.
The PostgreSQL companion verifies all retained streams after producer exit. These are engineering arithmetic examples.

## Check the account before interpreting the model

Read the [independent account qualification](testing.md#independent-equity-account-qualification) hand calculations.
Run the direct suite, then the PostgreSQL campaign in an isolated database. Inspect the expected signed cash/share
arithmetic alongside actual journals and complete snapshots. A fresh process independently reconstructs and replays
each case. The check separates trustworthy account mechanics from the still-unanswered question of whether a research
model predicts useful returns. Different scientific experiments can reuse these qualified mechanics.

## Build an experiment on the qualified platform

Start from the [E1–E8 extension matrix](backtesting.md#qualified-e1e8-public-extension-profiles), select the relevant
fixture, and read its supplied inputs before replacing any model logic. Retain a real source/calendar/action set and
pass its study-specific data gate first. Build features through the cutoff-bound reader, choose matching executable
labels and freeze the execution convention. Supply forecasts or absolute targets through the existing prediction/
strategy seams, declare the aggregate mandate and cash/loan assumptions, then run the actual funded account.
Inspect plans, rejections, fills, distributions/charges, daily NAV and charged baselines together. Finally implement
the programme's fitting, temporal splits, uncertainty and robustness requirements; passing this platform campaign
cannot substitute for that work. This is a Python research extension journey. The Console does not yet author these
programme models or batch robustness studies.

Backtest runtime output now follows the [live replay narrative](backtesting.md#follow-a-backtest-while-it-runs).
Use the shared INFO human/JSON sink to follow decisions, ordered risk outcomes, delayed execution and final evidence;
select DEBUG plus `log_cycle_details=True` for bounded cycle inspection. The injected example demonstrates an
application-owned sink. Other backend producer migrations remain separate.

## Follow ordinary runtime operations

The injected and library service examples now compose the same diagnostic sink as backtesting. Select shared JSON
format to follow run/cycle/order identities; use DEBUG for individual metrics/inference observations. Check a risk
rejection's manager and reason code, then inspect stored decisions/orders rather than inferring a fill from submission.
For buffered writes, a submitted snapshot is not yet a committed receipt. The normal local learning path remains
backtesting; service diagnostics do not require placing broker orders to learn the lifecycle.
See [operations](operations.md#operational-services-storage-and-optional-inference). The bounded service, failure,
thread and settings journey is exercised by `tests/trader/runtime/test_operational_diagnostics.py`.


## Declare bounded risk history

Managers declare terminal requirements before the host allocates state. This small library example exposes the
coverage of a fresh trial, which legitimately has fewer completed orders than the requested count:

<!-- verified: doctest -->
```pycon
>>> from datetime import UTC, datetime
>>> from trader.risk.history import HistoryRequirement, HistoryLimits, RiskHistory
>>> requirement = HistoryRequirement(count=5)
>>> inception = datetime(2026, 1, 1, tzinfo=UTC)
>>> owner = RiskHistory(account_id="research-account", run_id="trial-1", inception=inception,
...                     requirements=(requirement,), limits=HistoryLimits(terminal_capacity=5))
>>> view = owner.view(requirement, decision_ts=inception)
>>> (view.terminal, view.active, view.coverage_start == inception)
((), (), True)
```

The host applies `OrderHistoryUpdate` values as lifecycle facts become known. Sequence numbers and cumulative fills
prevent old updates from silently replacing current state. Worker code receives the detached view, never `owner`.
This does not create a cash reservation or establish durability; those are separate execution responsibilities.

In a normal backtest you do not drive this owner manually: override `history_requirements()` on your risk manager,
read `context.history`, and let `BacktestRunner` apply the actual order/fill lifecycle. Supply `risk_history_limits`
when the default capacity is unsuitable. A fresh trial may have fewer than N terminal orders; use the explicit
coverage start to distinguish fresh-run history from missing required prehistory. Actual integration examples are
verified by `tests/trader/backtest/test_risk_history_replay.py` and the real PostgreSQL counterpart
`tests/trader/backtest/test_risk_history_postgres.py`. Cash admission and paper recovery remain separate work.


## Inspect control authority

Research replay does not depend on the current paper halt. A host can explicitly supply local control to a backtest;
isolated strategy/risk code only receives its normal inputs and has no control owner. Trading service startup owns
refresh automatically. Inspect reason and age when diagnosing a blocked submission:

<!-- verified: doctest -->
```pycon
>>> from trader.control import ControlState
>>> local = ControlState(replay=True)
>>> (local.snapshot().scope, local.snapshot().reason)
('replay', None)
>>> clock = [0.0]
>>> paper = ControlState(clock=lambda: clock[0], max_age_seconds=5)
>>> paper.snapshot().reason
'control_unavailable'
>>> paper.observe(False, observed_at=clock[0])
>>> paper.snapshot().reason is None
True
>>> clock[0] = 5.0
>>> paper.snapshot().reason
'control_stale'
```

`observe` is a host adapter operation after a successful authoritative read, not a researcher or operator clear
command. Use the [existing operator runbook](operations.md#global-halt-runbook) to change global authority. The actual
cycle and PostgreSQL refresh examples are verified by `tests/trader/cycle/test_control_admission.py` and
`tests/trader/runtime/test_control_snapshots_postgres.py`.

## Distinguish evidence admission from commitment

When inspecting the storage layer, a `GroupTicket` means the producer admitted an immutable group; a `CommitReceipt`
means its entire prefix committed. An empty dispatch queue cannot prove completion because its writer may still be
working. The [ordered writer example](event_store.md#ordered-evidence-writer) shows immutable values and links to
executable PostgreSQL/threaded examples. The research tutorial still uses the existing synchronous account path;
the configured buffered core runner is now supported as described below, but no strategy-resume API is provided.


A slow evidence writer now pauses admission within configured byte/count/age limits. A failed deadline raises an
explicit failure instead of letting the research producer wait forever. Learn the policy independently of a database:

<!-- verified: doctest -->
```pycon
>>> from trader.event_store.evidence import WriterLimits, FrozenWrite
>>> budget = WriterLimits(max_bytes=4096, max_group_bytes=1024, max_batch_bytes=2048)
>>> budget.max_age_seconds < budget.stall_timeout_seconds
True
>>> FrozenWrite.freeze("sample", {"qty": 2}, max_bytes=budget.max_group_bytes).thaw()
{'qty': 2}
```

For a running storage integration, `health().pending_bytes` includes the group currently being written; its
`committed_sequence` advances only on acknowledgment. A `PersistenceFailure` means stop and inspect the attempt,
even if the database later finishes the in-flight write. The actual disconnected, cancelled and killed-process
examples are tested in `test_evidence_writer_limits.py` and `test_writer_lifecycle_postgres.py` under
`tests/trader/event_store/`. Follow the [operator response](operations.md#evidence-writer-failure-response); the E1
research tutorial continues using its existing synchronous account path until the integration gates are complete.


Storage contributors can choose an explicit gathering window without changing the commit contract:

<!-- verified: doctest -->
```pycon
>>> from trader.event_store.evidence import WriterLimits
>>> WriterLimits().batch_delay_seconds
0.0
>>> WriterLimits(batch_delay_seconds=0.002).batch_delay_seconds
0.002
```

The first policy dispatches available work immediately; the second may gather a short burst. Requesting a receipt
or closing bypasses gathering. Both policies pipeline SQL in the same group order and wait for real COMMIT before
confirming persistence. `tests/trader/event_store/test_writer_batching_postgres.py` demonstrates an independent reader
seeing no rows after pipeline synchronization but before COMMIT; the receipt remains pending at that point.


### Follow a buffered replay through completion

When you supply the configured `BufferedEventStore` to `BacktestRunner`, follow the same strategy/risk/data journey.
The runner now owns the working account/history and retention facts needed to keep decisions independent of writer
latency. A fill log with `persistence_state=admitted` means the simulation accepted a complete transition; PostgreSQL
may still show an earlier prefix. Compare `accepted_sequence` and `committed_sequence` for that `stream_id`.
A complete basket uses `execution.basket_admitted` until confirmed persistence; synchronous stores retain the existing
committed event name. Compute progress reaching its total still precedes final accounting and result publication.

Wait for `run()` to return and `backtest.completed` before treating the core result as successful. The runner drains
all evidence before final accounting, builds the result, then writes and confirms success. If the writer fails, keep
the incomplete evidence for diagnosis and replay pinned inputs with a fresh run identity. Reusing a persisted run ID is
rejected before it can overwrite prior success. This does not resume custom Python state, and outer research artifacts
still require their own publication. The real-writer examples in
`tests/trader/backtest/test_async_replay_postgres.py` demonstrate a held commit, rollback and failed result construction.
See [qualification](testing.md#asynchronous-replay-development-qualification) for the exact executable check.

### Read the completion boundary

Follow `backtest.progress` through `computing`, `draining` and `committed`. Reaching the total computed cycle count
can precede saving the fills; compare accepted and committed group sequences to see the remaining writer work.
After `run()` returns, inspect `result.completion`. With PostgreSQL, reopen the run using
`load_backtest_completion(store, result.run_id)` and compare the returned receipt. Before completion, use
`read_backtest_persistence` instead: it exposes the declared durable prefix without waiting on the running writer.
The public tutorial path and delayed/failing commit behavior are verified in
`tests/trader/backtest/test_completion_postgres.py`. Continue to the
[managed Python journey](../../trader_research/docs/tutorial.md#author-a-custom-python-strategy) for canonical research publication.

## Run a cash-constrained strategy decision

Start with [the funded admission example](../../../examples/funded_admission.py). The `OneUnitIdea` strategy asks
for one unit per completed bar. `run_funded_example(event_store, snapshot)` supplies starting cash 200, explicitly
selects `ReservationPolicy(capital="funded")`, and selects two-minute delayed recorded-open execution. The supplied snapshot
and event store remain caller-owned. Verification: `tests/trader/backtest/test_funded_replay_admission.py` exercises this
exact entry point over retained opens 100, 110, 120, 130 and 140.

At the first decision, the completed close is 105: one share reserves 105 while actual cash remains 200. The order
waits through another decision: a second requested unit at 115 cannot fit beside the existing 105 commitment.
The first order eventually fills at 130, leaving actual cash 70. Later proposed buys also fail funded admission.
The gap test changes that scheduled open to 300: the host refuses the fill before cash or positions change and
releases the rejected order's commitment. A price bound is an admission assumption, not a promise that market prices
cannot change.

Inspect validated/rejected `order_events.decision_evidence.admission`. A shared `proposal_id`, zero-based
`proposal_ordinal` and `proposal_order_count` link each outcome to its complete strategy decision without repeating
the whole order list on every row. The same evidence includes account/control versions and each final quantity,
price and fee reservation. `risk_decisions` still attributes every actual manager, including custom research wrappers.
The example proves cash discipline and inspectable execution for the E1 research journey; it does not demonstrate
an edge, select a strategy or establish real broker borrowing availability.

## Prepare a scoped paper restart after research

After inspecting an E1–E8 research result, paper startup must establish which real paper account and outstanding
orders it will inherit. Configure the expected remote account ID and the inception of complete retained local history
using [paper recovery settings](configuration.md#paper-account-recovery). Keep this distinct from a Console account
label or an experiment run ID. Retain fresh completed bars for every held or pending symbol.

The executable settings example in Configuration is checked by the package documentation suite. With those settings
passed to `TraderService` (through the configuration snapshot or typed injection), startup reads the broker, validates
scope, restores bounded manager history and reserves outstanding quantities before dispatch. Inspect
`runtime.recovery.ready`: it reports active and terminal counts, baseline version and raw evidence rows inspected.
A `runtime.recovery.blocked` event prevents startup or further strategy dispatch; use its reason to correct the account,
coverage, missing mark, budget overflow or unresolved order evidence. Never clear uncertainty by assuming a missing
lookup means cancellation.

A restart must retain the same partial-fill quantity and actual broker cash, with only the remaining order quantity
reserved. The real PostgreSQL fixture journey in `tests/trader/runtime/test_paper_account_recovery_postgres.py` verifies
that behavior without broker credentials. It also proves failures cannot publish a partial recovered account. Full
paper submission/reservation lifecycle qualification remains separate; successful startup does not establish it.


For the performance and durability claims behind this workflow, see [integrated research release qualification](testing.md#integrated-research-release-qualification). Its actual Python journey exercises authoring, validation, execution, inspection and reopening with human/JSON logs and synchronous/buffered persistence. Synthetic scale measurements establish engineering capacity; they do not establish an E1 research result or alpha. The [indicative integrated results](testing.md#indicative-integrated-development-evidence) now show faster completed backtests with matching economics; exhaustive release qualification is deferred.
