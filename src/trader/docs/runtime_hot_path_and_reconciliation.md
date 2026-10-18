# Runtime Hot Path And Reconciliation

This document explains the live execution path in implementation terms. It focuses on how data becomes a trading
cycle, where risk is applied, how broker and local state are reconciled, and where the current runtime already
optimizes for correctness and latency.

## Console read projection

The Console paper-operations route consumes only the published `console_read` projections for sessions, market bars,
positions, orders, fills, and risk decisions. It maps them into typed operational sections with source identity,
timestamps, and explicit `available`, `partial`, `stale`, or `unavailable` evidence states. Configured scope and
broker-account labels remain configuration evidence; they do not attest to the remote broker account.

Reconciliation attempts and operator halt state remain explicit `unavailable` sections until producer read projections
publish them. The Console does not query raw runtime tables or infer either state from API readiness. Operator controls
are a separate authorized queue: a human-authenticated Console request is admission- and scope-validated, persisted in
`paper_operator_commands`, and consumed by `TraderService` between cycles. The runtime applies halt, stop, and broker
reconciliation through its existing primitives and records ambiguous broker outcomes without guessing.

## Paper qualification evidence

The retained offline campaign at
`tests/cross_package/qualification/test_paper_trading_admission_campaign.py` runs the safety boundary with isolated
event stores and broker fixtures. It creates and revalidates one human paper admission, then exercises startup recovery,
stale data, broker/universe mismatch, duplicate triggers, risk and broker rejection, fresh-service restart, global halt,
reconciliation, and operator intervention. Every phase records the admission ID, runtime/session identity, broker
response, risk action, reconciliation result, and incident receipt.

Admission support requires all phases to pass these safety gates: stale or mismatched state is blocked, duplicate
triggers cannot create duplicate cycles, rejected orders retain their reason, restart recovery is idempotent across
unique sessions, halt prevents strategy and broker submission, and reconciliation reports completed or unknown rather
than guessing. The repeatable campaign is deterministic internal-paper evidence. An approved Alpaca-paper environment
may add a separate check, while funded-live execution and profitability remain outside this evidence.

## Hot Path Overview

The live path is triggered by new market data, not by a fixed schedule alone.

At a high level:

1. market-data ingestion persists a new bar
2. Postgres emits a notification
3. `TraderService` receives the notification and coalesces execution
4. `run_cycle(...)` loads the decision context
5. the injected strategy emits candidate orders
6. the injected risk pipeline filters them
7. the broker submits surviving orders
8. broker responses, fills, and portfolio refreshes are persisted

This is the system’s hot path because it is the latency-sensitive loop that determines whether a fresh market event
becomes a trade decision.

## Startup Path

Startup is part of the hot-path architecture because it defines the initial truth from which all later cycles run.

### 1. Configuration and injection

The wrapper script loads YAML and environment values, constructs the strategy object, constructs the risk pipeline,
and injects both into `TraderService`. This is a deliberate architectural boundary: the runtime never owns user-code
loading as a first-class concern.

### 2. Long-lived runtime object creation

`TraderService` constructs:

- the event store
- a persistent broker instance
- runtime control settings such as cadence and notification channel

Strategy and risk instances are reused across cycles rather than rebuilt on every invocation.

### 3. Run-session start

The service records a run session before entering the live loop. This establishes the audit boundary for the live
runtime instance.

### 4. Startup recovery

Startup recovery runs before the service begins processing market-data notifications.

Supported modes:

- `resume`
- `fail_closed`

Behavior:

- inspect local open `order_events`
- inspect broker open orders
- append local transitions for stale or changed orders
- adopt in-scope broker-open orders that are missing locally
- fail closed if out-of-scope broker orders are present

This is **local-state reconciliation against broker truth**. It is not an execution mode and it must not be confused
with order submission.

### 5. Alpaca portfolio reset and validation

When live trading is configured with broker-backed portfolio state:

- account cash and positions are fetched from Alpaca
- local `position_snapshots` are overwritten from the broker account
- the broker portfolio is validated against configured symbols and asset class

If the broker account is outside the configured universe, startup aborts. This is a deliberate fail-closed rule.

### 6. Metrics worker startup

The metrics worker starts after recovery and portfolio reset. This ordering matters: metrics should observe the same
broker-backed truth that the live runtime will trade against.
The worker shell owns broker/event-store reads, retained baseline/peak state, sleeps, logging, and persistence. Runtime
metrics sample math and persisted snapshot records are built through pure helpers from explicit positions, cash, prices,
timestamps, run IDs, and configured symbols.

## Steady-State Realtime Path

### 1. Notification receipt

The streamer persists bars and emits Postgres `NOTIFY` payloads containing:

- symbol
- timeframe
- timestamp
- asset class
- source

`TraderService` listens on the configured channel and receives these notifications as the primary realtime trigger.

### 2. Trigger coalescing and duplicate suppression

The service tracks the most recent notification key and timestamp so duplicate notifications do not cause redundant
cycle execution. This is an existing optimization and also a correctness guard.

### 3. Cycle invocation

`TraderService` calls `run_cycle(...)` with:

- the persistent broker instance
- the injected strategy
- the injected risk manager
- the event store
- the loaded config
- the service-owned control snapshot provider

This preserves object reuse and avoids rebuilding core runtime dependencies in the hot path.

### 4. Broker-backed portfolio load

For Alpaca live trading, the cycle loads current broker account state rather than trusting cached local intent. This
load also validates broker positions against the configured universe after symbol and asset-class normalization.

### 5. Market-data readiness and staleness checks

The cycle attempts to ingest or fetch bars, then falls back to recent stored bars when appropriate. The cycle skips
trading if no usable fresh data exists.

### 6. Strategy emission

The injected strategy receives the market context and emits candidate orders. The strategy is responsible only for
expressing trade intent, not for authorizing or reconciling that intent.

### 7. Risk filtering

Candidate orders are enriched with runtime metadata and passed through `RiskPipeline`.

The pipeline receives `RiskContext`, which includes:

- current positions
- active local orders (run-local memory in backtests; existing SQL projection in paper)
- price lookup
- run and cycle identifiers
- decision timestamp
- halt state

Risk managers run sequentially. Approved orders flow forward; rejected orders are persisted and logged with explicit
rejection reasons.

### 8. Broker submission

Orders that survive risk checks are submitted through the broker adapter.

For Alpaca:

- client order IDs are deterministic
- existing local order history is consulted for idempotency
- targeted reconciliation is preferred over repeated broad scans in the submit hot path

### 9. Broker response and fill handling

Broker responses are normalized into canonical status values and recorded. When fills occur:

- `fill_events` are appended
- Alpaca-backed portfolios are refreshed from the broker rather than locally inferred from order intent

### 10. Cycle summary

The cycle emits a summary covering:

- orders emitted
- orders rejected locally
- orders validated
- orders submitted
- broker responses

This makes the hot path externally reviewable from logs alone.

## Sequence Diagram

```mermaid
sequenceDiagram
    participant Stream as MarketDataStreamRunner
    participant PG as Postgres
    participant Service as TraderService
    participant Cycle as run_cycle(...)
    participant Strategy as Injected Strategy
    participant Risk as RiskPipeline
    participant Broker as AlpacaPaperBroker

    Stream->>PG: persist bar event
    Stream->>PG: NOTIFY market_data
    PG-->>Service: notification payload
    Service->>Cycle: invoke cycle with persistent broker/strategy/risk
    Cycle->>PG: load recent bars / record cycle start
    Cycle->>Broker: get_account + get_positions
    Cycle->>Strategy: emit candidate orders
    Strategy-->>Cycle: orders
    Cycle->>Risk: evaluate orders with RiskContext
    Risk-->>Cycle: approved + rejected
    Cycle->>PG: persist rejected order events
    Cycle->>Broker: submit approved orders
    Broker-->>Cycle: normalized broker responses
    Cycle->>PG: persist order/fill/run events
    Cycle->>Broker: refresh portfolio after fills when needed
    Cycle->>PG: persist portfolio snapshot / cycle finish
```

## Risk Management in the Hot Path

Risk is not a post-processing concern. It is part of the core execution path between strategy intent and broker
submission.

### Placement

Risk runs after order enrichment and before broker submission.

### Input model

`RiskContext` is the runtime contract for risk evaluation. It gives risk managers the minimum state they need to
make consistent decisions:

- positions
- active orders and, in backtests, declared immutable terminal history
- prices
- run/cycle identity
- decision timestamp
- halt state

Risk approval/rejection splitting is implemented as a pure functional-core helper. Orders with explicit
`client_order_id` are matched by that ID; anonymous order intents are matched by object identity so one approved
anonymous order does not accidentally approve every anonymous order in the batch.

Before risk evaluation, strategy order intents are normalized and enriched through immutable cycle-order helpers. Those
helpers own deterministic client-order IDs, price attachment, run/cycle identity, asset class, and time-in-force fields;
the surrounding cycle shell owns strategy calls, logging, broker submission, and persistence.

Market-data readiness is assessed by a pure helper that returns missing/stale/fresh state, latest timestamp, and age.
The cycle shell logs that result and decides whether to call the strategy, keeping freshness policy separate from
logging and event-store access. Streaming mode uses the same pattern for one event at a time: per-event freshness is
calculated as data, while the stream worker owns queueing and stale-event logs.

### Open-order guard behavior

The open-buy guard prevents the engine from stacking multiple open buy orders for the same symbol when earlier ones
have not yet reached terminal state. This is especially important in the live loop where market-data notifications may
arrive faster than broker fills settle.

### Persistence and logs

Risk rejections are:

- persisted into `order_events`
- logged explicitly at runtime

This keeps risk behavior explainable both from logs and from the event store.

Cycle order and fill records are built through immutable payload helpers before event-store writes. The cycle shell owns
UUID generation, fallback timestamps, broker response matching, logging, and persistence; timestamp ordering and record
shape are deterministic functional-core helpers. Terminal broker timestamps use a pure resolver that preserves broker
time when it sorts after local lifecycle rows and nudges stale or equal timestamps forward by one microsecond.
Metrics snapshots follow the same boundary: portfolio cash, priced positions, exposure, symbols, and asset class are
converted into a deterministic JSON payload before the event-store write.

## Broker and Internal-State Reconciliation

### Startup recovery modes

`TraderService` supports two startup recovery modes:

- `resume`
- `fail_closed`

`resume` is the normal live mode. `fail_closed` is for cases where any unresolved broker-open state should prevent
the service from starting.

### Local-open closure

If local history says an order is still open but broker reality does not confirm that order, the runtime appends a
terminal local event with `rejection_reason="reconciled_missing"`. This removes stale blockers without rewriting
history.

Order and fill event records are built through immutable payload helpers before they are written to the event store.
The recovery shell owns broker reads, timestamps, event IDs, and persistence; the payload builders keep the recovery
record shape deterministic and directly testable.

### Broker-open adoption

If broker-open orders exist in the configured universe but are missing locally, the runtime adopts them into local
order history. This ensures risk and audit state reflect the real broker state the service is inheriting.

### Clean-start semantics

`run_order_recovery.py clean-start` is not a broker action. It closes **local open orders only** in the configured
universe. Its purpose is to reset local order-state assumptions, not to cancel broker orders.

### Portfolio reset and mismatch handling

Portfolio reset is separate from order recovery:

- startup sync overwrites local portfolio snapshots from Alpaca
- then validates those positions against configured symbols and asset class
- mismatch causes immediate failure

This ordering ensures local state is made truthful even when the service later refuses to trade.

## Maintenance Procedures and Rationale

### `report`

Use `report` when the operator needs a read-only view of:

- local open order state
- broker open order state
- universe mismatch conditions

Rationale:
inspection should be possible without any state mutation.

### `reconcile`

Use `reconcile` when local order history and broker reality have diverged.

Rationale:
the engine needs local state repaired so runtime guards, idempotency logic, and operator diagnostics reflect the
current broker world.

### `clean-start`

Use `clean-start` when local open-order assumptions should be cleared before a new service run, but broker state
should remain untouched.

Rationale:
state cleanup and trade execution are intentionally separated so maintenance does not silently become a broker-side
control plane.

## Performance Characteristics

### Existing optimizations

- `TraderService` owns a persistent broker instance instead of rebuilding the broker each cycle.
- Strategy and risk instances are injected once and reused across cycles.
- Postgres `LISTEN/NOTIFY` is used for cycle triggering instead of polling for new bars.
- Duplicate notification suppression reduces redundant cycle execution.
- Single-flight behavior prevents overlapping work in the realtime loop.
- Submit-time reconciliation avoids repeated broad `GET /v2/orders` scans when a targeted broker lookup is sufficient.

### Pending optimizations

- Reduce repeated `get_account` / `get_positions` calls across metrics sampling and cycle execution.
- Make broker refresh boundaries more explicit so metrics and trading do not duplicate the same remote reads unnecessarily.
- Profile strategy and risk execution for reusable bar-window or price-lookup work.
- Review remaining hot-path queries against the event store for opportunities to reduce repeated reads.

These are optimization candidates, not current correctness gaps.

## Proposed snapshot ownership and admission boundary

The [account snapshot and risk admission proposal](strategy_and_risk.md#proposed-account-snapshot-and-risk-admission-contract)
is accepted by the PO. It distinguishes correctness changes from the performance work; none of the following is
implemented by documenting it. The history/context portion is now delivered: backtests use bounded run-local state
and immutable nested risk inputs. Paper recovery and full account admission remain separate.

One host owner per account/session would apply lifecycle updates and increment a monotonic account version whenever
cash, positions, active orders, reservations or economic account actions change. Capture detached strategy inputs at
version V. Independent signal/indicator calculations may run concurrently inside strategy work, but all results gather
before risk or submission. Risk managers execute in declared order, with no concurrent account mutation during local
admission. The proposal retains explicit output ordering and separates actual balances from commitments.

Before admission, compare V with current account state and recheck a separate control version. A changed account makes
the proposal stale: record the reason and submit none. Do not rerun a stateful Python strategy invisibly or pretend its
internal state rolled back. The next scheduled decision receives current state. A backtest normally has no external
fill racing its callback; its chronological event loop applies due fills/actions before snapshot capture.

Before each external submission, check current control authority again. A later confirmed fill updates the account and
revalues remaining reservations; if the new state cannot support unsubmitted commitments, stop new submissions and
release only commitments never sent. Already-sent orders remain obligations until confirmed terminal. A multi-order
external operation can partially succeed even if local admission was atomic. Paper orchestration must retain explicit
partial/uncertain state and reconciliation; no simulated complete-basket promise extends to Alpaca.

Implemented halt ownership:

- Backtests use explicit run-local halt state, initially false unless supplied; process cancellation remains separate.
  They do not consume a paper account's global halt row inside each risk check.
- Paper loads authoritative control at startup, with a default maximum age of five seconds and refresh interval
  of one second, both configurable with refresh strictly shorter than maximum age. Measure age using a monotonic clock.
- Notifications may accelerate refresh but do not renew authority without a successful authoritative read. Periodic
  refresh covers missed notifications; query failure never renews freshness or clears an existing halt. A known control
  read failure blocks new admission immediately, even before the age budget expires.
- An observed halt applies immediately; a halt not yet observed has the explicitly declared freshness bound. A current
  unhalted snapshot is not a claim of zero-latency distributed halt delivery. Stale/unavailable authority blocks submit.
- Only existing authorized operator commands clear a halt. Risk code and research workers cannot clear it. Every session
  sharing the account's control scope must observe the same authority, with its own freshness validation.

Existing order/cycle/risk logs remain. Control emits `runtime.control.changed` and `runtime.control.order_blocked`
with `global_halt`, `replay_halt`, `control_stale` or `control_unavailable`, host-local version, age and applicable
run/cycle/client-order identity. The existing `risk_context_halt_query_failed` warning now means admission is blocked;
its former not-halted fallback is removed. No history buffers or worker payloads are logged. Account-version and
reservation-specific reasons remain part of the later admission implementation.

The in-memory history implementation and backtest integration are delivered. The replay risk phase no longer scans
order history or reads SQL for lifecycle timestamp ordering. Backtests now also use explicit run-local control
without SQL halt reads. Paper service control refresh uses its own read-only connection and never executes a halt
SELECT in the risk/order loop. Standalone trading cycles load once and fail closed when that authority expires. Existing cycle/order/risk logs and synchronous persistence remain in place. See
[measured history scaling and parity](testing.md#risk-history-development-evidence) for bounded performance evidence.
This does not implement restart/resume, asynchronous persistence, reservations or complete paper release qualification.

## Failure Modes

### Stale or missing market data

The cycle skips trading. This prevents the runtime from acting on incomplete or obsolete information.

### Broker universe mismatch

The runtime fails closed. A live engine must not trade against an account whose state does not match the configured
instrument universe.

### Uncertain broker outcome (`error`)

The runtime preserves explicit error state and requires reconciliation before treating the order as resolved. This
prevents the engine from guessing whether a broker action actually completed.

### Stale local order state

Startup recovery or operator reconciliation repairs local history. The engine must not leave old local-open orders in
place indefinitely when broker reality no longer supports them.

### Operator misuse of maintenance commands

Maintenance commands are intentionally separated from normal trading execution. `clean-start` is local-only so that
maintenance does not silently become broker execution.

## Persistence ownership and publication boundary

The accepted [durability contract](event_store.md#proposed-asynchronous-durability-contract) now has one writer-owned
PostgreSQL connection, immutable atomic groups, bounded deferred evidence and contiguous-prefix receipts. Fresh core
replay uses this boundary: `BacktestRunner` supplies a `ReplayEventStore` with bounded retention facts and existing
risk history. Cycle entry skips its former flush only when this run-owned state is present. Policies, financing cursors,
pending exposure and basket plans come from working memory rather than SQL behind the writer.

Immediate response/fill/account groups and recorded-open transitions publish working account/history only after
whole-group admission. Capacity or encoding failures restore local tentative state; a subsequent writer failure
invalidates the attempt. Final drain precedes database-derived accounting, result construction and confirmed core
success. Existing fill/decision logs remain; buffered baskets use `execution.basket_admitted` and expose stream
accepted/committed sequences, while `execution.basket_committed` remains a synchronous commitment fact.

This lets E1–E8 trials overlap computation and evidence retention while preserving a readable completed core result.
Crash-tail loss and fresh replay are the accepted tradeoff; strategy resume is absent. Explicit run-to-stream ranges,
committed progress and outer research/Console artifact receipts remain the publication task. Paper durable-intent
integration also remains separate: it must confirm intent before external submission and resolve ambiguous outcomes
by stable client identity. This replay change grants no new paper-order guarantee or recovery permission.


## Complete strategy decision boundary

The cycle keeps its existing queue coordinator, but each strategy queue item is now a complete gathered proposal with
captured account/control authority. It awaits its submission-stage acknowledgement before generating the next decision.
This preserves stateful strategy sequencing while allowing internal indicator/signal computation to gather first.
Removing the coordinator's queues is separate work; no thread-based compute speedup is claimed here.

Admission performs no SQL history query: managers receive detached actual positions, current host obligations and
bounded history. The runner owns one `AccountAdmissionState` across all symbols/timestamps, with final admission count
and a pure immutable reservation book. Manager output is validated completely before any proposal can reach the
broker. Pending lifecycle events and account-action/accrual boundaries update this state on the replay owner, with
retained mark clocks. Optional detailed evidence controls do not disable the accounting rules.

Core and research composites expose their individual leaves through `RiskManager.components()`, preserving order,
implementation identity and per-manager traces. Managed risk receives a typed detached account snapshot and run count
through the closed JSON contract. See [policy and changed outcomes](strategy_and_risk.md#gathered-strategy-admission-in-actual-replay).

Paper injects its recovered scoped history into the same cycle. Full reservation/account reflection integration is
still a separate paper boundary: a successful startup snapshot alone cannot authorize continuing from stale state.
