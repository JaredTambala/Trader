# Runtime Hot Path And Reconciliation

This is the code-level walkthrough of the integrated execution path: resource ownership, decision computation,
account admission, evidence persistence and failure handling. Start here; [execution](execution.md) defines lifecycle
semantics, [strategy and risk](strategy_and_risk.md) defines account/manager contracts, and
[event store](event_store.md) defines storage primitives.

The source map covers the research runtime based on `ff060ec` and the integrated confirmed-paper execution owner
from `83977b3`, plus the integrated causal managed-worker protocol from `9ff5e65`. The transport integration evidence
separates startup-sensitive short E1 measurements from replay cost. Shared indicator caching has no retained implementation.
[Product state](../../../docs/product_state.md#current-integrated-development-evidence) separates implemented behavior,
indicative measurements and deferred release qualification. Notion owns task status.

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

There is one ordered execution dependency: acquire causal inputs, fully gather a strategy decision, validate and
reserve approved orders, execute, update the account and record evidence. The storage worker can commit earlier
admitted evidence while a replay computes its next decision. Risk and broker mutation do not run as independent
concurrent pipeline stages.

### Source and ownership map

Paths below are relative to `src/trader/` unless they explicitly name another package. Links open the implementation;
tests in the [contract verification map](testing.md#hot-path-documentation-contract-map) exercise these boundaries.

| Boundary | Implementation owner | Lifetime and effects |
| --- | --- | --- |
| Replay scheduling and terminal result | [`backtest/core.py`](../backtest/core.py), [`backtest/replay.py`](../backtest/replay.py) | One run; initial SQL/capture reads, chronological simulation, final SQL accounting and completion barriers |
| Cycle shell | [`cycle/core.py`](../cycle/core.py), [`cycle/pipeline.py`](../cycle/pipeline.py) | One cycle; lifecycle evidence, authority checks, portfolio/data selection and outcome |
| Compute resource | [`cycle/coordinator.py`](../cycle/coordinator.py) | One `asyncio.Runner` per run; same-thread, single-flight gather and cleanup |
| Strategy/risk transition | [`cycle/proposals.py`](../cycle/proposals.py), [`cycle/stream_pipeline.py`](../cycle/stream_pipeline.py) | Detached snapshot, complete proposal, ordered manager results, ordered submission |
| Account commitments | [`cycle/admission.py`](../cycle/admission.py), [`portfolio/reservations`](../portfolio/reservations) | Replay or recovered-paper reservation book, with confirmed lifecycle updates |
| Risk facts | [`risk/history`](../risk/history), [`cycle/risk_history.py`](../cycle/risk_history.py) | Bounded lifecycle owner, immutable views and rollback checkpoints |
| Halt authority | [`control`](../control) | Replay-local memory or service-owned independently refreshed global snapshot |
| Deferred replay evidence | [`backtest/evidence.py`](../backtest/evidence.py) | One fresh run's working facts, grouped admission and failure restoration |
| Storage coordination | [`event_store/evidence/writer.py`](../event_store/evidence/writer.py), [`event_store/evidence/postgres.py`](../event_store/evidence/postgres.py) | Writer thread owns write connection; watchdog observes deadlines; producer can block on bounded admission or receipts |
| Successful publication | [`backtest/completion.py`](../backtest/completion.py), [`research execution`](../../trader_research/experiments/backtests/execution.py) | Core durability validation precedes separate research artifact publication |
| External service recovery | [`runtime/account_recovery`](../runtime/account_recovery), [`runtime/service.py`](../runtime/service.py) | Scoped startup/periodic recovery, independent control/metrics workers, serial cycle dispatch |

### Execution modes and their remaining I/O

| Concern | `BacktestRunner` | Standalone `run_cycle` | Alpaca `TraderService` |
| --- | --- | --- | --- |
| Strategy lifetime | Injected object reused for the run; author owns state partitioning | Caller supplies object; reuse is caller-owned | Injected object reused for service run |
| Compute loop | One run-owned coordinator | Owns/closes one unless supplied | One run-owned coordinator |
| Bar reads | Preloaded causal replay reader; no per-decision strategy-history SQL | Supplied reader or ordinary stored reads | Stored recent bars after trigger/ingestion |
| Risk history | Fresh bounded owner shared across symbols | Backtest callers share their owner; external callers require recovered history and execution owner | Recovered account-scoped memory required before external dispatch |
| Portfolio/reservations | Shared working portfolio and run-owned commitments | Caller supplies reusable state; external Alpaca requires recovered execution owner | Recovered portfolio/history/commitments; confirmed fills update locally; periodic recovery still polls |
| Persistence | Synchronous default; opt-in deferred replay owner | Flushes at entry without run-owned working evidence | Ordinary cycle barriers remain; buffered `submitted` is not a pre-submit durability receipt |
| Control | Local state, no SQL or wall-clock expiry | Supplied authority, or one initial trading read | Dedicated refresh worker; cycle reads memory with freshness checks |

### One replay decision, in code order

1. `BacktestRunner.run()` starts `perf_counter`, binds diagnostic context and owns `CycleCoordinator`. Setup loads
   bars/capture timing, builds the portfolio, bounded history and admission owner, and records the run. The started
   session is flushed before simulation. A SQL-backed attempt cannot reuse an existing run identity.
2. The runner schedules completed-information timestamps. `per_symbol` invokes a cycle for each newly available
   symbol; `universe_snapshot` invokes one decision only with complete aligned coverage. Both share the account.
   With recorded-open execution, due account actions and pending fills are applied at their scheduled boundaries
   before later decisions. See [the chronological policy](execution.md#chronological-recorded-open-replay).
3. `run_cycle()` prepares stable strategy/risk metadata through the coordinator, applies evidence filters, and flushes
   only if `working_evidence` is absent. It records cycle start and checks current control. Replay supplies its
   portfolio and cutoff-bound reader; external paper paths have different loading behavior, as the table shows.
4. The coordinator runs data acquisition and strategy gathering. `gather_proposal()` captures a detached actual
   portfolio/account version and control version, consumes the entire selected strategy iterator, normalizes order
   identities/quantities/prices and closes the iterator. A late raised exception cannot submit an earlier yielded
   order. Optional maintained scalar signals can still log/skip individual failures; complete gather does not turn
   a helper's deliberately caught exception into a required-computation failure.
5. `admit_proposal()` rechecks account/control versions. It rejects a stale whole proposal without retrying arbitrary
   stateful strategy code. Manager leaves execute in declared order for each proposal; malformed identity/cardinality
   or quantity expansion fails. Each final approval reserves capacity before the next order is considered. Created
   evidence is not itself an obligation. History, actual holdings and outstanding commitments are distinct inputs.
6. `_admit_orders()` publishes created/rejected/validated order facts and per-manager evidence together. Only after
   successful admission does it replace the account book and final admission count. Failure restores the prior book.
7. `_submit_orders()` handles approved orders in proposal order. It checks control, records submitted intent, then
   checks control again immediately before the synchronous broker invocation. There is no per-order executor hop.
   Broker calls occur outside evidence builders. A local pending broker may supply a reversible submission checkpoint;
   external broker requests cannot be rolled back by a local transaction.
8. Replay response, fill and complete-account writes enter `admit_transition()`. The lifecycle observer updates risk
   history and commitments outside optional evidence filters. Failed admission restores tentative portfolio/history,
   counters and reversible local broker state. After admission, later writer failure invalidates the attempt; it does
   not restore Python strategy state or rewind simulation to a committed prefix. The next decision can see admitted
   working state while an independent SQL reader sees only the earlier committed prefix.
9. Cycle metrics, snapshots and outcome use the same owner. `decision.completed` means a decision completed, not that
   the backtest result is durably published. The coordinator cancels/awaits outstanding child tasks before reuse.
   Native compute or custom async work is allowed inside strategy computation; no host calculation pool is introduced.

### Persistence, blocking and completion

`ReplayEventStore` coordinates bounded policy/interval/basket facts with the existing risk owner. It avoids querying
writes that may still be queued. The producer freezes each evidence group before admission. Payload encoding and
validation still cost producer time; a full/old queue can block it. Backpressure is deliberate, not dropped evidence.

The writer owns the PostgreSQL write connection. It commits complete consecutive groups, domain rows, ledger digests
and the stream watermark in one transaction. Domain operations retain their order; new ledger identities share one
bounded INSERT. Only acknowledged commitment advances receipts. The producer's read connection is separate and does
not silently flush. `transaction()` waits for commitment even on a buffered store; `group()`/replay admission can return
with a ticket. A ticket proves acceptance, not persistence. See [writer semantics](event_store.md#ordered-evidence-writer).

After simulation, the runner closes compute and drains before reading SQL for final trade/account statistics.
It constructs the result and completion metadata, records terminal status, and waits for that later lifecycle write.
Owned store teardown must also succeed before `BacktestRunner.run()` returns successfully. Research closes its
managed implementations and verifies core completion before publishing its separate canonical artifact; publication
failure is not permission to rerun strategy code under the same identity. Empty/failed/partial runs retain their
explicit coverage/status rather than acquiring a successful replay receipt by inference.

The stopwatch includes runner setup/replay/accounting and owned cleanup. It excludes an outer application's artifact
save and fresh-process reopen; integrated measurements include those separately. No timing budget relaxes financial
comparison, and an enqueue-only measurement is not a complete-run speedup.

### Failure and recovery boundaries

| Failure | What is restored or refused | What is not promised |
| --- | --- | --- |
| Gather/validation failure | No earlier yielded proposal reaches broker submission | Rollback of arbitrary strategy-private state |
| Stale account/control | Whole proposal rejected, or unsent order blocked at submit check | Automatic strategy retry or zero-latency distributed halt |
| Evidence admission failure | Tentative account/history/retention state restored; local reversible intent restored where supported | Undoing an external order |
| Background SQL failure | Sticky writer failure stops admission/receipt success; attempt cannot publish success | Automatic rewind/resume from durable prefix |
| Timeout/blocked writer | Waiters fail within policy; writer retains connection ownership until safe closure | Killing a blocked Python thread or caller closing its connection |
| External broker uncertainty | Retain explicit error; scoped recovery requires positive resolution | Treating missing lookup as cancellation or exactly-once network execution |

### Managed Python and maintained computation

[`ManagedDecisionStrategy`](../../trader_research/experiments/implementations/isolation/adapters.py) sends one full
initial window, then ordered identities and changed bar values through
[`WindowEncoder`](../../trader_research/experiments/implementations/isolation/window_transport.py). The worker validates
consecutive sequence/predecessor, scope, cardinality and cutoff before reconstructing the complete `DecisionContext`.
Removed identities evict old bars; revisions replace their values. Both ends retain only the previous bounded window.
Account, training labels and manager-selected risk history remain fresh complete snapshots. The worker still rebuilds
closed bar values and the host still waits for a complete `DecisionResult`; delta transport removes repeated host
serialization, not all per-window work. There is one managed protocol, with no fallback full-window reader.

Fresh workers/trials start with a reset and fresh researcher state. Runtime/source changes require recapture and
readmission. Worker startup, supervision, serialization and terminal cleanup remain costs; no database/broker authority
or new mount is introduced. See [the protocol](../../trader_research/docs/architecture.md#causal-managed-python-window-transport)
and [integration evidence](testing.md#managed-window-transport-integration).

Maintained [`compute_signal_map`](../../trader_standard/bar_signals.py) calls `Signal.evaluate` once per signal and
uses the returned value and indicator observations. It does not share an indicator cache across signals or maintain
incremental EMA/RSI state. This preserves finite-window math and keeps custom Python authoring ordinary.

### Observability and verification

Run/cycle/order identities connect strategy, risk, execution and storage logs. Human and JSON rendering share the
same structured event vocabulary; ContextVar state is copied for each coordinator call. Thread/process boundaries
carry explicit diagnostic context. Logs describe computation, admission, drain and publication separately; progress
counts and writer health do not certify publication. Useful existing diagnostic events are retained; no bar/history
payloads or credentials are required to explain the path.

The [contract map](testing.md#hot-path-documentation-contract-map) links these statements to code and behavioral tests.
Documentation link/example checks alone do not establish semantic agreement with prose.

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

### 4. Bounded external paper account recovery

Alpaca service startup now enters `trader.runtime.account_recovery` before any strategy callback, control worker,
metrics worker or notification dispatch. Supply an explicit remote account ID and complete local-history inception
through [paper recovery settings](configuration.md#paper-account-recovery). The current run persists that scope in
`runs.config_snapshot.paper_account`; a symbol or account display label is not proof of ownership.

Recovery reads the actual broker account, positions and a bounded complete open-order page. It verifies configured
account/universe membership, then reads local lifecycle evidence and cumulative fill deltas under PostgreSQL statement
deadlines. The raw-order and fill budgets each default to 100,000 rows, with a one-row overflow probe. Exceeding either
budget blocks startup; it never discards old active orders to retain recent terminal orders. This is a conservative
bounded raw-history reader, **not a scalable latest-order projection**. A busy account may require an explicitly larger
startup budget or a later projection implementation.

Terminal facts are selected by the final decision-time union of manager count/horizon/strategy requirements. Every
active obligation remains, including orders older than that terminal window. Missing declared coverage, unscoped local
trading evidence, foreign client IDs and ambiguous broker lookup outcomes block. A missing/failed lookup is never a
cancellation acknowledgment. `pending_cancel` and `done_for_day` remain uncertain rather than being mapped to canceled
or filled. Startup rejects unresolved uncertainty and reports the affected client identities in the raised error.

The broker account/open-order snapshot is read twice to detect changes during recovery. This does not make separate
provider reads atomic or prevent later venue events. Fresh completed bars supply marks; unfinished intervals and
future ingestion are excluded, and actual completed-mark times are retained for short-policy age checks. Startup
rejects insufficient funds, missing marks, unsupported short commitments and exhausted active capacity.

### 5. Publish the recovered account

`RecoveredPaperAccount` contains a bounded `RiskHistory`, an immutable `ReservationBook` and retained source-order/run
provenance. Recovery adopts old facts into the current service session explicitly. The book starts from **actual broker
cash and positions** and installs cumulative fills as already observed commitments. It does not replay those fills
against holdings a second time. Outstanding quantity, conservative prices and remaining fee budgets stay reserved.

Changed order facts, newly observed fill deltas and a complete account snapshot are published in one synchronous
transaction. A failure rolls back the whole publication. Repeating the recovery or starting a fresh service session
with the same evidence does not duplicate order/fill facts. Readiness is logged only after successful publication.

The service supplies scoped history, actual portfolio and its reservation owner to every cycle. Risk consumes memory,
not a global order-history query. Both portfolio-source modes use the recovered account. Confirmed broker executions
advance cumulative quantity/notional/fees without broad per-fill or cycle-entry account reads. One
`SessionAdmissionCounter` retains final admissions across cycles and recovery baselines. Periodic and human-requested reconciliation use
the same bounded recovery boundary; failure invalidates readiness, stops further dispatch and records the enclosing
service run as failed. Reconciliation advances
the baseline version. Existing order/cycle/control logs remain, with `runtime.recovery.ready` adding state version,
active/terminal counts, raw rows inspected and updates; `runtime.recovery.blocked` names the failure reason. Account
payloads, history buffers and credentials are not logged.
The existing `trader.runtime.service.broker_account_summary` remains useful: after committed recovery it reports
actual cash, configured symbol count, matched position count, zero mismatches and the baseline version. A blocked
recovery cannot emit this successful baseline summary; obsolete snapshot-deletion/reset logs are removed.

The execution owner starts from the recovered immutable reservation baseline and advances it for admissions and
confirmed executions. Stable broker/execution identities and cumulative economics prevent duplicate charges.
The owner lock serializes snapshot capture, admission and account publication; strategy computation occurs outside
that lock, so a delivered fill changes the version and invalidates stale proposals. Unknown/conflicting evidence
blocks for recovery. The public `recovered_account.reservations` remains the last recovery baseline, not the changing
working book. Existing recovery continues to poll; this tranche installs no external event subscription and changes
no periodic refresh policy. Local reservations never imply atomic external fills.

### 6. Metrics worker startup

The metrics worker starts after recovery and complete account publication. This ordering matters: metrics should observe the same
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

### 4. Portfolio source after recovery

The service supplies the same actual portfolio, history and execution owner in both portfolio-source modes.
Synchronous submission responses and `TraderService.apply_paper_execution_update` apply normalized cumulative broker
facts to that owner and publish complete account snapshots. Neither path polls balances per fill. An external direct
cycle missing the recovered execution owner is rejected before strategy or broker submission. Periodic/human recovery
still supplies replacement baselines; the explicit update entry does not install a broker streaming subscription.

### 5. Market-data readiness and staleness checks

The cycle attempts to ingest or fetch bars, then falls back to recent stored bars when appropriate. The cycle skips
trading if no usable fresh data exists.

### 6. Strategy emission

The injected strategy receives detached account and market inputs. The coordinator fully gathers and closes the
selected decision iterator before risk. Strategy code expresses intent; the host owns authorization and reconciliation.

### 7. Risk filtering

Candidate orders are enriched with runtime metadata. `admit_proposal()` evaluates the injected manager composition
leaves in configured order, validates each result and reserves final approvals in proposal order. A `RiskPipeline`
provides composition, but the host admission boundary owns complete-proposal validation and account mutation.

The pipeline receives `RiskContext`, which includes:

- current positions
- active orders and declared terminal history (run-local memory in backtests; recovered account-scoped memory in Alpaca services)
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
    Cycle->>Cycle: read recovered account/version
    Cycle->>Strategy: capture detached account; gather complete decision
    Strategy-->>Cycle: complete ordered proposal
    Cycle->>Cycle: recheck account/control versions
    Cycle->>Risk: ordered manager leaves with scoped RiskContext
    Risk-->>Cycle: validated outcomes; reserve final approvals
    Cycle->>PG: persist rejected order events
    Cycle->>Broker: submit approved orders
    Broker-->>Cycle: normalized broker responses
    Cycle->>PG: persist order/fill/run events
    Cycle->>Cycle: apply confirmed cumulative fill delta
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

Before risk, the host assigns stable client-order identities and rejects duplicate proposal identities. Each manager
returns an outcome for the original order identity with validated cardinality and non-expanding quantity. The
standalone `RiskPipeline` API and pure helper utilities do not replace this gathered runtime admission contract.

Before risk evaluation, strategy order intents are normalized and enriched through immutable cycle-order helpers. Those
helpers own deterministic client-order IDs, price attachment, run/cycle identity, asset class, and time-in-force fields;
the surrounding cycle shell owns strategy calls, logging, broker submission, and persistence.

Market-data readiness is assessed by a pure helper that returns missing/stale/fresh state, latest timestamp, and age.
The cycle shell logs that result and decides whether to call the strategy, keeping freshness policy separate from
logging and event-store access. Streaming mode uses the same pattern for one event at a time: per-event freshness is
calculated as data, while the sequential cycle coordinator owns ordering and stale-event logs.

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

`resume` accepts a fully resolved baseline that can include outstanding obligations. `fail_closed` rejects a baseline
with any remaining active obligations. Both modes reject unresolved broker state.

### Local-open uncertainty

Scoped external service recovery requires positive broker evidence for every local active order. If a complete open
listing omits an order, recovery performs a targeted lookup by its stable broker ID. Missing IDs, failed lookups,
unknown outcomes and conflicting account/order identities block readiness. Cancellation is recognized only from a
confirmed terminal response. This is deliberately stricter than the local maintenance helpers' historical
`reconciled_missing` convention; those helpers are not the external service startup authority.

### Broker-open adoption

If broker-open orders exist in the configured universe but are missing locally, the runtime adopts them into local
order history. This ensures risk and audit state reflect the real broker state the service is inheriting.

### Clean-start semantics

`run_order_recovery.py clean-start` is not a broker action. It closes **local open orders only** in the configured
universe. Its purpose is to reset local order-state assumptions, not to cancel broker orders.

### Account publication and mismatch handling

Scoped external recovery validates the complete account and order baseline before publishing any changes. It commits
changed order facts, newly observed fill deltas and the complete actual portfolio together. Mismatched broker state
blocks without replacing the last complete local account snapshot. This avoids exposing a partly reconciled account
as ready. The obsolete service branch that deleted every portfolio snapshot before validation has been removed.
Pure portfolio normalization remains shared with recovery; it has no persistence or readiness authority.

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

### Remaining implementation boundaries

The integrated replay avoids repeated risk-history SQL, per-cycle loop construction, duplicate signal/evidence
calculation and unconditional cycle-entry writer drains. [Indicative complete-run evidence](testing.md#indicative-integrated-development-evidence)
measures these changes together without claiming scientific E1–E8 acceptance or release certification.

Confirmed paper updates now advance the recovered account owner without broad cycle-entry or per-fill balance reads.
Coherent periodic account merging and durable pre-submit intent remain separate. No new external execution subscription
is installed; existing reconciliation polls for undelivered outcomes. Metrics use their configured source, with local
snapshots as the default. These remaining paper limits do not block historical E1 research.

Shared indicator reuse and host compute parallelism are not implemented. Managed workers use bounded causal bar
deltas while retaining full account/risk context. Measurements apply to their named workloads, not every research idea.
See the [current source boundary](#hot-path-overview).

## Snapshot ownership and admission boundary

Replay implements detached strategy inputs, complete gathered proposals, ordered risk and host reservations.
See [the implemented admission contract](strategy_and_risk.md#gathered-strategy-admission-in-actual-replay).
External services share recovered history, actual holdings, reservations and a session counter across cycles.
Both paths check the independently owned [control snapshot](operations.md#freshness-and-failure-behavior).
The detailed replay sequence and rollback boundary are described above; the
[paper intent design](execution.md#proposed-paper-intent-durability-barrier) is explicitly not integrated.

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

Scoped Alpaca startup recovery or service-owned operator reconciliation repairs local history. The engine must not leave old local-open orders in
place indefinitely when broker reality no longer supports them.

### Operator misuse of maintenance commands

Maintenance commands are intentionally separated from normal trading execution. `clean-start` is local-only so that
maintenance does not silently become broker execution.

## Persistence ownership and publication boundary

The [execution walkthrough above](#persistence-blocking-and-completion) distinguishes local group admission,
committed evidence and successful result publication. All three are implemented for fresh replay: working state
advances after admission, core success waits for required evidence and terminal metadata, and research publication
validates the core completion before committing its own artifact. Run-to-stream ranges and committed-prefix
inspection are part of this implementation; they are not pending publication work.

Paper durable intent remains a separate boundary: ordinary buffered `submitted` evidence is not proof of a
committed intent before an external broker call. See the [current storage contract](event_store.md#asynchronous-durability-contract)
and the explicitly [unimplemented paper barrier](execution.md#proposed-paper-intent-durability-barrier).


## Complete strategy decision boundary

The run-owned cycle coordinator gathers a complete proposal with captured account/control authority, then admits
and submits it in order before generating the next decision. Internal queue workers and acknowledgement futures
are removed. One reused async loop preserves custom async compute, while ordered risk and broker/account mutation
stay on the account owner. No thread-based compute speedup is claimed here. Cleanup completes before successful
terminal publication; failures close generators/cancel child work without submitting an incomplete proposal.

Admission performs no SQL history query: managers receive detached actual positions, current host obligations and
bounded history. The runner owns one `AccountAdmissionState` across all symbols/timestamps, with final admission count
and a pure immutable reservation book. Manager output is validated completely before any proposal can reach the
broker. Pending lifecycle events and account-action/accrual boundaries update this state on the replay owner, with
retained mark clocks. Optional detailed evidence controls do not disable the accounting rules.

Core and research composites expose their individual leaves through `RiskManager.components()`, preserving order,
implementation identity and per-manager traces. Managed risk receives a typed detached account snapshot and run count
through the closed JSON contract. See [policy and changed outcomes](strategy_and_risk.md#gathered-strategy-admission-in-actual-replay).

Paper injects recovered history and the execution owner into the same cycle. Confirmed delivered fills advance its
account; uncertain outcomes block further admission. A successful startup snapshot alone cannot certify freshness
indefinitely: periodic recovery and delivered events still determine the ongoing paper account evidence.
