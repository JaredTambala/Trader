# Runtime Orchestration

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

An interrupted service can leave an open cycle, a submitted order, or a broker fill that the local store has yet to confirm. Start from the last committed run or cycle record. Check the service's health, the local open orders and the halt state before deciding whether the discrepancy requires a broker read or a local repair.

## Component responsibilities

`BacktestRunner` owns a bounded historical run. `TraderService` owns a paper session and its injected strategy, risk manager, broker and account state. Each calls `run_cycle` with the appropriate market-data source and records cycle start, finish, status and errors under that run. These identities tell you which history to inspect after an interruption. Historical replay is deterministic under its declared inputs, while a paper service blocks when its account or authority cannot be established.

## Backtest operation

Backtest orchestration is handled by `BacktestRunner`.

Primary entrypoints:

<!-- verified: integration:postgres/provider tests/trader/runtime/test_trader_service.py tests/trader/runtime/test_runtime_status.py -->
```bash
uv run python examples/run_injected_backtest.py
uv run python examples/run_library_backtest.py
uv run python examples/run_reproducible_backtest.py
```

Flow:

1. The wrapper loads YAML and builds `Config`.
2. The wrapper constructs strategy and risk objects.
3. `BacktestSpec` defines start, end, timeframe, and optional `max_runs`.
4. `BacktestRunner` loads historical bars into memory.
5. Initial cash and initial positions seed the in-memory portfolio.
6. Schedule completed-information timestamps: one cycle per newly available symbol in `per_symbol`, or one complete
   aligned-universe decision in `universe_snapshot`; both share the account and run-owned coordinator.
7. Each cycle uses the availability timestamp as `decision_ts` and `ingest_market_data=false`; source bar labels remain unchanged.
8. The runner forces a deterministic internal paper broker.
9. Run, cycle, signal, order, fill, and position records are persisted.
10. The runner closes compute, drains evidence, calculates final accounting and commits terminal completion before
    returning `BacktestResult`. Outer research artifact publication is a separate validated step.

When research execution supplies a qualified Data manifest, the runner is preceded by a read-only identity preflight. The
exact scope is re-read and its typed bar-content digest/source semantics are compared with the qualified identity. The
research service persists the result in the execution receipt and refuses to start replay when rows changed, coverage is
partial, a source changed, or the identity is malformed. The receipt's inspection timestamp records when the preflight
observed the rows; it does not change the deterministic digest.

Canonical research orchestration is exposed through MCP. It validates registered implementation versions and immutable
strategy/risk/backtest specifications before invoking this same runner, then stores complete run evidence in Postgres
research artifacts. See [Research Workflows](../../../docs/workflows/research.md).

Backtest mode does not call Alpaca, does not write market-data bars, and does not depend on wall-clock timing for
decisions. Its main persistence boundary is the run/cycle trail: `runs` records the run, `run_events` records each
cycle, and the shared `run_id`/`cycle_id` values connect those lifecycle records to signals, orders, fills, positions,
and result snapshots.

The mode is deterministic because bar timestamps drive cycle invocation and the broker is forced to the internal paper
path. It is currently a sequential in-process runner, so parallel or distributed backtest execution remains future
orchestration work.

## Live operation

Live orchestration is handled by `TraderService`.

Primary entrypoints:

<!-- verified: integration:postgres/provider tests/trader/runtime/test_trader_service.py tests/trader/runtime/test_runtime_status.py -->
```bash
uv run python examples/run_injected_trader_service.py
uv run python examples/run_library_trader_service.py
```

Startup flow:

1. The wrapper loads YAML and builds `Config`.
2. The wrapper constructs strategy and risk objects.
3. `TraderService` builds the event store and a persistent broker.
4. A trading session is recorded.
5. External startup performs bounded scoped recovery in `resume` or `fail_closed` mode.
6. Broker identity, positions, orders, history and marks are validated before account publication.
7. A complete account snapshot and repaired lifecycle evidence commit together; scoped history and the actual portfolio
   become cycle inputs. Unresolved state blocks readiness without deleting/replacing prior snapshots first.
8. Metrics sampling starts if enabled and reads event-store snapshots by default.
9. The service enters `once`, `loop`, or realtime mode.

Live execution modes:

| Mode | Trigger | Typical use |
| --- | --- | --- |
| `once` | One immediate cycle, then finish. | Smoke tests, manual dry runs, one-off decisions. |
| `loop` | Fixed cadence from `trader_service.cadence_seconds`. | Polling-style operation. |
| `real_time`, `realtime`, `real-time` | Postgres `LISTEN/NOTIFY`. | Normal event-driven paper trading. |

Realtime cycle flow:

1. Market-data process writes a bar and emits `NOTIFY`.
2. `TraderService` receives and parses the payload.
3. Duplicate triggers are suppressed.
4. Single-flight execution prevents overlapping cycles.
5. `run_cycle` checks fresh host-owned control before strategy execution and again before broker submission.
6. `run_cycle` loads market context, applies strategy/risk, submits orders, records results, and finishes the cycle.

Live orchestration records a `trading_sessions` row for the service lifetime and `run_events` rows for each cycle.
Startup recovery, broker portfolio validation, duplicate trigger suppression, and single-flight execution are the
mechanisms that keep live operation conservative. They reduce the chance of trading against ambiguous state, but they
also mean the current service favors safety over throughput.

### Inspect the interrupted session

Start with read-only commands from `run_operator.py`. They use the event store and do not require broker access. Compare the latest run and cycle with the service health and the list of locally open orders.

<!-- verified: integration:postgres/provider tests/trader/runtime/test_trader_service.py tests/trader/runtime/test_runtime_status.py -->
```bash
uv run python run_operator.py configs/example.yaml status --json
uv run python run_operator.py configs/example.yaml health --json
uv run python run_operator.py configs/example.yaml positions --json
uv run python run_operator.py configs/example.yaml open-orders --json
uv run python run_operator.py configs/example.yaml halt status --json
```

### Stop further admission

When the condition calls for a safety stop, record its reason. Setting the global halt blocks further admission at the control checks. An order already sent to the broker may remain open and require inspection.

<!-- verified: integration:postgres/provider tests/trader/runtime/test_trader_service.py tests/trader/runtime/test_runtime_status.py -->
```bash
uv run python run_operator.py configs/example.yaml halt set --reason "manual safety stop"
```

### Reconcile a known discrepancy

If local order history and broker reality disagree, establish the intended account and universe with the [recovery report](operations.md#order-recovery-runbook). Reconciliation reads the configured broker and appends local order or fill evidence where the records differ.

<!-- verified: integration:postgres/provider tests/trader/runtime/test_trader_service.py tests/trader/runtime/test_runtime_status.py -->
```bash
uv run python run_operator.py configs/example.yaml reconcile --json
```

### Resume after resolving the cause

A human operator can clear the global halt after checking the account, open orders, fresh control authority and the reason for stopping. Clearing permits later admission checks to proceed. It cannot confirm a previous submission or cancel an open order.

<!-- verified: integration:postgres/provider tests/trader/runtime/test_trader_service.py tests/trader/runtime/test_runtime_status.py -->
```bash
uv run python run_operator.py configs/example.yaml halt clear
```

The Console paper-control boundary is a separate audited request path. A human operator submits a typed `start`,
`pause`, `stop`, `set_halt`, `clear_halt`, or `reconcile` command with an approved paper-candidate admission and an
idempotency key. The Console validates the admission and configured scope, persists the request in
`paper_operator_commands`, and returns a receipt with `requested` status. The running `TraderService` consumes those
receipts between cycles and applies them through the existing halt, stop, and broker-reconciliation primitives. A
reconciliation exception is recorded as `ambiguous` because local evidence cannot establish remote broker state.
Agent, MCP, and non-human identities cannot submit these commands.
Health classification is computed as a typed pure assessment from normalized run, cycle, market-data, halt, and
open-order subsections before it is serialized for CLI/API output.

## Paper qualification campaign

The retained campaign in
`tests/cross_package/qualification/test_paper_trading_admission_campaign.py` is the repeatable admission gate for the
current paper horizon. It uses a fresh event-store fixture and broker double per scenario, creates and revalidates one
human-owned admission, and records the exact configuration and broker/account scope. The matrix covers startup order
recovery, stale market data, broker/universe mismatch, duplicate notification, risk rejection, broker rejection,
fresh-service restart, global halt, reconciliation success/ambiguity, and human operator intervention.

The threshold is operational and fail-closed: stale or mismatched state blocks execution; duplicate notifications do
not produce duplicate cycles or orders; risk and broker rejections retain their reasons; a restart creates a new
session without re-adopting an existing order; a halt prevents strategy and broker submission; and reconciliation
success or unknown outcome is explicit. Each phase retains the admission ID, runtime/session IDs, broker response,
risk action, reconciliation result, and incident receipt in the typed campaign report. The report is paper evidence only.
The repeatable gate uses deterministic internal-paper fixtures; an Alpaca-paper account check is a separate explicitly
available environment and is not implied by this campaign. No funded-live readiness or profitability claim follows from
the result.

AI/tool discovery may read JSON emitted by these operator commands as context. Recommendation and promotion readiness
will surface halted, stale, or unhealthy runtime state, but the discovery tools do not clear halt state, reconcile broker
orders, or start `TraderService`.

## Configurability

Runtime orchestration is controlled by:

<!-- verified: config -->
```yaml
runtime:
  mode: once

trader_service:
  mode: real_time
  startup_recovery_mode: resume
  cadence_seconds: 1.0
  min_trigger_interval_ms: 200
  notify_channel: market_data
  max_iterations: null
  portfolio_source: alpaca
  order_reconciliation_interval_seconds: 60
```

`portfolio_source` is a typed runtime setting. Use `alpaca` when the paper broker account is authoritative for cash and
positions; use `db` when local snapshots are the intended runtime state. Periodic reconciliation runs in loop/realtime
modes when `order_reconciliation_interval_seconds` is positive; set it to `0` to disable.

Paper startup admission is a governance prerequisite for the operator command path. A valid
`paper_candidate_admission` record must pin the candidate's strategy, risk, data, and evidence versions, broker/account
scope, risk limits, monitoring policy, and non-expired human decision. The admission validator and retained campaign
revalidate this evidence before paper qualification; Console startup controls and broker mutation remain separate
authority boundaries.

Backtest wrappers also read:

<!-- verified: config -->
```yaml
backtest:
  start: "2026-01-20T12:00:00Z"
  end: "2026-01-20T12:11:00Z"
  timeframe: 1Min
  max_runs: null
  log_cycle_details: false
```

Python callers construct the strategy and risk manager before handing them to the runner. For a repeatable replay
with maintained components, the [library wrapper](../../../examples/run_library_backtest.py) reads the selected
configuration and constructs one of three strategy families: `trend_following`, `mean_reversion` or `bollinger_band`.
A named Console run uses the [saved-definition executor](event_store.md#when-a-run-belongs-to-an-experiment).

## Current limits

- No distributed backtest executor.
- No parallel parameter-sweep job queue.
- No multi-service sharding by symbol universe.
- Single-flight live execution prioritizes safety over throughput.
- The component guarantees clear invocation boundaries and lifecycle records, not strategy quality or venue fill
  realism.


The service owns periodic [control refresh](operations.md#freshness-and-failure-behavior) on a dedicated read-only
connection. A failed read blocks immediately; stale snapshots cannot authorize orders. Global halt SELECTs have been
removed from cycle risk/submission loops. This preserves the existing human operator command boundary and does not
make queued Console commands immediately applied or promise atomic revocation at an external venue.
