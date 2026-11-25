# Event Store And Audit

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Suppose a replay produced a target but no fill. To explain it, reopen the run, find the decision by cycle, and inspect the proposal and any risk outcome before searching for a trade. A target seen by the running process is observable in PostgreSQL only after its transaction commits. If the run stopped, you may be looking at a durable prefix of its decisions.

`trader.event_store` persists runtime facts and their lineage for backtests and paper services. The [data model](data_model.md) connects the domain records, the [schema](schema.md) gives their keys, and the [Console read contract](#console-read-contract) defines the subset published for external inspection.

## Component responsibilities

- Bootstrap the runtime schema.
- Persist lifecycle rows, event rows, snapshots, and metrics.
- Persist experiment groups and their published run memberships when a caller supplies them.
- Enforce idempotency for bar ingestion.
- Provide Postgres notifications for realtime market-data triggers.
- Preserve append-only order and fill history.
- Tie records together with `run_id`, `session_id`, and `cycle_id`.
- Support direct SQL reconstruction after a run.
- Own versioned, allowlisted read views used by the separate Trader Console API.

## Backtest operation

Backtest mode uses Postgres as the source of historical bars and as the audit sink for trading events.

Start with the `run_id` printed by the [Python replay tutorial](tutorial.md). Use that ID to find the run and its committed evidence:

- `runs`
- `run_events`
- `signal_events` when enabled
- `indicator_events` when enabled
- `order_events`
- `fill_events`
- `position_snapshots`
- `risk_compositions` and `risk_decisions` for ordered risk-manager evidence
- `metrics_snapshots` for serialized aggregate results when persisted

The replay reads existing bars. It does not insert `stock_bar_events` during the replay loop.

### When a run belongs to an experiment

A standalone replay has a run ID even when there is no experiment membership row. In that case the Console read
view lists the run under `standalone_backtests`. This selector lets you find ungrouped runs while keeping their
original IDs. To answer what happened during a run, follow its `run_id` to the committed lifecycle and event rows.

For a named Console backtest, begin with the experiment the owner selected. The API retains the
authorised experiment and frozen definition on the execution command. The worker loads that membership when it
claims the command. Before starting the Core replay, the Console backtest executor upserts the group in
`experiments` and starts its membership in `experiment_runs`. This write records the experiment's ID, the
producer run ID and the saved data scope. The start call shows how the executor identifies the membership.

<!-- verified: source-excerpt ../../trader_console_api/backtest_executor.py -->
```python
        store.record_experiment_run_start(
            experiment_run_id=run_id, experiment_id=str(experiment.experiment_id), run_id=run_id,
```

Here the executor uses the same value for the membership key (`experiment_run_id`) and the key for runtime
evidence (`run_id`). The experiment's UUID groups its members. One older example illustrates why those keys must be read from the row:
the [Superset demo fixture](../../../examples/superset_demo/backtest_fixtures.py) supplies a separate membership key
ending in `_experiment`. Its setup expects the retired crypto bar table and cannot seed a current contract 13
database. Use the [stored identifiers](schema.md#identifier-guarantees) when inspecting historical or fixture rows.

If Core execution fails, the named executor attempts to mark the membership `failed`. An interrupted execution
requires reconciliation. On success the executor persists the completion-checked Core result before it finishes the membership as `completed`
or `partial`. On the named Console path, the start row carries the saved scope in `experiment_runs.provenance`.
The finish write replaces that JSON with an empty object. To recover the saved scope after completion, read
`backtest.data_scope.saved_scope_id` in the run's `config_snapshot`. The group metadata retains the Console scope.
If only the final membership update fails, the executor returns a warning and the committed result remains
available under its run ID. A queued command or a started membership alone cannot establish that a replay finished
or that an order filled. Use the [Console command and read endpoints](../../trader_console_api/docs/usage.md#named-experiments-and-command-membership)
to find the owned command, then inspect the [typed backtest read projections](#typed-backtest-read-projections) for the run.

The event store and its typed read projections are Trader domain surfaces, not Superset integration code. Backtest,
research, Console, SQL clients, and external dashboard tools consume these database surfaces independently. The core
runtime must not call a dashboard service, publish chart metadata, or add a consumer-specific completion hook. If a
consumer needs a field that is not present, add it only through a general evidence contract or a producer-owned typed
view with semantics that remain valid outside that consumer.

## Live operation

Live mode uses Postgres as the audit source of truth and trigger bus.

Live writes:

- `runs`
- `trading_sessions`
- `run_events`
- `stock_bar_events`
- `signal_events` and `indicator_events` when enabled
- `order_events`
- `fill_events`
- `position_snapshots`
- `metrics_snapshots`
- `config_kv` for operator control state such as global halt

Live Alpaca trading splits truth:

- Postgres is authoritative for audit history.
- Alpaca is authoritative for current broker account state.

Reconciliation joins those sources by appending records. It does not rewrite history.

## Configurability

Event-store config:

<!-- verified: config -->
```yaml
database:
  event_store: postgres
  pg:
    host: ${PG_HOST}
    port: ${PG_PORT}
    db: ${PG_DB}
    user: ${PG_USER}
    password: ${PG_PASSWORD}
  buffering:
    enabled: false
    flush_interval_ms: 1000
    max_batch_size: 5000
    max_queue_size: 10000
    block_on_full: true
```

Persistence flags:

<!-- verified: config -->
```yaml
logging:
  persist:
    signals: true
    indicators: true
    orders: true
    fills: true
    positions: true
```

Postgres is the runtime source of truth. DuckDB remains test/support-only.

## Console read contract

The core event-store owner publishes a versioned contract in the `console_read` schema. Installing it is an explicit deployment
step; `PostgresEventStore` construction does not install, upgrade, or repair this interface. The Console API uses a
separate connection pool and must never construct `PostgresEventStore` for reads.

The installed contract is currently version 13. Start with the [migration impact report](#migration-impact-report): offline status shows the producer and consumer requirements, and connected status inspects the installed version and relations. Then choose the run to inspect. The typed backtest projections prefer retained runtime evidence when present. The producer can use a saved result snapshot as a fallback for supported fields. For example, do not explain a fill by assuming it came from the latest metrics snapshot: check direct fill evidence for the run first. To distinguish a legitimately empty stream from an unavailable stream, read its evidence coverage together with run status.

### Typed backtest read projections

The typed backtest relations use `run_id` as their scope anchor. Experiment-linked rows use `experiment_runs`; standalone
`BacktestRunner` rows are sourced from `runs` and grouped under the Console-only `standalone_backtests` selector. The
projections read normalized runtime evidence directly: trade, position, lifecycle, indicator, signal, warning and
provenance rows retain source event identity, while equity, performance and exposure are derived from initial state,
fills, fees and bars at read time. `backtest_runs` retains the original experiment, strategy, environment, symbol,
timeframe, replay-window, status, error, and artifact identifiers. Original run IDs are never inferred from timestamps;
the standalone group label is only a UI selector context.

`backtest_trades.trade_index` is the stable fill ordinal used by Console's exact trade pages. Direct runtime fills
sort by fill timestamp, client-order identity, and retained `fill_event_id`; equal timestamps are separate fills.
Rows with unknown event identity retain an explicit null identity and sort by their published cycle, symbol, side,
quantity, prices, fees and slippage. Completely identical rows are interchangeable observations; this ordering does
not invent an event identity. Snapshot fallback fills retain their original array ordinality. Consumers page by the
published ordinal instead of deduplicating by timestamp or client order.

The producer's ordering is explicit in [console_read_contract.py](../event_store/console_read_contract.py):

<!-- verified: source-excerpt ../event_store/console_read_contract.py -->
```python
    ROW_NUMBER() OVER (
        PARTITION BY fill.run_id
        ORDER BY fill.fill_ts NULLS LAST, fill.client_order_id NULLS LAST,
            fill.fill_event_id NULLS LAST, fill.cycle_id NULLS LAST,
            fill.symbol NULLS LAST, fill.side NULLS LAST,
            fill.fill_qty NULLS LAST, fill.fill_price NULLS LAST,
            fill.raw_fill_price NULLS LAST, fill.fee_amount NULLS LAST,
            fill.slippage_amount NULLS LAST
    ) - 1 AS trade_index,
```

The guarded PostgreSQL test `tests/trader/event_store/test_console_trade_order_postgres.py` reverses insertion order
for equal-clock/order fills and verifies unchanged ordinals, including rows whose event identity is unavailable.
This changes only deterministic ordering within ties; it changes no accounting number, fill value, view column or
contract version. Existing deployments explicitly reinstall the current read contract before relying on this ordering;
API startup never mutates the installed producer views. Completed runs have stable pages while their evidence stays
unchanged. Independently refreshed pages of an active run can shift as new retained fills arrive.

Optional metrics snapshots may still be written for other consumers, but they are not required for Console evidence.
External database consumers may consume these views, and the relation names and fields remain independent of any
dashboard. The initial comparison is strategy versus benchmark within one run; cross-run ranking is intentionally outside
this contract.

Source reconciliation is bounded to the selected run: compare `console_read.backtest_runs` to `runs` and
`experiment_runs` on `run_id` and `experiment_run_id`; compare fills, positions, lifecycle, indicator and signal rows to
their source event tables; and validate the reconstructed equity timeline against the selected bars and signed fills.
Empty arrays produce no detail rows and remain distinguishable from a missing or incomplete result through the run status
and evidence coverage. Missing, null, or non-object provenance produces no provenance detail rows rather than failing the
read contract.

### How the published relations evolved

Version 2 added `backtest_runs`, `backtest_performance`, `backtest_exposure`, `backtest_equity_curve`, `backtest_trades`, `backtest_positions`, `backtest_assumptions`, `backtest_warnings` and `backtest_provenance` alongside the fixed-column sessions, runs, cycles, stock and historical crypto bars, signals, indicators, predictions, orders, fills and position views. At that release the producer projected typed columns from the latest serialised result, and dashboard SQL consumed them without parsing the payload. Exposure represented the aggregate final state. A time series needs explicit retained samples. General config snapshots, raw payloads, prediction values, order decision evidence, research JSON and `config_kv` remain outside the reviewed surface.

Contract version 3 adds producer-owned lifecycle projections: `signal_lifecycle`, `order_lifecycle`, and
`fill_lifecycle`. Signals receive a deterministic `signal_event_id`; orders retain their existing `order_event_id` and
may point to the originating signal; fills receive a deterministic `fill_event_id` and point to their client order.
These relations are the reviewed surface for causal signal-to-order-to-fill overlays. Older rows remain readable, but
their newly introduced identifiers or links are null and must be shown as unknown/unlinked rather than inferred.
Version 3 also adds `backtest_evidence_coverage`, which reports `recorded`, `not_recorded`, `not_applicable`, or
`unknown` for signal, order, fill, and position evidence. `recorded` includes a valid run with zero rows; it does not
mean that the stream necessarily contains a trade.

Contract version 4 adds the typed `backtest_scope` projection. It records the replay window, a content identity for the
loaded bars, benchmark identity and construction, initial cash and position count, execution and missing-data
assumptions, and separate strategy/parameter variant fingerprints. The scope fingerprint excludes intentional variant
dimensions, so runs can be compared only when the producer-owned scope matches. Legacy snapshots return null scope
fields and remain readable; they are unavailable for compatibility-gated comparison.

Contract version 5 adds `backtest_comparison_runs` and `backtest_comparison_curves`. The run projection combines scope,
variant and typed performance fields; the curve projection normalizes strategy and benchmark equity independently from
each run's first valid point and exposes drawdown. Consumers must select a single scope fingerprint before comparing
variants. Missing scope, zero starting equity, or an unavailable benchmark remains null rather than becoming a zero.
An empty selected cohort returns no rows; runs with a different scope fingerprint are outside that cohort, and legacy
runs without scope metadata are omitted from the comparison projections while remaining available through the single-run
views.

Curve projection materializes only narrow run identity/timestamps for the per-point join, keeping the potentially
large serialized result out of repeated metadata scans. Snapshot curves expand strategy and benchmark arrays once
in positional lockstep; missing benchmark points stay null and benchmark-only trailing points are omitted. Direct
runtime reconstruction retains precedence. The guarded PostgreSQL regression in
`tests/trader/event_store/test_console_curve_scale_postgres.py` exercises both producers at 41,004 points under the
normal ten-second statement budget, including absent/short/null benchmark evidence and scope exclusions.
The positional expansion uses PostgreSQL `ROWS FROM ... WITH ORDINALITY`: a shorter benchmark contributes SQL-null
padding, while a JSON-null strategy element retains its original index and unknown equity. Filtering SQL-null
strategy padding removes only points beyond the strategy array. Neither timestamps nor benchmark values are used to
invent additional strategy observations. This changes query execution cost without changing the view columns or
contract version. Existing deployments receive the revised SQL by explicitly reinstalling the producer read contract;
ordinary API startup does not migrate views.

Run predicates enter reconstruction before its materialized CTEs. The producer's
`_run_scoped_backtest_view` anchors each query on distinct run identities and evaluates the existing evidence SQL
through `CROSS JOIN LATERAL`. Inside that evaluation, `run_meta`, orders and fills bind to the selected run; account
calculation joins a materialized `account_config` containing only run identity and initial cash. Thus a bounded
single-run read does not rebuild another account's bar timeline or carry its serialized result through each marked
point. Before materialization, `_backtest_metadata_cte` retains only the snapshot keys used by the specific view:
scope reads retain scope/variant metadata, performance retains its summary fields, and curve reads retain their arrays.
Missing keys stay absent and explicit JSON nulls stay null; coverage and provenance do not read a metrics snapshot.
Runtime `run_meta` and `config` remain separate from `result_config`, which decodes the latest snapshot only where
declared metadata or a result fallback is consumed. Direct equity, exposure and trade branches can therefore use
their retained runtime evidence without decoding unused result arrays. This avoids repeatedly spilling an unrelated
large payload while reading a small summary.
In [console_read_contract.py](../event_store/console_read_contract.py), `_run_scoped_backtest_view` builds that
outer boundary without exposing the internal CTEs to consumers:

<!-- verified: source-excerpt ../event_store/console_read_contract.py -->
```python
    return (
        header + f"\nSELECT {columns}\n"
        "FROM (SELECT DISTINCT run_id FROM console_read.backtest_runs) AS selected_run\n"
        "CROSS JOIN LATERAL (\n" + body + "\n) AS evidence\n"
    )
```

The outer `run_id` column comes from `selected_run`, so a caller's predicate narrows that relation before entering
the evidence body. Null run identities still retain failed-experiment warnings and provenance, and multiple experiment memberships
retain their existing evidence multiplicity. Comparison summaries correlate performance through a lateral read as
well, so selecting several run IDs does not first reconstruct every account. The source rows, accounting formulas,
snapshot precedence, scope exclusions and published columns remain unchanged.

Indicator projection similarly parses each event's payload once in a lateral `parsed` row. Its `OFFSET 0` prevents
the planner from repeating the JSON conversion for each metadata field while sorting a bounded page. Labels, units,
lineage and explicit unknown values still come from the same persisted event. Both optimizations use the existing
installer and ten-second query budget; they add no cache, state table or automatic API startup migration.
Core schema installation and explicit read-contract installation also ensure `indicator_events_run_clock_idx` on
`(run_id, bar_ts)`. It lets an ordered page stop after its requested event clock buckets, using an incremental sort for
series identity within each bucket. Building this source index is an explicit deployment operation on an existing
database; read-contract rollback retains this core-owned index and all source rows.

`indicator_series` uses `security_barrier=false` so the planner can use that ordering through its projection, consistent
with the direct backtest views. It has no row or tenant exclusion predicate to protect: it exposes the same fixed typed
columns for all retained indicator events. Its `security_invoker=false`, owner and grants are unchanged, and raw payload
and configuration columns remain outside the contract. This setting does not grant client SQL or change the API's
server-owned scope. Selected-account
isolation, null-run metadata and indicator values are checked by
`tests/trader/event_store/test_console_run_isolation_postgres.py` and
`tests/trader/event_store/test_console_indicator_projection_postgres.py`, alongside the large-curve regression above.

Initial equity is a narrow `DISTINCT ON (run_id)` row joined to the timeline. Comparison curves select independent
first non-null strategy and benchmark values by point index, then join those scalars before computing running peaks.
Each comparison reconstruction is already restricted to one selected run, so each starting value uses an ordered
`LIMIT 1` rather than sorting the full curve by run identity for `DISTINCT ON`. PostgreSQL can use bounded top-N
selection for these two scalar reads. Scope filtering and join multiplicity remain in the original point projection;
null and zero starts preserve their existing normalization rules. This reduces read work without changing any
published row or increasing the API/browser deadlines.
This preserves zero/null normalization and duplicate timestamp ordering while avoiding a `FIRST_VALUE` window that
repeatedly fetches a spilled partition's first tuple. Sorting and full-run aggregation still occur; temporary reads grow
with the evidence rather than rereading the start of the partition for every point. A low-memory PostgreSQL regression
checks that behavior under actual spill without increasing the API's memory or time budgets.

Contract version 6 adds `indicator_series` and `signal_markers` for backtest review. `indicator_series` is a typed,
producer-owned projection of persisted indicator events: each point retains run/session/cycle lineage and declares its
series identity, strategy/implementation lineage, parameter fingerprint, data-scope fingerprint, pane, scale group,
unit, and rendering kind. `signal_markers` binds signal events to the recorded
decision-cycle timestamp, preserving the causal event identity instead of using wall-clock insertion time. Missing or
unknown display metadata remains explicit; consumers do not infer scale from names or recompute indicators from bars.

Contract version 7 adds standalone `BacktestRunner` sessions to the backtest projections. They retain their canonical
`run_id` and event evidence, while the Console groups them under `standalone_backtests` when no experiment membership
exists.

Contract version 8 makes the typed backtest evidence projections read directly from persisted runtime evidence. Run
metadata comes from `runs` and `experiment_runs`; execution evidence comes from signal, order, fill and position
tables; equity is reconstructed from initial cash/positions, signed fills and fees, and the persisted market bars.
Performance and exposure are derived from that equity curve. `metrics_snapshots` remains available to other consumers,
but is no longer a Console read dependency. Missing scope fingerprints or benchmark evidence remain explicit nulls,
while a run with sufficient runtime evidence can still expose its reconstructed metrics.

Contract version 9 adds `risk_composition`, `risk_summary`, and `risk_decisions`. The producer stores one idempotent
ordered composition snapshot per run and append-only per-manager decision records scoped to run, session, cycle, and
client order. The projections expose manager identity, catalogue version, typed parameters, composition fingerprint,
approval/transformation/rejection outcomes, reason codes, and normalized before/after order quantities and fields for
approved transformations. Rejected rows retain the candidate before-order and leave the after-order absent.
Composition is retained for zero-signal and zero-trade runs; legacy runs remain explicit `unavailable`. Risk blocks are
separate from broker rejections and missing fills, and the Console reads these projections with bounded detail limits.

Contract version 10 adds `data_scope_evidence`, a producer-owned projection over Data's persisted
`dataset_manifest` and `data_quality_report` artifacts. It binds the exact symbols, asset class, timeframe/interval,
bar type, UTC window, provider and source policy, and retains both artifact identities, coverage, findings, warnings and
provenance references. Its qualification state is explicit (`complete`, `partial`, `stale`, `warning`, `empty`, or
`unavailable`); the Console API projects this evidence without recalculating Data quality. When the research artifact
table is not installed, the contract installs an empty typed view so consumers fail closed to `unavailable`.

Contract version 11 carries the Console handoff's exact data-scope fingerprint and saved-scope identity through
standalone backtest review. The producer worker also persists the typed `BacktestResult` metrics snapshot; scope,
assumptions, benchmark fields, performance metrics, curves, trades, positions, and warning evidence remain available
when a review is reopened after worker completion or runtime evidence is incomplete. Runtime evidence still takes
precedence when it is present, and the snapshot is an explicit producer fallback rather than an untyped Console read.

`console_read.contract_versions` records the installed version and the oldest admitted consumer. A consumer is
compatible when its supported version is between `minimum_consumer_version` and `contract_version`, inclusive. Missing
or malformed metadata, catalog drift, or unavailable views fails readiness. Relation and Python symbol names do not
embed the version; compatibility metadata carries evolution explicitly.

The installer does not provision service principals, roles, new grants, credentials, or database-wide policy.
When an upgrade must recreate a producer view, it replays only that view's existing relation and column grants,
including their original grantors and grant options; this preserves externally managed authority. Local
development may use the existing developer connection while the API enforces short read-only transactions and bounded
queries. The API configuration is the extension point for a later deployment to supply a secret-backed DSN, managed
identity, proxy, or another IAM mechanism without changing the read contract.

The versioned implementation and rollback guard live in
`trader.event_store.console_read_contract`. Ordinary runtime schema bootstrap remains in `schema.py`; the two paths are
deliberately separate. Upgrades must remain additive while their recorded `minimum_consumer_version` admits the
deployed API. Removing or changing a column requires a new contract version and coordinated API rollout. Rollback of
the current contract drops only the `console_read` schema, refuses to run over an unknown/later version, and leaves
source evidence and externally managed database access unchanged.

### Upgrading an installed version 9 scope

The explicit installer supports the observed version 9 `backtest_scope` layout, where `benchmark_id` follows
`data_scope_id`. Version 11 inserts `data_scope_fingerprint` and `saved_scope_id` between those fields. PostgreSQL
cannot apply that ordinal change with `CREATE OR REPLACE VIEW`. Appending the new columns would produce a different
current contract and break existing version 11 consumers, so the installer retains the single canonical version 11
column order. It accepts the exact old scope names and PostgreSQL types, and the known dependent view column layouts;
version metadata alone does not authorize replacement of drifted views.

`console_read_migration.prepare_scope_upgrade` acquires exclusive DDL locks on `backtest_scope`, `indicator_series`,
`backtest_comparison_curves`, and `backtest_comparison_runs` with an unchanged-owner `ALTER VIEW`. Unlike `LOCK TABLE`
on a view, this avoids recursively requesting exclusive locks on source relations under historical view owners.
It reads PostgreSQL dependencies and removes only those four producer views, dependents first, with `DROP VIEW RESTRICT`.
The regular installer recreates their current definitions in its existing dependency order. It then restores the old
owners, named-column and relation grants, original grantors, and supported nonsecurity view options, clearing any new
view default privileges before replay. The migration identity must be authorized to restore these existing owners and
assume their grantor roles. It creates no database identities or new authority.

Security options come from each current producer definition. The direct `backtest_scope` projection retains the
canonical `security_barrier=false, security_invoker=false`; the three dependent projections use
`security_barrier=true, security_invoker=false`. Historical security flags never override current SQL. Ordinary current
version reinstallation uses `CREATE OR REPLACE VIEW`, retains view identity and access rights, and returns the same
canonical options. The resulting catalog still has one version 11 layout; the API gains no alternate layout reader.

An unknown or external dependent is a named migration blocker. Dependencies outside view rules, such as a function
accepting the view's composite row type, are also protected by PostgreSQL's `RESTRICT` check. A refusal, unsupported
option, missing migration permission, or later installer failure aborts the transaction, restoring the previous
view definitions, OIDs, ACLs, and version metadata. No source evidence is rewritten, and this upgrade never uses
`CASCADE`. Resolve the named deployment dependency explicitly before retrying; API startup remains read-only with
respect to this migration. The canonical version 11 SQL deliberately adds benchmark/snapshot recovery behavior already
described above, so unchanged source rows can expose additional previously unavailable evidence after the upgrade.

The historical SQL fixture and real PostgreSQL regression in
`tests/trader/event_store/test_console_scope_migration_postgres.py` qualify the old-to-current replacement, source and
dependent row semantics, grant chains and default privileges, external and composite-type refusal, late-failure
rollback, and unchanged current-version reinstall. This bounded migration is owned by `trader.event_store`; it does
not admit arbitrary older layouts or external consumer migrations.

### Migration impact report

Contract releases and the Console API's requirement are declared together in `trader.event_store.console_contract_status`.
The report makes the producer migration surface explicit without registering or discovering external database clients:

<!-- verified: integration:console tests/trader/event_store/test_console_contract_status.py -->
```bash
uv run python -m trader.event_store.console_read_contract status --offline
TRADER_CONSOLE_DATABASE_URL='postgresql://reader@127.0.0.1/trader' \
  uv run python -m trader.event_store.console_read_contract status --json
```

`--offline` reports known releases, affected relations, source-table owners, and the API's declared requirement without credentials.
The connected form reads only `console_read` metadata/catalog information using a bounded read-only transaction. It
reports whether the API is ready, which require a release, catalog damage, newer-producer boundaries, and a manual
installer action. It never installs, repairs, grants, refreshes external assets, reads trading rows, or falls back to
general `PG_*` credentials. The versioned backtest views therefore do not force an API migration. A database consumer
that declares those views validates that requirement in its own setup rather than being registered in Trader core.

## Persistence model

Table semantics:

| Table group | Tables | Write behavior |
| --- | --- | --- |
| Lifecycle | `runs`, `trading_sessions`, `run_events` | Start rows are inserted; finish calls update terminal fields. |
| Experiment membership | `experiments`, `experiment_runs` | The caller upserts a group by `experiment_id`. Start and finish target a member by `experiment_run_id`; its `run_id` links to the runtime evidence. |
| Market data | `stock_bar_events` | Idempotent insert on `(symbol, timeframe, ts, source)`. |
| Decision history | `signal_events`, `indicator_events` | Append-oriented when enabled. |
| Execution history | `order_events`, `fill_events` | Append-oriented order/fill history. |
| State snapshots | `position_snapshots`, `metrics_snapshots` | Append-oriented observations. |
| Control state | `config_kv` | Key/value operational state. |
| Operator command ledger | `paper_operator_commands` | Human-authorized Console requests with idempotent identity and runtime outcomes. |

Operator control keys:

- `halt`: `true` or `false`.
- `halt_reason`: free-text operator reason.
- `halt_updated_at`: UTC timestamp string.

The halt state is read by `run_cycle` before live strategy execution. A halted cycle writes
`run_events.status='halted'` and `error_message='global_halt'`; no strategy orders or broker submissions are produced.
The same keys are surfaced by `run_operator.py status`, `health`, and `halt status`.

Fill audit fields:

- `raw_fill_price`: unadjusted reference price.
- `fill_price`: effective accounting price.
- `slippage_amount`: deterministic modeled slippage cost when supplied.
- `fee_amount`: modeled fee when supplied.

Old rows can have null cost fields. Readers should treat null fees/slippage as zero.

Indicator audit fields:

- `indicator_name`: stable indicator observation name.
- `value`: scalar value when the indicator output can be represented as one float.
- `payload`: JSON-encoded structured observation for component indicators or model outputs.
- `bar_ts`: timestamp of the bar/window endpoint used for the observation.
- producer metadata in `payload.metadata`: `series_id`, `series_label`, `display.pane`, `display.scale_group`,
  `display.unit`, `display.series_kind`, `signal_name`, and the deterministic `signal_event_id` used to bind the
  observation to its signal evaluation.

This allows SMA/EMA-style scalar indicators, MACD-style component indicators, and future model-backed indicators to be
observed independently from the strategy orders they influence.

Realtime notification path:

1. Streamer/replay inserts a bar.
2. Insert succeeds only if the uniqueness tuple is new.
3. Postgres emits `NOTIFY`.
4. `TraderService` parses the payload.
5. A cycle runs after duplicate suppression.

The notification is a trigger; the bar row is the durable fact.

The `experiments` and `experiment_runs` tables remain generic core event-store capabilities. Canonical agent research no
longer uses them: its specifications, runs, trials, and reports are owned by the separate Postgres research artifact
store. Detailed runtime audit remains in `runs`, `run_events`, `order_events`, `fill_events`, and `position_snapshots`.

Postgres allows separate stream, replay, backfill, service, and analysis processes to coordinate through one runtime
store. Optional buffered writes can reduce write contention, idempotent bar inserts support safe retries, and session
or run indexes support common review queries.

The event store preserves what the runtime observed and decided. It is not a market-data validator by itself; that
role belongs to data-quality tooling and future dataset/versioning work.

## Current limits

- Runtime tables still have no general migration framework beyond event-store bootstrap/alter support. The Console
  read interface has a separate explicit versioned installer and guarded rollback.
- No table partitioning or retention policy.
- No warehouse/export pipeline beyond current result/research exports and SQL access.

For exact columns and query examples, use [Schema](schema.md).

## Complete account publication

`portfolio_snapshots` is the completion header for identified `position_snapshots` rows. Readers choose one header
by timestamp and database sequence; they never merge the latest row for each historical symbol. The writer publishes
rows before the header in one transaction. `account_action_events` joins its resulting snapshot in the same transaction;
`EventStore.supports_atomic_events` confirms synchronous retention; replay transition producers use
`supports_admitted_events` with all required event types and the run-owned admission boundary below. Postgres
uses native nested transactions/savepoints. Filtered stores delegate only when every required event type survives;
no-op stores do not qualify. Buffered stores qualify only for explicit admitted transitions, not synchronous atomic capability. Legacy unidentified rows remain audit history, not recoverable accounts.

Console final-position/exposure membership now follows one complete account per run, including empty accounts.
Its direct initial-position projection uses only the first account group, rather than replaying action snapshots as
new seed positions. The full Console equity curve is not yet qualified for corporate-action research accounts.

## Rebalance intent evidence

`rebalance_plans` retains one complete typed plan per run/cycle before its net security orders are emitted. It includes
zero and pending-blocked targets plus contributor attribution. It is enabled with signal evidence and the target
adapter requires atomic plan/order retention. Fresh buffered replay uses working plan identities and active-order
history rather than querying writes still in flight. Order decision evidence links to the plan content ID. This
relation adds no Console read contract or agent write permission. Execution success still requires actual fill and
account evidence; a retained plan alone is not an executed rebalance.

## Financed account publication

The synchronous store retains `cash_financing_policies` once per run and commits each `cash_accrual_events` record
with its resulting identified account snapshot. The capability check includes policy, accrual and both snapshot
relations; unsupported stores fail preflight. The declared policy remains available when a charge transaction rolls
back. No failed charge or partial account is published, and committed interval identities prevent duplicate accrual.

Funded backtests require atomic `backtest_account_boundaries` retention plus order/fill/complete-account writes.
The terminal transaction publishes all closing legs and the outcome together. These records establish bounded
end-of-run accounting and do not implement interrupted strategy resumption or multi-writer run ownership.

`daily_account_series` is retained producer output over complete run-scoped account snapshots, funded/terminal
boundaries, action evidence and cash-rate policy. The account is read at bounded timestamps; an unrelated later run
cannot replace those holdings. Publication only writes the derived series artifact. Exact repeats reuse content
identity; fresh-process reads validate that identity. This does not introduce a warehouse-wide metrics schema.

Complete research baskets require atomic `rebalance_plans` and `rebalance_executions` alongside ordinary
order/fill/complete-account retention. The outer basket transaction encloses all leg publications and the outcome;
rollback cannot leave a subset of fills committed. This is single-writer research simulation, not durable strategy
resumption or a live broker transaction protocol.

Conditional short replay requires atomic loan-policy, borrow-charge, cash-accrual and complete-account writes.
One interval transaction posts both economics and its account state before memory changes. The rate/source/model
identity and mark provenance survive restart; this does not grant external broker borrowing or resume strategy state.


The `matched_account_comparisons` event retains a successfully matched set of real funded runs and daily account
observations. `comparison_id` is content-derived; `payload` contains full streams, matching assumptions and exclusions.
A failed individual replay or scope match publishes no comparison, while its existing run evidence remains inspectable.

## Asynchronous durability contract

The PO accepted this durability decision before the ordered-writer implementation. Its purpose is to let E1–E8
compute while PostgreSQL writes evidence, while preserving reproducible successful results. The group/receipt core, bounded-failure policy, fresh replay admission and run-bound completion validation are
implemented. Research publication consumes the completion contract and Console can inspect committed progress.
External paper pre-submit intent is not integrated. Full release qualification is deferred; current measurements
are [development evidence](testing.md#indicative-integrated-development-evidence).

### Existing behavior and cutover boundary

The replaced buffer copied only the outer payload mapping, dequeued outside the write lock, had a no-op producer
`transaction()`, and logged worker failure without retaining a terminal error for producers. Queue-empty/in-flight
races made `flush()` insufficient, and timed joining could race connection closure. These paths have been removed;
`BufferedEventStore` now delegates to the ordered writer described below.
Recorded-open fills, complete baskets, corporate actions, financing and short charges accept buffering only under
the fresh replay owner. Ordinary standalone cycle entry still flushes; runner-owned replay skips that barrier and
uses bounded working facts. Final core result construction and successful return require committed evidence.
Research artifact publication is a separate implemented application step after core completion. Full release-scale
qualification remains deferred, not implied by that functional contract.

The buffer was replaced in place; there is no second legacy facade. `transaction()` remains a synchronous
commit/rollback contract. Explicit `group()` and `admit_transition()` operations distinguish deferred admission from
commitment. The run-owned replay path coordinates account, history and pending facts with admission; standalone
helpers retain synchronous contracts. Core owns the ledger and commit receipt. Research and Console own application
artifact/job publication and consume core evidence without core importing them.

### Identity, ordering and atomicity

- One writer owns its PostgreSQL connection, recreating it only for a bounded connection-failure retry. Its stream
  orders all operations for the store lifetime, which may contain multiple run lifecycles. Replay integration must
  bind each run to its stream/sequence range; a fresh replay uses a new run identity. Concurrent submissions are serialized at admission. Two writers
  cannot own the same stream: database ownership/locking must enforce this, including after connection uncertainty.
- Freeze the complete nested payload, event identities, event order, schema version and canonical content digest
  before admission. A group identity is `(stream_id, sequence)` with sequences starting at one. Failed admission
  allocates no sequence. Retrying reuses the exact identity, payload and timestamps; never regenerate random fill IDs.
- One group is one indivisible domain transition, not necessarily an entire cycle. A complete basket includes every
  leg, order/fill/account row and its outcome. An action or charge includes the resulting complete account. Nested
  builders merge into the outer group; a builder exception discards all tentative rows and state. Required evidence
  cannot be filtered away. No external broker request or strategy callback runs inside a database transaction.
- Persist all group rows, a unique identity/digest ledger record, and the contiguous committed watermark in one
  PostgreSQL transaction. Reject a gap or identity/content conflict. Batching can combine whole compatible consecutive
  groups, preserving their event order; no batch may split a group. A failed batch commits none of its new groups.
- A commit receipt for N confirms every required group through N, including in-flight work. It is not a queue receipt,
  row count, maximum observed sequence or a database sequence allocated before rollback. Normal PostgreSQL durability
  remains enabled; do not use unlogged evidence or turn off synchronous commit/fsync to claim a gain.
- An ambiguous commit is resolved on a healthy connection under the same stream serialization. A matching ledger
  identity/digest proves commitment; an absent identity after the original transaction is resolved permits retry of
  the exact group. A conflicting digest is terminal. If resolution remains unavailable, stop; never infer rollback
  from a timeout or a temporarily absent row while the original transaction could still commit.

### Working state and reader visibility

**Accepted decision:** research account/history/pending state may advance once its entire immutable group has been
accepted into the bounded queue. Admission and local publication form one host-owned step; capacity/encoding failure
leaves the previous local state intact. The writer may commit faster than the host publishes; a host failure in that
small interval still invalidates the attempt. Subsequent strategy decisions use working memory rather than reading
lagging evidence back from SQL. Working sequence and confirmed committed sequence are distinct.

Readers see only whole committed groups. Partial-run inspection is allowed but must identify the committed prefix
and incomplete run status. Group payloads must retain run/stream identity; cross-table reads needing a coherent prefix
use one database snapshot or an explicit receipt boundary. No asynchronous producer may bypass the group path to
write successful lifecycle metadata. An independent failed/interrupted status repair may only invalidate a run; it
cannot advance its watermark or publish success.

Progress/logging may describe accepted simulation outcomes before commit, with explicit persistence state and group
sequence. Existing useful signal/risk/fill messages remain; `execution.basket_committed` and other committed wording
must be emitted only after receipt. Queue admission is never logged as durable success. Aggregate diagnostics expose
pending groups/encoded bytes, oldest uncommitted age, accepted/committed sequences, backpressure duration, commit wait,
final drain duration and terminal writer reason. Do not log whole payloads or credentials.

### Completion, interruption and crashes

`BacktestRunner` implements this order:

1. Commit run-start/provenance before simulation. Then compute with bounded deferred groups, including zero-trade
   cycles and all enabled evidence. The selected evidence policy is frozen with the run.
2. Close the compute coordinator, capture the admitted prefix N with `flush()` and await its receipt, including any
   dequeued/in-flight batch. Database-backed final accounting follows this barrier. Queue emptiness is insufficient.
   This barrier does **not** seal the writer: terminal lifecycle metadata still has to be written.
3. Build the result and its run-bound `BacktestCompletion`, then write the successful session marker containing that
   completion and flush again. If the runner owns the store, `run()` closes/drains it before reporting success.
   Result construction failure enters failure handling instead of publishing a successful run marker.
4. Research artifacts, experiment summaries, comparisons and Console job success follow core completion. Each owner
   confirms its own persistence before reporting saved success. There is no distributed transaction: core evidence
   may be complete while application publication is unfinished. A completed core prefix is not itself a saved research
   artifact; callers validate the publication they intend to consume.

On any escaping `BaseException`, the runner attempts to write and flush a `failed` session marker if the session
started, closes an owned store, emits `backtest.failed` and re-raises. `KeyboardInterrupt` and `SystemExit` use the
`cancelled` diagnostic code; this is not an `interrupted` core session status or a strategy checkpoint. If the marker
cannot be confirmed, `backtest.failure_not_persisted` says so. A writer error/deadline can prevent the failure write;
durable status can remain `started`. A late commit cannot turn the failed caller result into reported success.

A process/host crash may lose the uncommitted tail. Committed groups remain an inspectable prefix, not a completed
research result. The core writer has no abandoned-run sweeper, stream takeover or mid-run resume API. Application job
owners have their own recovery policies; the storage primitive does not supply those policies. Research replay starts
a new run from the pinned inputs/code/seed while preserving the failed attempt. Arbitrary custom Python internal state
cannot be reconstructed from order evidence.

### Bounded resource and shutdown policy

Current budgets live in `WriterLimits` and `database.buffering`, with defaults in the
[configuration reference](configuration.md#evidence-writer-budgets). The [implemented resource policy](#resource-bounds-and-failed-shutdown)
describes builder reservations, encoded byte accounting, soft age gating, watchdog deadlines and failed close. These
are current configuration and behavior; the original proposed budget table is no longer a separate contract.

Successful close seals admission, waits for the captured prefix and joins the writer. Failed close does not tear down
a connection still owned by a blocked writer thread. The sticky failure remains visible even if a late commit succeeds.

### Executable decision examples and implementation gates

`tests/trader/event_store/test_durability_proposal.py` is a **test-only decision model**, with no production database,
worker or broker. It checks the following review examples; it does not qualify their implementation:

| Example | Required outcome |
| --- | --- |
| Two-leg basket fails during construction or SQL write | No partial group/account; no receipt. |
| Queue empty, group 1 still in flight | Barrier 1 still waits; results cannot publish. |
| Group 2 observed without group 1 | No contiguous receipt or successful result. |
| Commit succeeds, acknowledgment is lost | Exact retry resolves one committed group, with no duplicate events. |
| Same identity reused with changed content | Terminal conflict, never an overwrite. |
| Working state is at 3, PostgreSQL at 2, process crashes | Prefix 2 remains incomplete; rerun uses a new run identity. |
| Capacity/age exhausted or writer failed | Stop admission before local publication; wake waiters on failure. |
| Final evidence drained but completion not committed | No successful result; later artifact publication is also withheld. |
| Paper intent queued or ambiguous (unimplemented paper barrier) | Target: no broker submission until confirmed committed intent; ordinary buffered submit does not yet guarantee this. |

TRD-535 owns groups/receipts and real PostgreSQL atomicity/idempotency; TRD-536 owns bounded failures/shutdown;
TRD-537 owns database batching; TRD-538/539 own replay cutover and result/publication barriers. TRD-546 owns the paper
intent barrier described in [execution](execution.md#proposed-paper-intent-durability-barrier). Their tests must exercise
real APIs, crashes and fresh-process reopen. Existing economics and ordered evidence stay exact; metadata additions are
checked separately. Measure end-to-end elapsed time including final drain and publication, and producer wait separately.
The design examples themselves supply no throughput evidence. Replay and publication are implemented below;
external paper intent remains a separate integration. Historical component measurements retain their source identity.


## Ordered evidence writer

`BufferedEventStore` now uses `event_store.evidence` for frozen values, writer coordination and PostgreSQL persistence.
`build_event_store` creates the read store on the caller and supplies a writer factory. The worker alone creates,
uses, reconnects and closes its write connection. Direct constructor callers must supply `writer_factory(stream_id,
owner_id)` returning a `GroupSink`; the old `write_store`/shared-connection constructor path is removed.

`record_event` freezes nested mappings/sequences immediately into canonical typed JSON bytes. Datetime/date, Decimal,
UUID and tuple values round-trip; unsupported objects, non-string mapping keys and nonfinite float values fail before
admission. Existing lifecycle builders retain actual PostgreSQL upsert semantics through reserved operations.
Research metadata writes also use the writer and wait for a receipt; they never bypass it on a caller-owned thread.

- `with store.group() as group` collects an explicit deferred atomic transition. After successful outer exit,
  `group.ticket` identifies admission; it is not proof of persistence. Empty scopes have no ticket. Scopes are
  synchronous and producer-thread local: do not suspend across asynchronous task switches or share a builder.
- Nested scopes merge in call order. A nested exception or payload-validation failure poisons the outer scope even if
  caught. A failed scope admits nothing and consumes no sequence number. No external state rollback is implied.
- `store.wait(group.ticket)` returns a `CommitReceipt` only after the entire admitted prefix has committed.
  `store.flush()` captures the current admitted sequence under the coordination lock and waits for it; later producers
  do not extend that barrier. Queue emptiness is irrelevant when a batch is in flight.
- `with store.transaction()` uses the same whole-group builder but waits at successful outer exit. It is no longer
  a no-op. Synchronous scopes cannot nest inside deferred scopes; flush/wait/close inside an unadmitted scope fails
  early rather than deadlocking or promising durability. `supports_atomic_events` remains false for the buffered facade. Migrated replay account/basket
  consumers explicitly use `supports_admitted_events` and the run-owned admission boundary instead; standalone
  helpers cannot silently substitute queued writes for their synchronous return contract.
- Batches contain whole consecutive groups. The existing `max_batch_size` and `max_queue_size` now count groups;
  outstanding capacity includes in-flight work. Nonblocking capacity rejection consumes no sequence. Admission wakes
  the worker immediately; `flush_interval_ms` remains its maximum idle condition-wait interval.
- A terminal worker error is sticky and wakes admission/barrier waiters. Close seals admission, drains and joins the
  worker on success and surfaces failure. The resource and deadline policy below also bounds failed drains; a caller
  never closes a connection still owned by the writing thread.

The PostgreSQL adapter commits group operations, `evidence_groups` identity/digest and `evidence_streams` contiguous
watermark in one transaction. A row lock serializes the stream. Owner identity persists across the worker's reconnect;
a different writer cannot take over that stream. There is no restart/resume/takeover API. Connection-class failures
receive one reconnect/retry of the exact frozen batch. A matching ledger digest skips already-committed operations;
changed content or a sequence gap fails. The stream lock resolves any prior transaction before retrying absent work.
SQL/data errors roll back without retry; a second connection failure is terminal. PostgreSQL durability is unchanged.

Ledger tables are internal producer metadata, excluded from generic `record_event` writes and the Console read contract.
Historical event rows remain unchanged; no backfill invents group identities for them. Existing useful
`storage.batch.completed`, `storage.batch.failed` and `storage.worker.failed` events remain; completion is emitted
only after the sink confirms commitment. Bounded backlog observations and explicit deadline reasons augment these
logs; payloads, credentials and provider exception prose remain excluded.

Executable use of the immutable boundary (checked by the package documentation doctest):

<!-- verified: doctest -->
```pycon
>>> from trader.event_store.evidence import FrozenWrite, EvidenceGroup
>>> payload = {"nested": {"qty": 2}}
>>> frozen = FrozenWrite.freeze("order_events", payload)
>>> payload["nested"]["qty"] = 9
>>> frozen.thaw()["nested"]["qty"]
2
>>> group = EvidenceGroup("example-stream", 1, (frozen,))
>>> group.digest == EvidenceGroup("example-stream", 1, (frozen,)).digest
True
```

Actual group, lifecycle, metadata, transaction and factory examples execute against guarded PostgreSQL in
`tests/trader/event_store/test_evidence_groups_postgres.py`; threaded scope examples are in
`tests/trader/event_store/test_evidence_writer.py`. See [verification](testing.md#ordered-evidence-writer-verification).
The storage primitive underpins the implemented replay admission and completion boundaries described below.
It does not implement paper pre-submit intent. Buffering stays disabled by default; component timing alone is not
a full-run speedup claim.


### Resource bounds and failed shutdown

`BufferedEventStore(..., limits=WriterLimits(...))` owns one validated policy from `trader.event_store.evidence`.
The equivalent YAML fields live under `database.buffering`; see [configuration](configuration.md#evidence-writer-budgets).
Queue capacity counts accepted uncommitted groups **including in-flight batches**, plus active builder reservations.
Before encoding, each outer group reserves one count and `max_group_bytes`. Successful admission converts that
reservation to the actual UTF-8 event-name plus canonical payload bytes; commit acknowledgment releases them.
Empty/failed scopes release reservations without consuming a sequence. Batches respect both byte and count limits
without splitting a group. A single oversized group fails wholly with `ValueError`; it is never dropped or fragmented.

The encoder streams scalar escaping and bounds nesting to 64, rejecting oversize input without a second normalized
payload tree. These are encoded-payload limits, not a promise that process RSS equals `max_bytes`: Python objects,
SQL encoding, connection buffers and caller-owned input also occupy memory. The maximum group reservation is
conservative: 64 MiB total / 8 MiB per builder allows at most eight simultaneous empty builders, even with a larger
count limit. Lower the individual group budget when the workload needs more concurrent small builders.

`max_age_seconds` is a soft admission gate measured from each group's admission using a monotonic clock. Once the
oldest uncommitted group exceeds it, new builders block (or immediately reject when `block_on_full=false`). Already
reserved builders can still submit within their reserved capacity. Progress below the threshold reopens admission.
A wait exceeding `admission_timeout_seconds` instead latches terminal failure. An independent watchdog detects
startup, uncommitted-group or active-builder age beyond `stall_timeout_seconds`, even without another producer call.
It polls at most every 100 ms (shorter for smaller policies); wall-clock limits have ordinary thread-scheduling tolerance.

`wait(ticket, cancel=event)`, `flush(cancel=event)` and `close(cancel=event)` accept an optional `threading.Event`.
Each barrier/close has one `drain_timeout_seconds` deadline; close includes connection teardown. Cancellation during
an incomplete drain or expiration seals admission, latches `PersistenceFailure.reason`, and wakes waiting callers.
Enqueue, barrier and close subsequently fail with that reason; `health()` remains readable. Successful close joins
the worker. Failed close returns without joining an externally blocked call, closes only the separate read adapter,
and leaves the writer connection with its owning thread. That thread closes it when it can safely finish. Python
cannot forcibly terminate a blocked thread; an application supervisor may terminate the process after failed drain.

The factory also configures writer connect/statement timeouts from the stall budget (rounded up to seconds/ms).
These bound individual database operations, not every network or whole-batch failure; the independent watchdog is
still required. Direct `writer_factory` implementations own their adapter timeouts and must obey worker ownership.
Transient connection uncertainty gets one retry of the retained batch. A PostgreSQL query cancellation or permanent
SQL error does not get a connection retry. A late successful commit after a caller deadline can advance the durable
prefix, but never clears the latched failure or returns a successful receipt for that failed attempt.

After process interruption, only committed groups survive. An already-started run can remain `started` with a shorter
ledger prefix: it is **incomplete**, not successful and not resumable. A database outage cannot reliably persist a
new failed-status row. Record the structured failure externally, inspect the durable prefix after recovery and start
a fresh run. Run-level publication uses the completion contract below; the storage primitive alone cannot guarantee that
every caller uses the completion barrier correctly.

`health()` returns detached `WriterHealth` facts: pending/reserved groups and bytes, oldest uncommitted age,
accepted/committed sequence, state/reason, cumulative admission/barrier wait and peak accounted capacity. The writer
emits `storage.queue.health` at INFO at most once per five seconds while work/builders exist, `storage.queue.wait`
at DEBUG on resumed admission, `storage.writer.retry` at WARNING, and `storage.drain.completed` at INFO after successful
close. Failure uses the existing `storage.worker.failed` event. See [operator response](operations.md#evidence-writer-failure-response)
and [measured verification](testing.md#bounded-writer-lifecycle-verification).


### PostgreSQL statement batching

The ordered PostgreSQL sink now sends each batch's existing event, lifecycle, experiment-metadata and ledger
statements through a Psycopg pipeline **inside** its explicit transaction. The stream row is locked before emitting
its work. Domain statement order, group order, conflict behavior and original SQL writers are retained; domain
events are not regrouped by table. New group ledger rows are inserted together after domain statements, using
one bounded `unnest` INSERT per batch. Each sequence retains its own digest and event count. A local batch map
validates duplicates of newly written groups; previously committed retries still validate their durable digest. Exact duplicate groups, including duplicates within the same batch, still resolve through their
ledger digest. A failed statement rolls back the entire transaction, including earlier groups in that batch.
`PostgresEventStore.pipeline_writes()` reuses one write cursor for event, lifecycle and experiment statements
within that worker-owned scope, reducing allocation/garbage-collection pressure. It requires an explicit transaction,
rejects nesting and restores ordinary writes even after failure; read helpers retain independent cursors.

Pipeline exit synchronizes statement results. The outer transaction must then acknowledge COMMIT before the sink
returns and the writer advances its receipt. A pipeline flush alone is never a durability acknowledgment, and
`synchronous_commit` is unchanged. Connection uncertainty still receives only the existing single exact-batch retry;
permanent SQL errors remain terminal. Current verification uses Psycopg 3.3.2 with libpq 18 and PostgreSQL 16.
Pipelining requires a capable Psycopg/libpq installation (libpq 14 or newer); startup checks that capability before
opening the writer connection and fails explicitly if unavailable, without a hidden unbatched fallback.
See the [driver pipeline contract](https://www.psycopg.org/psycopg3/docs/advanced/pipeline.html).

`WriterLimits.batch_delay_seconds` adds an optional coalescing window, default **0.0**. Zero preserves immediate
opportunistic dispatch. With a positive value, the deadline is anchored to the oldest pending group's admission;
later arrivals cannot extend it. Reaching group/byte batch bounds, exhausting queue capacity, requesting a receipt,
or sealing the writer for close bypasses this optional wait. Groups are still indivisible. This is a maximum
intentional gathering delay, not a bound on SQL execution or commit time; the existing stall/drain policy applies.

The [configuration reference](configuration.md#evidence-writer-budgets) describes the field; the
[qualification ledger](testing.md#postgresql-batching-qualification) retains measured protocol, latency and exact-row
parity evidence. The storage primitive is used by the implemented replay admission/publication paths below.
Paper pre-submit intent still requires its separate durability integration.

## Replay transition admission

`EventStore.admit_transition()` defaults to a synchronous transaction. `group()` also defaults to a transaction;
`BufferedEventStore.group()` explicitly returns after bounded admission. `transaction()` retains synchronous commit
semantics everywhere, including the buffer. `supports_admitted_events(required_types)` confirms the durable backend
can retain all required rows atomically without misrepresenting deferred admission as synchronous commitment.
Filters preserve both capabilities and reject requirements for excluded evidence.

Only `backtest.evidence.ReplayEventStore` opts account producers into deferred groups. It owns one fresh run's
`ReplayRetention`, coordinates rollback of tentative policy/interval/plan facts and delegates immutable writes to the
existing writer. The risk-history adapter restores its own checkpoint on admission failure. Account producers restore
or publish their working state at the same scope boundary. Helpers used outside a run-owned replay remain synchronous;
helpers that would otherwise read stale policy/plan/order history reject an unowned deferred store.

The buffer's reader does not flush implicitly. A replay avoids SQL for retention decisions and cycle entry, but retains
start, final-accounting and terminal-status barriers. SQL readers observe complete committed groups; they must not
interpret an admitted execution log or a completed simulation progress callback as a published result. The final core
result is returned only after required evidence and success status commit. Run-bound publication receipts are described below;
see [backtesting](backtesting.md#deferred-evidence-and-successful-results)
for failure behavior and [testing](testing.md#asynchronous-replay-development-qualification) for measured scope.

### Run-bound completion receipts

Replay stores `evidence_binding` in the initial `runs.config_snapshot` and `evidence_completion` in the final snapshot.
Run-session finish updates a supplied complete config snapshot together with status; omitting it preserves the stored
snapshot. The runner preserves its original config/risk-history metadata when adding completion evidence. The ordered
receipt's inclusive required sequence precedes final accounting; the successful lifecycle marker is a later group
whose commitment is separately awaited. There are no extra per-cycle SQL reads or progress writes.

`BacktestCompletion` and its readback checks belong to `backtest.completion`; no research dependency enters storage.
`read_backtest_persistence` joins the run and writer watermark in one statement snapshot for partial-run inspection.
Publication checks require matching run/binding and sufficient committed prefix. Synchronous SQL results explicitly
carry no writer identity. These receipts are neither Python-state checkpoints nor automatic retry permission.
Final account/report publishers may use `supports_admitted_events` to admit a capable backend, but must still use
`transaction()` when their public return promises commitment. See [results](results_and_metrics.md#completion-evidence-and-publication).

The sink inserts each batch's new ledger identities together, preserving every group digest and domain-operation
order within the same transaction. See [ledger consolidation](testing.md#ledger-insert-consolidation) for component
measurements and [integrated development evidence](testing.md#indicative-integrated-development-evidence) for whole-run
measurements. Older wait figures in the testing history apply only to their named pre-consolidation revision.

The ledger optimisation changes no public API, writer limit, log event, research tutorial step or completion
contract. The [ledger batching qualification](testing.md#ledger-insert-consolidation) distinguishes direct-writer
measurements from the separate full research release gate.
