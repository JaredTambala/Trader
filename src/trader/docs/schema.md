# Schema

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

PostgreSQL is the authoritative runtime store. DuckDB provides a test and support backend. When tracing a decision, start with the run and cycle, then choose the table for the event you expect to see. A plan can be durable even if it produced zero orders. For that case, go directly to the [retained plan](#retained-rebalance-plans) and follow its keys across the account records.

The event store installs its tables and indexes in the active PostgreSQL schema. An isolated test
must select its own schema before opening the store. Installing the Console read contract is a
separate operation that explicitly uses `public` producer tables and their indexes.

## Table Semantics

### Upserted lifecycle tables

These tables use insert-or-update behavior through helper methods in `EventStore`:

- `runs`
- `trading_sessions`
- `run_events`
- `experiments`
- `experiment_runs`

`record_run_session_start(...)` and `record_cycle_start(...)` create initial rows.
`record_run_session_finish(...)` and `record_cycle_finish(...)` update terminal status fields.
`upsert_experiment(...)`, `record_experiment_run_start(...)`, and `record_experiment_run_finish(...)` maintain the
group metadata and per-member status and summaries. The [event-store guide](event_store.md#when-a-run-belongs-to-an-experiment) traces the named Console writer.

### Stock backfill receipts

`stock_backfill_receipts` stores one row per prepared stock download. Its primary key is `operation_id`.
The writer inserts the immutable batch binding, accepted count and inserted count on the same connection
and transaction as the stock bars. The database checks that both counts are nonnegative and that inserted
rows fit within accepted rows. Schema initialization creates an empty receipt table on an existing database.
Historical bars retain their values and predate operation-specific attribution.

### Append-oriented event tables

These tables are append-oriented at the application level:

- `signal_events`
- `indicator_events`
- `prediction_events`
- `order_events`
- `fill_events`
- `position_snapshots`
- `metrics_snapshots`

`order_events` is the canonical append-only order lifecycle history.
`fill_events` allows multiple rows per `client_order_id`.

### Idempotent market-data tables

These tables accept inserts with a unique constraint on `(symbol, timeframe, ts, source)`:

- `stock_bar_events`

Duplicate inserts with the same uniqueness tuple are ignored.

## Tables

### `runs`

- `run_id` (TEXT, PK)
- `run_type` (TEXT: `backtest|trading`)
- `started_at` (TIMESTAMPTZ)
- `finished_at` (TIMESTAMPTZ, nullable)
- `status` (TEXT)
- `error_message` (TEXT, nullable)
- `config_snapshot` (JSONB, nullable)
- `mode` (TEXT, nullable)
- `symbols` (TEXT[], nullable)
- `timeframe` (TEXT, nullable)
- `start_ts` (TIMESTAMPTZ, nullable)
- `end_ts` (TIMESTAMPTZ, nullable)

### `trading_sessions`

- `session_id` (TEXT, PK)
- `strategy_id` (TEXT, nullable)
- `started_at` (TIMESTAMPTZ)
- `finished_at` (TIMESTAMPTZ, nullable)
- `status` (TEXT)
- `error_message` (TEXT, nullable)
- `config_snapshot` (JSONB, nullable)
- `mode` (TEXT, nullable)
- `symbols` (TEXT[], nullable)
- `timeframe` (TEXT, nullable)
- `start_ts` (TIMESTAMPTZ, nullable)
- `end_ts` (TIMESTAMPTZ, nullable)

### `experiments`

- `experiment_id` (TEXT, PK)
- `name` (TEXT, unique)
- `description` (TEXT, nullable)
- `tags` (TEXT[], nullable)
- `created_at` (TIMESTAMPTZ)
- `updated_at` (TIMESTAMPTZ)
- `metadata` (JSONB, nullable)

The writer supplies `experiment_id` when upserting the group. A named Console experiment uses its generated UUID.
The store updates metadata on conflict with that ID. The name is a separate unique column.

### `experiment_runs`

- `experiment_run_id` (TEXT, PK)
- `experiment_id` (TEXT)
- `run_id` (TEXT)
- `status` (TEXT)
- `created_at` (TIMESTAMPTZ)
- `finished_at` (TIMESTAMPTZ, nullable)
- `strategy_id` (TEXT, nullable)
- `strategy_name` (TEXT, nullable)
- `strategy_version` (TEXT, nullable)
- `symbols` (TEXT[], nullable)
- `asset_class` (TEXT, nullable)
- `timeframe` (TEXT, nullable)
- `start_ts` (TIMESTAMPTZ, nullable)
- `end_ts` (TIMESTAMPTZ, nullable)
- `parameters` (JSONB, nullable)
- `assumptions` (JSONB, nullable)
- `provenance` (JSONB, nullable)
- `data_quality` (JSONB, nullable)
- `result_summary` (JSONB, nullable)
- `artifact_dir` (TEXT, nullable)
- `error_message` (TEXT, nullable)

`experiment_runs` records a member's comparison fields and provenance. Read `experiment_id` for the group and
`run_id` for the associated runtime evidence. A failed historical sweep member can still have a membership row
when no complete backtest result exists.

### `run_events`

- `cycle_id` (TEXT, PK)
- `run_id` (TEXT)
- `session_id` (TEXT, nullable)
- `strategy_id` (TEXT)
- `mode` (TEXT)
- `decision_ts` (TIMESTAMPTZ)
- `started_at` (TIMESTAMPTZ)
- `finished_at` (TIMESTAMPTZ, nullable)
- `status` (TEXT)
- `error_message` (TEXT, nullable)

### `stock_bar_events`

- `symbol` (TEXT)
- `timeframe` (TEXT)
- `ts` (TIMESTAMPTZ)
- `ingested_at` (TIMESTAMPTZ)
- `open` (DOUBLE PRECISION)
- `high` (DOUBLE PRECISION)
- `low` (DOUBLE PRECISION)
- `close` (DOUBLE PRECISION)
- `volume` (DOUBLE PRECISION)
- `trade_count` (DOUBLE PRECISION, nullable)
- `vwap` (DOUBLE PRECISION, nullable)
- `source` (TEXT)

### `crypto_bar_events`

Historical schema only. Contract 13 retires the crypto bar relation. The installer checks that an older table is empty before dropping it and refuses to cascade through unmanaged dependencies. These columns identify an older installation during migration.

- `symbol` (TEXT)
- `timeframe` (TEXT)
- `ts` (TIMESTAMPTZ)
- `ingested_at` (TIMESTAMPTZ)
- `open` (DOUBLE PRECISION)
- `high` (DOUBLE PRECISION)
- `low` (DOUBLE PRECISION)
- `close` (DOUBLE PRECISION)
- `volume` (DOUBLE PRECISION)
- `trade_count` (DOUBLE PRECISION, nullable)
- `vwap` (DOUBLE PRECISION, nullable)
- `source` (TEXT)

### `signal_events`

- `signal_event_id` (TEXT, nullable for legacy rows)
- `run_id` (TEXT)
- `session_id` (TEXT, nullable)
- `cycle_id` (TEXT, nullable)
- `symbol` (TEXT)
- `signal_name` (TEXT, nullable)
- `signal_value` (DOUBLE PRECISION)
- `target_qty` (DOUBLE PRECISION)
- `generated_at` (TIMESTAMPTZ)
- `prediction_event_refs` (TEXT, nullable)
- `mapper_id` (TEXT, nullable)
- `payload` (TEXT, JSON-encoded, nullable)

### `indicator_events`

- `run_id` (TEXT)
- `session_id` (TEXT, nullable)
- `cycle_id` (TEXT, nullable)
- `symbol` (TEXT)
- `indicator_name` (TEXT)
- `value` (DOUBLE PRECISION, nullable)
- `bar_ts` (TIMESTAMPTZ)
- `payload` (TEXT, JSON-encoded, nullable)

`value` preserves the scalar audit path for simple indicators. `payload` stores structured indicator observations,
including components such as MACD line/signal/histogram or future model-classifier metadata. This keeps richer
indicators independently observable without forcing every output into one float.

### `prediction_events`

- `prediction_event_id` (TEXT, PK)
- `run_id` (TEXT)
- `session_id` (TEXT, nullable)
- `cycle_id` (TEXT, nullable)
- `deployment_id` (TEXT)
- `deployment_validation_id` (TEXT)
- `model_version_id` (TEXT)
- `feature_set_id` (TEXT)
- `feature_batch_hash` (TEXT)
- `decision_ts` (TIMESTAMPTZ)
- `symbol` (TEXT)
- `output_name` (TEXT)
- `semantics` (TEXT)
- `horizon` (TEXT)
- `value_payload` (TEXT)
- `latency_ms` (DOUBLE PRECISION, nullable)
- `status` (TEXT)
- `error_message` (TEXT, nullable)
- `payload` (TEXT, JSON-encoded, nullable)

Custom research producers also use `prediction_events`. Their `value_payload` is the complete `PredictionObservation`,
including optional `provenance` (subject, decision/availability times, source references and fit reference). `payload`
identifies `producer_kind=custom_strategy`, strategy ID, admitted implementation reference and typed diagnostics.
Deployment/model/feature IDs are null for these rows. Diagnostics-only decisions have null `value_payload`, symbol,
output, semantics and horizon; no-trade evidence does not require an order row. No schema change is required.

### `order_events`

- `order_event_id` (TEXT, PK)
- `client_order_id` (TEXT)
- `signal_event_id` (TEXT, nullable)
- `run_id` (TEXT)
- `session_id` (TEXT, nullable)
- `cycle_id` (TEXT, nullable)
- `symbol` (TEXT)
- `side` (TEXT)
- `qty` (DOUBLE PRECISION)
- `order_type` (TEXT)
- `status` (TEXT)
- `broker_order_id` (TEXT, nullable)
- `rejection_reason` (TEXT, nullable)
- `decision_evidence` (TEXT, JSON-encoded, nullable)
- `created_at` (TIMESTAMPTZ)

### `fill_events`

- `fill_event_id` (TEXT, nullable for legacy rows)
- `client_order_id` (TEXT)
- `run_id` (TEXT)
- `session_id` (TEXT, nullable)
- `cycle_id` (TEXT, nullable)
- `fill_ts` (TIMESTAMPTZ)
- `fill_qty` (DOUBLE PRECISION)
- `raw_fill_price` (DOUBLE PRECISION, nullable)
- `fill_price` (DOUBLE PRECISION)
- `slippage_amount` (DOUBLE PRECISION, nullable)
- `fee_amount` (DOUBLE PRECISION, nullable)

`fill_price` is the effective execution price used for accounting. When cost modeling is enabled, `raw_fill_price`
preserves the unadjusted bar-close reference while `slippage_amount` and `fee_amount` expose the explicit execution
costs applied to the fill. Older rows may leave these fields null.

`signal_event_id`, `order_event_id`, and `fill_event_id` are stable lifecycle identities. New strategy emissions derive
signal identities from the run/cycle/symbol/signal name, and fills derive identities from the client order and fill
evidence. The event-store bootstrap adds indexes for signal-to-order and fill lookups. These identifiers are additive:
legacy rows remain valid, but consumers must treat missing IDs or links as unknown rather than reconstructing causality
from timestamps.

The `console_read.signal_lifecycle`, `console_read.order_lifecycle`, and `console_read.fill_lifecycle` views expose the
typed causal chain without raw payloads. `console_read.backtest_evidence_coverage` exposes whether each optional event
stream was recorded for a persisted backtest result.

The `console_read.backtest_scope` view exposes the typed replay window, content-based data identity, benchmark
construction, initial cash and position count, execution assumptions, and separate strategy/parameter variant
fingerprints. Legacy result snapshots return null comparison fields and are not eligible for compatibility-gated cohorts.
The `console_read.backtest_comparison_runs` and `console_read.backtest_comparison_curves` views expose the bounded
cohort rows and independently normalized strategy/benchmark curves used by comparison consumers.

### `portfolio_snapshots`

- `snapshot_id` (TEXT primary key), `snapshot_sequence` (BIGSERIAL unique)
- `asof_ts` (TIMESTAMPTZ), `position_count` (nonnegative integer), `cash_balance` (DOUBLE PRECISION)
- nullable `run_id`, `cycle_id`, `session_id` (TEXT)

This completion header identifies all holdings in one account. Order by timestamp and sequence, then join only its
position rows. An empty header is authoritative. Legacy unidentified position rows are unavailable for recovery.

### `account_action_events`

A unique `(run_id, action_id)` records source capture, action-evidence and policy identities, effective timestamp,
security/symbol, action kind/value and explicit cash timing. Signed quantities, average costs and cash before/after,
plus cash delta, reconcile splits, long distribution receipts and short distribution liabilities. It commits with the
resulting complete account snapshot; it is not a broker fill or a statistical total-return observation.

### `position_snapshots`

- `snapshot_id` (TEXT, nullable only for pre-cutover audit history)

- `asof_ts` (TIMESTAMPTZ)
- `symbol` (TEXT)
- `qty` (DOUBLE PRECISION)
- `avg_price` (DOUBLE PRECISION, nullable)
- `cash_balance` (DOUBLE PRECISION)
- `run_id` (TEXT)
- `session_id` (TEXT, nullable)
- `cycle_id` (TEXT, nullable)

### `metrics_snapshots`

- `ts` (TIMESTAMPTZ)
- `run_id` (TEXT, nullable)
- `session_id` (TEXT, nullable)
- `cycle_id` (TEXT, nullable)
- `payload` (TEXT, JSON-encoded)

### `config_kv`

- `key` (TEXT, PK)
- `value` (TEXT)

Current operator keys:

- `halt`: `true` or `false`.
- `halt_reason`: operator-supplied text.
- `halt_updated_at`: UTC timestamp string.

### `paper_operator_commands`

The Console installs this additive ledger explicitly when paper command routes are enabled. The core event-store
bootstrap creates the same relation for a runtime-owned database. Rows retain the authenticated request and the
runtime outcome:

- `command_id` (UUID, PK)
- `scope_id`, `command`, `admission_id`, `idempotency_key`, `request_digest`, `requested_by` (TEXT)
- `reason`, `outcome_code`, `outcome_message` (TEXT, nullable)
- `status` (`requested`, `accepted`, `completed`, `rejected`, `ambiguous`, or `failed`)
- `requested_at`, `accepted_at`, `completed_at` (TIMESTAMPTZ)

`(scope_id, idempotency_key)` is unique. The Console writes only `requested` rows after admission and scope
validation; `TraderService` claims them between cycles and records terminal or ambiguous outcomes. A reconciliation
failure is intentionally ambiguous because the broker's remote state cannot be inferred from a timeout.

## Constraints and Indexes

- `runs.run_id` is unique.
- `trading_sessions.session_id` is unique.
- `run_events.cycle_id` is unique.
- `experiments.experiment_id` is unique.
- `experiments.name` is unique.
- `experiment_runs.experiment_run_id` is unique.
- `experiment_runs.run_id` is indexed.
- `experiment_runs.experiment_id`, `status`, and `created_at` are indexed for comparison queries.
- `order_events.order_event_id` is unique.
- `config_kv.key` is unique.
- `stock_bar_events` has a unique index on `(symbol, timeframe, ts, source)`.
- The retired crypto table used the same natural key in older installations.
- Session and run indexes exist on the major runtime event tables.
- Timestamps are stored in UTC.

## `console_read` contract schema

`console_read` is a producer-owned, versioned projection boundary for the read-only Trader Console. It is not part of
runtime bootstrap and is installed explicitly. The current contract contains stable relation names:

| Relation | Source | Deliberate exclusions |
| --- | --- | --- |
| `contract_versions` | migration metadata | No runtime configuration or secrets. |
| `sessions` | `trading_sessions` | `config_snapshot` |
| `runs` | `runs` | `config_snapshot` |
| `cycles` | `run_events` | None; every current scalar column is allowlisted. |
| `stock_bars` | `stock_bar_events` | None; every current scalar column is allowlisted. |
| `signals` | `signal_events` | `payload`, `prediction_event_refs` |
| `indicators` | `indicator_events` | `payload` |
| `predictions` | `prediction_events` | `value_payload`, `payload` |
| `orders` | `order_events` | `decision_evidence` |
| `fills` | `fill_events` | None; identity limitations still apply. |
| `positions` | `position_snapshots` | None; retention limitations still apply. |
| `signal_lifecycle` | `signal_events` | `payload`, `prediction_event_refs` |
| `order_lifecycle` | `order_events` | `decision_evidence` |
| `fill_lifecycle` | `fill_events` | None; legacy identity fields may be null. |
| `backtest_evidence_coverage` | `metrics_snapshots` + `experiment_runs` | Result payload details. |
| `backtest_scope` | `metrics_snapshots` + `experiment_runs` | Untyped result payload and raw parameter values. |
| `backtest_comparison_runs` | typed `console_read` projections | Raw result payload and mixed-scope aggregation. |
| `backtest_comparison_curves` | typed `console_read` projections | Raw result payload and unnormalized cross-run curves. |
| `data_scope_evidence` | `research_artifacts` (`dataset_manifest` + `data_quality_report`) | Unbounded artifact-store rows; only exact scope, bounded payloads and qualification evidence are exposed. |
| `backtest_scope` (contract 11) | `runs` + `metrics_snapshots` | Producer-carries the exact Console data-scope fingerprint/saved-scope ID, benchmark identity, and persisted assumptions. |

The exact ordered column lists are declared by `CONSOLE_READ_COLUMNS` in
`trader.event_store.console_read_contract` and checked against the PostgreSQL catalog during deployment verification.
Database identities and grants are deployment concerns outside this migration. Consumers must issue bounded,
parameterized queries against these views and preserve explicit session/data-source scope.

## Identifier Guarantees

- `run_id` identifies the producer run. By default the Core runner uses `run_<sha256>` derived from the run type and UTC start time. It also accepts a supplied ID. The Console saved-definition worker derives its ID from the execution command ID and definition fingerprint.
- `cycle_id` is `cycle_<sha256>` derived from strategy identity and `decision_ts` (UTC).
- `experiment_id` is the group key supplied by the producer. The named Console executor publishes the UUID of the selected experiment. Historical research commands used `exp_<normalized-name-slug>`.
- `experiment_run_id` is the membership key. The named Console executor uses the producer run ID. Historical research commands derived `exp_run_<sha256-prefix>` from the experiment and run IDs. Use each row's stored `run_id` to reopen runtime evidence.
- `client_order_id` is `order_<sha256>` derived from `cycle_id`, normalized `symbol`, normalized `side`, and normalized `target_qty`.
- `order_event_id` is `order_evt_<uuid>` generated per order lifecycle row.
- `signal_event_id` is deterministic for a run/cycle/symbol/signal identity; legacy signal rows may not have one.
- `fill_event_id` is deterministic for a client order and fill evidence; legacy fill rows may not have one.

## Query Patterns

Latest run session:

```sql
SELECT *
FROM runs
ORDER BY finished_at DESC NULLS LAST, started_at DESC
LIMIT 1;
```

For a selected replay, bind its run ID as parameter 1 in a PostgreSQL prepared query. First choose the latest complete snapshot within that run. The left join then preserves a cash-only snapshot as a row with a null symbol.

```sql
WITH latest AS (
    SELECT * FROM portfolio_snapshots
    WHERE run_id = $1
    ORDER BY asof_ts DESC, snapshot_sequence DESC LIMIT 1
)
SELECT p.symbol, p.qty, p.avg_price, h.cash_balance, h.asof_ts
FROM latest AS h
LEFT JOIN position_snapshots AS p ON p.snapshot_id = h.snapshot_id;
```

Latest stock bar per symbol and timeframe:

```sql
SELECT DISTINCT ON (symbol) symbol, close, ts
FROM stock_bar_events
WHERE timeframe = '1Min'
ORDER BY symbol, ts DESC;
```

Historical installations only: inspect the latest retained crypto bar per symbol and timeframe before migration. This table is absent after contract 13 installation.

```sql
SELECT DISTINCT ON (symbol) symbol, close, ts
FROM crypto_bar_events
WHERE timeframe = '1Min'
ORDER BY symbol, ts DESC;
```

Latest order state per `client_order_id`:

```sql
SELECT DISTINCT ON (client_order_id)
    client_order_id,
    status,
    broker_order_id,
    rejection_reason,
    created_at
FROM order_events
ORDER BY client_order_id, created_at DESC, order_event_id DESC;
```

Latest research runs for comparison:

```sql
SELECT
    experiment_run_id,
    run_id,
    status,
    strategy_id,
    symbols,
    timeframe,
    result_summary,
    artifact_dir,
    finished_at
FROM experiment_runs
WHERE experiment_id = 'experiment_...'
ORDER BY created_at DESC
LIMIT 20;
```

## Conventions

- Review schema changes alongside the owning `src/trader/` module, this package documentation, and Postgres integration tests.
- Keep docs aligned with the runtime schema rather than historical DuckDB-first descriptions.

## Equity snapshot retention tables

These tables are installed explicitly by `PostgresEquitySnapshotStore.install_schema()` in the connection's current schema; ordinary event-store initialization does not install them.

| Table | Key | Contents |
| --- | --- | --- |
| `equity_snapshot_manifests` | `snapshot_id` | JSONB source/scope metadata and positive row count |
| `equity_snapshot_bars` | `(snapshot_id, ordinal)` | normalized JSONB observation; foreign key to manifest |

A transaction inserts the manifest and all observations. Identical saves verify the existing capture, while corrections produce another ID. Reads reconstruct and hash the entire capture before returning it. Retention is append-only through this adapter, not enforced against privileged SQL edits. No automatic retention/deletion policy or production migration is performed.

## Retained rebalance plans

`rebalance_plans` has primary key `(run_id, cycle_id)`, `plan_id`, `decision_at` (TIMESTAMPTZ), `netting_policy` and
`plan` (JSONB). The bounded plan contains typed target and contribution arrays from `RebalancePlan.to_dict`; it contains
no hidden reasoning or model message trace. Inserts are immutable and duplicate decisions fail explicitly. The
cycle's signal logging retains these plans; the maintained target adapter requires both target and order evidence.

`rebalance_plans.plan.mandate_assessment` retains supplied limits/model inputs and whole-account measures or rejection
reasons. It is null when the caller did not request a mandate check. No separate table or inferred default mandate
is introduced. The optional `target_risk` object records a disposition, policy and revision, original violations and
sparse absolute share replacements keyed by security ID. The final assessment determines permission. Earlier plan
JSON may omit this object. Its original target and assessment remain readable through `RebalancePlan.from_dict`.
See [strategy and risk](strategy_and_risk.md#validate-the-aggregate-mandate).

A strategy can reject its aggregate mandate before returning executable orders. To investigate, locate `(run_id, cycle_id)`, read `plan_id` and inspect the assessment in `plan`. If orders did leave the strategy, inspect the risk decisions for the same cycle before looking for a broker outcome. A missing fill alone cannot distinguish those two cases. In a deferred run, queue admission precedes SQL visibility. Use the [commit ledger](#evidence-commit-ledger) and the [run-bound receipt](event_store.md#run-bound-completion-receipts) to interpret an incomplete read.

`rebalance_executions` retains `(run_id, cycle_id)` as primary key, nullable `plan_id`, `execution_at TIMESTAMPTZ`,
`outcome` and `evidence JSONB`. Evidence records reference exclusions or raw marks, actual costs, execution-time
mandate assessment and submitted securities. Its transaction includes all corresponding fills and complete account
snapshots. All-risk-rejected groups produce ordinary risk evidence without reaching this broker table.

## Cash financing evidence

- `cash_financing_policies`: one row per `run_id`, with `policy_id` and the complete source/coverage/rate/convention
  document in `policy` (JSONB). A different policy cannot replace it within a run.
- `cash_accrual_events`: `event_id` primary key; `run_id`, `policy_id`, `start_at`, `end_at` (TIMESTAMPTZ),
  `cash_before`, `cash_after`, signed `amount` and `kind` (`cash_interest` or `financing_charge`). Interval identity
  is unique per run; sequential application requires contiguous bounds. Each charge commits with the resulting
  complete portfolio snapshot. Zero-rate intervals retain explicit zero evidence.

These core research-account relations add no Console read projection or agent write authority.

## Funded account boundaries and daily series

`backtest_account_boundaries` stores `(run_id, kind)` as its primary key, `occurred_at TIMESTAMPTZ` and `evidence JSONB`.
The `funded` boundary retains initial NAV/marks/cash/holdings and terminal policy. The `terminal` boundary retains
actual final cash/holdings, outcome, missing references and used exit references. Successful terminal closures and
this record are atomic with their fill and complete account snapshot writes. A failed missing-exit policy is visible
as a failed run; it does not create a false successful terminal boundary.

`daily_account_series(series_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, payload JSONB NOT NULL)` retains canonical
same-clock account evidence. Its content hash covers the complete payload. Multiple policies may derive separate
series from one run; exact publication retries reuse the existing identity. See
[the observation contract](results_and_metrics.md#common-exchange-session-account-observations).

## Conditional borrowing evidence

`short_borrow_policies(run_id PRIMARY KEY, policy_id, policy JSONB)` binds one immutable conditional loan model to a
run. `borrow_charge_events` retains event/run/policy IDs, start/end timestamps, cash before/after the fee, positive
`borrow_fee`, reserved `collateral` and JSON mark/source evidence, unique per run/interval. The preceding interest
entry is in `cash_accrual_events`; both ledgers and the resulting complete snapshot share one transaction. Committed
retries do not double-charge. Existing policies cannot silently change within a run.

## Matched account comparisons

`matched_account_comparisons` has `comparison_id TEXT PRIMARY KEY` and `payload JSONB NOT NULL`. The content-hashed
payload retains actual run results, daily series, plans/executions, matched input scope and paired comparison decisions.
It is written only after all replays and matching checks succeed; reread verifies its identity.

## Evidence commit ledger

`evidence_streams` contains `stream_id` (TEXT primary key), `owner_id` (TEXT, required), and `committed_sequence`
(BIGINT, required, initially zero, nonnegative). `evidence_groups` contains `stream_id` (TEXT foreign key), `sequence`
(positive BIGINT), `digest` (required 64-character SHA-256 text), `event_count` (positive INTEGER), and `committed_at`
(TIMESTAMPTZ, default transaction timestamp). Its primary key is `(stream_id, sequence)`.

Bootstrap adds these tables idempotently without rewriting old event rows or the Console interface. Only the group
adapter writes them; they are not allowed generic event types. The adapter locks the stream row, checks owner and
contiguous sequence, and commits ledger/domain rows together. Matching identity/digest repeats skip all domain writes;
conflicts and gaps fail. `committed_at` is the transaction timestamp, not a measured commit-acknowledgment time.

No ledger backfill or strategy resume is inferred for historical runs. There is no automatic stream takeover or ledger
retention policy yet. Preserve ledger rows with their domain evidence: deleting identities would invalidate idempotent
retry. Existing Console schema/version and external-role permissions are unchanged.
