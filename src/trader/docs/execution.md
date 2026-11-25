# Execution

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A bar arrival can wake a paper service. It cannot by itself authorise a trade. The service decides whether a cycle may run, the strategy host evaluates eligible inputs, and risk considers the gathered orders against one account. A broker call only becomes possible once admission and current control authority allow it.

The two processes below explain how a new bar reaches that decision. For a specific blocked or interrupted cycle, use the [architecture](architecture.md) to identify its owner and the [hot-path walkthrough](runtime_hot_path_and_reconciliation.md) to trace the last evidence it could have written.

## Architecture (Two Processes)

The supported streaming runtime runs as two long-lived processes:

1) **Market data streamer** (`uv run python run_market_data_stream.py configs/example.yaml`)
   - Connects to Alpaca websocket feeds.
   - Persists incoming bars to the event store (idempotent).
   - Emits a trigger that “new market data is available”.

2) **Trader** (`uv run python examples/run_injected_trader_service.py`)
   - Subscribes to triggers and runs the trading cycle single-flight.
   - Generates signals, applies risk checks, and submits orders (paper).
   - Persists all events (signals, orders, fills, positions, runs).

### Trigger mechanism

The trigger mechanism uses Postgres `LISTEN/NOTIFY`:

- Streamer inserts a new bar (unique on `(symbol, timeframe, ts, source)`).
- If the insert succeeds (i.e., it was not a duplicate), streamer performs `NOTIFY` with a small
  payload (`symbol`, `timeframe`, `ts`, `asset_type`).
- Backfill sends a summary `NOTIFY` per symbol once the batch completes.
- Trader `LISTEN`s and runs a coalesced single-flight cycle.

This avoids shared in-process state and supports separate container/process lifecycles.

## Real Trading Execution Loop

The lowest-level execution primitive is `run_cycle(...)`. In supported runtime usage, it is called
from an injected runtime such as `TraderService`, where the strategy and risk manager are supplied
directly from user code.

A single cycle performs:

1) Ensure a `runs` session exists (`status=started`).
2) Record `run_events` cycle start (`status=started`).
3) Read host-owned control authority (fresh global state for trading, explicit local state for replay).
   - If blocked, record `run_events.status='halted'` with the halt/stale/unavailable reason and submit no orders.
   - Recheck current authority before each broker invocation, including after submitted-intent persistence; validated orders cannot bypass an observed halt.
4) Load portfolio state.
   - A recovered Alpaca service supplies its actual portfolio and reservation owner in both source modes.
   - Internal/no-op standalone cycles retain their supplied/local portfolio behavior.
5) Ingest market data (polling or streaming-lite) and persist bar events.
   - If ingestion yields no new events, the cycle loads the latest bars from the event store.
   - For streamer/backfill workflows, set `market_data.source: noop` and rely on the event store lookup.
6) Skip trading if market data is missing, incomplete or stale.
7) The selected `StrategyHost` materializes the bounded `StrategyContext`, calls
   `Strategy.evaluate(context)`, validates `StrategyOutput`, persists signal/indicator and producer evidence, and
   returns candidate orders. Strategy code never receives the event store, broker or mutable portfolio.
8) Validate every manager output, recheck account/control authority, and reserve final commitments in proposal order.
9) Submit orders (Broker).
10) Persist the complete resulting account with confirmed fill evidence.
11) Record `run_events` cycle finish (`status=success|failed|halted`).
12) If this is a one-off run, record `runs` finish (`status=success|failed|halted`).

## Backtest Execution Loop

`BacktestRunner` replays cycles over a timestamp window using in-memory bars loaded from the event
store. It does **not** ingest or mutate bar data during the run.

1) Load bars for the requested symbols/timeframe into memory (including indicator lookback bars).
2) Optionally seed `initial_positions` into `position_snapshots` at `backtest.start`.
3) Build an in-memory market data source.
4) For each completed-bar availability timestamp in the decision window:
   - In `per_symbol` scope, run `run_cycle` for each symbol with newly available information.
   - In `universe_snapshot` scope, run one decision only when all configured symbols have complete aligned coverage.
   - Both use `decision_ts=ts`, `ingest_market_data=false`, the shared in-memory account and injected strategy/risk manager.
   - Fetch completed bars for that scope and provide a history reader bound to the cutoff. Source labels stay unchanged.
   - The host fully gathers `StrategyOutput` for the selected scope, then the existing risk gather point and deterministic internal broker execute approved orders.
   - Apply adjusted fill prices, slippage, and fees to the shared in-memory portfolio.
   - Persist trading events (`run_events`, `signal_events`, `order_events`, `fill_events`,
     `position_snapshots`).

Errors during a cycle are captured in `run_events.error_message` and the cycle is marked `failed`.

## Backtest vs Real Trading (Key Differences)

- **Data source**: backtest uses historical bars from Postgres loaded into memory; live cycles use Alpaca (or streamer/backfill) as the source of truth.
- **Bar writes**: backtest does not write bar events; live cycles persist bar events as they arrive.
- **Portfolio state**: backtest keeps portfolio state in memory during the run; live Alpaca cycles refresh portfolio state from the broker and persist snapshots for auditability.
- **Execution costs**: backtest can apply deterministic fee/slippage assumptions; live execution records broker-observed fills.
- **Time semantics**: backtest uses deterministic `decision_ts`; live cycles use wall-clock time for freshness checks.
- **External side effects**: backtest does not talk to brokers; live cycles submit orders to the broker.

## Idempotency & Identifiers

- `run_id` is based on wall clock: derived from `run_type` and the run session `started_at`.
- `cycle_id` is deterministic: derived from `strategy.id` and the cycle `decision_ts`.
- `client_order_id` is deterministic: derived from `cycle_id`, `symbol`, `side`, and `target_qty`.

These IDs ensure retries do not create duplicate orders. The canonical formats are documented in
[Schema](schema.md).

## Order Lifecycle (Implemented)

The canonical order state machine is:

- `created` → `validated` → `submitted` → `accepted` → `partially_filled` → `filled`
- Confirmed terminal order outcomes: `filled`, `rejected`, `canceled`, `expired`.
- `error` records an uncertain broker outcome. It ends the current submission attempt but does not release an
  unresolved account obligation; authoritative reconciliation is required before treating the order as resolved.

### Alpaca status mapping

Alpaca order statuses are mapped into canonical states by `AlpacaPaperBroker`:

| Alpaca status | Canonical status |
| --- | --- |
| `new`, `pending_new`, `pending_replace`, `replaced` | `submitted` |
| `accepted`, `accepted_for_bidding` | `accepted` |
| `partially_filled` | `partially_filled` |
| `filled` | `filled` |
| `canceled` | `canceled` |
| `expired` | `expired` |
| `rejected` | `rejected` |
| `held`, `suspended`, `stopped`, `pending_cancel`, `done_for_day` | `error` |

## Startup Recovery and Reconciliation (Implemented)

`TraderService` calls `runtime.account_recovery.recover_paper_account` for external Alpaca startup and reconciliation.
It validates account/universe scope, bounded complete local history, broker snapshots and marks before atomically
publishing lifecycle/fill changes and a complete account. It returns recovered risk history and a reservation baseline.

`resume` retains resolved outstanding obligations. `fail_closed` refuses a baseline with remaining active obligations.
Both modes reject unresolved local orders: absence from a complete open-order listing triggers targeted lookup,
not automatic cancellation. Unknown/missing outcomes block readiness. `pending_cancel` and `done_for_day` remain uncertain.
See [the recovery algorithm and budgets](runtime_hot_path_and_reconciliation.md#bounded-external-paper-account-recovery).

With a positive `trader_service.order_reconciliation_interval_seconds` (Alpaca default 60 seconds), periodic service
reconciliation repeats that scoped boundary. Human runtime reconciliation uses the same path. Failure invalidates
readiness and fails the enclosing service run; it does not replace a good account with a partly recovered one.

`runtime.order_recovery` also serves local/operator maintenance. Its historical `reconciled_missing` convention is
not the external service's recovery authority. `clean-start` closes only local orders; it cannot cancel broker orders
or certify a clean broker account. Use [operations](operations.md) for command examples and authority boundaries.

## Live Portfolio Semantics

For Alpaca-backed paper trading:

- Scoped startup validates the complete broker/account baseline before publishing it; it never deletes history first.
- Every external cycle requires the recovered execution owner, scoped history and matching portfolio before submission.
- Both portfolio-source settings use that owner. Cycle entry and confirmed fills do not query broad account balances.
- Confirmed cumulative fills advance actual cash/holdings once; acceptance alone reserves exposure without a holding.
- Unknown/conflicting evidence blocks further admission for reconciliation. Account mismatch still fails closed.
- Existing periodic/human reconciliation supplies a replacement baseline. The metrics worker defaults to retained snapshots.

Broker updates can contain provider-specific symbol and enum spellings. Normalisation lets recovery identify a previously recorded execution. New Alpaca orders support equities and reject crypto-class or crypto-shaped symbols before building a request.

## Status

The deterministic run lifecycle and staleness checks are implemented in `trader.cycle`.
The runtime service is implemented in `trader.runtime.service` (once, loop, and realtime modes).
The supported integration model is direct strategy/risk injection from user-owned wrapper scripts.
The full broker lifecycle and reconciliation are implemented by `AlpacaPaperBroker`.

---

## Design Primitives: Signal → SignalGenerator → Strategy

### Indicator
`Indicator` computes derived values from OHLCV bars (e.g., SMA, RSI). Indicators return a series
aligned with the input bars and can be composed inside Signals.

### Signal
`Signal` is the smallest unit of decision logic. It takes a window of market data (OHLCV bars)
and computes a scalar value that can be interpreted by a Strategy. Signals are stateless and
reusable (e.g., SMA, RSI, ML model score).

---

## Implemented strategy and signal interfaces

The package-root `Strategy` and [`trader.strategies.Strategy`](../strategies) expose one authoring contract. Its `evaluate` method takes a closed `StrategyContext` and returns a `StrategyOutput`. The host can gather an asynchronous runtime proposal before admission. That orchestration belongs to the host. It changes neither the author method nor the information available to it.

A universe decision can combine several assets and return several orders. Each of those orders proceeds through risk against the same run-owned account. Counting orders therefore tells you neither how many decision calls ran nor how many independent accounts were used.

Maintained indicators, scalar signals and generators belong to `trader_standard`, not core orchestration.
`SimpleBarsSignalGenerator` and `InMemoryBarsSignalGenerator` are pure evaluators over host-materialized latest-first
windows; neither reads an event store or writes evidence. `Signal.evaluate` returns value plus observations from one
finite-window calculation. The host persists the returned evidence after validating the complete output. Helpers can
catch/log optional scalar-signal failures; a raised strategy/gather failure prevents any prefix of that proposal
reaching submission. See [authoring](../../trader_standard/docs/strategy_authoring.md).

`Strategy` and `RiskManager` instances persist for their owner's run. State partitioning belongs to the strategy;
there is no automatic per-symbol instance or hidden reset between decisions. Research trials construct fresh
runtime instances. Researchers must explicitly express cross-asset ordering, dependent baskets and causal inputs.

Risk is composed through `RiskManager.components()`. Host admission evaluates its leaves in order and validates
identity, cardinality and permitted reductions before reserving final commitments. It does not dispatch an unchecked
stream directly through independent risk/submission workers. See [gathered admission](#gathered-admission-and-reservation-lifecycle).

## Execution resource and modality boundaries

The [code-level hot-path walkthrough](runtime_hot_path_and_reconciliation.md#one-replay-decision-in-code-order)
traces the source functions in order. Replay owns preloaded bars, history, reservations, the account and compute
coordinator across both scheduling scopes. The service owns its broker/coordinator and recovered history; standalone
callers own any state they intend to reuse. External cycles use their recovered execution owner and read stored bars;
periodic/human recovery still polls the broker. Backtests force internal execution and never ingest new bars or invoke an external broker.

`CycleCoordinator` is one reusable async loop on the caller's account thread. Risk and execution are ordered after
complete gather. The separate evidence writer may commit earlier groups concurrently, but its thread never calls
strategy/risk code or brokers. No default shared indicator cache, calculation pool or per-order executor is present.

The internal broker records modeled slippage and fees explicitly. The optional recorded-open broker models actual
scheduled simulated execution boundaries. Neither models a venue order book or establishes real fill probabilities.
External paper refresh/intent lifecycle work and scientific strategy acceptance remain separate; see
[product state](../../../docs/product_state.md#current-integrated-development-evidence).

## Chronological recorded-open replay

The optional recorded-open broker acknowledges approved intents as pending. The backtest timeline then merges
completed-information decisions with scheduled execution boundaries and corporate-action events. At a boundary,
actions apply first and cancel incompatible pre-action intents; due orders then select their exact raw open and
admit terminal order, fill and complete account state as one transition before a later strategy decision can see them.
Synchronous stores commit first; buffered replay uses its run-owned working state and confirms durability before return. Optimistic
same-boundary intents execute after their creating decision. Missing/zero-activity references reject, and a replay
boundary cancels remaining intents. Fill timestamps remain the recorded price time; microsecond lifecycle ordering
is retained only on the order audit event. See [Backtesting](backtesting.md) for policy and limitations.

## Research basket execution boundary

The optional recorded-open `complete_basket` policy collects the risk-approved legs of one retained target decision.
It compares them with the full original target book before any fill, selects all exact references, computes actual
costs and reassesses aggregate feasibility. The cycle still owns per-order risk decisions; the research broker owns
all-or-reject simulation and atomic publication. This prevents a per-order rejection/resize from silently creating
a different portfolio. It does not change Alpaca execution or claim atomic fills at a real venue. See
[complete-basket backtesting](backtesting.md#complete-research-rebalance-baskets).

## Account admission policy and limits

The [account snapshot and admission contract](strategy_and_risk.md#account-snapshot-and-risk-admission-contract)
is implemented for gathered replay. The order is capture account, compute complete output, validate account/control
versions, evaluate ordered managers, reserve final accepted commitments, then submit.

Capital policy is explicit: `funded` prevents spending beyond free funded capacity, `credit` permits its finite
allowance, and `unconstrained` retains the labelled research convention. Selecting funded admission can intentionally
reject orders an unconstrained run would accept; that is a changed experiment, not performance parity. Reservation
policy is part of research specification identity and provenance. Cash interest and conditional short financing have
additional explicit contracts and are not inferred from a credit allowance.

Dependent complete baskets require unchanged complete membership; missing/rejected/resized legs reject local admission.
Recorded-open complete-basket execution reassesses actual prices and costs. No local reservation promises atomic
external fills. `error` and cancellation requests retain unresolved exposure; only confirmed lifecycle transitions
release it. See [reservation semantics](strategy_and_risk.md#pure-account-reservation-transitions) and the production
contracts in `tests/trader/cycle/test_gathered_admission.py` and `tests/trader/backtest/test_admission_postgres.py`.

External service history, admission counters and confirmed-execution account updates are integrated. The following
pre-submit barrier and coherent periodic refresh policy remain separate from that delivered account boundary.

## Proposed paper intent durability barrier

This proposed boundary accompanies the [asynchronous durability contract](event_store.md#asynchronous-durability-contract)
and is accepted by the PO; paper integration remains pending. Current stream execution records `submitted` before
calling the broker;
with the optional buffer that call is an enqueue, not confirmed intent durability. The proposal must replace that
ambiguity rather than infer durable intent from an existing status label.

Before an external submission, freeze the final risk-approved order, broker/account scope, originating run/cycle,
stable client-order identity, content digest and reservation linkage in an intent group. Await its confirmed commit
receipt. Recheck control freshness/halt and account admission after that wait; invalid authority records an unsent
outcome and releases only never-sent commitments. Intent persistence does not itself mean broker acceptance.

After sending, persist actual broker response/fill facts with that same identity. On timeout, crash or lost response,
retain the obligation as uncertain. Restart recovery queries the broker by the same client identity and reconciles
before permitting further affected-account admission. Finding an existing order adopts its status; an inconclusive
or temporarily missing broker result never authorizes a new identity or blind resubmission. Any eventual resubmission
must be explicitly supported by the broker's idempotency contract and authoritative reconciliation; otherwise require
operator resolution. A crash after durable intent but before send is deliberately indistinguishable from a lost
acknowledgment until reconciliation establishes the outcome.

Failure to persist the response stops new affected-account submissions; it does not undo the external order. Keep
reservations until confirmed rejection/cancellation/fill resolves them. Targeted order reconciliation handles this
uncertainty without waiting for every broad account refresh; periodic account refresh remains a separate coherence
boundary. Neither a local evidence transaction nor an all-leg intent group promises atomic multi-leg venue fills.

The test-only examples in `tests/trader/event_store/test_durability_proposal.py` distinguish queued/committed intent
and ambiguous broker outcomes. Actual broker-adapter, restart and PostgreSQL fault qualification belongs to TRD-546
and the paper release gate; this decision does not authorize any broker mutation.

## Replay evidence outside the cycle hot path

The runner supplies a `ReplayEventStore` and existing bounded `RiskHistory` to each cycle. With this owner present,
cycle entry does not flush, and target/policy/charge helpers use working facts rather than read-your-writes SQL.
The strategy→risk→broker dependency remains unchanged; this optimization moves persistence, not strategy ordering.

For immediate simulation, the submitted intent precedes broker calculation. Its response, actual fill and complete
account snapshot are collected in one `admit_transition()` scope with no asynchronous suspension. On failure, the
portfolio, processed response list, counters and risk history restore their prior local values. The local recorded-open
broker implements `ReversibleSubmission` so a rejected acknowledgement group also restores its pending intents.
This protocol is for deterministic simulation; it does not promise rollback of an external broker request.

Recorded-open terminal fills, rejected/cancelled outcomes, baskets, actions and financing use the same admission
contract. Complete-basket diagnostics are published after the outer scope, not after individual legs. Existing fill
messages carry explicit persistence state; `execution.basket_admitted` replaces committed wording only on the deferred
path. A writer failure stops the attempt, while bounded capacity can pause admission. Final accounting and successful
return still wait for confirmed persistence. See [backtesting](backtesting.md#deferred-evidence-and-successful-results).


## Gathered admission and reservation lifecycle

`run_cycle(..., admission_state=...)` receives a session-owned `AccountAdmissionState`. `BacktestRunner` creates one
for the whole replay, retaining explicit policy/cost provenance and the policy in comparison identity. Both decision
scopes consume all required strategy outputs before risk evaluation. Order evidence is published only after every
manager result passes identity/cardinality/reduction validation; invalid later output cannot submit an earlier prefix.

The host snapshots actual cash/holdings and account/control versions, applies individual managers in composition
order, and reserves each fully approved commitment before considering the next proposal. A state change during
computation rejects the whole stale proposal without an automatic callback retry. Complete-basket risk edits reject
all local legs before submission; actual-open complete-account qualification remains in the pending broker.

The replay lifecycle observer filters for order/fill events before inspecting payloads or reservation history.
Other evidence still follows its normal persistence/logging path; it has no account-lifecycle work.

The replay lifecycle observer mirrors confirmed fills once, outside optional logging filters, and restores prior
reservation/history values when evidence admission fails. Pending sells supply no spendable cash. Confirmed terminal
acknowledgements release outstanding amounts; error/cancel requests retain obligations. Known simulated price and cost
bounds are rechecked at recorded-open execution. The executable funded tutorial and exact semantics are in
[strategy and risk](strategy_and_risk.md#gathered-strategy-admission-in-actual-replay).

Account preparation now calls `ReservationBook.refresh_account`: changed cash, holdings, marks and clocks
are copied and validated, while already validated immutable active/terminal tuples are reused. It advances
the version once, refuses stale authority/backward time, and preserves rollback snapshots. Preparation no
longer revalidates completed orders; lifecycle admission/fill validation and all useful logs are unchanged.

Existing strategy/risk/order/fill diagnostics are preserved. `risk.basket_rejected` adds an explicit pre-submission
complete-basket outcome. Created intent evidence is not a committed account obligation. Confirmed paper execution
updates now advance the recovered owner; durable intent and periodic account merging remain separate work.
No simultaneous external-fill guarantee is introduced.

External Alpaca cycles require explicitly recovered, account-scoped `RiskHistory`; direct calls without it fail
closed with an instruction to use `TraderService` recovery. External cycles also require the recovered execution
`AccountAdmissionState`; scoped history alone cannot authorize submission. The service shares that owner and its
`SessionAdmissionCounter` across cycles. Recovery replaces the baseline without resetting final admission counts.
Paper history uses current host observation time, while the strategy retains its market decision timestamp.
`RiskAccountSnapshot.authority="reserved_account"` identifies its account commitments. Confirmed fills arriving during
computation advance the version and invalidate the earlier proposal. Replay uses the same authority label with a
deterministic historical clock. External broker calls remain synchronous; there is no new automatic event subscription.


## Coordinator ownership and complete compute

`BacktestRunner.run()` and `TraderService.run()` own one `CycleCoordinator` per run. Each cycle fully consumes and
closes the selected custom strategy async generator before ordered risk admission. The broker is then called on the
same account-owning thread, with fresh control authority after intent persistence. The next symbol/timestamp cannot
start until those account transitions finish. Genuine async strategy work remains supported without rebuilding an
event loop or launching idle queue workers per cycle.

Standalone `run_cycle` closes its owned compute before recording successful cycle/session completion. A service or
backtest closes run-owned compute before final successful session publication; close/cancellation failures produce
failed terminal evidence. Failed gathers cannot publish or submit earlier yielded proposals. Async iterator objects
without `aclose` remain valid; owned generators with `aclose` are explicitly closed. Outstanding child compute is
cancelled and awaited before reuse. Unexpected cleanup errors do not replace the original failure.

Stable strategy/risk identities, descriptor parameters and execution configuration belong to the run. Descriptor
contents are detached and immutable once fingerprinted. A coordinator rejects different strategy/manager bindings
or execution-plan configuration; changing symbol subsets does not reuse stale decision inputs. The ordering and
cadence of order, fill, risk, composition and portfolio evidence remain unchanged.
