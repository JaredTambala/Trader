# Operations

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

When a run stops unexpectedly, preserve the last run and cycle identifiers. Use status and health to establish what the local store knows. If a paper submission may already have reached the broker, establish the remote account and order state before choosing a repair. For the wider path from a decision to this point, use the [core manual](../README.md).

## Deployment Baseline

- Single-node development/runtime baseline.
- Postgres-backed services run as separate processes.
- Deployment packaging and VPS productization remain deferred.

## Runbook (skeleton)

### Inspect a running or stopped service

- Operator status: `uv run python run_operator.py configs/example.yaml status --json`.
- Operator health: `uv run python run_operator.py configs/example.yaml health --json`.
- Inspect positions: `uv run python run_operator.py configs/example.yaml positions --json`.
- Inspect local open orders: `uv run python run_operator.py configs/example.yaml open-orders --json`.
- Inspect order recovery state: `uv run python run_order_recovery.py configs/example.yaml report`.

Read those results before deciding whether to change anything. A local open order can be evidence of an outstanding broker obligation. The [order recovery runbook](#order-recovery-runbook) explains the report, the local repair and its account boundary.

### Choose an operator action

| Condition | Command and effect |
| --- | --- |
| New admissions must stop | `uv run python run_operator.py configs/example.yaml halt set --reason "manual safety stop"` stores the global halt in PostgreSQL `config_kv`. The cycle checks it before strategy evaluation and again before submission. |
| The cause of the halt has been resolved | Check the [halt prerequisites](#global-halt-runbook), then use `uv run python run_operator.py configs/example.yaml halt clear`. |
| Broker evidence accounts for every local open order and confirms a discrepancy | After checking the [write scope](#order-recovery-runbook), use `uv run python run_operator.py configs/example.yaml reconcile --json` or `uv run python run_order_recovery.py configs/example.yaml reconcile` to align local history. |
| A deliberate fresh start requires closing local open-order state | After the [same preflight](#order-recovery-runbook), use `uv run python run_order_recovery.py configs/example.yaml clean-start` to close local open orders in the scope described there. |

### Start or stop a development process

- Start service: `uv run python examples/run_injected_trader_service.py`.
- Start streaming market data: `uv run python run_market_data_stream.py configs/example.yaml` (set `stream.symbols`/`stream.asset_class`).
- Backfill historical bars: `uv run python run_market_data_backfill.py configs/example.yaml` (set `backfill.since` or `backfill.start/end`).
- Run a backtest: `uv run python examples/run_injected_backtest.py`.
- Operate DB-first research tools through the MCP server; see
  [Research And Agent Operations](../../../docs/workflows/research_operations.md).
- Run data quality checks: `uv run python run_data_quality.py configs/example.yaml` (set `data_quality.symbols/timeframe`, optionally `data_quality.sessions` and per-symbol `max_gap_samples`). The standalone entrypoint is core-owned and does not require MCP or research packages.
- Write data quality JSON: `uv run python run_data_quality.py configs/example.yaml --output-json artifacts/data_quality/example.json`.
- Start Postgres (Docker): `docker compose -f docker-compose.postgres.yml up -d`.
- Restart Postgres (Docker): `docker compose -f docker-compose.postgres.yml restart`.
- Stop Postgres (Docker): `docker compose -f docker-compose.postgres.yml down`.
- Stop service: terminate process safely.

When running the streamer/backfill alongside the trader service:
- Set `market_data.source: noop` in the YAML used for the trader service (data already arrives via streaming/backfill).
- Use `runtime.mode: realtime` to react to Postgres `NOTIFY` events, or `loop` for a polling cadence.

The injected and library paper-service examples require `ALPACA_ACCOUNT_ID` (the actual provider account ID) and
`PAPER_HISTORY_COVERAGE_START` (an explicit UTC ISO timestamp from which retained account history is complete).
Their YAML passes these through `trader_service.paper_recovery`; see [the settings reference](configuration.md#paper-account-recovery).
Choose the coverage declaration from verified retained evidence. Missing settings or old unscoped trading rows block
startup; they must not be bypassed by choosing a convenient recent date. Backtests ignore remote paper settings.

## Configuration (market data)

<!-- verified: config -->
```yaml
market_data:
  source: alpaca # or noop
  asset_class: stocks
  stock_feed: iex # or sip
  symbols: [AAPL, MSFT]
  max_age_seconds: 60
```

<!-- verified: config -->
```yaml
alpaca:
  api_key: ${ALPACA_API_KEY}
  secret_key: ${ALPACA_SECRET_KEY}
  data_base_url: https://data.alpaca.markets
```

## Configuration (event store)

<!-- verified: config -->
```yaml
database:
  event_store: postgres # or noop
  pg:
    host: localhost
    port: 5432
    db: trader
    user: trader
    password: traderpass
  buffering:
    enabled: true
    flush_interval_ms: 250
    max_batch_size: 500
    max_queue_size: 10000
    block_on_full: true
```
The buffered writer uses a dedicated Postgres connection to avoid read/write contention.

<!-- verified: config -->
```yaml
logging:
  level: INFO
```

<!-- verified: config -->
```yaml
runtime:
  mode: loop
```

<!-- verified: config -->
```yaml
trader_service:
  cadence_seconds: 1.0
  min_trigger_interval_ms: 200
  notify_channel: market_data
  startup_recovery_mode: resume # or fail_closed
  portfolio_source: alpaca
  order_reconciliation_interval_seconds: 60
```

## Incidents (skeleton)

Use the health exit status to decide how far the local record can take you. Preserve the reported reason and its run or cycle ID before changing state.

- If risk checks fail, the system must not trade.
- If `run_operator.py ... health` returns `1`, treat the service as degraded or safe-stopped and inspect the JSON
  reasons before continuing.
- If it returns `2`, treat the runtime as unhealthy; latest run/cycle failure or stale market data needs operator
  action before trading resumes.
- On errors, inspect Postgres event store logs for traceability.
- Research MCP tools are outside the live trading hot path and cannot start trading, clear halt, reconcile broker state,
  or write canonical filesystem artifacts.

## Order Recovery Runbook

For the architectural rationale behind these procedures, see [Runtime Hot Path And Reconciliation](runtime_hot_path_and_reconciliation.md).

Before either mutation, run the read-only `uv run python run_order_recovery.py configs/example.yaml report`
with the intended paper account and service configuration. Review all of `local_open`, not just the incident
order or configured symbols. Compare client order IDs with both broker-open lists and check individual broker
status and fills where needed: absence from the broker-open list does not establish the order's disposition.
If any local open row is unaccounted for, keep the halt set and run neither repair.

- `reconcile` (including `run_operator.py ... reconcile`) considers every latest local open order in the selected
  event store, even outside the configured universe and across runs. It can append a broker status update and,
  when applicable, a fill, or append a local `canceled` event with reason `reconciled_missing` if an order cannot
  be found. That cancellation is not proof of a venue outcome. Only in-scope broker-open orders with no local
  history can be adopted, but the universe does not limit repairs to existing local open orders. Local events
  may already have been appended if the command then fails on an out-of-scope broker-open order.
- `clean-start` appends local cancellations only for open orders matching the configured symbol set (normalized
  using the configured asset class). An empty symbol set does not restrict clean-start. Handle broker obligations
  separately first. This command does not contact the broker, cancel venue orders, or start trading.

For example, with only SPY configured and both SPY and AAPL locally open, reconciliation can change both.
Clean-start can close SPY locally and leaves AAPL untouched.

## Broker Universe Mismatch

The service fails closed when Alpaca reports positions outside the configured symbols or asset class.

This is intentional safety behavior. It prevents the runtime from trading against an account whose
state does not match the configured strategy universe.

To resolve a mismatch:

- inspect the live Alpaca account positions and open orders
- decide whether the broker-side state is intentional
- either flatten or otherwise resolve the broker-side mismatch manually
- then restart the trader service

## Account Publication on Startup

When the service uses the external Alpaca broker:

- startup validates the configured actual account, universe, history coverage and outstanding order evidence
- recovery builds bounded risk history and a reservation baseline over actual broker cash/positions
- changed lifecycle facts, new cumulative fill deltas and a complete portfolio snapshot commit together

Failure preserves the prior complete portfolio and prevents strategy dispatch. Existing portfolio history is not
globally deleted. A periodic/operator reconciliation failure also stops further dispatch and marks the service run
failed. See [bounded recovery](runtime_hot_path_and_reconciliation.md#bounded-external-paper-account-recovery).

## Global Halt Runbook

Global halt state lives in `config_kv`:

- `halt`: `true` or `false`
- `halt_reason`: operator-supplied text
- `halt_updated_at`: UTC timestamp

Set a halt before maintenance, suspected broker mismatch, or any manual safety stop:

<!-- verified: integration:postgres/provider tests/trader/operator/test_operator_cli.py tests/trader/runtime/test_order_recovery.py -->
```bash
uv run python run_operator.py configs/example.yaml halt set --reason "manual safety test"
uv run python run_operator.py configs/example.yaml health --json
```

At cycle entry, an observed global halt records `run_events.status='halted'` with `error_message='global_halt'`.
Unavailable or expired authority instead records `control_unavailable` or `control_stale`. If authority changes after
strategy work starts, each remaining validated order is rejected before broker invocation with the applicable reason.
A successful cycle can therefore contain control-rejected orders; already-submitted orders are not automatically
cancelled. Clear the halt only after the event store, broker account, and open-order state are understood:

<!-- verified: integration:postgres/provider tests/trader/operator/test_operator_cli.py tests/trader/runtime/test_order_recovery.py -->
```bash
uv run python run_operator.py configs/example.yaml halt clear
uv run python run_operator.py configs/example.yaml status --json
```

### Freshness and failure behavior

`TraderService` loads control at startup and refreshes it independently of strategy execution, using a dedicated
read-only PostgreSQL connection. Defaults are one-second refresh and five-second maximum age; see
[configuration](configuration.md#control-freshness). The cycle reads the host snapshot at entry and during risk; broker
submission checks it again after submitted-intent persistence, immediately before calling the broker. No halt SELECT runs in the risk/order loop.

A known failed read blocks immediately, preserving the last observed halt. A stalled reader expires at the maximum
age even when no error has returned. Recovery requires a successful authoritative read; an empty/malformed stored
value is an error, while an absent key after a successful query retains the existing unhalted default. Stop/shutdown
permanently withdraws that service owner's authority, including late responses from in-flight reads.

All services in the same existing global database/schema scope observe the same flag with their own freshness clocks.
No subscription is required: periodic refresh covers missed notifications, and hints cannot clear halt or authorize.
An unobserved remote halt has a polling/freshness delay; this is not instantaneous distributed revocation. A halt
committed just after the final check can race an external submission. The operator must still reconcile sent orders.

Existing CLI writes and the Console's human-authorized command admission remain authoritative. Console commands are
consumed at service loop boundaries; a queued request is not yet an applied halt. Applied commands trigger a refresh
before the next cycle. Strategy/risk workers do not receive the owner or the reader and cannot clear control.

Watch `runtime.control.changed`, `runtime.control.order_blocked`, and the retained
`trader.cycle.state.risk_context_halt_query_failed` warning. Logs include bounded reason codes, control version, age and
applicable run/cycle/order identifiers. Versions are host-local observations, not globally comparable SQL revisions.

## Recovery Decision Tree

1. Run `status --json` and `health --json`.
2. If halted, inspect `halt.reason` and confirm whether the stop is still intended.
3. If market data is missing or stale, restart stream/backfill/replay before clearing operational blockers.
4. If local open orders are stale, follow the [order recovery preflight](#order-recovery-runbook). Reconcile only
   after accounting for every local open row, including orders outside the configured universe; otherwise keep
   the halt set and abstain.
5. If Alpaca reports positions or orders outside the configured universe, resolve the broker-side state manually and
   restart the service.
6. If latest run or cycle failed, inspect `run_events.error_message`, service logs, and the corresponding order/fill
   events before restarting.

## Expected Live Logs

For a healthy live startup, the important milestones are:

- committed broker account summary with actual cash, symbol/position counts and baseline version
- `runtime.recovery.ready` with retained active/terminal counts and bounded evidence rows inspected
- trader service start / LISTEN on market-data notifications
- cycle order summary

For order-level diagnosis, expect explicit logs for:

- risk rejections
- order created
- order validated
- order submitted
- broker response
- periodic order reconciliation summary when enabled

## Verification

- Trader service logs retain `Trader service start` and `Cycle start` as static messages in the shared envelope.
- Backfill/stream logs show `Market data ...` entries and (for Postgres) `NOTIFY` events.
- Confirm that the expected stock bars reach `stock_bar_events`. In a run with evidence logging enabled, follow its `signal_events` and `position_snapshots` by run and cycle.

## Notes

- `run_trader_service.py`, `python -m trader.backtest`, and `python -m trader.cycle` are not supported strategy-bearing entrypoints.
- Use user-owned injected wrapper scripts such as `examples/run_injected_trader_service.py` and `examples/run_injected_backtest.py`.
- API/UI backtest flows are compatibility surfaces, not the primary operations path. They do not yet expose the full
  assumptions and strategy/risk injection surface available through wrapper scripts.

## Structured runtime logging

The [backend runtime logging contract](../../../docs/system_architecture.md#backend-runtime-logging-contract)
defines shared levels, correlation, human/JSON output and safe field rules. Backtests now emit that narrative by
default, preserving start, assumptions, decision and result semantics. Service/operator examples now use the same
application-owned sink. Explicit YAML `logging.level` overrides `TRADER_LOG_LEVEL`; `TRADER_LOG_FORMAT` selects
human or JSON stderr. Legacy `LOG_LEVEL` and package-specific agent/MCP log settings are removed.
Research admission, execution, persistence and reopen use the same envelope; see the
[research runtime narrative](../../trader_research/docs/experiments.md#runtime-research-narrative).
Managed workers also emit host lifecycle and bounded awaiting-reply events under the same operation and attempt IDs. Persisted event-store evidence
is separate from diagnostic logs; `logging.persist` controls retained records, not console verbosity.

Backtest runtime output now follows the [live replay narrative](backtesting.md#follow-a-backtest-while-it-runs).
Use the shared INFO human/JSON sink to follow decisions, ordered risk outcomes, delayed execution and final evidence;
select DEBUG plus `log_cycle_details=True` for bounded cycle inspection. The injected example demonstrates an
application-owned sink. Runtime, broker, ordinary-cycle and optional inference diagnostics share the same format.

Market-data entrypoints now use the [common data diagnostics](market_data.md#follow-data-acquisition-and-readiness-at-runtime).
Choose `--log-format json` for machine-readable stderr and `--log-level DEBUG` for bounded-operation bar detail;
CLI options override YAML logging settings, which override `TRADER_LOG_*`. Streaming/replay INFO output reports
batch/progress summaries rather than every bar. The data commands no longer configure global stdlib handlers or
read legacy `LOG_LEVEL`. JSON results stay on stdout; failed command execution exits nonzero with safe diagnostics.


### Operational services, storage and optional inference

`trader.operational.operational_logging` scopes an application-owned `RuntimeLogger`; embedded callers can inject a
stream, while standalone producers lazily resolve shared defaults. Scope restores on failure. Service runs bind run
identity, ordinary cycles bind run/cycle identity, and metrics threads explicitly carry their parent sink and context.
Root operator commands retain their existing stdout reports, exit codes and authority. These diagnostics do not retry,
clear halts, change reconciliation policy, or submit additional orders.

Useful lifecycle, recovery counts, broker/order outcomes, missing-price and stale-input warnings, portfolio counts and
cash, risk manager/rejection codes, and metrics remain visible. Exception prose, notification payloads and account
payload dumps are excluded. `trader_standard` normal strategy/order narration is owned by host decision events;
existing input/indicator failure warnings remain safe projections. Pure numerical kernels remain unchanged.
Metrics persist every sample; INFO sampling observations are limited to one per five seconds and final suppressed
sample count. DEBUG exposes individual samples. Replay suppresses routine adapter narration already covered by host
strategy/risk/execution events; warnings and failures remain observable.

A snapshot or session finish **submitted** to an event-store API is not a durable receipt when buffering is enabled.
`storage.transaction.completed` means the SQL scope exited; nested savepoints do not claim an outer commit.
`storage.batch.completed` follows confirmed commitment and includes batch count plus safe queue/receipt facts.
Background batches can contain multiple runs; the stream identity identifies storage progress, not every event's
domain run. Writer/watchdog threads inherit the constructing operation context. A failing writer stops admission and
emits the existing safe terminal event. One bounded connection retry resolves identical group evidence; permanent
SQL failure, deadlines and cancellation remain sticky on enqueue, barrier and close. `storage.batch.failed`
includes the safe five-character SQLSTATE in `code` when PostgreSQL supplies one (for example `57014` for statement
cancellation); it excludes query text, parameters and exception prose.

The optional MLflow adapter reports pinned-model loading and failure at INFO/ERROR, individual inference at DEBUG,
and returned error/timeout at WARNING, with run/cycle identity, row count and latency. Model/connection URIs, input
frames and provider exception prose are absent. Existing prediction batches and parity decisions remain authoritative.

Executable verification: `tests/trader/runtime/test_operational_diagnostics.py`,
`tests/trader/cycle/test_pipeline.py`, `tests/trader_mlflow/inference/test_pyfunc_runtime_diagnostics.py`, and existing
broker/recovery/storage suites. All use local simulations or controlled storage; none submit live broker orders.

### Checking the assembled diagnostic journey

The [qualification matrix](../../../docs/system_architecture.md#qualification-evidence-and-exemptions) links each
observable claim to its executable oracle. Human and JSON output are checked against the same retained Python
journey, not against independently invented expected log strings. Per-symbol and basket fills are matched to fresh
Postgres reads; rollback must produce no committed-fill claims. The explicit scale qualification compares three
alternating INFO/CRITICAL pairs of 100,000 decisions, preserving counts and reporting sink time separately.
The opt-in timing check is outside ordinary quick tests; its flag and evidence semantics are documented in the matrix.
Always distinguish lifecycle diagnostics from durable results, and worker waiting from scientific progress.

Backtest completion and failure diagnostics report monotonic `duration_seconds` in both human and JSON output.
A historical run start is identity metadata, not a timing reference. Existing start/progress/risk/fill/account and
performance events remain. Signal evaluation failures retain `signal_compute_failed`; optional indicator evidence
failures retain `indicator_values_failed` and do not erase an already computed scalar. The latter event describes
evidence validation/persistence after `Signal.evaluate`, not a second indicator calculation.


### Evidence writer failure response

Inspect `store.health()` or the structured `storage.queue.health` fields before increasing a budget. Pending bytes
include dequeued work; reserved bytes belong to producers still building a group. `oldest_age_seconds` covers accepted
uncommitted evidence, while the watchdog separately checks active builder and startup age. A sustained increase means
the database is falling behind. INFO observations are sampled every five seconds; DEBUG `storage.queue.wait` exposes
individual resumed waits. Neither a queue ticket nor `pending_groups=0` alone is a successful-run certificate.

| `PersistenceFailure.reason` | Response |
| --- | --- |
| `admission_timeout` | Stop the attempt; investigate sustained capacity/age backpressure before changing limits. |
| `writer_stalled` | Inspect database availability/locks and any long-held producer group; do not keep producing. |
| `writer_error` | Inspect safe SQL/connection diagnostics; the one connection retry is exhausted or an error is permanent. |
| `drain_timeout` / `drain_cancelled` | Treat completion as incomplete or uncertain; inspect the committed prefix after recovery. |
| `writer_close_error` | Treat shutdown as failed even if the last known prefix committed. |

An oversized group raises `ValueError` without admission; nonblocking capacity/age rejection raises `RuntimeError`
without consuming a sequence. Those rejected groups are not silently retained: the caller must handle the error.
A terminal failure is different: it seals admission and remains visible even after an in-flight commit finishes late.
Failed `close()` returns within its budget and never closes the worker's live connection from another thread. Keep
that writer isolated until its owning thread exits; a supervisor may stop the process if the external call remains
blocked. Do not reuse the failed facade or advertise a timeout as rollback certainty.

After a killed process, a durable `started` run without confirmed completion is incomplete. Do not rewrite it as
successful from queue counters or resume a lost strategy state. Retain the logs and ledger prefix, then use a fresh
run identity after fixing the cause. This storage policy does not yet implement research-job completion gates or
the paper pre-submit barrier. See [resource policy](event_store.md#resource-bounds-and-failed-shutdown) and
[verification](testing.md#bounded-writer-lifecycle-verification).


PostgreSQL evidence batches use pipeline transport inside explicit transactions. Connection/SQL failures retain the
same retry, latch and shutdown policy above. An unavailable pipeline capability fails writer startup explicitly;
verify Psycopg's libpq version before enabling buffered storage. The optional `batch_delay_seconds` is a gathering
window (zero by default), not extra permission to exceed the age/stall budgets. Full queues, receipt requests and
close bypass it. Existing `storage.batch.completed` remains after actual COMMIT acknowledgment, never merely after
pipeline synchronization. See [batching qualification](testing.md#postgresql-batching-qualification).

### Distinguish computed progress from saved results

For a buffered replay, `backtest.progress.computed_cycles` (and existing `processed`) counts finished decisions.
`accepted_sequence` and `committed_sequence` count whole writer groups. At `phase=draining`, computed work may be 100%
while pending groups/bytes remain. Inspect `oldest_age_seconds`, `writer_state`, `writer_reason`, admission wait and
barrier wait rather than treating that percentage as saved success. `backtest.evidence_committed` reports the final
evidence drain duration; successful `backtest.completed` follows the separate lifecycle barrier and owned close.
`research.run_persisted` follows the research store's own successful publication.

After interruption, `read_backtest_persistence` reads one PostgreSQL snapshot of status, stream binding and committed
prefix. Started/failed status or absent completion is incomplete. A final timeout can be followed by a late database
commit; readback resolves that uncertainty, but it does not manufacture a missing research artifact. Do not rerun
under the same ID. Logs are operational evidence; the retained receipt and canonical artifact are the readback basis.
See [completion semantics](backtesting.md#deferred-evidence-and-successful-results).
