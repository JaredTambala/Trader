# Runtime Hot Path And Reconciliation

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

This walkthrough explains how a research decision becomes orders, an updated account and durable evidence. Its
purpose is to let you predict what Trader will do, identify where it can wait, and find the statements that enforce
that behavior. It follows the current implementation through completion and then explains the differences when an
Alpaca paper account is involved. The Python blocks are verbatim source excerpts for reading, not standalone examples.

Start with four objects that have different responsibilities:

| Object | Question it answers | Example before a buy fills |
| --- | --- | --- |
| `Portfolio` | What cash and positions do we actually have? | Cash remains 1,000; no shares have arrived. |
| `ReservationBook` | What capacity has already been promised to approved orders? | A pending buy can reserve 700 without creating a holding. |
| `RiskHistory` | What active and relevant terminal order facts may a manager inspect? | The earlier buy remains an active obligation. |
| Event store | What evidence has been accepted or committed? | An accepted write can still be waiting for the storage worker. |

We will use an **arithmetic illustration**, not a market-data experiment: start with cash of 1,000, no holdings,
a share price of 100, zero fees/slippage, funded long-only admission, ordinary independent orders, and managers
that approve both proposed buys unchanged. The strategy proposes two distinct seven-share buys. The first reserves
700; the second cannot spend the same cash again. A fill of the first buy leaves seven shares and cash of 300.
These assumptions matter: an unconstrained account policy, a resizing manager or complete-basket policy can produce
a different admission outcome. [Strategy and risk](strategy_and_risk.md) defines those policy contracts.

## Hot Path Overview

One strategy decision may emit zero, one or many orders, including orders across a universe. “One decision” means
one complete invocation against the selected inputs. It does not mean one symbol or one broker order.
The dependency is visible in the flow below. Only persistence has a separate platform worker in this diagram.

```mermaid
    %% Source: src/trader/docs/runtime_hot_path_and_reconciliation.md; Scope: one decision hot-path ordering
flowchart LR
    A[Bars available at decision time] --> B[Gather complete strategy proposal]
    B --> C[Risk checks and ordered reservations]
    C --> D[Ordered broker submission]
    D --> E[Apply confirmed response to working account]
    E --> F[Next decision]
    C --> Q[Admit evidence groups]
    E --> Q
    Q --> W[Storage worker commits groups]
    W --> R[Final receipt and result publication]
    F --> R
```

Risk needs the completed strategy output. The broker needs the risk result. The next decision needs the account
changes from the previous one. Those dependencies stay ordered even when strategy code uses asynchronous work
internally. An evidence worker can commit earlier groups while replay computes later decisions; that overlap does
not make account mutation concurrent.

### Which execution mode are we following?

| Boundary | Historical `BacktestRunner` | Alpaca `TraderService` |
| --- | --- | --- |
| Market inputs | Preloaded bars behind a decision-time cutoff | Recent stored bars after a trigger or ingestion |
| Initial account | Run-owned portfolio and reservations | Validated broker recovery before dispatch |
| Risk history | Bounded run-local memory, shared across symbols | Bounded recovered account history |
| Repeated compute | One coordinator and injected strategy/manager objects per run | The same lifetime model per service run |
| Persistence | Synchronous by default; deferred replay is opt-in | Ordinary cycle barriers and confirmed-update transactions |
| Control | Replay-local authority | Independently refreshed service control snapshot |

A direct `run_cycle()` call can own its own coordinator or receive one from its caller. It flushes at entry when
there is no run-owned working evidence. Therefore, a performance property of the replay runner does not automatically
apply to arbitrary standalone calls. The owning code is [cycle/core.py](../cycle/core.py); the main hosts are
[backtest/core.py](../backtest/core.py) and [runtime/service.py](../runtime/service.py).

### One replay decision, in code order

#### 1. Reuse a compute loop without overlapping decisions

`CycleCoordinator.__init__` creates the async runner once for its lifetime:

[src/trader/cycle/coordinator.py](../cycle/coordinator.py)

<!-- verified: source-excerpt ../cycle/coordinator.py -->
```python
self._runner = asyncio.Runner()
self._binding: tuple[object, ...] | None = None
self._prepared: PreparedCycle | None = None
self._closed = False
self._owner = get_ident()
self._flight = Lock()
```

`_owner` records the creating thread. `_flight` prevents two decisions from using this coordinator at once.
`_prepared` caches stable execution preparation, such as strategy/manager identities and composition; it is not an
indicator-result cache. The replay runner retains this coordinator across timestamps instead of constructing and
closing an event loop for every cycle.

After checking thread ownership and rejecting a call from an already-running async loop, `CycleCoordinator.run`
enters the selected coroutine this way:

[src/trader/cycle/coordinator.py](../cycle/coordinator.py)

<!-- verified: source-excerpt ../cycle/coordinator.py -->
```python
acquired = self._flight.acquire(blocking=False)
if not acquired:
    raise RuntimeError("Cycle coordinator already has an active decision")
wrapper = self._execute(operation)
return self._runner.run(wrapper, context=copy_context())
```

`blocking=False` means a concurrent attempt fails rather than queuing a second decision behind the first.
`Runner.run` runs on the owner thread and returns the coroutine's result. `copy_context()` carries the caller's
current diagnostic identities into that invocation. This is support for async strategy computation, not a host
thread pool for indicators. CPU-heavy Python does not become parallel merely because its function is `async`.

#### 2. Advance market time and expose only available bars

Before simulation, `BacktestRunner._run` loads bars and timing information, creates the account/history owners, and
records and flushes the started session. A SQL-backed replay requires a fresh run ID: an existing run is rejected,
not treated as a checkpoint from which arbitrary strategy state can resume.

The runner iterates a sorted timeline. Account actions and financing are processed at their configured boundaries.
For recorded-open execution, pending orders due at a timestamp are advanced before the strategy sees that timestamp:

[src/trader/backtest/core.py](../backtest/core.py)

<!-- verified: source-excerpt ../backtest/core.py -->
```python
filled = False
if pending_broker is not None:
    filled = pending_broker.advance(ts, portfolio)
    pending_broker.set_decision_time(ts)
if evaluation_scope == "universe_snapshot" and ts in decision_timestamps:
    universe_data_source.set_as_of(ts)
```

`pending_broker.advance` can change actual holdings and cash. `set_decision_time` establishes the clock for newly
submitted orders. In `universe_snapshot` scope the following branch makes one decision only at timestamps with
complete aligned symbol coverage. In `per_symbol` scope the other branch invokes a cycle for each symbol whose bar
becomes available. All those cycles share the account; a symbol is not a separate wallet. The detailed price/timing
policy is in [chronological recorded-open replay](execution.md#chronological-recorded-open-replay).

Each replay cycle receives `decision_ts=ts`, `ingest_market_data=False` and a reader restricted to that cutoff.
`InMemoryRecentBarReader.read` finds the end of the available history by binary search:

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

`timestamps` contains availability times, so `bisect_right` includes information available at the requested instant
and excludes later entries. The slice takes at most `request.limit` bars and returns newest first. This removes
repeated strategy-history SQL during replay, but still performs a search, slice and tuple allocation for each read.
The cutoff wrapper also rejects a request later than the cycle's permitted time; a strategy cannot move its reader
forward just by asking for a later timestamp.

#### 3. Finish the strategy before authorizing any of its orders

`gather_proposal` in `cycle/proposals.py` captures an account snapshot under the account owner's lock, then releases
that lock before invoking researcher code:

[src/trader/cycle/proposals.py](../cycle/proposals.py)

<!-- verified: source-excerpt ../cycle/proposals.py -->
```python
account_clock = timestamp if runtime.control.replay else getattr(runtime.event_store, "effective_at", timestamp)
with runtime.admission_state.lock:
    account = runtime.admission_state.prepare(runtime.portfolio, prices, account_clock)
authority = runtime.control.snapshot()
async with closing_stream(factory(account.portfolio)) as orders_stream:
    raw = [deepcopy(dict(order)) async for order in orders_stream]
```

`account` is the captured reservation book; `account.portfolio` is a detached view of actual cash and positions.
`authority` is the control snapshot, including its version. The list comprehension consumes the **whole** async
iterator and copies each emitted order. It does not submit orders as they arrive. `closing_stream` also closes the
owned iterator on completion or failure.

In our illustration, both seven-share intents are collected before either is admitted. If the strategy yields the
first buy and then raises while computing the second, neither reaches the broker. This protects execution from an
incomplete decision; it cannot undo changes the strategy made to its own private Python state. A helper that
intentionally catches an optional signal failure can still return a successful decision with fewer signals.

Account preparation refreshes actual holdings, cash, prices and clocks before this capture. It should not revalidate
all completed orders on every decision. `ReservationBook.refresh_account` validates the changed inputs, then reuses
its already-validated immutable commitment tuples:

[src/trader/portfolio/reservations/state.py](../portfolio/reservations/state.py)

<!-- verified: source-excerpt ../portfolio/reservations/state.py -->
```python
self._check_version(expected_version)
if utc(as_of) < self.as_of:
    raise ReservationError("Cannot refresh a past account")
refreshed = replace(
    self, portfolio=portfolio, prices=prices, as_of=as_of, marked_at=marked_at,
    version=self.version + 1, active=(), terminal=(),
)
# Identity, policy, capacities and watermarks are unchanged; time only advances.
# Frozen commitments therefore retain every constructor invariant. Install them
# only after the changed account inputs have passed the normal constructor.
object.__setattr__(refreshed, "active", self.active)
object.__setattr__(refreshed, "terminal", self.terminal)
return refreshed
```

The temporary `active=(), terminal=()` prevents the normal constructor from rescanning retained history. The tuple
assignments are deliberately restricted to this transition: identity, policy and capacities have not changed, the
version is checked, and time cannot move backward. General construction still validates the entire book. This saves
work proportional to retained history while preserving detached old snapshots for rollback; it does not remove
validation when an order is admitted or filled.

The rest of `gather_proposal` validates positive finite quantities, JSON-shaped decision evidence and known positive
prices, attaches runtime metadata and resolves stable client-order identities. It rejects duplicate explicit IDs.
It returns a `StrategyProposal` containing the complete order tuple, captured account, control version and decision
time. Malformed later output therefore fails before an earlier order can escape to execution.

#### 4. Recheck authority and reserve in proposal order

Strategy computation can take time. A paper fill or operator halt may arrive while it runs. `admit_proposal` compares
the captured versions with current authority before evaluating the orders:

[src/trader/cycle/proposals.py](../cycle/proposals.py)

<!-- verified: source-excerpt ../cycle/proposals.py -->
```python
owner = runtime.admission_state
original = owner.book
authority = runtime.control.snapshot()
actual = PortfolioState(dict(runtime.portfolio.positions), runtime.portfolio.cash_balance)
reason = authority.reason
if authority.version != proposal.control_version:
    reason = reason or "stale_control_version"
if original.version != proposal.account.version or actual != proposal.account.portfolio:
    reason = "stale_account_version"
if reason:
    return _outcomes(runtime, proposal, (),
                     tuple({**order, "rejection_reason": reason} for order in proposal.orders), (), original)
```

`original` is the current reservation book; `actual` copies current holdings/cash. Either a changed version or changed
actual portfolio makes the proposal stale. Every order receives a rejection reason and the current book is retained.
Trader does not silently rerun stateful strategy code to obtain a newer answer. There is a second version/control
check after risk evaluation as well.

For a current proposal, the function builds obligations from active reservations and non-duplicated active history.
It obtains the manager's history view from the bounded in-memory owner at the decision clock. The following passage
shows where manager evaluation becomes an account commitment:

[src/trader/cycle/proposals.py](../cycle/proposals.py)

<!-- verified: source-excerpt ../cycle/proposals.py -->
```python
context = RiskContext(book.portfolio.positions, obligations, book.prices,
    runtime.run_id, runtime.cycle_id, risk_at, history=history,
    account=owner.account_view(book), admitted_count=owner.admitted_count + len(approved))
evaluation = _evaluate_cycle_order_risk(order=order, context=context, risk_manager=runtime.risk_manager)
traces.extend(evaluation.decision_traces)
final = evaluation.approved_orders[0] if evaluation.approved_orders else None
bound, fee = owner.bounds(final or order)
candidate = ReservationOrder(original.order_watermark + index + 1, str(order["client_order_id"]),
    str(order["symbol"]), str(order["side"]), float(order["qty"]),
    float(final["qty"]) if final else None, bound, fee)
admission = book.admit((candidate,), expected_version=book.version)
book = admission.book
blocker = admission.outcomes[0][1]
if final is None:
    rejected.extend(evaluation.rejected_orders)
elif blocker:
    rejected.append({**order, "rejection_reason": blocker})
else:
    approved.append(final)
```

`context` contains actual positions, current obligations, prices, identities, time, history and the account view.
Manager leaves run in their declared order. Their results must preserve order identity and valid cardinality, and
cannot expand the requested quantity. `final` is the remaining approval, if any. `owner.bounds` calculates the
conservative price/fee reservation. `book.admit` returns a new book, and assigning `book = admission.book` makes that
commitment visible when evaluating the **next** order in this same proposal.

This is why our second 700 buy cannot reuse the first buy's cash. The first approval reserves 700 from the available
1,000; the next sees only 300 available for another commitment. Actual cash is still 1,000 until execution.
If complete-basket policy is enabled, a rejection or quantity change instead rejects the whole basket and discards
its tentative commitments. That is a decision-admission rule, not a promise that an external broker fills a basket
atomically.

#### 5. Publish the admitted book with its evidence

Risk evaluation above produces a candidate book. `_admit_orders` holds the owner lock and only replaces the live
book after the corresponding event group has been admitted:

[src/trader/cycle/stream_pipeline.py](../cycle/stream_pipeline.py)

<!-- verified: source-excerpt ../cycle/stream_pipeline.py -->
```python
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

The group records created orders, each manager's decision, rejections and final validations. `count` is the previous
session admission count; adding only final approvals avoids counting intents that risk refused. If group admission
raises, the previous book and count are restored. With deferred replay, successful admission means the group has
been accepted by the evidence owner; it does **not** yet mean PostgreSQL has committed it.

The lifecycle observer updates risk history and obligations outside optional detailed-evidence filters. Turning off
verbose order evidence therefore does not let the next decision forget an outstanding buy. The host keeps working
facts in memory because querying an independent SQL reader could return only the earlier committed prefix.

#### 6. Recheck control immediately before the broker call

`_submit_orders` walks approved orders in proposal order. It first checks control, records submitted intent and logs
it. Recording can take time, so the nested `submit` function checks authority again at the last local boundary:

[src/trader/cycle/stream_pipeline.py](../cycle/stream_pipeline.py)

<!-- verified: source-excerpt ../cycle/stream_pipeline.py -->
```python
def submit():
    # Intent persistence may have delayed this call since the first
    # authority check. Recheck immediately before broker mutation.
    authority = runtime.control.snapshot()
    if authority.reason is not None:
        return None, authority
    return runtime.broker.submit_orders([order]), authority
```

If a halt became visible while intent evidence was being recorded, the broker call is skipped and the order is
recorded as blocked. The actual broker invocation is synchronous on this path; there is no executor hop for each
order. Broker calls occur outside evidence group builders, so a slow external request does not hold an open builder.

The second check narrows the race; it cannot provide a zero-latency distributed halt. Also, a buffered `submitted`
record is not a durable pre-submit receipt. The proposed stronger paper guarantee is explicitly separate in
[paper intent durability](execution.md#proposed-paper-intent-durability-barrier).

#### 7. Apply a response, with a bounded rollback promise

For an immediate internal fill, our first buy changes actual cash to 300 and holdings to seven. For recorded-open
execution it remains a commitment until a later eligible fill, with funding rechecked against actual execution
conditions. Fill timing, fees and slippage belong to the selected execution policy.

For replay with working evidence, `_submit_orders` captures the pre-response portfolio and counters. It then applies
the response inside a transition:

[src/trader/cycle/stream_pipeline.py](../cycle/stream_pipeline.py)

<!-- verified: source-excerpt ../cycle/stream_pipeline.py -->
```python
try:
    with runtime.event_store.admit_transition():
        _apply_recorded_responses(runtime, state, order, responses)
except BaseException:
    runtime.portfolio.positions, runtime.portfolio.cash_balance = positions, cash
    del state.processed_orders[processed_count:]
    state.counters.broker_responses = response_count
    if reversible:
        runtime.broker.restore_submission(checkpoint)
    raise
```

If transition admission fails, the copied portfolio, processed-response list and counters are restored. A broker
implementing the local `ReversibleSubmission` contract can restore its submission checkpoint too. An external HTTP
order cannot be recalled by rolling back these Python objects.

The evidence wrapper has its own corresponding rollback. `ReplayEventStore.admit_transition` checkpoints the
bounded facts used by subsequent replay decisions:

[src/trader/backtest/evidence.py](../backtest/evidence.py)

<!-- verified: source-excerpt ../backtest/evidence.py -->
```python
checkpoint = self._retention.checkpoint()
try:
    with self._inner.group():
        yield
except BaseException:
    self._retention.restore(checkpoint)
    raise
```

The risk-history observer coordinates its own history/reservation checkpoint with this transition. These mechanisms
restore tentative **admission** work. If admission succeeds and the background SQL writer later fails, the run is
invalidated; the simulation and arbitrary strategy state are not rewound to the last committed sequence.

## Custom Python and the work that still happens

A managed strategy follows the same complete-decision contract, but computes in an isolated worker.
`ManagedStrategyWorker.evaluate` shows the host boundary directly:

[src/trader_research/experiments/implementations/isolation/adapters.py](../../trader_research/experiments/implementations/isolation/adapters.py)

<!-- verified: source-excerpt ../../trader_research/experiments/implementations/isolation/adapters.py -->
```python
return StrategyOutput.from_dict(self._worker.request(
    {"operation": "evaluate", "context": self._window_encoder.encode(context)}))
```

The host encodes the supplied context, sends an `evaluate` request, waits for the worker response and validates it as a
`StrategyOutput`. Isolation does not make this request fire-and-forget. The platform still needs the complete result
before risk and execution.

`WindowEncoder.encode` reduces repeated serialization when adjacent decisions share most bars:

[src/trader_research/experiments/implementations/isolation/window_transport.py](../../trader_research/experiments/implementations/isolation/window_transport.py)

<!-- verified: source-excerpt ../../trader_research/experiments/implementations/isolation/window_transport.py -->
```python
    windows[symbol] = {
        "order": [bar.ts.isoformat() for bar in bars],
        "changed": [asdict(bar) for bar in bars if old.get(bar.ts) != bar],
    }
self._sequence += 1
payload["windows"] = windows
payload["window_delta"] = {"sequence": self._sequence, "base": 0 if reset else self._sequence - 1}
self._previous_windows = {symbol: tuple(context.windows[symbol]) for symbol in context.symbols}
self._scope = scope
return payload
```

`order` names every timestamp in the desired current window; `changed` carries only new or revised values relative
to `old`, the previous bounded window. Thus a 32-bar window advancing by one unchanged-history bar usually sends one
new bar value, while still sending the ordered 32 identities. `_sequence` and `base` let the worker reject a missing
or out-of-order predecessor. A scope change or fresh worker starts with a reset (`base=0`).

The decoder validates scope, sequence, symbol coverage, size and cutoff, removes evicted bars, and reconstructs a
complete `StrategyContext` for ordinary researcher code. Account, training and selected risk-history inputs remain
fresh full snapshots; only window transport is incremental. Both ends retain only the previous bounded window.
There is one protocol, without a fallback full-window reader. See the
[worker protocol](../../trader_research/docs/architecture.md#causal-managed-python-window-transport) for its owner.

This saves repeated encoding of overlapping bars. It still costs a process request, ordered identities, validation
and window reconstruction. Worker startup, admission and cleanup remain part of a research run. Source/runtime
changes require recapture and readmission. Maintained scalar signals likewise use one `Signal.evaluate` result for
value and indicator evidence, but do not share an indicator cache across signals or maintain incremental EMA/RSI
state. Those are separate computational changes, not consequences of this transport.

The maintained `compute_signal_evaluations` makes the single-evaluation boundary visible:

[src/trader_standard/bar_signals.py](../../trader_standard/bar_signals.py)

<!-- verified: source-excerpt ../../trader_standard/bar_signals.py -->
```python
for signal in signals:
    try:
        evaluation = signal.evaluate(bars[: signal.window])
        if not isinstance(evaluation, SignalEvaluation):
            raise TypeError("Signal.evaluate must return SignalEvaluation")
        output[signal.name] = evaluation
```

`signal.window` is this signal's finite lookback. `evaluation` carries both the strategy value and the observations
used for its indicator evidence. `StrategyHost` receives those observations through `SignalObservation` and persists
them only after validating the complete `StrategyOutput`:

[src/trader/strategies/host.py](../strategies/host.py)

<!-- verified: source-excerpt ../strategies/host.py -->
```python
for indicator in signal.indicators:
    self._record_indicator(event_store, run_id, cycle_id, symbol, signal_id, indicator)
```

There is no second indicator computation just to explain the signal. Another signal with overlapping indicators
still evaluates its own inputs. An evaluation exception logs and skips that signal; an evidence-recording exception
is logged separately. This maintained helper's explicit optional-failure policy explains why complete gather does
not imply every configured scalar signal produced a value.

## Persistence, blocking and completion

### Acceptance and commitment are different states

With deferred replay, the producer freezes a group of writes and receives an acceptance ticket. The writer thread
owns the PostgreSQL write connection; the producer's read connection is separate. A ticket identifies accepted work;
a receipt says that the writer has committed through that sequence. `group()` can return after acceptance, whereas
`transaction()` waits for commitment. This distinction permits overlap without treating queued evidence as durable.

A finite queue cannot absorb writes forever. `EvidenceWriter.reserve` checks capacity **before** the producer encodes
a maximum-sized group:

[src/trader/event_store/evidence/writer.py](../event_store/evidence/writer.py)

<!-- verified: source-excerpt ../event_store/evidence/writer.py -->
```python
if (self._accounted_groups() < self._capacity
        and self._accounted_bytes() + self.limits.max_group_bytes <= self.limits.max_bytes
        and self._oldest(now) < self.limits.max_age_seconds):
    break
if not self._block:
    raise RuntimeError("Buffered event queue is full or exceeds its age budget")
waited = True
if now - started >= self.limits.admission_timeout_seconds:
    self._fail("admission_timeout")
    self._check()
```

The accounting includes builders, queued groups and groups currently being written. It limits group count, bytes
and oldest age. In nonblocking mode insufficient capacity raises immediately. In blocking mode the following
condition wait releases the condition lock and waits for capacity, checking the admission deadline on each pass.
The producer can therefore still wait for storage. It never silently drops evidence to make a benchmark look faster.
Encoding and validating the payload also remain producer work.

### The transaction must finish before the receipt can advance

`PostgresEvidenceSink._commit` begins the durable operation by acquiring the stream's database row inside a real
transaction:

[src/trader/event_store/evidence/postgres.py](../event_store/evidence/postgres.py)

<!-- verified: source-excerpt ../event_store/evidence/postgres.py -->
```python
connection = self._store.connection()
with self._store.transaction():
    connection.execute(
        "INSERT INTO evidence_streams (stream_id, owner_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
        (self._stream_id, self._owner_id),
    )
    owner, committed = connection.execute(
        "SELECT owner_id, committed_sequence FROM evidence_streams WHERE stream_id = %s FOR UPDATE",
        (self._stream_id,),
    ).fetchone()
    if owner != self._owner_id:
        raise ValueError("Evidence stream already belongs to a different writer")
```

The `FOR UPDATE` row lock serializes updates to that stream's committed sequence; the owner check refuses a different
writer claiming the same stream. Inside this transaction, ordered domain writes are pipelined, existing group digests
are checked for exact replay, and new sequences must be consecutive. New ledger rows are inserted in one bounded
batch and the stream watermark is updated. A pipeline synchronization confirms statement results; transaction exit
is what establishes commitment. [Event-store documentation](event_store.md#ordered-evidence-writer) owns those SQL
contracts in full.

Back in `EvidenceWriter._run`, `sink.commit(...)` must return successfully before this block runs:

[src/trader/event_store/evidence/writer.py](../event_store/evidence/writer.py)

<!-- verified: source-excerpt ../event_store/evidence/writer.py -->
```python
with self._condition:
    self._committed = batch[-1].group.sequence
    self._bytes -= sum(item.size for item in batch)
    self._inflight = ()
    self._condition.notify_all()
```

`_committed` advances through the final sequence of the completed batch; retained byte accounting is released and
waiting producers/readers are notified. A thrown commit error skips this block and makes the writer failure sticky.
There is no successful receipt merely because the queue has been emptied into an in-flight database operation.
`EvidenceWriter.wait` makes that distinction explicit:

[src/trader/event_store/evidence/writer.py](../event_store/evidence/writer.py)

<!-- verified: source-excerpt ../event_store/evidence/writer.py -->
```python
while True:
    self._check()
    if cancel is not None and cancel.is_set():
        self._fail("drain_cancelled")
        self._check()
    if self._ready and self._committed >= ticket.sequence:
        return CommitReceipt(self.stream_id, ticket.sequence)
    remaining = self.limits.drain_timeout_seconds - (monotonic() - started)
    if remaining <= 0:
        self._fail("drain_timeout")
        self._check()
    self._condition.wait(min(self._interval, remaining))
```

The caller can succeed only when `_committed` covers its ticket. Cancellation, writer failure or an expired drain
deadline raises. For example, if the seven-share fill is accepted at sequence 12 while SQL is committed through 11,
the next replay decision may see the working seven-share position; an independent SQL reader may not. A waiter for
12 must remain blocked until commitment or fail.

### Finish replay, then finish the result

The last strategy callback is not the end of the run. `BacktestRunner._run` first closes compute and drains replay
evidence before computing final SQL-backed statistics:

[src/trader/backtest/core.py](../backtest/core.py)

<!-- verified: source-excerpt ../backtest/core.py -->
```python
coordinator.close()
drain_start = perf_counter()
receipt = replay_store.flush()
completion = None
if connection is not None:
    if replay_store.deferred and not isinstance(receipt, CommitReceipt):
        raise RuntimeError("Deferred replay did not return a commit receipt")
    completion = BacktestCompletion(run_id=run_id, **binding,
        required_sequence=receipt.sequence if isinstance(receipt, CommitReceipt) else None)
```

A deferred SQL replay must produce a `CommitReceipt`; otherwise it cannot construct successful completion evidence.
`BacktestCompletion` binds the result to the run and required sequence. The function then builds its portfolio
summary, trade statistics and result. After that, it still has a later lifecycle write to commit:

[src/trader/backtest/core.py](../backtest/core.py)

<!-- verified: source-excerpt ../backtest/core.py -->
```python
self._run_snapshot["evidence_completion"] = completion_payload(completion)
self._finish_session(run_id, started_at, status="success")
self._event_store.flush()
progress(count, effective_limit or total_runs, last_timestamp, final=True,
         persistence=replay_store.persistence_fields, phase="committed" if completion else "computed")
return replace(result, duration_seconds=perf_counter() - elapsed_start, completion=completion)
```

That second flush matters: a receipt for the last fill does not cover a terminal status written afterwards.
The outer `BacktestRunner.run` also requires owned-store cleanup to succeed before returning. Research execution
then verifies core completion and publishes its separate canonical artifact after managed implementation cleanup.
An artifact-save failure is not permission to rerun stateful strategy code under the same run ID. Empty, failed or
unretained runs keep their explicit coverage/completion state rather than receiving a successful receipt by inference.

The runner's stopwatch includes setup, replay, accounting and owned cleanup. Outer artifact publication and a fresh
process reopening the result are additional work. The retained
[complete-run measurements](testing.md#indicative-integrated-development-evidence) identify what their timing includes;
an enqueue-only measurement would not demonstrate completion performance.

## Startup Path

Historical replay creates an account from declared initial conditions. External paper trading must first establish
what already exists at the broker. Configuration/loading code injects the strategy and manager; `TraderService`
retains those objects, its broker and its coordinator across cycles. It records the service session before recovery.
The runtime does not load arbitrary researcher source itself.

<a id="4-bounded-external-paper-account-recovery"></a>

### Bounded external paper account recovery

Alpaca service recovery runs before strategy callbacks, control/metrics worker startup and notification dispatch.
[Recovery settings](configuration.md#paper-account-recovery) require an explicit account ID and local-history inception.
An account display label cannot establish that scope.

`TraderService._recover_account` clears dispatchable state before trying to replace it:

[src/trader/runtime/service.py](../runtime/service.py)

<!-- verified: source-excerpt ../runtime/service.py -->
```python
prior = self.recovered_account
prior_book = self._paper_admission.book if self._paper_admission else None
self.recovered_account = None
self._paper_portfolio = None
self._paper_admission = None
```

`prior` and `prior_book` provide version continuity. Clearing the three service fields prevents a failed replacement
from leaving an old baseline advertised as ready. `recover_paper_account` checks the remote account, actual positions,
a complete bounded open-order listing and scoped local history. Local order and fill reads have explicit row and
statement-time budgets; each raw-row budget defaults to 100,000 with an overflow probe. Exceeding a budget blocks
recovery rather than truncating old obligations. This is a bounded history read, not a scalable latest-order projection.

After successful validation and publication, the service constructs its ongoing working account from that baseline:

[src/trader/runtime/service.py](../runtime/service.py)

<!-- verified: source-excerpt ../runtime/service.py -->
```python
self.recovered_account = recovered
self._paper_portfolio = Portfolio(positions=dict(recovered.reservations.portfolio.positions),
                                  cash_balance=recovered.reservations.portfolio.cash_balance)
self._paper_admission = AccountAdmissionState(
    book=recovered.reservations, counter=self.admission_counter,
    authority="reserved_account", paper_execution=True,
    mark_times={symbol: recovered.reservations.marked_at
                for symbol in recovered.reservations.prices},
)
```

The recovered cash/positions are already broker-reflected actual values. Previously observed fills must not be
applied to them again. Remaining order quantities and conservative fee/price budgets become commitments.
`self.admission_counter` survives baseline replacement so reconciliation does not reset the session's admission count.
`recovered_account.reservations` remains the last recovery baseline; `_paper_admission.book` is the book that advances
as later orders and fills arrive. Both configured portfolio-source modes use this recovered owner.

Recovery reads the broker snapshot twice and rejects a changed baseline. This detects inconsistency during recovery;
it cannot make separate provider requests atomic. It retains all active obligations, even those older than a manager's
terminal-history window. Terminal facts are bounded by the union of declared manager count/horizon/strategy needs.
Changed order facts, newly observed fill deltas and a complete account snapshot commit together before readiness is
logged. Repeating recovery does not charge the same fill twice.

### Missing from an open-order list does not mean canceled

Consider a local pending buy that no longer appears in the broker's open list. It may have filled, canceled or become
unavailable to the query. `_resolve_orders` requires positive evidence:

[src/trader/runtime/account_recovery/core.py](../runtime/account_recovery/core.py)

<!-- verified: source-excerpt ../runtime/account_recovery/core.py -->
```python
resolved = remote.get(client_id)
if resolved is None:
    if not row.get("broker_order_id"):
        raise PaperRecoveryError("unresolved_local_order", unresolved_orders=(client_id,))
    try:
        resolved = broker.get_order_by_id(row["broker_order_id"])
    except Exception as exc:
        raise PaperRecoveryError("broker_order_lookup_failed", unresolved_orders=(client_id,)) from exc
    if resolved is None:
        raise PaperRecoveryError("unresolved_local_order", unresolved_orders=(client_id,))
```

`remote` is the complete broker-open listing indexed by client identity. When it lacks an active local order, the
stable broker ID supplies a targeted lookup. An absent ID, failed request or missing result raises a recovery error.
The function then checks returned scope and identity; uncertain statuses such as `pending_cancel` and `done_for_day`
cannot be invented into terminal confirmation. Broker-open orders in scope that are absent locally can instead be
adopted with their broker evidence.

In `resume` mode a fully resolved baseline can retain outstanding obligations. `fail_closed` refuses remaining active
obligations. Both refuse unresolved uncertainty. Startup, periodic and human-requested reconciliation use this same
boundary. `_recover_account` sets the service stop flag and re-raises on failure, so a failed refresh cannot silently
continue dispatching against the earlier account. No strategy callback is involved in recovery.

## Steady-State Realtime Path

### Trigger a cycle without rebuilding its owners

The market-data streamer persists bars and emits PostgreSQL notifications. `TraderService._run_realtime` parses a
notification and evaluates it against `last_seen`, the most recent timestamp per notification scope:

[src/trader/runtime/service.py](../runtime/service.py)

<!-- verified: source-excerpt ../runtime/service.py -->
```python
notify_data = parse_market_data_notify(notify.payload)
if notify_data is not None:
    notify_decision = deduplicate_market_data_notify(notify_data, last_seen)
    last_seen = notify_decision.last_seen
    if not notify_decision.should_run:
        duplicate_key = notify_decision.duplicate_key or ("", "", "")
        duplicate_ts = notify_decision.duplicate_ts
```

The false branch logs the duplicate and continues without a cycle. The true branch calls the cycle synchronously
with the existing broker, strategy, manager, account/history and coordinator. General notifications are coalesced;
if notification support is absent the service uses its configured loop fallback. These triggers do not create
concurrent account-mutating cycles.

The cycle still verifies market-data availability/freshness before strategy work. Missing or stale input skips
trading with its reason. Unlike historical replay's preloaded reader, this path can perform stored-bar reads and
configured ingestion. A persistent broker and duplicate suppression save setup and redundant work, not every I/O.

### Apply confirmed cumulative fills without refreshing balances per fill

Suppose the approved seven-share paper buy fills in two parts: first three shares at 100, then four at 101.
The broker's second cumulative observation describes seven shares and total notional 704. Reapplying all seven would
charge twice. `normalize_paper_execution_response` instead subtracts the confirmed cumulative amounts already held:

[src/trader/cycle/paper_events.py](../cycle/paper_events.py)

<!-- verified: source-excerpt ../cycle/paper_events.py -->
```python
delta_qty = cumulative_qty - old_qty
delta_notional = cumulative_notional - old_notional
delta_fee = cumulative_fee - old_fees
if (delta_qty == 0 and (delta_notional != 0 or delta_fee != 0)) or (delta_qty > 0 and delta_notional <= 0):
    return _uncertain(owner, f"Execution gap or revision for {key}; reconcile the account")
```

For this illustration the second delta is four shares and notional 404, so its price is 101. Cash moves from 700 after
the first fill to 296 after the second. Cumulative fees are differenced the same way. An unchanged duplicate adds
nothing; inconsistent economics or identity cannot be treated as a valid new fill. Older observations do not reverse
already-confirmed execution. Unknown/conflicting evidence requires reconciliation and prevents further admission.

`apply_confirmed_paper_execution` wraps the evidence in a `RiskHistoryEventStore`, whose lifecycle observation updates
the account book. It records the broker response and complete actual account inside one transaction:

[src/trader/cycle/paper_events.py](../cycle/paper_events.py)

<!-- verified: source-excerpt ../cycle/paper_events.py -->
```python
with observed.transaction():
    _record_broker_responses(observed, [order], [normalized])
    if normalized["_paper_fill_delta"]:
        actual = owner.book.portfolio
        snapshot_portfolio = Portfolio(positions=dict(actual.positions), cash_balance=actual.cash_balance)
        persist_portfolio_snapshot(snapshot_portfolio.snapshot(
            asof_ts=clock, run_id=owner.book.run_id, cycle_id=order.get("cycle_id"),
            session_id=owner.book.run_id,
        ), observed)
if normalized["_paper_fill_delta"]:
    portfolio.positions = dict(owner.book.portfolio.positions)
    portfolio.cash_balance = owner.book.portfolio.cash_balance
```

`actual` includes both cash and positions; the persisted snapshot is not merely the changed symbol. Only after this
transaction succeeds are the supplied `Portfolio` fields replaced from the book. Synchronous submission responses
and `TraderService.apply_paper_execution_update` use this boundary. Neither polls broker balances per fill.

The owner lock serializes these updates with snapshot capture/admission. A fill delivered while strategy computation
runs changes the book version, causing the stale-proposal check shown earlier to reject its old answer. This entry
point does **not** install an external execution subscription. Periodic recovery still polls for outcomes not delivered
to it. Stable execution identities have a retention bound; exhaustion or conflicts block for recovery rather than
forgetting duplicates and risking a second charge.

### Keep local maintenance separate from external account readiness

The maintenance CLI has `report`, `reconcile` and `clean-start` operations described in
[operations](operations.md). `report` inspects local/broker state without mutation. The local reconcile helper retains
its historical `reconciled_missing` convention; it is not the stricter external service recovery described above.
For example, `plan_local_clean_start_close` creates this local record:

[src/trader/runtime/order_recovery.py](../runtime/order_recovery.py)

<!-- verified: source-excerpt ../runtime/order_recovery.py -->
```python
return LocalOrderRecoveryPlan(
    action="local_clean_start_close",
    order={
        **local_event,
        "run_id": run_id or local_event.get("run_id"),
        "session_id": run_id or local_event.get("session_id") or local_event.get("run_id"),
        "cycle_id": None,
    },
    status="canceled",
    rejection_reason="local_clean_start",
    event_ts=event_ts,
)
```

The returned `LocalOrderRecoveryPlan` says to append a local canceled status with reason `local_clean_start`.
There is no broker cancellation in this function. Closing the local assumption does not prove a remote buy stopped
existing, so this command cannot clear external uncertainty or certify readiness to trade. External service recovery
must still inspect the real broker and may adopt that outstanding buy again.

## Completion, shutdown and evidence you can trust

### Finish child computation before reusing or closing the loop

A strategy may create child async tasks. `CycleCoordinator._execute` invokes `_cancel_pending` after a decision;
on failure it also attempts cleanup while preserving the original error. The cleanup body is:

[src/trader/cycle/coordinator.py](../cycle/coordinator.py)

<!-- verified: source-excerpt ../cycle/coordinator.py -->
```python
current = asyncio.current_task()
pending = [task for task in asyncio.all_tasks() if task is not current]
for task in pending:
    task.cancel()
if pending:
    await asyncio.gather(*pending, return_exceptions=True)
```

The current task is excluded; every other task in this owned loop is canceled and awaited before reuse. This prevents
leftover work from an earlier decision being mistaken for work of the next one. `close` rejects closure during an
active decision and closes the runner's async generators/executors. This is lifecycle cleanup, not reversal of
researcher-private state or external side effects.

### Stop admission and retain writer connection ownership until closure

`EvidenceWriter.close` marks admission sealed, wakes the writer and waits for it to stop. Its bounded wait ends with:

[src/trader/event_store/evidence/writer.py](../event_store/evidence/writer.py)

<!-- verified: source-excerpt ../event_store/evidence/writer.py -->
```python
        remaining = self.limits.drain_timeout_seconds - (monotonic() - started)
        if remaining <= 0:
            self._fail("drain_timeout")
            self._check()
    self._stopped.wait(min(self._interval, remaining))
self._thread.join()
with self._condition:
    self._check()
self._observe("storage.drain.completed", "Evidence writer drained and closed", level="INFO",
              drain_seconds=monotonic() - started)
```

The stop event belongs to the writer: its `finally` block closes the sink before setting that event. Only then can
the caller join the thread and report a successful drain. If the deadline expires, waiters fail; the caller does not
close a connection still being used by the worker or pretend it killed a blocked Python thread. A sticky write or
close failure prevents a successful result even after strategy computation has finished.

The service likewise closes compute, control resources and owned persistence, records terminal outcome and stops its
metrics worker. Cleanup errors are failures, while an earlier execution error remains the primary cause. Metrics run
outside the strategy dependency chain and use their configured source, with local snapshots as the default; an
optional metrics poll should not be confused with a required broker refresh after every fill.

### Read logs according to the boundary they describe

`_log_cycle_stream_summary` retains explicit order counters and passes them to the structured summary:

[src/trader/cycle/stream_pipeline.py](../cycle/stream_pipeline.py)

<!-- verified: source-excerpt ../cycle/stream_pipeline.py -->
```python
counters = state.counters
cycle_summary(run_id=runtime.run_id, cycle_id=runtime.cycle_id, emitted=counters.orders_emitted,
              validated=counters.orders_validated, rejected=counters.orders_rejected_locally,
              submitted=counters.orders_submitted, responses=counters.broker_responses)
```

For our first illustration, successful ordinary admission/execution gives emitted=2, validated=1, rejected=1,
submitted=1 and one response if the broker returns one. A later halt can make validated differ from submitted;
responses count broker responses, not shares filled. Run/cycle/client-order identities let you follow the same intent
through strategy, risk and execution. Existing detailed order and cycle logs remain alongside the common vocabulary.

`decision.completed` describes completed computation. Storage health separates accepted and committed sequences;
`backtest.evidence_committed` follows the replay drain, and terminal result/publication has the further barriers
shown above. Progress reaching the last timestamp is therefore insufficient proof of a published research result.
Human and JSON rendering share event meaning, and thread/process boundaries carry diagnostic context. These logs
explain outcomes without dumping bars, account history, researcher source or credentials.

The Console consumes published `console_read` projections, not arbitrary runtime tables. Its available/partial/stale/
unavailable evidence states describe those reads; they cannot infer broker account ownership or reconciliation from
API health. Human-authorized paper commands enter a persisted queue that the service consumes between cycles.
See the owning [Console package](../../trader_console_api/README.md) for that application boundary. It is separate from
the execution evidence discussed here.

## What the performance changes do and do not establish

In the example, the decision still has to inspect bars, compute its strategy, evaluate managers and execute its order
in that order. The implementation reduces repeated infrastructure work around those operations: a reused async loop,
causal in-memory bar reads, bounded risk-history views, one maintained signal evaluation for value/evidence, and
optional deferred grouped writes. Managed transport reduces repeated serialization of overlapping windows. Confirmed
paper updates remove broad per-fill account refreshes.

Costs remain at specific places explained above: bar slicing and strategy math, risk and reservation evaluation,
payload encoding, admission backpressure, managed-worker requests, broker calls, final durable barriers and periodic
paper recovery. There is no host indicator thread pool or retained shared indicator cache. Existing measurements
apply to their named workloads, not every possible research idea.

For E1 this provides an inspectable path from custom Python decision to a durably reviewable backtest result. It does
not establish that the hypothesis is profitable or robust; experiment design and acceptance remain research work.
The [contract verification map](testing.md#hot-path-documentation-contract-map) links each mechanism to its existing
behavioral tests. The [paper admission campaign](testing.md) adds deterministic broker-fixture evidence, not a claim
of external broker qualification or funded-live safety. Source-excerpt checks keep quotations faithful; a reviewer
must still check whether the surrounding explanation accurately teaches the implementation.
