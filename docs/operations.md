# Operations

**Reader question:** how do I start, observe, stop, recover, or reconcile a run?

This page is the cross-package runbook. The detailed core procedure is in [core operations](../src/trader/docs/operations.md);
research worker lifecycle and publication are in [research operations](workflows/research_operations.md). Research and MCP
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

Stop a process safely, then inspect its final status. To block new trading decisions:

<!-- verified: integration:postgres/provider tests/trader/operator/test_operator_cli.py tests/trader/runtime/test_order_recovery.py -->
```bash
uv run python run_operator.py configs/example.yaml halt set --reason "manual safety stop"
uv run python run_operator.py configs/example.yaml halt clear
```

The halt is stored in Postgres `config_kv`. The cycle checks the service-owned control snapshot at entry, risk
construction, proposal admission, and immediately before broker invocation. A late halt can race a final external
submission, so reconcile broker orders after clearing or setting a halt. Research job cancellation is a lifecycle
transition at a safe boundary; a worker cancellation or lost lease is retained as `cancelled` or
`reconciliation_required`, never silently treated as success.

## Failure and recovery decision tree

```text
health --json
  ├─ exit 0: inspect status and evidence; continue observation
  ├─ exit 1: degraded/safe-stopped → read JSON reasons and runtime logs
  └─ exit 2: unhealthy → inspect latest run/cycle and stale-data reasons
       ├─ missing or stale data → restart stream/backfill/replay, then recheck health
       ├─ stale local orders → open-orders --json, then reconcile --json
       ├─ broker universe mismatch → resolve broker-side state, then restart service
       ├─ failed latest run/cycle → inspect run_events.error_message and order/fill events
       └─ evidence writer failure → inspect storage.queue.health and committed prefix
```

For local order repair:

<!-- verified: integration:postgres/provider tests/trader/operator/test_operator_cli.py tests/trader/runtime/test_order_recovery.py -->
```bash
uv run python run_order_recovery.py configs/example.yaml reconcile
# local-only cleanup before a fresh run, after the operator has inspected the state
uv run python run_order_recovery.py configs/example.yaml clean-start
```

`reconcile` appends repair evidence from broker reality. `clean-start` only removes local open-order state and never
cancels a broker order. If a broker response, storage commit, or research publication is ambiguous, read by its stable
operation/run/artifact identity first. Do not repeat a mutation under the same identity. A killed process leaves a
started or failed run with its durable prefix; retain that evidence and use a fresh run ID after the cause is fixed.
There is no automatic restoration of arbitrary strategy Python state.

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
[core operations](../src/trader/docs/operations.md), [runtime recovery walkthrough](../src/trader/docs/runtime_hot_path_and_reconciliation.md),
and [managed research operations](workflows/research_operations.md).
