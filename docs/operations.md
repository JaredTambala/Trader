# Operations

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

**Reader question:** how do I start, observe, stop, recover, or reconcile a run?

This page is the cross-package runbook. The detailed core procedure is in [core operations](_packages/trader/operations.md);
research worker lifecycle and publication are in [managed research operations](workflows/managed_research_operations.md). Research and MCP
operations run outside the live trading hot path and cannot clear a halt, reconcile a broker, or write core runtime state.

## Start and pre-flight

Use the injected wrappers so strategy and risk objects are explicit:

<!-- verified: integration:postgres/provider tests/trader/runtime/test_trader_service.py tests/trader/market_data/test_quality_cli.py -->
```bash
# Postgres baseline
 docker compose -f docker-compose.postgres.yml up -d
uv run python examples/run_injected_trader_service.py

# Historical run
uv run python examples/run_injected_backtest.py

# Data readiness (writes a bounded JSON report when requested)
uv run python run_data_quality.py configs/example.yaml --output-json artifacts/data_quality/example.json
```

Before a paper service starts, configure the real Alpaca account ID and a verified
`PAPER_HISTORY_COVERAGE_START`. Startup recovery reads broker account, positions, and bounded order history, publishes
the recovered `RiskHistory` and reservation/account state, and fails closed when coverage, account identity, or local
scope is ambiguous. Backtests ignore those remote paper settings. A service with `market_data.source: noop` can consume
bars written by the separate stream/backfill process; `runtime.mode: realtime` waits on Postgres `NOTIFY`, while `loop`
polls at the configured cadence.

## Observe one run

The normal operator queries are:

<!-- verified: integration:postgres/provider tests/trader/operator/test_operator_cli.py tests/trader/runtime/test_order_recovery.py -->
```bash
uv run python run_operator.py configs/example.yaml status --json
uv run python run_operator.py configs/example.yaml health --json
uv run python run_operator.py configs/example.yaml positions --json
uv run python run_operator.py configs/example.yaml open-orders --json
uv run python run_order_recovery.py configs/example.yaml report
```

Healthy startup and cycle evidence should include a committed broker account summary, `runtime.recovery.ready`, the
service/listener milestone, and a cycle order summary. For order diagnosis, look for risk rejection, order-created,
order-validated, order-submitted, broker-response, and periodic reconciliation records. Runtime diagnostics use the
shared envelope: `operation_id`, `run_id`, `cycle_id` (when applicable), `attempt_id` for managed workers,
`event`, `status`, `duration_seconds`, bounded counts, and safe error `code`. JSON stderr is selected with
`TRADER_LOG_FORMAT=json` or the CLI option; `logging.level` and the CLI level control verbosity. Diagnostic logs explain
lifecycle; event-store receipts and research artifacts prove persistence.

A backtest's `computed_cycles` is progress, not saved success. During draining, inspect `writer_state`,
`writer_reason`, `oldest_age_seconds`, admission wait, barrier wait, and `committed_sequence`. A final
`backtest.evidence_committed` and lifecycle completion event follow the storage barrier. Research emits
`research.run_persisted` only after its own artifact store confirms publication.

## Stop, halt, and cancel

### Set a halt and check it

If new orders must stop while you investigate, set the global halt in the event store used by the paper service.
Use the same configuration for the readback. These commands leave the halt in place.

<!-- verified: integration:postgres/provider tests/trader/runtime/test_operator_control.py tests/trader/runtime/test_runtime_status.py -->
```bash
uv run python run_operator.py configs/example.yaml halt set --reason "manual safety stop"
uv run python run_operator.py configs/example.yaml halt status --json
```

Look for `"halted": true`, the reason you supplied and an `updated_at` timestamp. This is the flag stored in
PostgreSQL `config_kv`. The running service refreshes its control snapshot and checks it at cycle entry, during
risk construction, at proposal admission and immediately before broker invocation. A submission can already have
passed the last check when the halt is set. Leave the halt set and use the [order report](#inspect-orders-before-choosing-a-repair)
to see what reached the broker. If you also stop the process, inspect its final run and cycle status.

### Clear a halt when the incident is resolved

Clearance allows a running service to admit new work once it observes the change. Before clearing, establish why
the halt was set, confirm that the cause is resolved, and account for outstanding orders in the intended broker
account and event store. If an order is still unexplained, keep the halt set. The
[Core halt runbook](_packages/trader/operations.md#global-halt-runbook) explains what the service does if it cannot
read fresh control state.

<!-- verified: integration:postgres/provider tests/trader/runtime/test_operator_control.py tests/trader/runtime/test_runtime_status.py -->
```bash
uv run python run_operator.py configs/example.yaml halt clear
uv run python run_operator.py configs/example.yaml halt status --json
```

Expect `"halted": false` with an empty reason. Recheck the order report for any change at the broker.
A stored clearance alone establishes neither service health nor the outcome of an earlier submission.

For a research job, an authorised cancellation records a terminal `cancelled` decision. An interruption of the
worker alone leaves the producer outcome uncertain. If its lease expires, the attempt requires reconciliation.
Follow the [managed worker procedure](workflows/managed_research_operations.md#3-let-console-and-agents-request-durable-work)
to inspect the attempt, lease and publication evidence.

## Failure and recovery decision tree

```text
health --json
  ├─ exit 0: inspect status and evidence; continue observation
  ├─ exit 1: degraded/safe-stopped → read JSON reasons and runtime logs
  └─ exit 2: unhealthy → inspect latest run/cycle and stale-data reasons
       ├─ missing or stale data → restart stream/backfill/replay, then recheck health
       ├─ stale local orders → compare local and broker orders in the order report below
       ├─ broker universe mismatch → resolve broker-side state, then restart service
       ├─ failed latest run/cycle → inspect run_events.error_message and order/fill events
       └─ evidence writer failure → inspect storage.queue.health and committed prefix
```

### Inspect orders before choosing a repair

Start with the paper account, configured symbols and asset class for the incident. Run the report with the service
configuration. It displays the latest local open orders and separates broker-open orders inside and outside the
configured universe. Reading the report writes no order events.

<!-- verified: integration:postgres/provider tests/trader/runtime/test_order_recovery.py -->
```bash
uv run python run_order_recovery.py configs/example.yaml report
```

Compare the same `client_order_id` in `local_open`, `broker_open_in_scope` and `broker_open_out_of_scope`.
For example, an accepted order visible only in the broker's in-scope list is still an open broker obligation.
Look up its client order ID in local order history. An ID absent from the local open list may already have a terminal
event, such as a local cancellation.
Review every row in `local_open`, including symbols outside the configuration and orders from earlier runs.
Reconciliation can append events for any of these rows in the selected event store. The configured universe
limits which broker-open orders can be adopted, not which existing local open orders can be repaired.
Clean-start instead closes only local open rows matching the configured symbol set (normalized using the
configured asset class). An empty symbol set does not restrict clean-start. With only SPY configured and both
SPY and AAPL locally open, reconciliation can change both; clean-start changes only SPY.

Establish the broker disposition of every locally open order before choosing a repair. If any row is unaccounted
for, or the account, scope or broker response is uncertain, keep the halt in place and run neither command.
The [Core order recovery runbook](_packages/trader/operations.md#order-recovery-runbook)
owns both operations.

### Reconcile when local history must follow the broker

Choose this branch only after accounting for the full local write scope above. Reconciliation can append a missing local
record for an in-scope broker-open order whose client order ID has no local history, or update an open local order
from its broker status, with a fill event when applicable. If the broker-open ID already has a terminal local
event, the helper skips adoption. Keep the halt set and investigate why the broker still has the order open.

An earlier submission may already have filled and disappeared from the broker's open list. Check its individual
order status and fills in the intended account before choosing reconciliation. If the helper finds no match in the
open list and has no broker order ID to look up, or that lookup fails, it can append a local `canceled` event
with reason `reconciled_missing`. That event alone cannot establish what happened at the venue. While the broker
outcome is unknown, keep the halt in place and continue investigating.

<!-- verified: integration:postgres/provider tests/trader/runtime/test_order_recovery.py -->
```bash
uv run python run_order_recovery.py configs/example.yaml reconcile
uv run python run_order_recovery.py configs/example.yaml report
```

For an adopted order, check the adoption action and find the same client order ID in both open lists.
That is the expected result of the repair. Stop here. If reconciliation reports an error, inspect the order events
and rerun the report before deciding what to do. Local repairs can already have been appended when an out-of-scope
broker order causes reconciliation to fail.

### Clean up local records for a deliberate fresh start

Choose this branch only when you have handled the broker obligations separately and intend to close the remaining
local open records in the clean-start scope above. Clean-start appends local cancellation events and
preserves earlier history. It never contacts the broker. If you still need an open broker order represented locally,
consider reconciliation only after accounting for every local open row.

<!-- verified: integration:postgres/provider tests/trader/runtime/test_order_recovery.py -->
```bash
uv run python run_order_recovery.py configs/example.yaml clean-start
uv run python run_order_recovery.py configs/example.yaml report
```

The affected IDs should disappear from `local_open`; out-of-scope local rows remain. If an ID still appears in a
broker-open list, the broker obligation is still open even though the latest local event says `canceled`. Resolve
it before restarting.

### After an interrupted run

If a broker response, storage commit or research publication is ambiguous, read back the result by its stable
operation, run or artifact identity before taking further action. Do not repeat the mutation under that identity.
A killed process can leave a started or failed run with a durable prefix. Retain that evidence,
fix the cause and use a fresh run ID. An arbitrary strategy's Python state cannot be restored automatically.

## Research operations and duplicate-work limits

A research job has an operational state (`queued`, `running`, `partial`, `succeeded`, `failed`, `cancelled`,
`ambiguous`, or `reconciliation_required`) and append-only transitions with attempt and lease identity. Workers claim
only queued jobs, renew a lease, and publish canonical child artifacts through their owning context. An expired lease is
reconciled to `reconciliation_required`; it is not replayed blindly. Reopen reads exact canonical references in a fresh
process and does not execute the strategy again. The job projection is not scientific evidence, and a successful core
run still needs the separate research artifact publication barrier.

## Operational boundaries

- Core owns broker mutation, halt state, account admission, and event-store writes.
- Research owns deterministic evidence and worker lifecycle but has no broker or live-trading authority.
- MCP exposes typed envelopes and structured side-effect metadata; it does not add retries or hidden persistence.
- Agents may choose among permitted tools and decisions, but they do not call SQL, clear halts, or persist hidden
  scratchpads.

The package runbooks contain the exact state transitions, configuration, resource limits, and persistence failure matrix:
[core operations](_packages/trader/operations.md), [runtime recovery walkthrough](_packages/trader/runtime_hot_path_and_reconciliation.md),
and [managed research operations](workflows/managed_research_operations.md). For the model-backed agent session and its
checkpoints, see [research and agent operations](workflows/research_operations.md).
