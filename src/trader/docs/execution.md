# Execution

This document describes the execution loop semantics, idempotency rules, and order lifecycle
expectations for the current core runtime.

For architecture-level review, this operational reference is complemented by:

- [Architecture](architecture.md)
- [Runtime Hot Path And Reconciliation](runtime_hot_path_and_reconciliation.md)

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
   - `portfolio_source: alpaca` refreshes cash/positions from Alpaca.
   - `portfolio_source: db` uses local `position_snapshots`.
5) Ingest market data (polling or streaming-lite) and persist bar events.
   - If ingestion yields no new events, the cycle loads the latest bars from the event store.
   - For streamer/backfill workflows, set `market_data.source: noop` and rely on the event store lookup.
6) Skip trading if market data is missing, incomplete or stale.
7) Gather the complete strategy decision against detached actual account/version inputs.
8) Validate every manager output, recheck account/control authority, and reserve final commitments in proposal order.
9) Submit orders (Broker).
10) Persist a portfolio snapshot or refresh broker-backed portfolio state after confirmed fills.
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
   - Fully gather strategy output for the selected scope, then execute approved orders through a deterministic internal broker.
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
- Terminal states: `rejected`, `canceled`, `expired`, `error`

`error` indicates an uncertain broker outcome and must trigger reconciliation before retrying.

### Alpaca status mapping

Alpaca order statuses are mapped into canonical states by `AlpacaPaperBroker`:

| Alpaca status | Canonical status |
| --- | --- |
| `new`, `pending_new`, `pending_replace`, `replaced` | `submitted` |
| `accepted`, `accepted_for_bidding` | `accepted` |
| `partially_filled` | `partially_filled` |
| `filled`, `done_for_day` | `filled` |
| `canceled`, `pending_cancel` | `canceled` |
| `expired` | `expired` |
| `rejected` | `rejected` |
| `held`, `suspended`, `stopped` | `error` |

## Startup Recovery and Reconciliation (Implemented)

The primary runtime reconciliation flow is now service startup, not an ad hoc broker method call.

`TraderService` runs startup recovery before beginning the live loop. The supported startup recovery
modes are:

- `resume`: inspect broker-open orders, repair local `order_events`, adopt in-scope broker-open
  orders into local state, and close stale local-open orders as `reconciled_missing`
- `fail_closed`: perform the same inspection but abort if broker-open orders remain in the configured universe

Startup recovery is local-state reconciliation against the broker. It is not a broker-execution mode.

The runtime behavior is:

- read local open `order_events`
- read broker open orders for the configured universe
- append status transitions to `order_events`
- append `fill_events` when reconciliation reveals fills
- adopt broker-open orders into local state when they are in scope and missing locally
- close stale local-open orders that no longer exist broker-side

`run_order_recovery.py clean-start` is a separate operator tool that closes local open orders in the
configured universe. It does not cancel broker orders.

`TraderService` can also run periodic reconciliation in loop/realtime modes when
`trader_service.order_reconciliation_interval_seconds` is positive. The default for Alpaca paper trading is 60
seconds. Periodic reconciliation calls the broker capability when available and appends `order_events` / `fill_events`;
it never updates or deletes old lifecycle rows.

The unified operator entrypoint is:

<!-- verified: integration:postgres/provider tests/trader/cycle/test_pipeline.py tests/trader/runtime/test_order_recovery.py -->
```bash
uv run python run_operator.py configs/example.yaml status --json
uv run python run_operator.py configs/example.yaml health --json
uv run python run_operator.py configs/example.yaml halt set --reason "manual safety stop"
uv run python run_operator.py configs/example.yaml halt clear
uv run python run_operator.py configs/example.yaml reconcile --json
```

Read-only operator commands use the event store only. `reconcile` is the only operator command here that constructs a
broker.

## Live Portfolio Semantics

For Alpaca-backed live trading:

- `trader_service.portfolio_source: alpaca` makes Alpaca the source of current portfolio truth.
- Startup sync resets local `position_snapshots` from Alpaca before mismatch validation.
- Per-cycle Alpaca portfolio refresh happens only when `portfolio_source=alpaca`.
- `portfolio_source: db` keeps cycle reads event-store-first and avoids broker account/position reads.
- If the broker account contains positions outside the configured symbols or asset class, the runtime
  fails closed.
- When confirmed Alpaca fills occur, the runtime refreshes portfolio state from the broker rather than applying local
  intent-based portfolio mutations.
- The metrics worker defaults to event-store snapshots and does not duplicate broker account reads.

Equivalent Alpaca forms such as `BTCUSD` and enum-style asset classes like `assetclass.crypto` are
normalized into the canonical runtime model before validation.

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

## Architecture Review (Object/Class Level)

This section provides a clear, end‑to‑end review of the mechanisms that support market data ingestion,
strategy instantiation, indicator‑driven signals, order generation, and order filling across backtest
and realtime modalities.

### Market data ingestion

**Primary classes**
- `AlpacaMarketDataSource`: polling source for historical/latest bars (alpaca‑py).
- `MarketDataStreamRunner`: websocket consumer that writes bars to Postgres and emits NOTIFY.
- `MarketDataIngestor`: persists bar events and exposes `ingest()` / `ingest_stream()` helpers.

**Realtime flow**
1) Websocket delivers bar → `MarketDataStreamRunner._handle_bar`.
2) Bar is persisted to `stock_bar_events` / `crypto_bar_events`.
3) A minimal NOTIFY payload is emitted (`symbol`, `timeframe`, `ts`, `asset_class`, `source`).

**Polling flow**
1) `MarketDataIngestor.ingest()` calls the configured `MarketDataSource.fetch()`.
2) New bars are persisted to the event store.
3) The events are returned to the cycle for processing.

### Strategy definition & instantiation

**Primary classes**
- `Strategy` (interface): produces broker‑ready orders.
- `SimpleStrategy`: SMA crossover strategy built on a signal generator.
- `NoOpStrategy`: produces no orders.

**Instantiation**
- User code instantiates `Strategy` and `RiskManager` objects directly and injects
  them into `run_cycle`, `TraderService`, or `BacktestRunner`.

### Signal generation & indicators

**Primary classes**
- `SignalGenerator`: interface for producing signals from bars.
- `SimpleBarsSignalGenerator`: reads bars from the event store and computes signals.
- `InMemoryBarsSignalGenerator`: uses preloaded bars for backtests.
- `SmaIndicator` + `SmaCrossoverSignal`: compute the SMA crossover signal.

**Flow**
1) Strategy invokes the `SignalGenerator`.
2) Generator loads the required bar window and computes indicator values.
3) Optional `indicator_events` are persisted when logging is enabled.

### Order generation & validation

**Primary classes**
- `RiskManager`: validates candidate orders.
- `Broker`: submits orders (paper or no‑op).

**Flow**
1) Strategy emits candidate orders.
2) Risk managers filter those orders through a `RiskPipeline` (rejects include `rejection_reason`).
3) Broker submission returns responses; `order_events` and `fill_events` are appended.
4) Runtime logs make the path explicit: created, validated, rejected, submitted, broker response.

### Order filling

**Primary classes**
- `InternalPaperBroker`: paper fills with optional tunables plus deterministic fee/slippage fields for backtests.
- `NoOpBroker`: dry‑run mode, no fills.

**Flow**
- Fills are recorded as `fill_events`; order lifecycle is append‑only in `order_events`.
- In backtests, `raw_fill_price` is the unadjusted reference price and `fill_price` is the effective accounting price
  after deterministic slippage. `fee_amount` and `slippage_amount` expose modeled execution costs.

---

## Execution cycle (Backtest)

**Trigger**: deterministic timestamp replay over historical bars.

**Cycle steps**
1) Load all required bars into memory (including lookback windows).
2) Reuse the injected `Strategy` and `RiskManager` for the run.
3) For each timestamp and symbol with a bar:
   - Call `run_cycle` with `ingest_market_data=false` and the injected runtime objects.
   - Signals and orders are generated against in‑memory bars.
   - Fills are normalized through the internal broker before portfolio accounting.
4) Persist run/cycle events, fills, positions, and optional signal/indicator trading events.

**State**
- Portfolio is in‑memory for the run.
- Strategy state persists per symbol.
- Bars are **not** written during the backtest loop.

## Execution cycle (Realtime)

**Trigger**: Postgres LISTEN/NOTIFY from the stream process.

**Cycle steps**
1) Stream writes bar → emits NOTIFY.
2) Trader service de‑duplicates NOTIFY events per symbol/timeframe/asset class.
3) Trader service calls `run_cycle` with `ingest_market_data=false` and the injected runtime objects.
4) `run_cycle` reads the latest bars from the event store and processes signals/orders.

**State**
- Strategy and risk manager are persistent injected runtime objects for the service lifetime.
- Portfolio is loaded from snapshots each cycle (seeded once if configured).
- Bars are written by the stream process, not the trader service.

---

## Summary of modality differences

- **Triggering**: backtest is timestamp‑driven; realtime is NOTIFY‑driven.
- **Bar sourcing**: backtest uses in‑memory bars; realtime reads from Postgres after streaming writes.
- **Strategy lifetime**: both backtest and realtime reuse injected runtime objects supplied by user code.
- **Portfolio state**: backtest uses in‑memory portfolio; realtime reloads snapshots each cycle.
- **Latency**: realtime includes DB write/notify/read overhead; backtest is compute‑bound.

Examples:
- `SmaIndicator(period=N)` returns the SMA series for the last N bars.
- `SmaCrossoverSignal(short, long)` compares two SMA indicators and emits `+1/-1/0`.

### SignalGenerator
`SignalGenerator` is responsible for:
1) Pulling the required data from the event store.
2) Applying one or more Signals.
3) Returning a mapping of `symbol -> {signal_name: signal_value}`.

`SimpleBarsSignalGenerator` is the current implementation. It reads recent bars from
`stock_bar_events` or `crypto_bar_events`, applies all configured Signals, and returns computed
values per symbol. It does not decide trades; it only computes signal values.

### Strategy
`Strategy` consumes SignalGenerator outputs and market context to produce broker-ready
**order intents**. Strategies are responsible for:
- Choosing which signals matter (e.g., a primary signal).
- Translating signal values into order intents (side/qty/type).
- Recording `signal_events` for traceability.
- Leaving risk filtering to the separate `RiskManager` / `RiskPipeline` layer.

`SimpleStrategy` is the current minimal implementation:
- If the primary signal > 0 ⇒ emit a **buy** market order.
- If the primary signal < 0 ⇒ emit a **sell** market order.
- If the primary signal = 0 ⇒ emit nothing.

---

## Remaining Gaps

1) **Health/status runtime surface**
   The health/status API remains incomplete and still needs runtime-backed endpoints.

2) **Backtest execution realism**
   Internal broker realism is present, but richer statistical fill modeling is tracked separately.

3) **Fill-driven accounting depth**
   Fill-driven synchronization is implemented for Alpaca runtime flows, but portfolio/performance
   accounting can still be tightened further across all execution modes.

4) **Interface/deployment work**
   UI, Superset, and deployment productization remain outside the core runtime boundary.

## Follow-Up Focus

1) Keep extending the direct-injection library workflow.
2) Finish the retained execution/runtime safety work.
3) Keep deferred UI and deployment concerns out of the active core-runtime path.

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

## Proposed risk admission decision and its limits

The [risk admission decision record](strategy_and_risk.md#proposed-account-snapshot-and-risk-admission-contract)
contains the current-code comparison and recommended policy, **accepted by the PO**. The proposed gather boundary
is: capture account → compute complete strategy output → check snapshot/control versions → evaluate ordered risks →
reserve final accepted commitments → submit. There is no production cutover in this design change.

The current immediate internal broker does not enforce a generic funded-cash limit. A 1,000 cash account can fill two
700 orders and report -400 cash; explicit financing models may deliberately allow negative cash. The proposal enforces
the selected account mandate, reserving costs and outstanding commitments before a new funded buy. That is an economic
policy change wherever the old setup admitted otherwise unaffordable orders, not a performance-only optimization.

Independent orders retain explicit strategy priority. Dependent complete baskets require unchanged complete membership;
any missing/rejected/resized leg rejects the whole proposed basket before submission. Existing recorded-open
complete-basket execution still reassesses prices/costs and publishes the simulated account atomically. Other execution
policies do not gain that guarantee automatically, and no local reservation makes external broker fills atomic.

Under the proposed contract, `error` remains a persisted lifecycle outcome but is **unresolved for risk capacity**.
Cancellation requests and ambiguous submit acknowledgements retain commitments; only definitive terminal reconciliation
releases them. Partial fills move filled quantity into actual cash/positions while keeping unfilled capacity reserved.
Unknown short/borrow/collateral requirements or inadequate history prevent admission. Existing explicit short and
financing research capabilities must be preserved and tested under their own account policies.

Focused executable evidence is in `tests/trader/cycle/test_risk_admission_baseline.py` (actual current components),
`tests/trader/cycle/test_risk_admission_proposal.py` (test-only decision arithmetic) and
`tests/trader/backtest/test_complete_baskets.py` (existing research basket behavior). No benchmark is needed to review
this decision. Subsequent runtime work must prove query-count reduction and exact parity for unchanged semantics,
while reporting accepted behavior corrections separately.

## Proposed paper intent durability barrier

This proposed boundary accompanies the [asynchronous durability contract](event_store.md#proposed-asynchronous-durability-contract)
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
complete-basket outcome. Created intent evidence is not a committed account obligation. Broker paper lifecycle,
provider pending-cancel mapping, durable intent and account-reflection handling still require their own qualification;
no simultaneous external-fill guarantee is introduced.

External Alpaca cycles require explicitly recovered, account-scoped `RiskHistory`; direct calls without it fail
closed with an instruction to use `TraderService` recovery. The service shares `SessionAdmissionCounter` through
`run_cycle(admission_counter=...)`, preserving final admissions across cycles and recovery refreshes. Scoped paper
history uses current host observation time, never an older market bar timestamp; the strategy retains its original
market decision time. `RiskAccountSnapshot.authority="scoped_history"` explicitly limits this seam: full paper
reservation ownership, broker reflection and pending-order recovery remain separate work. Replay uses
`authority="reserved_account"` and its deterministic historical clock.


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
