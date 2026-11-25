# Execution and backtest behaviour atlas

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

This atlas is the scenario-led map of the execution platform. It answers a concrete question for each stage: **what
runs, what state changes, what evidence is written, and what happens when the stage cannot complete?** The examples
below describe platform behaviour that E1–E8 demonstrations can use; those labels are demonstrations, not product
features implemented by this page.

The detailed contracts remain in [Execution](execution.md), [Backtesting](backtesting.md), and [Runtime hot path and
reconciliation](runtime_hot_path_and_reconciliation.md). This page joins them around the same cycle so a reader can
follow one decision without guessing which package owns a step.

## The invariants a cycle must preserve

1. **Information cutoff.** A strategy sees only bars available at its decision timestamp. A replay reader rejects a
   future request instead of silently returning later data.
2. **Complete proposal before admission.** A strategy output is gathered and validated before risk or broker code can
   observe an order. A failure halfway through an order stream therefore submits no prefix of that proposal.
3. **One account owner.** Per-symbol evaluations and universe evaluations use the same run-owned account. A universe
   decision is one complete invocation that may return orders for several symbols; it is not one wallet per symbol.
4. **Ordered authority.** Risk reserves capacity before broker submission. Control authority is checked again immediately
   before a broker mutation, because a halt may have changed while strategy code was running.
5. **Evidence follows state.** Signals, risk decisions, order transitions, fills, and portfolio snapshots retain the
   identities needed to explain a result. Buffered evidence may commit asynchronously, but a successful run drains the
   required prefix before its result is published.
6. **Uncertainty fails closed.** An unknown broker outcome, incomplete recovery baseline, or failed evidence drain is
   visible as a failed or reconciliation-required state. It is never converted into a guessed fill or clean account.

```mermaid
%% Source: src/trader/docs/behavior_atlas.md; Scope: shared cycle invariant and ownership map
flowchart LR
    B[Completed bars at cutoff] --> H[StrategyHost context]
    H --> O[Validated StrategyOutput]
    O --> R[Risk admission and reservation]
    R --> X[Broker or deterministic internal broker]
    X --> P[Portfolio and reservation transition]
    O --> E[Signal and indicator evidence]
    R --> E
    X --> E
    P --> E
    E --> W[Ordered evidence writer]
    W --> C[Run result and reviewable artifacts]
```

## Scenario 1: one live or paper cycle

**Trigger.** The market-data streamer publishes a newly completed bar, or a once/realtime service receives a
market-data event. The cycle uses the stored bar as its source of truth and starts with a recovered account when the
broker is Alpaca.

**Normal path.** The stream pipeline chooses the evaluation scope. A `per_symbol` strategy is invoked once for each
eligible symbol event. A `universe_snapshot` strategy waits for exactly the configured symbols at one aligned timestamp,
then invokes the strategy once. Both branches call `gather_proposal`; no order reaches risk until the complete strategy
output has been collected.

[src/trader/cycle/stream_pipeline.py](../cycle/stream_pipeline.py)

<!-- verified: source-excerpt ../cycle/stream_pipeline.py -->
```python
if runtime.strategy.evaluation_scope == "universe_snapshot":
    proposal = await _gather_universe_proposal(
        runtime=runtime,
        state=state,
        event_stream=event_stream,
    )
    approved = _admit_orders(runtime=runtime, state=state, proposal=proposal)
    _submit_orders(runtime=runtime, state=state, orders=approved)
    return
if runtime.strategy.evaluation_scope != "per_symbol":
    raise ValueError(f"unsupported strategy evaluation scope: {runtime.strategy.evaluation_scope}")
```

The universe branch rejects stale, missing, duplicate, or misaligned symbols before evaluation. The per-symbol branch
skips unavailable or stale bars and evaluates only the symbol that became available. In both cases the account is shared
and the cycle timestamp is the information cutoff.

**State and evidence.** The host records the strategy's signals and indicators, risk admission rows, order lifecycle
rows, broker responses, fills, and the resulting position snapshot. Structured logs bind `run_id` and `cycle_id` to the
same events. A broker rejection is an order lifecycle outcome; it is not a risk decision.

**Failure and limit.** A stale bar skips that decision. A strategy exception, malformed output, risk failure, broker error,
or persistence failure marks the cycle failed or uncertain according to the owning boundary. Paper execution can require
operator reconciliation before another order is admitted. This path does not promise venue-level atomic fills.

Relevant executable evidence:

- `tests/trader/cycle/test_stream.py` checks scope selection and unavailable data handling.
- `tests/trader/cycle/test_gathered_admission.py` checks complete proposal gathering, ordered risk admission, and the
  external-paper recovery boundary.
- `tests/trader/cycle/test_paper_execution_events_postgres.py` checks uncertain broker outcomes and reconciliation.

## Scenario 2: the same strategy in a deterministic backtest

**Trigger.** `BacktestRunner` receives a historical window, symbols, a strategy, a risk manager, and explicit fill/data
assumptions. It loads the bar set once, creates an in-memory reader and deterministic internal broker, and reuses the
production `run_cycle` orchestration.

[src/trader/backtest/core.py](../backtest/core.py)

<!-- verified: source-excerpt ../backtest/core.py -->
```python
class BacktestRunner:
    """Replay historical bars through the production cycle orchestration.

    The runner loads bars, seeds initial portfolio state, creates an internal
    broker from assumptions, invokes `run_cycle` for each replay timestamp, and
    aggregates persisted events into performance, trade, and portfolio summaries.
    Strategy and risk dependencies are injected so backtests exercise the same
    contracts as live trading without constructing hidden defaults.
    """
```

For each completed-bar availability timestamp, `per_symbol` schedules one cycle for every symbol becoming available;
`universe_snapshot` schedules one cycle only when the configured symbols have complete aligned coverage. Each cycle uses
`decision_ts=ts` and `ingest_market_data=False`. Pending recorded-open fills, account actions, and financing boundaries
are advanced before the strategy sees the next decision.

[src/trader/backtest/recent_bars.py](../backtest/recent_bars.py)

<!-- verified: source-excerpt ../backtest/recent_bars.py -->
```python
end_index = bisect_right(timestamps, request.as_of_ts)
if end_index <= 0:
    return ()
start_index = max(0, end_index - request.limit)
window = tuple(reversed(bars[start_index:end_index]))
self._bars_returned += len(window)
return window
```

The binary search is the cutoff guard: later bars cannot enter a strategy window. The internal broker applies the
configured fill model, slippage, fees, and (when selected) recorded-open timing to the shared in-memory portfolio.
Events are persisted to the run's event store, then the completion barrier drains required evidence before metrics and
SQL-backed result reads are returned.

**Failure and limit.** Backtest data is historical input, not a live feed. It cannot establish provider publication
latency, venue queue position, or real fill probabilities. A missing observed bar is not invented from a wall-clock
interval. Unsupported assumptions, incomplete evidence, or a failed completion barrier leave an auditable failed or
incomplete run rather than a successful metric summary.

Relevant executable evidence:

- `tests/trader/backtest/test_core.py` and the focused backtest modules exercise timestamp scheduling, shared account
  state, and deterministic fills.
- `tests/trader/backtest/test_recorded_open_execution.py` exercises delayed fills and boundary ordering.
- `tests/trader/backtest/test_backtest_completion.py` exercises the completion barrier and final evidence visibility.

## Scenario 3: StrategyHost is the authority boundary around user code

A researcher-authored strategy receives a bounded immutable `StrategyContext` and returns a validated
`StrategyOutput`. The host owns data loading, provider inputs, account snapshots, evidence persistence, and run
lifecycle. A strategy cannot access the event store, broker, mutable portfolio, or raw replay reader.

[src/trader/strategies/host.py](../strategies/host.py)

<!-- verified: source-excerpt ../strategies/host.py -->
```python
context = materialize_strategy_context(
    decision_ts=decision_ts,
    symbols=symbols,
    asset_class=self._asset_class,
    timeframe=self._timeframe,
    lookback=self.required_lookback,
    reader=reader or StoredRecentBarReader(event_store),
    account=PortfolioState(portfolio.positions, portfolio.cash_balance),
)
context = self._with_provider_inputs(context)
result = validate_strategy_output(
    self._strategy.evaluate(context), context,
    evaluation_scope=self._evaluation_scope,
)
```

After validation the host computes deterministic signal IDs, records signals and indicator observations, links candidate
orders to those signals, and records prediction/strategy evidence. This keeps custom Python close to the strategy idea
while keeping side effects and authority in platform code. The same source can be selected by a backtest, paper, or live
host because the contract is the same.

**Failure and limit.** Invalid scope, future data, unknown symbols, duplicate evidence, unbounded output, or an
exception from `evaluate` fails host evaluation before risk admission. A run-scoped strategy instance may retain private
state between evaluations; a new run must construct a fresh instance and replay from explicit inputs.

Relevant executable evidence:

- `tests/trader/strategies/test_host.py` checks context materialization, output validation, signal identity, and
  run-scoped instance reuse.
- `tests/trader/strategies/test_context.py` checks future-data and immutable-context boundaries.

## Scenario 4: risk, broker, and portfolio form one ordered transition

Risk sees the complete proposal and applies manager components in declared order. Admission records `created`, risk
traces, `rejected`, and `validated` order evidence while holding the account owner's lock. Only validated orders are
submitted, in proposal order. A confirmed fill changes cash/positions and the reservation history; an acceptance without
a fill does not create a holding.

[src/trader/cycle/stream_pipeline.py](../cycle/stream_pipeline.py)

<!-- verified: source-excerpt ../cycle/stream_pipeline.py -->
```python
with owner.lock:
    approved, rejected, traces, book = admit_proposal(runtime, proposal)
    before, count = owner.book, owner.admitted_count
    for order in proposal.orders:
        _log_order_status("created", order, run_id=runtime.run_id, cycle_id=runtime.cycle_id)
    try:
        with runtime.event_store.admit_transition():
            _record_order_events(runtime.event_store, proposal.orders, status="created")
            _record_risk_decisions(runtime.event_store, traces)
            _record_order_events(runtime.event_store, rejected, status="rejected")
            _record_order_events(runtime.event_store, approved, status="validated")
        owner.book, owner.admitted_count = book, count + len(approved)
    except BaseException:
        owner.book, owner.admitted_count = before, count
        raise
```

The rollback branch restores the in-memory admission book if the evidence transition fails. Submission then rechecks
control authority immediately before broker mutation and records the broker response. In replay, the internal broker
applies adjusted price, slippage and fees to the run-owned portfolio; in paper/live, the broker response and subsequent
fill events are authoritative.

**Failure and limit.** Risk rejection is a normal, reviewable outcome. A broker `error` is uncertain and requires
reconciliation. The complete-basket research policy can reject all legs atomically in the simulation, but no simulation
policy proves an atomic real-venue fill.

Relevant executable evidence:

- `tests/trader/cycle/test_gathered_admission.py` checks ordered manager traces and rollback.
- `tests/trader/cycle/test_order_recording.py` checks lifecycle rows and signal/order identity links.
- `tests/trader/portfolio/test_reservation_refresh.py` checks account refresh and reservation invariants.

## Scenario 5: persistence is asynchronous, but completion is explicit

A buffered event store admits immutable evidence groups to an ordered writer. The producer can continue while the writer
commits earlier groups, subject to bounded count, byte, and age budgets. Admission waits when those budgets are full; it
does not silently drop evidence. A completion barrier waits for a specific sequence prefix, and close seals admission and
drains the writer.

[src/trader/event_store/evidence/writer.py](../event_store/evidence/writer.py)

<!-- verified: source-excerpt ../event_store/evidence/writer.py -->
```python
def wait(self, ticket: GroupTicket, *, cancel: Event | None = None) -> CommitReceipt:
    """Confirm the prefix or fail on cancellation, deadline or terminal writer error."""
    started = monotonic()
    with self._condition:
        if (ticket.stream_id != self.stream_id or type(ticket.sequence) is not int
                or not 0 <= ticket.sequence <= self._accepted):
            raise ValueError("Commit barrier requires a ticket from this writer")
```

The hot path therefore has two different kinds of waiting. It must wait for strategy computation, risk admission,
ordered broker effects, and account mutation. It may overlap SQL writes through the evidence worker, but a result is only
published after the caller requests and receives the required commit prefix. A writer failure is surfaced as a
persistence failure and leaves the run incomplete for diagnosis/replay.

Relevant executable evidence:

- `tests/trader/event_store/test_evidence_writer.py` checks ordered group admission and commit receipts.
- `tests/trader/event_store/test_evidence_writer_limits.py` checks bounded backpressure and failure.
- `tests/trader/backtest/test_backtest_completion.py` checks that result publication follows the drain barrier.

## Scenario 6: failure, cancellation, and recovery

There are three distinct recovery boundaries:

- **Cycle cancellation:** `CycleCoordinator` cancels pending async work and closes strategy/worker resources. It does
  not pretend a partially computed proposal was admitted.
- **Replay failure:** a failed cycle is retained in `run_events`; a failed completion barrier prevents a successful
  result from being published. Start a fresh run identity for a retry so strategy state and evidence are unambiguous.
- **Paper startup/reconciliation:** `recover_paper_account` repeatedly reads the broker, validates scoped local history,
  open orders, fills, marks, and account identity, then publishes one complete baseline. Unknown or moving evidence blocks
  readiness and requires reconciliation.

[src/trader/runtime/account_recovery/core.py](../runtime/account_recovery/core.py)

<!-- verified: source-excerpt ../runtime/account_recovery/core.py -->
```python
def recover_paper_account(*, event_store: EventStore, broker: object, settings: PaperRecoverySettings,
                          run_id: str, symbols: Sequence[str], asset_class: str, timeframe: str,
                          requirements: Sequence[HistoryRequirement], as_of: datetime,
                          max_price_age_seconds: float, mode: str = "resume", state_version: int = 1) -> RecoveredPaperAccount:
    """Build and persist a complete bounded startup baseline before strategy execution.

    Broker reads are repeated to detect moving account/order snapshots. Unknown
    outcomes and missing scope/history/marks block. Existing cumulative fills are
    installed over actual broker holdings, never applied to those holdings again.
    No broker mutation occurs. The caller owns subsequent lifecycle integration.
    """
```

Recovery is deliberately separate from strategy evaluation: no strategy code runs until the account owner, reservation
book, risk history, and broker scope are coherent. Periodic reconciliation repeats this boundary for paper trading; a
local clean-start operation cannot certify broker truth.

Relevant executable evidence:

- `tests/trader/cycle/test_coordinator_completion.py` checks cancellation and coordinator closure.
- `tests/trader/runtime/test_paper_account_recovery_postgres.py` checks complete startup recovery and fail-closed cases.
- `tests/trader/cycle/test_paper_execution_events_postgres.py` checks unresolved broker outcomes and reconciliation.

## How to use this atlas for a demonstration

When documenting an illustrative E1–E8 journey, link the demonstration's strategy and research pages to the scenarios
above in this order:

1. State the idea and strategy scope (`per_symbol` or `universe_snapshot`).
2. Identify the host and bounded inputs, including the information cutoff and lookback.
3. Describe the expected signals and candidate orders before risk.
4. State the risk policy, account assumptions, broker/fill model, and portfolio transition.
5. Name the persisted evidence and the structured logs a reviewer should inspect.
6. Include one meaningful rejection, failure, cancellation, or recovery case.
7. State what remains researcher-owned: data fitness, model/parameter choice, robustness design, and scientific
   acceptance. A passing platform run demonstrates execution and evidence plumbing; it does not establish alpha.

This keeps an E1–E8 example close to the real platform path and makes its limits reviewable before any result is used as
research evidence.
