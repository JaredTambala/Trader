# Trader Console API Architecture

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

## Follow a query through the application

A person comparing two runs asks for evidence by run ID. The request reads rows that the producer already published. Trace one run through the API before considering the command that could have produced it.

1. The browser asks for `GET /api/runs/{run_id}/comparison-evidence`. The router accepts an exact run identity, obtains the scoped resource service and translates its outcome into HTTP.
2. `ResourceService.comparison_evidence` asks the repository for the bounded projections. It converts their persisted shapes into the wire model. The service distinguishes an absent run from a present run with missing review evidence:

<!-- verified: source-excerpt ../services/resources.py -->
```python
        row = await self._repository.get_comparison_evidence(run_id=run_id, section_limit=section_limit)
        if row is None:
            return None
        return ComparisonEvidence(
```

3. The repository starts with the producer's run and left-joins the scope on that run ID. An older standalone run can therefore be found even if its scope projection is missing. The database binds the value supplied for `%s`. The client cannot choose the relation name.

<!-- verified: source-excerpt ../repositories/resources.py -->
```python
            "FROM console_read.backtest_runs AS runs "
            "LEFT JOIN console_read.backtest_scope AS scope ON scope.run_id = runs.run_id "
            "WHERE runs.run_id = %s"
```

The query reads the comparison summary, chart and review evidence in the same read-only snapshot. When the run is absent, the router returns 404 with `run_not_found`. A failed database read produces 503. When it finds the run but a review is missing, the response describes that gap. The browser can display the published run, preserve its scope and show the missing assessment without inventing a value.

### Which process owns each transition?

| Starting action | API process | Authoritative result |
| --- | --- | --- |
| Open a published run | Resource router → service → repository → producer-owned `console_read` views | Bounded evidence from a read transaction |
| Submit an ordinary backtest | Execution router → service → Console command storage | An admitted command with a durable identity |
| Claim and execute that command | The separately composed worker claims the stored command, renews its lease and invokes the canonical producer | Terminal command outcome and, when published, the exact producer run |

The HTTP server can return a receipt while the worker is stopped. Reopening that receipt reads the same command. Only the worker and producer can supply the corresponding execution evidence. The [submission tutorial](tutorial.md#submit-work-and-observe-its-outcome) follows those identities across processes.

## Responsibility

`trader_console_api` is Trader's outward-facing HTTP application boundary. It is independently startable and is
intended to grow into the primary human-facing interface for Trader queries and commands. The process owns scope configuration, pooled database access, compatibility admission, public context, health, market-data and run evidence. It also serves definition preflight and separately authorised commands for research, operator control and worker-backed execution.

The health, compatibility, and evidence-read slices import FastAPI, Pydantic, Psycopg, and Psycopg Pool directly and
do not construct `PostgresEventStore`, run producer migrations, create a broker, execute a strategy, or reach research,
MCP, Agent, or MLflow behavior. Explicit command slices have their own allowed service boundaries. Maintained
admission invokes bounded Research validation fixtures only after a human command; it does not execute a backtest.
The paper-command adapter imports only the typed core
operator-control boundary so the running service can consume an already-authorized receipt; it never constructs a
broker or bypasses the runtime.

## Router-service-repository direction

Research artifact readers select the explicit canonical `ResearchArtifactRecord` columns. The Research-owned
insert-only flag is a persistence guard and is not unpacked into that domain record or exposed as a second API shape.
The Research installer protects immutable component rows against updates/deletes, including writes through another
repository. See the [Research persistence boundary](../../trader_research/docs/artifacts_and_persistence.md#insert-only-component-evidence).

- `routers/` owns FastAPI paths, dependency resolution, response status codes, and HTTP headers. It performs no
  database inspection or application orchestration.
- `services/` converts repository evidence and failures into application outcomes, including readiness and startup
  admission.
- `repositories/` owns persistence access, parameterized SQL, catalog normalization, pool protocols, and transaction
  policy.
- `application.py` is only the composition root and lifespan owner. It wires the pool, repository, service, and router.

Catalogue and preflight extend the same direction: `routers.catalogue` resolves typed HTTP contracts,
`services.catalogue` requires and qualifies a typed `BacktestDataScopeHandoff`, normalizes an allowlisted
`trader_standard` profile selection and checks budgets/coverage, and `repositories.resources` reads bounded bar
coverage. The composition root injects `SavedDataScopeService` as the server-owned handoff lookup. A mismatch, stale
or unavailable saved scope blocks preflight before coverage is queried; no aggregate coverage result replaces the
selected manifest/quality evidence. The same service validates the typed implementation-lineage projection (version
ID, source digest, validation report, optional separately authored specification identity and authoring decision).
The normal composition injects `PooledResearchArtifactLineageResolver`: bounded asynchronous read-only SQL captures
exact reports/versions, then the maintained resolver checks canonical admission and current installed source away
from the event loop. The generic Research resolver remains available for separately supported custom specification
consumers. Preflight never registers source or starts a worker.

## Process and scope boundary

One API process serves one `ConsoleScope` backed by one isolated PostgreSQL database and one bounded connection pool.
Paper, backtest, and synthetic-demo scopes run as separate process deployments. A same-origin gateway may later
present several authorised deployments as one product surface without giving this process a multi-database registry.

`ConsoleScope` separates three concepts:

- the Trader principal, supplied by an authentication gateway when remote access is introduced;
- the external brokerage account represented by a paper database; and
- the safe public scope binding exposed to Console consumers.

Connection details and brokerage provider references are not members of the public scope. The current paper binding
status is `configured`, not verified. Backtest and demo scopes use `not_applicable`.

## Lifecycle and database compatibility

The FastAPI lifespan creates one pool through an injected factory, opens it with a finite timeout, checks database
compatibility, and closes it during shutdown. API startup fails before serving when the compatibility record is missing or
the catalog does not exactly match the expected allowlisted projections.

The API declares the exact producer-owned relation set required by its current resources. This includes OHLCV views,
backtest run/evidence views, lifecycle views, and risk composition/decision views. Additive producer relations remain optional until a resource actually
uses them; the contract impact report identifies which consumer requires an explicit installer run.

The current compatibility repository enters through `repositories.ConsoleDatabase.transaction()`. It acquires one
pooled connection, starts one transaction, applies `SET TRANSACTION READ ONLY`, sets a transaction-local statement
timeout, performs the query, and releases the connection. Repositories never receive client-supplied SQL identifiers.

Comparison rendering enters through `GET /api/runs/{run_id}/comparison-evidence`, with its own closed response contract.
The resource router calls `ResourceService`, which maps run identity and review states in
`ConsoleResourceRepository`. The repository reads run/scope, comparison summary, linked review evidence and the same
bounded whole-run chart used by individual review. Its repeatable-read, read-only transaction gives counts, boundaries
and points one snapshot. It does not construct strategy metrics or fetch full-detail indicator, trade and lifecycle
streams. The browser limits evidence loading to two requests at a time and verifies the returned experiment and scope
against the saved view's current eligibility before rendering. Full run-detail orchestration remains separate and
retains every supported evidence section, with explicit prefix coverage.

The Console duplicates the consumer-side catalog expectation intentionally. It does not import the producer migration
module from `trader`; this keeps deployment and schema mutation outside API startup.

Superset is an independent database consumer, not an API downstream service. The API does not proxy Superset, create
Superset datasets, or require Superset-specific contract relations for its own startup. Both consumers may read
producer-owned PostgreSQL views independently, with each consumer declaring only the relations it actually needs.

## Health semantics

`/health/live` means only that the HTTP process is responding. `/health/ready` means the configured PostgreSQL database
is reachable and its `console_read` metadata and relation shapes are compatible. Neither endpoint claims broker
connectivity, trading-session health, evidence freshness, broker-account attestation, or production authorization.

Both endpoints return `Cache-Control: no-store`. An incompatible contract blocks startup; loss of compatibility or
database access after startup makes readiness return HTTP 503 while liveness remains HTTP 200.

## First-screen context and contract

`GET /api/context` returns the existing `ConsoleScope` through `routers.context` → `services.ContextService`.
The composition root supplies only the public, immutable scope. This service needs no repository because it returns
configuration, not persisted evidence; database availability continues through the existing health service/repository.
The context remains available after a database outage in an already running process. Startup admission is unchanged:
if the process cannot start, the browser cannot obtain context and must report API unavailability.

The first screen uses the environment (including `synthetic_demo`), optional account display label and binding status,
plus the existing liveness/readiness responses. No account label is invented or required. Readiness failure already has
a typed response with issue codes, so this slice introduces no generic response/problem envelope or domain catalogue.

`trader_console_api.openapi` exports the registered application's schema with fixed non-secret settings and without
running its lifespan. The checked artifact is `contracts/trader-console/openapi.json`; a package contract test rejects
drift. `apps/trader-console` generates TypeScript types from this artifact and consumes them with `openapi-fetch`,
without parallel handwritten models. Its Next.js server rewrites the currently implemented browser resource paths to
the configured API origin. The browser makes independent, cancellable, timeout-bounded requests on load and manual
refresh only.

The dedicated fixture under `examples/console_demo` composes producer-owned core initialization and Console schema
installation outside this package and outside API startup. It owns a separate local PostgreSQL database and volume;
it does not make the API depend on producer or execution packages. Cross-package workflow tests own Docker/process
lifecycle, while browser assertions remain with the app. Neither fixture nor screen qualifies trading readiness.

## Current resource boundary

Backtest definition discovery is exposed through `GET /api/backtests/catalogue`; `POST /api/backtests/preflight`
accepts an exact saved Data scope handoff and returns a normalized, content-fingerprinted definition plus coverage
and field-level issues. The normalized definition retains the saved scope ID, fingerprint, provider/source policy,
manifest and quality references, and evidence state. The service uses the maintained catalogue's explicit strategy
and risk resolvers, including risk manager composition metadata and reason codes, while the separately composed worker owns execution and durable command transitions.

The durable command record extends this boundary through `routers.backtest_executions` →
`services.backtest_executions` → `repositories.backtest_executions`. Submit uses an idempotency key and snapshots the
latest definition revision into `console_app.backtest_executions`; status/list reads are bounded and read-only. Its
explicit installer depends on definition storage, and no worker or producer event write is started by the API.

`trader_console_api.worker.BacktestExecutionWorker` is the separately composed lifecycle seam. It claims queued or
expired unstarted commands, reserves a deterministic run ID, and independently renews its lease every third of the
configured lease duration while the executor runs. This covers retained-source verification, replay preparation,
producer execution and result publication before or between coarse progress callbacks. Timer and callback writes share
a lock and the latest actual counts, so a heartbeat cannot invent cycles or overwrite newer progress. Both use the
existing worker/attempt/unexpired-lease fence. The timer is stopped and awaited before the terminal write; loss or
unavailability of heartbeat authority prevents a successful executor result from becoming completed. The worker records
terminal or explicit reconciliation-required outcomes. The injected `BacktestExecutor` owns core imports,
catalogue resolution and internal-broker enforcement; the API process does not construct that adapter.
After the executor persists the canonical metrics snapshot and completion evidence, an experiment-membership terminal
publication is ancillary. If that separate metadata upsert fails, the worker returns `completed` with an explicit warning
rather than replaying the producer; the durable run result and ownership fence are authoritative, while the membership
projection remains a visible repair item. If the worker terminal receipt itself was lost after the canonical run committed,
a separate evidence verifier may call the repository one-way reconciliation update with the exact run identity and
measured completion counts; SQL checks ambiguous status, scope and deterministic identity and never starts the producer again.
Lease-renewal and terminal-write rejection cannot be reported as success. Once the producer may have written events,
runner or result-persistence failure becomes reconciliation-required rather than an invented clean failure; an expired
reserved run is never replayed by the next worker process.

Approved research experiments use the parallel `trader_console_api.worker.ResearchJobWorker` seam. It claims only
queued `backtest` jobs admitted by the MCP handoff, renews the typed ResearchJob lease while an injected adapter runs
the canonical `BacktestRunner` under a deterministic run ID derived from the job and request digest, and persists produced artifact refs, warnings, partial results, failures, or explicit
reconciliation-required outcomes. `PostgresResearchJobStore` uses `FOR UPDATE SKIP LOCKED` for claims and refuses to
replay an expired lease; its reconciliation pass marks a lost worker terminal without creating a duplicate child run.

`ApprovedExperimentBacktestExecutor` is the research-owned handoff adapter
used by the integrated UJ-08 qualification. It rereads the immutable request,
proposal, and approved protocol through `ResearchArtifactStore`, validates
every digest and authority edge, and delegates only the typed request and
protocol to the canonical `BacktestRunnerResearchProducer` in the worker
composition. That producer rereads the pinned implementation and Data
manifest/quality records, creates passed implementation and strategy/risk/backtest
specifications through the canonical research services, and delegates execution
to `run_backtest_specification`. Specification lineage names actual persisted
artifacts; logical dataset identity is distinct from manifest artifact identity.
The worker's deterministic run ID and progress callback enter that same service,
which revalidates replay bars and suppresses an exact retained-run replay. A bounded injected producer remains a
test seam for denial and partial-path tests only. This keeps worker lease state,
research approval state, and operation-specific runner construction in separate
owners. Before execution, the producer re-reads and validates the qualified
replay-data identity against the event store; the retained run therefore carries
both the qualified digest and the observed replay receipt. Child references are reread before the worker can retain a successful
outcome. A missing successful receipt becomes partial; evidence that cannot be
verified after producer execution requires reconciliation because side effects
may already have occurred.

The completed execution-to-review path keeps that process boundary explicit. The demo/bootstrap owner installs the
core event tables, the producer research-artifact projection, the `console_read` contract, and the three Console
command tables in one fresh database. A worker process reads the immutable definition, translates it into the canonical
core configuration snapshot, runs `BacktestRunner` against the configured PostgreSQL event store, and persists one
typed aggregate metrics snapshot. The standalone `console_read` projections then derive scope identity, assumptions,
performance, fills, warnings, and provenance from the run and its persisted evidence. The API process remains a read
and command boundary: it does not run the worker, migrate schemas, or infer missing producer evidence.

The end-to-end qualification uses a disposable Compose database and separate API, worker, and browser processes. It
replays the same execution idempotency key and restarts the worker to prove one durable run, checks the published review
after completion, and records a human next-decision against canonical artifacts. The same database fixture forces an
expired reserved command and proves a fresh worker marks it reconciliation-required without creating a producer run.
Focused worker tests own partial, failed, ambiguous, and lost-lease outcomes; this fixture does not turn a deterministic local run into a live or
profitability claim.

### How Data and implementation pins reach a command

An inventory row tells a client what it can select. Qualification associates that selection with durable evidence. The saved scope and the admitted implementation give preflight exact inputs to recheck before a definition can be used. Trace each identity separately if the server reports a blocker.

## Human qualification of existing data

`routers.data_qualifications` → `DataQualificationService` → `DataQualificationRepository` owns the explicit command
boundary. Existing resource, health and compatibility slices keep their read-only policy. This command may call the
public Research Data services and persist their canonical artifacts; it neither constructs a broker nor loads data
from a provider. Authentication supplies the exact human namespace, and every receipt query binds that owner plus
the server-configured Console scope.

The router's POST admits normalized request intent through `DataQualificationJobRepository` and returns a durable
qualification identity immediately. `console_app.data_qualification_jobs` holds only bounded public progress, the exact
request and eventual result; it is operational state, not a research artifact. Scope/owner/idempotency uniquely bind
intent. Exact retries return its current state, while changed intent conflicts. The bounded list and status routes read
persisted state without hashing captures. Historical immutable receipts still reopen through the supported receipt read;
status projects their actual completion without manufacturing a command record.

The separately composed `DataQualificationWorker` claims only this scope's qualification commands with
`FOR UPDATE SKIP LOCKED`, an attempt counter and a bounded lease. Its supported `trader-data-qualification-worker`
entrypoint loads the same server-owned calendar configuration as the API. It does not share a queue with backtest or
ResearchJob execution. Their existing lease/worker patterns are reused within the qualification owner; no generic queue
or orchestration framework is introduced. The worker independently renews its lease while source reads and Data
computation proceed. Process loss leaves an expired attempt eligible for bounded reclaim using the same qualification
identity. Exhaustion produces an explicit retained failure.

The repository reads existing rows or verifies a source-aware frozen parent capture under a repeatable evidence
snapshot. It bounds complete source capture size before hashing; materialization and CPU work run outside the event
loop. The service passes the same exact fetched records to public inventory/quality services. Data owns the content
digest, calendar-session coverage, optional explicit equity eligibility and canonical artifact construction. Console
never inserts a synthetic passed report. The captured feed, adjustment, timestamp convention, security mapping,
calendar identity and explicit unqualified action policy survive into the saved scope fingerprint.
A daily capture without an eligibility policy can record an absent calendar. Reopening that scope
compares the same optional calendar identity and verifies the complete parent capture before selecting
the requested bars. A changed calendar or capture makes the evidence stale. Minute captures and
explicit eligibility policies require a retained calendar.

Computation finishes its read snapshot before publication. In a fresh short write transaction,
`DataQualificationJobSession.fence` locks and checks the exact running worker/attempt and unexpired lease. One transaction
then retains canonical Data records/projections, the immutable saved scope, `console_app.data_qualifications` receipt and
completed command result. The parent snapshot and ingestion rows remain untouched. An error rolls back every new
artifact, scope and receipt. Completion is atomic with job status, so a replacement worker never duplicates a committed
scope. An expired obsolete attempt cannot retain its output. Independent heartbeat updates stop before the final
repeatable-read write snapshot to avoid racing that transaction's own ownership row.

A job's `completed` status is separate from its receipt's `qualified`, `blocked` or `stale` assessment. Failed execution
retains an actionable error and no invented Data result. Browser navigation does not affect execution; the early
qualification ID and cheap status/list surface permit recovery after both browser and API restarts. The service's
60-second synchronous operation guard remains on explicit receipt revalidation, not durable submission or computation.

Reopening compares the retained manifest/report to canonical records and recomputes source content identity. For
qualification-owned scopes the normal saved-scope resolver invokes the same check before preflight. Frozen replay
also loads and verifies the entire existing parent capture through the core store; coverage and strategy warmup come
only from it. Within a single preflight call, a fresh `ContextVar` view retains the immutable capture already fully
verified during saved-scope qualification and passes it to coverage. Coverage still matches source, symbols, timeframe
and selection, but avoids a second full capture read/hash. It counts verified completion timestamps and retains a
bounded deque of prior timestamps for warmup. The core runner constructs replay bar objects when execution begins;
preflight does not construct them just to count observations. Interval-start and interval-end counts are checked
against actual core replay in `tests/trader_console_api/services/test_equity_snapshot_replay.py`. The view is discarded in `finally`; a later preflight and
the separate worker reread current retained data. This is request input reuse, not a cache of cross-request truth.
Its prior bars may satisfy an allowlisted strategy's lookback, while only the selected trading window
has the reported Data qualification. Missing history, source drift, corruption or an unavailable capture fail closed.
The worker passes the verified object as `ResolvedBacktest.data_snapshot`; mutable ingestion cannot substitute prices.

This source excerpt shows the atomic evidence-to-scope ordering. Its inputs are already validated Data records;
subsequent scope/receipt failures still roll back the artifact writes in the surrounding transaction.

<!-- verified: source-excerpt ../services/data_qualifications.py -->
```python
            await session.persist_artifacts(store)
            saved = await session.save_scope(SavedDataScopeCreate(
```

`routers.resources` currently exposes a general resource surface rather than a permanently named experiment/comparison
API:

- `GET /api/market-data/datasets` discovers available symbol/timeframe/source slices.
- `GET /api/market-data/bars` returns bounded, ordered OHLCV observations for one asset class and time range.
- `GET /api/market-data/evidence` resolves the exact Data manifest/quality pair through the producer-owned
  `console_read.data_scope_evidence` projection. The service returns artifact identity, coverage, findings, warnings,
  provenance, and producer qualification state without recalculating Data quality.
- `POST/GET /api/data-scopes` and `GET/POST /api/data-scopes/{saved_scope_id}` persist and reopen exact Data scope
  handoffs. `SavedDataScopeService` owns fingerprinting and evidence-state transitions; its repository writes only the
  additive `console_app.saved_data_scopes` table and reads the optional producer-owned
  `console_read.data_scope_evidence` projection. Missing, stale, superseded, or unavailable evidence is explicit and
  never replaced with a broader query.
- `POST /api/data-scope-comparisons` reads two or more saved scopes through
  `DataScopeComparisonRepository` → `DataScopeComparisonService`. It compares every unordered pair only after checking
  exact non-source/window dimensions, retains each scope's independent Data evidence, and reports explicit exclusion
  reasons for mismatches or unavailable evidence. It has no preferred-source, bar-merge, or producer-write behavior.
- `GET /api/experiments` derives groups from `console_read.backtest_runs`. Experiment-linked runs retain their
  published experiment ID; standalone `BacktestRunner` runs appear under the stable `standalone_backtests` group.
  Experiment name, description, and tags are not currently published by the Console contract, so the response reports
  stable IDs and makes metadata availability explicit.
- `GET /api/experiments/{experiment_id}/runs` returns run summaries. `compatible_with_run_id` asks the service to mark
  scope-compatible runs; eligibility is a property of discovery, not a persisted comparison object. A missing reference
  run is an explicit exclusion, not an unfiltered comparison request.
- `GET /api/runs/{run_id}` assembles the run summary, performance, exposure, scope, equity and normalized comparison
  curves, trades, positions, assumptions, warnings, provenance, lifecycle events, typed indicator series, signal
  markers, and evidence coverage from bounded producer projections. Equity, performance and exposure are SQL-derived
  from persisted initial state, fills, fees and market bars; a metrics snapshot is optional.
- `GET /api/runs/{run_id}/risk-decisions` reads the same producer-owned risk projection as a separate bounded page.
  Manager, outcome, cycle, and client-order filters remain parameterized and the route checks run existence so an empty
  trace for a known run stays distinct from an unknown run.
- The run detail also returns `review_evidence`, a fixed projection of the producer-owned Evaluation,
  multiple-testing, and Adversarial/robustness artifacts. The producer view joins only exact run references and exposes
  claim scope, data roles, limitations, blockers, identity, digest, and the retained session/graph/node revision when
  one is published. Statuses are explicit (`complete`, `partial`, `negative`, `missing`, `incompatible`, `stale`, or
  `blocked`); the service never calculates statistics or promotes optimisation output to independent confirmation.

The service boundary filters producer-only columns from the repository's `runs.*` selection before validating the
closed run-summary contract. Standalone runs retain their canonical `run_id`; the stable group label only supplies the
selector context required by the current UI.

No endpoint joins by matching timestamps, table names, or inferred identifiers. All cross-projection joins use the
published `run_id`/`experiment_id` keys. User-authored comparison definitions belong to the API's application schema
and never mutate canonical backtest evidence.

### Explicit maintained implementation admission

A user needs a genuine admitted version before a maintained definition can be saved. `routers.implementation_admissions`
translates authenticated human requests; `services.implementation_admissions` selects the finite server-owned
Bollinger/risk definition and calls Research registration/validation; `repositories.implementation_admissions` owns
one transaction containing canonical artifacts, typed Research projections and the owner/scope idempotency receipt.
Receipt storage has an explicit installer; HTTP startup and discovery perform no DDL or registration. A changed retry
request conflicts, and rollback removes both evidence and receipt when any write fails.

The service's `_admit` in [implementation_admissions.py](../services/implementation_admissions.py) delegates report
production to the canonical validator:

<!-- verified: source-excerpt ../services/implementation_admissions.py -->
```python
    result = validate(implementation_version_id=implementation.implementation_version_id, artifact_store=contextual)
    if "implementation_validation_report" not in result.data:
        raise ValueError(str(result.errors))
    return store
```

Here `contextual` binds the authenticated human as requester and actor, and `implementation` comes entirely from
Research's maintained definition. A blocked validator report remains actual inspectable blocked evidence; it never
becomes a manufactured pass. Successful admission provides the exact source-free lineage for authoring and candidate
comparison, with no invented specification and no experiment approval. The strategy's current generic validator checks
construction and deterministic no-data output, so trading behavior still requires an actual replay.

Research's `maintained` boundary hashes installed Python files in `trader_standard` and `trader` into a stable source
manifest and incorporates it, the adapter source, schema, version and profile into canonical implementation identity.
This deliberately conservative boundary invalidates admission after any core or maintained Python change, including
an indirectly imported dependency. Source paths and bodies stay server-side. Canonical passed-admission reads and
runtime constructors recheck that complete current identity; normal preflight and workers additionally require the
selected exact maintained profile. A stable import name cannot hide changed installed code. Discovery, receipt reopen,
candidate creation and worker execution therefore reject stale or substituted source instead of silently readmitting.

The normal standalone worker performs both canonical reads in a bounded read-only connection off the event loop,
then constructs the catalogue strategy/risk only after equality with retained lineage. Missing evidence or any changed
public report summary prevents producer execution. The normal queue loop remains alive while idle; `--once` exits on
an empty queue. Worker execution still owns its fresh independent replay verification.

Immutable definitions use the same explicit boundary through `routers.backtest_definitions` →
`services.backtest_definitions` → `repositories.backtest_definitions`. The service requires a successful preflight
before a command transaction inserts a Console-owned JSONB revision. The additive `console_app.backtest_definitions`
table is installed and checked by an operator command; startup does not create it. Scope and IDs are supplied by
composition/server storage, fingerprints are unique per scope, and revision writes append rather than update prior
rows. Each JSONB revision includes the complete strategy and risk lineage, so a later review can inspect the exact
admitted source hash and validation blockers that governed submission.

## Registered Python strategies in ordinary named runs

Console reuses canonical Research implementation records and the existing managed `StrategyHost`. Python remains
in the repository/notebook/editor. Authenticated implementation discovery projects the parameter schema, exact lineage,
execution profile and resource bounds without source or import paths. Definitions retain their existing four strategy
fields: a server-derived `registered:{implementation_version_id}` key, fixed `registered-python-1` adapter version,
parameters and canonical lineage. A prefix alone grants no authority; preflight and the worker resolve the exact
version/report/source from canonical storage and require managed execution:

<!-- verified: source-excerpt ../services/registered_strategies.py -->
```python
    if implementation.runtime_requirements["execution_profile"] != "linux_bwrap":
        raise ValueError("Console registered strategies require admitted linux_bwrap isolation")
```

`PooledResearchArtifactLineageResolver.resolve_registered_profile` reads a bounded exact artifact snapshot and
initializes the selected factory through the existing isolated process. It reads actual evaluation scope/lookback
for the configured parameters, then closes that instance without evaluating a strategy decision. Canonical parameter
defaults/schema checks reject invalid or nonfinite values. Existing Data, warmup, risk, budget and immutable-definition
checks still apply. Scope/lookback appear as preflight findings; prediction bindings remain unsupported here.

```mermaid
flowchart LR
    %% Source: src/trader_console_api/services/registered_strategies.py, src/trader_console_api/services/catalogue.py; Scope: admitted registered strategy discovery through named execution
    P[Repository Python and helper bundle] --> A[Existing registration and representative admission]
    A --> D[Source-free exact discovery]
    D --> F[Existing preflight: managed initialization and close]
    F --> C[Existing immutable definition and named command]
    C --> W[Existing leased worker: revalidate and create fresh managed host]
    W --> B[Same core runner and accounting]
    B --> R[Same publication and review]
```

The worker revalidates current canonical admission, constructs a fresh managed strategy using `instantiate_strategy`,
and closes it in `finally`, including producer/publication failure. Existing worker supervision, closed causal inputs,
output validation, risk and accounting remain authoritative. Isolation absence cannot trigger trusted execution.
Maintained strategies retain their installed-source resolver. The checked example uses existing editable tutorial
code through `examples/register_console_strategy.py`; its guarded test is
`tests/trader_console_api/repositories/test_registered_strategy_execution_postgres.py`. That test checks actual CLI
registration, configured managed execution, named publication, restart and forged source/version rejection.
No additional implementation registry, queue, result store or scientific approval is introduced.

### Minimum named-experiment integration

The next Console journey is an exact saved Data scope → a named experiment → configured strategy, risk and costs →
execution → another deliberate run in that experiment → review/comparison. This section records the implementation
delta. Console-owned named metadata and command membership are implemented; worker publication and named browser setup now reuse the existing execution path. An experiment groups a human's
research question. Each definition/run retains its own immutable Data scope, so another run may deliberately change
the symbols, source or window. Incompatible Data or benchmark bases must retain explicit limitations/exclusions;
strategy parameter differences can remain valid comparisons under the existing eligibility rules.

The working pieces already carry almost all execution inputs. `BacktestDefinition` in [contracts.py](../contracts.py)
contains the exact Data handoff, admitted strategy/risk lineage and parameters, initial account state, benchmark,
fees/slippage, fill policy and budgets. `BacktestExecutionSession.submit` in
[backtest_executions.py](../repositories/backtest_executions.py) retains its chosen revision and fingerprint:

<!-- verified: source-excerpt ../repositories/backtest_executions.py -->
```python
            "(scope_id, execution_id, definition_id, definition_revision, definition_fingerprint, "
            "idempotency_key, experiment_id, source_execution_id, status, attempt, processed_cycles, warning_summary) "
```

Those references freeze a command's configuration without copying results. Definitions are currently shared within
the server Console scope, with `UNIQUE (scope_id, fingerprint)`; they have no individual owner or experiment field.
Keep that existing definition identity. Reusing identical settings for a second run must not require another
definition or weakening its uniqueness constraint.

| Journey step | Existing caller and owner | Integration responsibility |
| --- | --- | --- |
| Qualify/reopen Data | `features/market-data/qualification-panel.tsx`, `SavedDataScopeService`, authenticated qualification receipt | Reuse the actual `saved_scope_id` handoff; no new Data object or qualification pipeline. |
| Create/select experiment | Resource `ExperimentSummary` and `ConsoleResourceRepository.list_experiments` currently group published runs only | Console-owned metadata now follows the existing router/service/repository pattern: generated identity, server scope, authenticated owner, name, optional question, creation idempotency and revision-checked metadata edits. Owner-filtered list/detail include empty named experiments. This does not duplicate `public.experiments` configuration/results or require one experiment-wide Data scope. |
| Configure/save | `features/backtest-authoring/backtest-authoring-workspace.tsx`, `PreflightService`, `BacktestDefinitionService` | Carry selected experiment through the page URL and command. Reopen a retained definition to edit its draft; append a preflighted revision when changed. Keep profile admission, costs, Data revalidation and fingerprinting. |
| Submit/retry | `BacktestExecutionSubmit`, `BacktestExecutionService`, `BacktestExecutionSession.submit` | Immutable experiment membership is stored on the existing command/record. Admission resolves the authenticated experiment owner and configured scope, validates saved-scope ownership and exact handoff, and retains the selected definition revision/fingerprint in the existing command transaction. |
| Execute/publish | `BacktestExecutionWorker`, `BacktestDefinitionExecutor`, core `EventStore` | The worker loads retained membership from its claimed command; the executor uses the existing start/finish methods around the same core runner and completion-checked metrics persistence. The canonical `run_id` also identifies producer experiment membership. |
| Reopen/review/compare | Resource run discovery/detail, `ComparisonViewService`, `features/backtest-review` and `features/comparisons` | Request-bound repositories apply the shared metadata owner/scope predicate before aggregates, direct evidence and comparison access. Existing charts, fills, metrics and eligibility remain authoritative; historical standalone reads remain available after explicit metadata installation. Browser naming/navigation is a separate integration. |

The same command optionally retains `source_execution_id` for a deliberate rerun or variation. Admission resolves
that source inside the server scope and authorizes its named experiment owner before retaining the link; public
standalone visibility is not ownership proof. A composite self foreign key preserves the source command identity.
The link does not copy results or create a version graph. Each new command owns its immutable definition pin and
can resolve its source's actual producer run through the existing command record.

Exact configuration reads use the existing definition repository's revision lookup through
`GET /api/backtests/definitions/{definition_id}?revision=N`. New authoring submissions include `definition_revision`,
so rerunning an older source cannot silently select a newer revision of the same definition identity. Existing
callers may omit this optional HTTP pin to select latest on first admission. Retry lookup still precedes revision
resolution and compares supplied revision, source, definition and experiment intent; changing any explicit pin under
the same key conflicts. The new UI always sends its saved revision, reuses an identical source definition after fresh
matching preflight and uses a new key only for an explicit additional submission.

The writable `/api/named-experiments` boundary follows the existing router → service → repository direction.
`NamedExperimentService` obtains `owner` from the authenticated human principal; requests cannot set scope, owner,
identity or timestamps. `console_app.named_experiments` stores generated UUID, owner, name, optional question,
revision, creation key/digest and timestamps. The creation digest preserves the original request after a metadata
edit, so an exact creation retry reopens the same identity without overwriting its current name/question. Metadata
replacement atomically compares `expected_revision`; stale edits conflict. List/get filter owner and server scope
before returning or counting rows. Empty experiments are durable and visible to their owner.

The explicit execution installer installs metadata and adds nullable `experiment_id` to existing command storage,
with a composite foreign key to `(scope_id, experiment_id)`. It preserves every existing command as standalone;
there is no inferred owner or membership backfill. HTTP startup performs no DDL. New named admission resolves the
selected experiment and the definition's exact saved scope in the command transaction using the existing
`SavedDataScopeSession`; both must belong to the authenticated owner. The existing worker remains responsible for
current Data/admission checks. Each command's definition revision/fingerprint and membership remain fixed; ordinary
lease, heartbeat and finish updates do not update membership. A new key can reuse the same definition across named
experiments or repeat it within one experiment. No additional configuration or results hierarchy exists.

Existing execution list/get routes retain local standalone access. Without an authenticated human, named rows are
excluded before pagination and counts, and direct named lookups fail. Authenticated owners see their own named
commands plus existing standalone history. An optional `experiment_id` filter checks ownership and narrows the
existing command list. These commands expose durable membership before a producer run exists; producer-based
`/api/experiments` continues to describe published evidence only.

The existing saved-definition worker now carries the admitted membership through publication and authorized reads.
The API continues to write only Console application state; the worker owns producer writes. Core already has
`public.experiments` and `public.experiment_runs` plus `EventStore.upsert_experiment` and the start/finish methods in
[base.py](../../trader/event_store/base.py). Its current
[read projection](../../trader/event_store/console_read_contract.py) already reads published experiment membership and
places only ungrouped runs in `standalone_backtests`. Reuse this publication path instead of changing accounting,
rebuilding result views or relabelling historical standalone runs. Console metadata remains the authority for human
ownership/name/question; any producer metadata publication uses the same stable ID.

The worker loads the selected named metadata in its existing claim transaction. After current admission and replay
checks, the executor publishes membership **before** invoking core execution, preventing an active named run from
appearing in the historical standalone group. The exact existing `run_id` identifies the experiment-run row too.
On success, existing completion-checked metrics persist before the existing experiment finish method records the
actual completed/partial result. Setup can fail before any producer membership exists. After membership starts,
a known execution failure attempts to record `failed`; interrupted execution or uncertainty about the durable result
requires reconciliation. If only the terminal membership write fails after result persistence, the executor returns the
completed or partial outcome with a warning. Command leases, reservation, heartbeats and terminal writes retain
their existing authority and diagnostics. No approval, Research `backtest_run`, evaluation, account calculation or
second result store is introduced. Console metadata remains the authority for later name/question edits; producer
metadata is a publication-time copy under the same stable identity.

At the HTTP boundary, supplied deployment credentials resolve an optional human owner. Resource/comparison service
instances bind that owner through small repository copies instead of mutating the shared service. The shared
`experiment_visibility` predicate in [named_experiments.py](../repositories/named_experiments.py) denies a protected
identity unless **both** stored scope and owner match. Discovery applies it before counting/pagination; direct run
sections check the same run membership before loading details, charts, trades, risk or comparison evidence. Saved
comparison sessions apply it before any read or write, including saved definitions. A foreign comparison reference
is treated as missing rather than exposing its scope. Missing ownership metadata fails closed with 503 because
producer evidence may outlive application storage; explicit installation restores supported historical reads.

The guarded [publication integration tests](../../../tests/trader_console_api/repositories/test_named_experiment_publication_postgres.py)
cover the intended comparison with direct Core execution, owner and scope checks, restart, metadata loss, source
drift and lease loss. Their shared seed still queries the retired crypto bar table, so fixture setup stops on a
fresh contract 13 database. The [focused executor tests](../../../tests/trader_console_api/services/test_backtest_executor.py)
exercise partial results and publication uncertainty.

```mermaid
flowchart LR
    %% Source: src/trader_console_api/services/named_experiments.py, src/trader_console_api/worker.py; Scope: named experiment membership and worker publication
    S[Saved Data scope] --> D[Immutable definition revision]
    E[Owned named experiment] --> C[Durable execution command]
    D --> C
    C --> W[Existing leased worker and runner]
    W --> P[Existing experiment-run publication]
    P --> R[Existing run review and comparison]
```

The repository resolves an existing scoped command key before looking up the latest definition. It rejects a
changed experiment/definition under the same key and returns the original pinned receipt for an exact retry, even
after a newer definition revision exists. Owner checks precede replay. Deliberate **Run again**
uses a fresh key with the existing definition (or an explicitly revised one), yielding another execution in the same
experiment. The current worker identity function in [worker.py](../worker.py) already gives that distinction:

<!-- verified: source-excerpt ../worker.py -->
```python
    return hashlib.sha256(
        f"console-backtest:{execution_id}:{fingerprint}".encode()
    ).hexdigest()
```

A retry preserves execution/run identity; a new command changes it. Retain existing lease fencing and
`reconciliation_required` behavior after an ambiguous reserved run. The browser currently retains a retry key in
`submissionKey` but disables further submission once an execution exists; add the explicit new-run action and retain
experiment/definition links across reload. Do not turn an interrupted request or polling retry into that action.

Historical reads continue to use the retained revision and recorded assumptions, including definitions that cannot
be executed under today's admission rules. New execution revalidates current Data/source admission; it never rewrites
old evidence or moves an existing run between experiments. Existing public standalone visibility is not ownership
proof for a new named experiment, and the old scope-only definition routes do not establish human authorization.
Apply the existing authenticated-principal dependency and service/repository owner checks to the new boundary.

Focused verification should extend existing definition/execution persistence, router/service and worker suites:
two named experiments survive restart; unauthorized/cross-scope reads and commands fail; metadata revision conflicts
are explicit; exact retry after a newer definition still returns the old command; changed input under one key conflicts; a new
key produces a second run in the same experiment; differing Data scopes stay independently pinned and excluded when
incompatible. The final browser path must reopen both runs and a saved comparison using real published evidence.
Install/reinstall checks must preserve existing producer rows and standalone review; generated OpenAPI/frontend
contracts change with the HTTP fields. No additional execution framework is needed.

### What survives submission, interruption and reopening

Once the HTTP transaction commits, the command can outlive both the browser and the API process. Inspect the execution boundary, its lease and the terminal publication before following any proposed recovery. A missing observation, an expired claim and a published terminal run represent different states.

## Execution consolidation design

The resolved execution boundary and shared worker loop are implemented. Both operational entrypoints use these owners; complete journey and programme qualification exercise the shared path. The existing two entry modes remain supported. The goal is one implementation of shared execution and worker rules, with admission
and evidence ownership still explicit.

| Stage | Saved backtest | Approved research | Canonical owner |
| --- | --- | --- | --- |
| Admission | Scoped immutable definition, allowlisted profile lineage and preflight | Human approval, pinned request/protocol/code/environment and Data hashes | Existing distinct Console and Research admission services |
| Implementation resolution | Maintained catalogue and its parameter validation | Admitted source loader, risk pipeline and prediction bindings | Existing Standard catalogue and Research implementation services; these are different authorities |
| Runtime normalization | Definition scope, cash/positions, cost mapping | Validated specification scope, cash/positions, cost mapping and retained snapshot | Both adapters produce one core resolved execution request |
| Invocation | Resolved core request from maintained definition | Resolved core request from validated specification | Core synchronous execution function; one Console async progress bridge |
| Evidence | Core metrics snapshot and scoped command receipt | Canonical backtest_run with exact specification, Data and implementation lineage | Existing evidence owners; no synthetic protocol for a saved definition |
| Claim/terminal lifecycle | Async scoped SQL, retry unreserved work, reserve run identity | Typed job store, unique lease token, no automatic retry of expired jobs | One Console backtest worker loop over two narrow persistence adapters |

### Resolved execution boundary

Core `trader.backtest.invocation.ResolvedBacktest` owns the frozen resolved execution request containing core `BacktestSpec`, constructed
`Strategy`/`RiskManager`, symbols/asset class, initial portfolio, assumptions, run ID, config snapshot and optional
retained data/account/execution policies already supported by `BacktestRunner`. It contains no Console definition,
Research artifact or catalogue dependency. `execute_resolved_backtest` constructs and invokes the runner, wrapping only failures after execution begins as
`BacktestExecutionInterrupted`.
Adapters must pass exact resolved inputs rather than reinterpreting a request in the engine. Do not introduce a
second strategy registry or a general workflow framework.

Console retains definition-to-core translation and its allowlist checks; Research retains specification validation,
source loading, source-hash revalidation and exact retained-run lookup before execution. Shared cost semantics use
core `build_backtest_assumptions`; Console only maps its flattened HTTP fields. Research model bindings
and core equity policies remain explicit values; unsupported authoring inputs must fail rather than silently drop
policies. This does not expose every E1–E8 policy in Console or complete the scientific experiments.

Core runtime event writing is unchanged. Saved-definition metrics persistence remains with its adapter; Research
artifact writing remains with its service. Neither receipt is success until its required evidence can be reread.
Once execution begins, an absent trustworthy result or failed durable write is ambiguous. Preserve public outcome
vocabularies through explicit mappings (completed/succeeded, partial, failed, reconciliation-required), not aliases.

### Durable lifecycle and fencing

Keep both physical stores. Console definitions/revisions, scope-bound idempotency and progress are not Research
approval/job artifacts; merging their tables would add migration risk without removing a shared domain invariant.
The common backtest loop owns claim → prepare/reserve → execute with heartbeat → classify outcome → finish, including
rejected heartbeat/finish handling. Adapters own transaction boundaries, exact IDs, authority checks, evidence mapping
and the intentional retry distinction. Remove the duplicated try/except/terminal orchestration from the two workers
and duplicated synchronous-to-async progress callbacks from the producers. Paper and agent-session workers are outside
this consolidation.

A claim must fence every reservation, renewal and finish by its current generation and unexpired deadline. Research checks a unique lease ID and expiry. Console now additionally fences reservation, heartbeat and finish
by claim generation and the database clock, correcting its former worker-ID-only predicate.
Console uses its existing monotonic `attempt` as the generation, together with scope, execution ID, worker ID and
`lease_expires_at > clock_timestamp()`. This needs no new column or historical-row rewrite. Research retains its
unique lease token and deadline. Old workers must be stopped before deploying changed internal repository signatures;
there is no supported mixed-worker version window or fallback signature. Existing definitions and terminal results
remain readable. Expired reserved Console work and all expired Research work require reconciliation; only expired
unreserved Console claims can retry within the existing attempt limit. A lost terminal write is never success.

### Exact retirement and verification

Direct runner construction has been removed from `backtest_executor.py` and Research `experiments/backtests/execution.py`.
Console `_core_assumptions` and both inline progress bridge bodies are removed; `execution_progress.thread_progress_sink`
is shared. `worker._run_backtest_once` owns the common execution/exception/terminal sequence. Each worker prepares
a narrow work item with its own claim, authority, heartbeat and outcome mapping.
Retain the narrowly named admission adapters and the two stores; their differing lineage and persistence contracts
are useful capabilities. Keep deterministic run-ID prefixes and existing API resource identities unchanged. Rewrite
entrypoint wiring and current-state docs in the same cutover; do not leave old executable copies behind.

Acceptance must compare equivalent admitted saved/research inputs through actual producers: fills, fees, positions,
cash, terminal NAV, window/initial-state identity and partial outcomes. Extend real PostgreSQL coverage for concurrent
claims, same worker ID reused across generations, expired reserve/renew/finish, process loss after reservation,
rejected final writes, duplicate idempotency keys and fresh-process review. Existing recording-connection worker tests
cannot prove these properties. Research denial cases must retain missing approval, stale source, wrong scope and
code/environment rejection.

Use `tests/cross_package/workflows/test_candidate_execution_worker.py`, the guarded ResearchJob store suite, and
new Console PostgreSQL lease contracts alongside worker/producer unit tests. Complete the real browser journeys in
`apps/trader-console/tests/e2e/maintained-backtest.spec.ts` and `manual-research.spec.ts` with actual workers and retained
results. Finish with E1–E8 extension campaigns, independent account oracles, package boundaries, generated contracts,
documentation and relevant installation checks. Tests based on seeded outcomes or fake executors remain unit checks,
not cutover acceptance.

## Runtime diagnostic boundaries

`diagnostics` adapts the distribution-level `trader_logging` contract without importing core execution, Research,
Agents or persistence. `request_diagnostics.RequestDiagnostics` is a pure ASGI observer composed by `create_app`.
It allocates request identities, observes terminal response status, and projects only registered route templates.
It never reads bodies or authentication data. The supported Uvicorn entrypoint disables access duplication and
uses a safe residual server-error handler; arbitrary framework messages/tracebacks are never forwarded.

Application services publish request-to-job links after command transactions exit. The shared backtest worker
loop scopes claim/job/run identities around execution, while authority-specific adapters observe successful
renewals and terminal receipts after persistence. Agent-session command workers use the same envelope while
retaining their existing authority and lifecycle. No stored schema, response job model, lease fencing, heartbeat
cadence, retry policy or progress owner changes. The HTTP response gains only a server-generated request ID header
and a static JSON error for unhandled pre-response failures.

The execution adapters pass the scoped sink into core and Research producers. `asyncio.to_thread` carries context
to the producer, and the existing progress bridge carries it back to the owning loop. Per-claim monotonic budgets
throttle diagnostic INFO only; failure/terminal events and authoritative progress writes are not throttled. A
cancelled awaiting task does not establish that its thread stopped, so diagnostics preserve that ambiguity rather
than manufacturing a durable cancellation outcome.

### Bounded complete-run review

The individual review separates summary/ancillary evidence, chart exploration and exact fill pages. This lets the
Product Owner inspect the end of a large experiment without transferring every retained event or rendering thousands
of table rows. Stock study child runs use the same review contract as standalone equity runs.

```mermaid
flowchart LR
    %% Source: src/trader_console_api/routers/resources.py, src/trader_console_api/repositories/resources.py; Scope: bounded whole-run chart and exact fills
    Browser[Run review and comparison] --> Routes[Resource routes]
    Routes --> Service[ResourceService]
    Service --> Repository[ConsoleResourceRepository]
    Repository --> Snapshot[Repeatable read / read only]
    Snapshot --> Chart[Original-point chart reduction]
    Snapshot --> Trades[Exact fill count and page]
    Chart --> Views[Producer console_read views]
    Trades --> Views
```

`GET /api/runs/{run_id}/chart` validates inclusive, offset-aware time bounds and a 100–5,000 point display budget.
The repository admits the canonical run, then `repositories.run_review.read_run_chart` reads published equity and
comparison curves into narrow, run-filtered materialized sources. The join uses `(run_id, point_index)`, preserving
same-clock observations. A materialized full join followed by an equity-domain filter prevents underestimated
producer set-returning-function cardinalities from selecting a quadratic nested loop. Comparison-only rows cannot
extend the equity domain. No raw runtime table or strategy executor enters the API.

The [ConsoleResourceRepository.get_run_chart](../repositories/resources.py) method passes its existing snapshot
and display budget to the bounded selector:

<!-- verified: source-excerpt ../repositories/resources.py -->
```python
            return await read_run_chart(
                connection, run_id=run_id, start=start, end=end, max_points=max_points,
            )
```

Source comparison values already use the full-run normalization base and running peak. Time filtering occurs after
those producer values and per-series null-segment counters exist. For an oversized range, ordinal buckets retain
first/last observations plus minimum/maximum observations of all six chart series. With at most
`floor(max_points / 14)` buckets, deduplicated original rows cannot exceed the budget. Small ranges return every row.
Exact source/range counts, boundary identities and extrema are aggregated before reduction, including empty ranges.
This is deterministic overview selection, not averaging, interpolation or accounting recomputation.

Segment counters make missing evidence visible even when intervening null-value or missing-timestamp rows are omitted by reduction. A renderer
breaks a line whenever that series' counter changes, uses timestamps for horizontal coordinates, and retains duplicate
timestamps in source-index order. Comparison series use their own observation arrays, so different selected times do
not create artificial nulls. Zero is a real value. Missing scope leaves normalized/drawdown series unavailable while
raw equity can still be shown.

`GET /api/runs/{run_id}/trades` admits the run and reads an independent exact count plus one ordered 1–100-row page
in the same repeatable snapshot. It preserves producer rows and indices, including tied timestamps. The producer's
source-fill-ID tie-break makes repeated completed-run pages stable. Offset beyond the last fill returns an empty page
with its real total. The frontend defaults to 50 rows and exposes direct first/last navigation. Responses are snapshot
consistent; pages across separate requests are stable for completed immutable runs, while active-run refreshes may
change membership. No cross-request snapshot or export is claimed.

Ancillary detail arrays retain their supported shape and add `section_coverage`. One extra row determines `has_more`;
`source_total` is exact for complete sections and null for truncated prefixes. This avoids reconstructing all retained
indicator/lifecycle rows merely to count them. The UI requests 100 ancillary rows and labels coverage independently
of chart/fill totals. Unknown run IDs are 404, invalid bounds are 422, and database failures remain uncached 503s.
Timeouts do not become empty successful charts. The chart selector disables PostgreSQL expression JIT only inside
its caller's explicit transaction: compiling the many nested producer/selection expressions costs more than the
narrow observation scans. `SET LOCAL` restores the pooled connection's prior setting on commit or rollback; it does
not alter global settings, the statement budget or working memory. Guarded PostgreSQL tests check restoration after
the read. Refresh cancels stale browser reads; no retained account state or execution setting changes. Stopping the API releases its pool; selection leaves no new persisted product state.

The guarded PostgreSQL review tests cover 41,004-point equity child evidence, exact boundaries/extrema, null and
short benchmarks, equal timestamps, empty/ranged reads and complete fill paging. Producer ordering tests exercise
tied direct fills. Transport and frontend tests cover admission, bounded requests, rendering and controls; actual
retained-run API/browser qualification remains separate from those engineering fixtures.

### Saved comparison definitions

`routers.comparison_views` → `services.ComparisonViewService` → `repositories.ComparisonViewRepository` owns
preview, create, list, load and revision-checked replacement of named view definitions within one experiment.
The required storage gap is user intent: the producer has runs and evidence, but no name, ordered selection, reference
run or display preferences for a user's saved view. One API-owned `console_app.comparison_views` table stores those
fields, definition version 1, timestamps and a revision. Its compound key binds scope, experiment and generated UUID.
Scope is supplied only by application composition; users of the same local scope share definitions.

The definition holds up to 20 unique run IDs, an explicit reference among them, and allowlisted metric and series keys.
Empty selections require a null reference. Preview and load evaluate current `console_read` evidence; response-only
eligible IDs and exclusions are never saved. A missing fingerprint, missing projection or mismatched fingerprint
excludes a run. Zero and one eligible runs are valid draft states; two or more allow comparison. Saving requires the
experiment and every selected run to exist in that experiment, but allows excluded selections to remain inspectable.
Loading a saved definition preserves IDs even if evidence was subsequently removed.

Only create and replace use `ConsoleDatabase.command_transaction()`: a bounded repeatable-read write transaction.
Validation and the single definition write share that transaction. Other queries retain enforced read-only transactions.
The adapter writes only `console_app.comparison_views`, and uses parameter values for all client content. POST creates
a new UUID each time (not retry-idempotent); PUT requires `expected_revision`, increments it atomically, and returns
409 on stale edits or serialization conflicts. No calculation, evidence copy, compatibility verdict or execution command
is stored. Names need not be unique. List pages return definitions only; detail/preview returns current eligibility.

`python -m trader_console_api.repositories.comparison_schema install` explicitly installs and validates the application
table using the configured DSN; `status` checks its shape without writes. Startup and requests never install it.
Missing or incompatible storage gives comparison routes an actionable 503 while evidence/readiness routes retain their
existing contract. Named experiment comparisons require the exact authenticated owner and configured scope;
historical standalone producer groups retain their local read policy. Database grants remain bounded to the required
read projections and Console-owned metadata commands, with no producer-evidence writes or DDL through request paths.

Maintained producer runs publish their canonical review-scope fingerprint. Historical runs without one remain
excluded with `missing_scope_fingerprint`; saving a view cannot invent provenance. Strategy parameter fingerprints
remain separate from scope, so same-basis parameter variations compare. The scope intentionally includes all loaded
bars, including lookback history, and accounting assumptions. A period change may therefore change the canonical
scope; the Console preserves that exclusion rather than rewriting the fingerprint.

The existing comparison evidence read also projects the optional original `BacktestDefinitionRevision`. After run
visibility admission, `ConsoleResourceRepository._comparison_configuration` requires a named execution in the exact
configured scope/experiment owned by the authenticated human. It joins the command's immutable definition ID,
revision and fingerprint, using the definition repository's existing row normalization. Missing or historical
bindings stay null. Configuration is response-only: no duplicate persisted settings or second comparison store.
The frontend shows explicit changed fields for all inspected selected runs, including exclusions, and admits only
server-eligible evidence to metrics/curves. This display cannot override scientific comparability.

```mermaid
flowchart LR
    %% Source: src/trader_console_api/services/comparison_views.py, apps/trader-console/src/features/comparisons; Scope: live comparison eligibility and selected definition settings
    A[Experiment and saved view URL] --> B[Existing live eligibility]
    B --> C[Bounded selected-run evidence reads]
    C --> D[Exact owner-bound definition revision]
    D --> E[Visible changed settings]
    C --> F[Eligible metrics and curves only]
```

Saving or choosing a view updates its experiment/view URL; reload uses the same saved definition and current
eligibility. No producer data, metric calculation or verdict is copied into that view. The guarded actual-worker
variation test demonstrates same-basis parameter comparison, cost-basis exclusion and original revision recovery.

## Ordinary observation persistence

Human observations use the existing execution membership boundary rather than the governed scientific decision
pipeline. [`run_observations.py`](../repositories/run_observations.py) resolves one command by exact configured scope
and execution ID (or by its actual producer run ID), then reuses `BacktestExecutionSession.authorize_experiment` to
require the authenticated named owner. Historical producer-only groups confer no note-write authority.

```mermaid
flowchart LR
    %% Source: src/trader_console_api/services/run_observations.py, src/trader_console_api/repositories/run_observations.py; Scope: owner-authorised observation on an exact published execution
    A[Authenticated human observation] --> B[Resolve exact named command]
    B --> C[Validate owner and experiment in same transaction]
    C --> D[Lock command and compare displayed run identity]
    D --> E[Append or replay ordinary observation]
    E --> F[Reopen notes with actual command outcome]
```

The router accepts prose, an idempotency key and the displayed nullable run identity. The service derives the owner
through the existing `experiment_owner` boundary; the repository owns the single transaction. A write takes a shared
row lock before resolving command state and rejects stale `expected_run_id`. It stores only prose, optional next
action, authenticated owner and exact command/experiment/run identity, plus note identity, time and retry fingerprint.
Configuration, results, approval and scientific status are not duplicated. An exact retry returns the existing note;
changed text conflicts. Reads are bounded and read-only. Failures roll back; missing/incompatible additive storage
returns explicit unavailable state rather than creating tables.

`console_app.run_observations` references the existing named experiment and execution keys. An explicit installer
owns its additive schema. Observations are append-only, so failure notes written before any run exists retain null
run identity after later command progress. Neither storing nor reopening prose changes execution outcome, produces
an independent assessment, or grants scientific/broker authority. Existing governed decision routes retain their
own canonical evidence requirements.

### Workflow availability and command controls

`WorkflowReadinessRepository` reads the existing schema installers' column definitions and current scoped execution
leases. `HealthService.workflows` returns these observations at `/health/workflows`; it does not change startup's
core schema admission or create a capability registry. A missing optional table produces a specific unavailable
entry, while queue observations distinguish current work, expired leases and waiting commands. The browser's
`WorkflowGate` disables only its enclosed command controls when a required storage check is absent or failed.

<!-- verified: source-excerpt ../repositories/workflow_readiness.py -->
```python
                rows = await (await connection.execute(module.CATALOG_SQL)).fetchall()
                compatible = dict(rows) == module.COLUMNS
```

The equality checks the installed shape against the same owner contract used by the explicit installer. Successful
inspection grants no strategy, protocol or broker authority. Worker evidence is narrower: a live execution lease
shows current activity; no live lease leaves an idle worker unobserved. Queue submission is therefore presented as
queueing, with the existing worker command as the remedy for work that remains queued.

### Contract map

The current resource mapping is deliberately field-oriented:

| Resource | Producer projection | Identity and joins | Nullable/preserve rules | Ordering and bounds |
| --- | --- | --- | --- | --- |
| Dataset/bar | `stock_bars` | `(symbol, timeframe, ts, source)`; no run join | OHLCV, volume, trade count, VWAP, source and ingestion timestamp are returned as published, including nulls | Dataset pages are grouped; bars are `ts ASC`, `limit` 1–50,000 with offset |
| Experiment | `backtest_runs` grouped by `experiment_id` | `experiment_id` groups experiment-linked runs; standalone runs use `standalone_backtests` | `status` values are preserved as an array; metadata availability is explicitly false | Latest `created_at` first, then ID; paged |
| Run | `backtest_runs` plus `backtest_scope` | `experiment_run_id`, `experiment_id`, and canonical `run_id`; scope joins only on `run_id` | Failed, partial and zero-evidence runs remain rows; optional fields remain null | Latest `created_at` first; paged |
| Run evidence | `backtest_performance`, `backtest_comparison_runs`, `backtest_exposure`, `backtest_equity_curve`, `backtest_comparison_curves`, `backtest_trades`, `backtest_positions`, `backtest_assumptions`, `backtest_warnings`, `backtest_provenance`, `backtest_evidence_coverage`, lifecycle views, `indicator_series`, `signal_markers`, `risk_composition`, `risk_summary`, and `risk_decisions` | Every section is selected by canonical `run_id` and retains producer IDs; risk rows retain manager order and composition fingerprint; marker timestamps join recorded cycle IDs; equity joins initial state, fills, fees and bars | Empty sections are empty arrays; scope, benchmark and unsupported accounting fields remain null; legacy risk evidence is explicitly unavailable; optional metrics snapshots are not required; no indicator is recomputed | Run detail sections use `section_limit` 1–5000; risk decisions also expose limit/offset pagination and manager/outcome/cycle/order filters |

Representative producer-side queries are:

```sql
SELECT symbol, timeframe, ts, open, high, low, close, volume, trade_count, vwap, source
FROM console_read.stock_bars
WHERE symbol = $1 AND timeframe = $2 AND ts >= $3 AND ts <= $4
ORDER BY ts ASC
LIMIT $5 OFFSET $6;

SELECT runs.run_id, runs.experiment_id, scope.scope_fingerprint,
       performance.strategy_total_return
FROM console_read.backtest_runs AS runs
LEFT JOIN console_read.backtest_scope AS scope ON scope.run_id = runs.run_id
LEFT JOIN console_read.backtest_performance AS performance ON performance.run_id = runs.run_id
WHERE runs.experiment_id = $1;
```

These examples describe the approved join keys; the repository uses Psycopg `%s` parameters and allowlisted relation
names. Pagination metadata is calculated with a window count and never exposed as a client SQL primitive. The API does
not query `public.experiments` directly because experiment metadata is not currently part of the published Console
contract; exposing names/tags is an explicit producer-contract gap for later work.

Blocked-evidence commands use the same transaction and immutable projection. The adapter preloads the exact terminal
outcome, objective, protocol, Data/quality and implementation chain and applies the research-owned blocked validator.
It never treats client-supplied hashes as proof: every payload is reloaded and compared. Missing reviews remain
unassessed; optional sessions require explicit canonical linkage. No graph digest is invented for a blocked outcome
without a retained graph. The genuine review-record path and its session/revision checks remain supported.

### Where a human or external runtime takes responsibility

A read model can display another owner's result. Changing paper state, recording a scientific decision or resuming an agent session requires a command with its own authority. The following boundaries identify the principal, the persisted evidence and the process allowed to act.

## Paper operations read model

`routers.paper_runtime` → `services.paper_runtime` → `repositories.paper_runtime` maps the producer-owned
`console_read` session, bars, positions, orders, fills, and risk-decision projections into one bounded read-only
response. Every subsection carries a `RuntimeEvidence` qualifier and an observation timestamp. The service filters
freshness to the published session scope when one exists and never treats API readiness, configured account labels, or
visible rows as proof of broker identity. Reconciliation attempts and halt state remain explicit `unavailable` until
the producer publishes those projections; the API does not query raw runtime tables or infer them from health.

The route is `GET /api/paper/runtime` and uses the same enforced `READ ONLY` transaction as other Console resources.
Its response is safe to render during partial startup, stale feed, missing session, empty portfolio, bounded fill
history, and database outage cases.

## Paper operator command boundary

`routers.paper_operator_commands` → `services.paper_operator_commands` → `repositories.paper_operator_commands`
owns the separate mutation boundary for paper operation. `POST /api/paper/commands` accepts only a typed command,
an approved immutable `admission_id`, an idempotency key, and an optional human reason. The server binds the request
to its configured paper scope; it never accepts a client scope, account, broker, or database override. Every command
is checked against the projected human paper admission, including approval, expiry, revocation, paper environment,
and any supplied scope/account identity, before it is written to the explicit `paper_operator_commands` ledger.

The request ledger is an audited queue. Duplicate idempotency keys replay the original receipt, while material
replays are rejected. The core runtime consumes queued receipts at safe loop boundaries and applies `start`, `pause`,
`stop`, `set_halt`, `clear_halt`, and `reconcile` through existing runtime primitives. A failed broker reconciliation
is recorded as `ambiguous`; the API never guesses broker state. `GET /api/paper/commands` and
`GET /api/paper/commands/{command_id}` expose bounded receipts for an authenticated human operator. Missing
authentication, agent/MCP principals, missing storage, stale admissions, and scope mismatches fail closed.

Install the additive command ledger explicitly with:

<!-- verified: integration:console tests/trader_console_api/repositories/test_paper_operator_commands_schema.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  uv run python -m trader_console_api.repositories.paper_operator_commands_schema install
```

The Console never constructs a broker and no MCP or research tool is registered for these commands. The browser
paper-operations workspace provides admission/reason inputs and renders the queued or terminal receipt; it does not
claim that a queued command has already changed runtime state.

## Agent session workspace boundary

`routers.agent_sessions` → `services.AgentSessionService` → `repositories.AgentSessionRepository` exposes the
human-facing projection of one model-backed research session. The repository reads the research-owned
`research_agent_sessions` and `research_agent_decision_receipts` projections and never reads LangGraph checkpoint blobs
or model-provider messages. The service converts the canonical session payload and accepted public receipts into a
closed `AgentSessionProjection`: identity, objective, allowlisted Data scope facts, budget ceilings and use, specialist
progress, exact evidence references, public transition summaries, pending operator input, and terminal decision lineage.
The service verifies the session row against its payload and pins each decision receipt to the same session, admitted
program, and model profile before projecting it. Unknown lifecycle states fail closed. Only coordinator terminal
receipts can close the session; a specialist's terminal branch is still specialist progress.

The projection is deliberately lossy. Prompts, completions, hidden reasoning, raw tool payloads, credentials, source
code, and arbitrary receipt metadata have no response fields and are dropped at the repository/service boundary.
Missing or incompatible producer projections fail closed with `agent_session_storage_unavailable`; the Console never
invents agenda, checkpoint, or completion state from a missing row. The event list is a public decision trajectory,
not a replacement for retained observability evidence.

Each delegation also carries a typed specialist outcome (`running`, `complete`, `partial`, `failed`, `blocked`,
`stale`, or `unavailable`) and, when a receipt identifies an attempt, a bounded handoff containing its owner, digest,
blockers, and artifact references. References include an optional positive revision and an explicit availability state
(`available`, `stale`, `missing`, `unavailable`, or `incompatible`). The browser renders these fields per branch so a
human can distinguish concurrent progress from a failed or stale handoff and can inspect the exact URI, revision, and
source hash that was retained. Missing revision evidence remains visible as unavailable rather than being inferred.

`POST /api/agent-sessions/{session_id}/commands` records an explicit human command intent (`inspect`, `interrupt`,
`resume`, or `cancel`) in `console_app.agent_session_commands`. The endpoint requires an authenticated human principal
who owns the immutable session; agents and MCP identities are rejected. Commands are append-only and idempotent by
scope plus key. A separately composed agent runtime consumes these intents and applies its own checkpoint-backed
`resume`/`cancel` authority; the Console neither invokes LangGraph nor grants model/tool authority. `GET` routes expose
the projection and bounded command receipts with `no-store` headers.
The projected `available_commands` is the service's admission policy for `POST`, so the browser and API use the same
state decision. Without an inspected public runtime state only `inspect` is admitted. Running states admit pause and
cancel; a pending operator boundary admits resume and cancel; blocked and terminal states admit inspect only. The
runtime revalidates the checkpoint when applying an admitted intent, covering state changes after the Console read.

An approved specialist continuation binds the operator’s selected result ID to the command receipt.
The owner can retry the identical command and retrieve its recorded status after another question appears.
A new command must match the current question. The worker forwards the selected ID unchanged. Reapply the command
table installer to add the nullable `result_request_id` column. Existing rows retain their original content.
An older command without an ID cannot select a specialist result from a later review.

Install the Console command and public-state tables explicitly after the research artifact store has installed its
producer projections:

<!-- verified: integration:console tests/trader_console_api/repositories/test_agent_sessions_schema.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  uv run python -m trader_console_api.repositories.agent_sessions_schema install
```

The browser workspace at `/agents/{session_id}` renders these typed summaries and asks for a reason or bounded answer
when an interrupt is pending. A separate `trader-agent-session-worker` process claims each intent with a lease, loads
the exact `ResearchSession`, calls the agent-owned runtime command boundary, and stores a fresh `agent_public_state`
snapshot. It marks a lost runtime response `ambiguous` and never replays an accepted side effect automatically. The
Console still labels a queued receipt as an intent until the worker records `completed`.

The agent runtime also acquires process ownership for the whole session invocation. This is separate from the
Console command lease: a concurrent remote lifecycle command fails busy instead of racing checkpoint advancement.
The checkpoint writer's PostgreSQL connection holds its non-expiring advisory lock and performs its checkpoint SQL;
backend loss fences further writes and MCP admission. Inspect and reconcile an ambiguous command before recovery;
renewing a Console lease does not restore an obsolete runtime writer.

## IAM extension points

### Human research intent and prospective decisions

`routers.hypothesis_briefs` → `services.HypothesisBriefService` →
`repositories.HypothesisBriefRepository` adapts the canonical Research `HypothesisBrief` service. The request cannot
choose its actor or owner: both come from the authenticated human principal. A repeatable-read command transaction
checks the current brief stream, loads the exact canonical history, invokes Research validation, and atomically persists the
canonical artifact and `console_app.hypothesis_brief_revisions` ownership/digest binding. The explicit installer creates
only that Console binding; Research storage is a prerequisite and startup never migrates either schema. Old exact
revision retries are stable, changed retries conflict, and append operations must extend the current revision.
Unique revision identities reject concurrent conflicting writes without retaining a partial artifact.
Reads require the configured scope and owner and revalidate the canonical payload, producer, metadata and retained
digest. An existing Research artifact without a Console ownership binding cannot be silently adopted.

`routers.strategy_candidates` → `services.StrategyCandidateService` →
`repositories.StrategyCandidateRepository` reopens exact candidate evidence through Research's canonical resolver.
Ownership comes from the pinned hypothesis brief. Passed specification and implementation validators recheck the
source hashes and admission chain; the projection exposes inspectable identities and parameters, never arbitrary
source execution. The candidate's content identity and every referenced payload must remain valid. Prediction-bound
implementations need their configured canonical readers; absent readers are blockers rather than an admission bypass.

`routers.protocol_reviews` → `services.ProtocolReviewService` → `repositories.ProtocolReviewRepository` separates
prospective human approval from execution. Reads pin the proposal and design digest, validate its input references
and optional canonical session, and expose prospective settings without expanding protected evidence. The exact
human owner may approve, deny or request revision with an idempotency key and rationale. Canonical Research approval
semantics produce an approved or blocked protocol; the same transaction persists it with the immutable
`console_app.protocol_decisions` receipt. A revision request grants no approval and requires a new proposal and human
decision. Replays verify both the decision and retained protocol. The approval routes create no ResearchJob and start no worker.
The ledger's explicit installer is separate from Research schema installation and API startup.

Candidate authoring adds `CandidateAuthoringRepository` to the candidate service. Its transaction-local snapshot
feeds canonical comparison, specification validation and candidate creation; only validated staged artifacts and their
projections commit. An immutable `console_app.candidate_comparisons` binding records scope, human and complete input
hash. Exact Data and admission refs are re-read at comparison, creation and proposal boundaries. Saved producer
statuses are normalized to saved-scope qualification states at the repository boundary.

`HumanProtocolProposalService` composes `HumanProtocolProposalRepository` over the same scope-owned candidate
repository. The Research `experiments.human_proposals` service preserves the authenticated human actor and derives
accepted intent and candidate parameters. It uses canonical governance design/pin helpers without impersonating an
Experiment Design Agent or relaxing that agent entry point. The Console idempotency binding and canonical objective/
unapproved proposal commit together. Approval remains the independent decision-ledger command above.

`CandidateExecutionService` and `CandidateExecutionRepository` adapt the existing canonical approved-experiment job
handoff. They bind the owner, candidate, proposal, approved protocol and trusted deployment pins in one admission
transaction. Scope/owner receipt reads inspect the existing ResearchJob lifecycle. The separately composed
`ApprovedExperimentBacktestExecutor` requires matching code/environment pins for human jobs and rechecks the exact
candidate/protocol/implementation/Data seam before calling the real backtest producer. The maintained `research_worker_entrypoint` composes that worker separately; API startup never launches it. A successful
manual run publishes a canonical one-step workflow and an honest blocked scientific outcome through Research-owned
services, retaining the real human provenance. The existing decision-basis adapter consumes this output for reject/refine
with `not_assessed` science. Failed execution supplies no positive review. No client-selected source, deployment identity or synthetic scientific review enters this path.

Local development supplies `TRADER_CONSOLE_DATABASE_URL`. The app factory accepts a pool factory so deployment
composition can resolve database credentials without changing repositories. Separately, its `AuthenticationProvider`
resolves the Trader principal for the human and operator routes; public resource/context/health routes keep their
local-development behavior.

The normal entrypoint and app factory compose `LocalBasicAuthenticationProvider` when complete local-auth settings
are supplied. `LocalAuthenticationSettings` normalizes the exact human principal, secret, scope and loopback API/browser
origins at startup. The scope must match the server scope, and the CLI also verifies its actual bind host/port.
The provider verifies the exact Host, any browser Origin and fetch metadata before constant-time credential comparison.
Forwarded headers never confer identity or scope. A successful request yields only `TraderPrincipal`; existing
services remain responsible for human namespace, resource owner, scope and operation authority.

Connection requests a non-prompting `/api/authentication` status. Its explicit sign-in navigation challenges with
HTTP Basic at an `/api/` credential path and redirects to Connection after verification. Chromium retains the credential
for subsequent same-origin API requests and reloads. The frontend proxy forwards those browser credentials and never
inserts a server secret. The private credential generator creates a mode-0600 file exclusively; loading the same file
preserves identity across API restarts. No user table, session database or model/broker authority is created.
See the [usage reference](usage.md#supported-local-human-authentication) for setup, revocation, the browser-cache
sign-out limitation and the boundaries that still prevent remote deployment claims.

## Human next-decision boundary

The reviewed-run decision path is composed as `routers.next_research_decisions` →
`services.NextResearchDecisionService` → `repositories.NextResearchDecisionRepository`. The Console service accepts
only a human/operator principal for writes, converts the request into the research-owned `NextResearchDecision` value,
and asks the repository to resolve every canonical reference in the same repeatable-read command transaction. The route
run ID must match the cited `backtest_run`; the run's published scope fingerprint is compared with the cited Data
artifact, and review artifacts must be available and belong to that run. Missing, stale, cross-run, or incompatible
evidence produces a typed blocker before either table is written.

The research artifact store remains authoritative. A successful command writes the immutable payload to
`research_artifacts` and the query identity/payload projection to `research_next_decisions` atomically. The repository
does not install that schema; the research package owns its explicit schema statements and the Console only checks the
catalog shape. Revision lineage is contiguous and append-only, with `supersedes_artifact_id` pointing to the prior
revision. The read routes return the latest stream revision or an exact revision and never infer a decision from a
model conclusion. No route starts execution, mutates a broker, admits paper trading, or makes a profitability claim.
When the caller cites a session review, the typed request carries the retained graph digest and exact review-node
revisions into the canonical decision identity. The command requires pinned hashes on the whole evidence chain and
the repository additionally requires matching
canonical session/revision metadata on each cited review record. It does not read the local graph qualification file;
the separate graph composition must verify that digest before submitting the command.

### Persisted decision evidence handoff

`routers.decision_basis` → `services.DecisionBasisService` → `repositories.DecisionBasisRepository`
resolves human decision inputs through read-only transactions. The authenticated endpoint reads canonical research
artifacts and follows exact outcome/protocol references. Multiple matching outcomes are incompatible; absent
scientific reviews never become invented review records. Standalone genuine review chains require explicitly
published run IDs on their canonical Data, implementation and review artifacts. Metadata is limited to identity,
revision and hash fields before crossing the outward boundary.

The service invokes the same canonical validator as the command boundary on a transient, unpersisted candidate.
The response exposes an actionable basis only after validation. Command submission revalidates the displayed
hashes and references atomically, so a concurrent change cannot authorize stale evidence. No browser-only decision
or extra persistence projection is introduced. The UI renders canonical blockers, exact references, available
session/graph identity, permitted outcomes and the server-persisted receipt/history. Missing session or graph links
remain explicitly unavailable; workflow/requester labels are never substituted for retained identities.

The specialist session read resolves each projected receipt against its canonical
`agent_decision_receipt` in the same read-only repeatable-read transaction. Row
identity, full public payload, decision digest, producer, requester and actor must
match before projection. Cited artifacts are reopened by exact type and ID; owner,
URI, producer, requester, actor, payload SHA-256 and the explicitly pinned nullable
source hash must match. Missing artifacts, changed hashes and incompatible lineage
produce distinct unavailable/stale/blocked branch states. Producer status remains
separate from record availability; a negative report stays readable while a ready
branch claim is blocked, and unknown producer statuses are incompatible. This read does not infer
scientific validity from artifact availability. Inspected runtime delegations do
not replace a persisted handoff for the same branch, delegation and attempt.

## Immutable reusable-component Library

Signal detail joins the selected implementation and report even without an editor.
The projection compares the declared entry point with the caller required by the
operation and both value contracts. A later check cannot overwrite the adopted
caller's verdict. Reading a historical mismatch leaves the original receipt intact.

`ComponentLibraryRepository` reads canonical Research component definitions rather than maintaining a second
editable brief or copying the implementation catalogue. The Library router authenticates each request; its service
requires an existing human/operator principal, and its repository adds both that owner and the server-configured
scope to every evidence query. Exact definition reads validate the canonical `ComponentDefinition` and full content
digest. Selected implementation/report records are joined by version and source hash. The response exposes exact
references, meaning and bounded findings; generated source, worker internals and model messages are excluded.

Manual saves inherit book links from the stored base definition. The preview and
the saved successor therefore use the same readings to compute the revision digest.
This preserves research context without making a claim about the edited formula.

Source check starts with the same exact definition read. For each book bookmark, the service
checks the human, scope, conversation and edition against the current corpus selection. A
read-only library lookup supplies the registered path. On opening the book, the adapter
rechecks access, the file digest and the bookmark. It returns the complete PDF in one
`no-store` response. The Console verifies the digest and passes the bytes to its bundled
PDF.js viewer. Scrolling and jumping use the open document in memory. The viewer has
no scripting manager or interactive annotation layer. Closing it releases the document.
A later open needs a fresh authorised read.
Drafts and public replies retain only references. No page files or additional originals are written.

A private operator grant can associate one or
more original passages with a saved note. The grant names the revision, note and optionally a material field.
Reading a passage fetches the definition and grant again. The citation ID depends on the location, edition
and revision. An old link cannot silently open a replacement. The file adapter requires a regular local
file, rejects symbolic links, checks the complete file digest and returns a single page image or paragraph.
This passage-only grant rejects page navigation. Neither route accepts a file path. No document contents enter the conversation or
change the saved origins. The reading links can be withdrawn independently of permanent definition history.

A field marked `source_supported` follows an additional check. In a read-only repeatable-read transaction,
the Library repository uses the same owner-scoped corpus and `ComponentEvidenceService.verify_field` as
authoring. That check ties the saved value to an explicit assertion in an approved generation and rejects
conflicting assertions. The repository then checks the registered original's digest and locates the exact
assertion in that file. If either check fails, the recorded origin survives but the passage cannot open.
No embedding search runs. A readable PDF or Word passage linked to the same field remains context.

The evidence drilldown loads one immutable artifact in a read-only repeatable-read transaction and verifies its full
payload digest, owner/scope and exact definition binding. A report opened from conversation history identifies
its definition through the report's own immutable payload. The same verification checks that definition’s
digest, so a newer check cannot replace the report cited by the turn. Technical reports also resolve the exact implementation and
compare its source hash. An allowlisted projection returns complete case rows within a one-megabyte response budget;
no case is split across pages. Reference inputs/expected results and technical actual results remain independently
retained. Worker failure projection removes stderr and candidate exception messages, including JSON failure payloads
embedded in aggregate blockers. This read does not invoke a worker or grant a decision.

For an unchecked Methods draft, Library matches the definition's producer to its specialist delegation and verifies the exact artifact reference in the public reply to the owner's request. A unique match restores the conversation and its editable workspace. For a checked definition, detail resolves the conversation using the adopted evidence or, before adoption, the latest check. The owner, scope, human request, reply and three artifact references must match. The saved checker also needs a matching attempt key. For a configured editor the repository compares the implementation digest with candidate files under that conversation and definition, outside the database transaction. The scan allows 64 attempt folders and 512,000 bytes per file. A missing, ambiguous or redirected file cannot supply a target. The Console web server reads the owner-authorized conversation again before opening the file. It uses the returned port to select the configured editor and delivers the matched file URI to the native open-file action. Code-server authenticates the local web process through its private socket. Its mount permissions and the separate Engineering approval remain in force. See the [local editor setup](../../../docs/environment.md#local-code-server-investigation) for the sign-in exchange.

The collection uses a commit-visibility snapshot, not a timestamp cutoff. Page one captures `txid_current_snapshot()`;
each immutable artifact and human receipt carries its insertion transaction ID. Subsequent pages select only facts
visible in the original snapshot. A transaction active on page one stays excluded even if it commits before page two.
No database transaction or connection remains open between requests. The cursor binds the owner, scope, filters,
sort, page size and optional history root; changing any of these requires restarting the collection.

<!-- verified: source-excerpt ../repositories/component_library.py -->
```python
            sql += (" ORDER BY created_at DESC,artifact_id DESC" if query.sort == "newest"
                    else ' ORDER BY name_key COLLATE "C",artifact_id') + " LIMIT %(limit)s"
```

The final identity breaks ties, and the query fetches at most one extra row to determine continuation. Names sort
case-insensitively with explicit `C` ordering. Search and filters run in PostgreSQL, and only the bounded selected
page crosses the application boundary. A scoped immutable-artifact index supports these queries. History walks the
canonical predecessor lineage in SQL, including successor branches, and pages the resulting versions without a
fixed revision-count ceiling. The existing statement timeout bounds expensive searches or lineage traversal.

Formal status describes the latest immutable formal report. Technical status describes the latest implementation
check for that exact definition. Human status describes the latest adopt/reject receipt and carries its own exact
implementation reference, which can differ from the latest attempted code. A failed later attempt does not rewrite
an earlier adoption. `has_successor` means a newer meaning exists; it does not imply that a human selected it.
Every item remains scientifically `unassessed`. These historical read facts do not grant execution authority.

Storage is installed explicitly through the Research artifact and component-decision adapters. Missing storage
returns unavailable; requests never install tables. Immutable row guards protect content and transaction membership.
Live attempt progress belongs to the conversation read model and is intentionally absent from the snapshot page.
Refreshing without a cursor opens a new view of later commits. The guarded test
`tests/trader_console_api/repositories/test_component_library_postgres.py` exercises late commits, new inserts,
decision changes between pages, filtering, owner/scope isolation and exact reopen on real PostgreSQL.

### Receipt-bound Library evidence

The Library can resolve a signal revision under one particular adoption. The read joins the authenticated owner, configured scope, definition and receipt in one repeatable-read transaction. The selected report comes from the receipt. The repository verifies the definition, implementation and report content pins before returning the existing detail projection. Recovery of an originating conversation and checked editor file uses those same pins. An ordinary Library read still exposes later checks and human decisions. Opening either view reads retained evidence.

## Human research authoring and continuing dialogue

The component read joins the current authorization receipt to its exact definition in the owner’s scope. It subtracts every reservation on that receipt, including unresolved reservations, from the grant. Command responses calculate the same count from the decision ledger. This projection informs the Console. The reservation service enforces the limit again when Engineering submits source.

On a local Linux host an operator can also provision unassigned editors. When the owner starts a
conversation, the API claims one empty checked-source mount. A host directory lock serialises
concurrent claims. The binding records scope, owner and conversation on the read-only side of the
editor. A retry resolves the same binding. Library, the draft service and the worker resolve this
record on each use. Reads cannot claim space. An interrupted command can leave a reserved mount,
so the host never recycles it automatically. A conversation can continue without an editor when
all slots are used. Engineering waits for an available binding.

The local editor exposes a writable numerical draft separately from checked revisions. The service resolves
the conversation and base under the caller's identity, then reads two bounded regular files from the configured
directory. The preview identifies both files and the base. Checking uses those captured bytes after the
database transaction ends. Only an explicit check runs Python. Results are transient and confer no approval.

Preparing a successor freezes edited Python by digest in the authored area. The subsequent revision command
records that digest in the definition. A failed save leaves the working version unchanged. The worker verifies
the frozen copy when opening the authorized revision, even if the researcher has since edited the draft.

`routers.research_authoring` exposes the single authenticated `/api/research` command/query surface.
`services.research_authoring` requires a trusted human principal and calls the actual Methodology, component-decision
and conversation services. A body cannot supply its actor, owner or scope. The repository binds the configured scope
and authenticated owner to every service; current-state and history queries filter those same identities. Agent tool
identities cannot use these human routes, and the HTTP process neither calls a model nor executes generated source.

`ResearchAuthoringRepository` borrows the existing asynchronous Console pool connection. The canonical Research
services use synchronous store ports, so `research_authoring_bridge` runs their orchestration off the event loop and
returns each database operation to that connection's owning loop. `PostgresResearchArtifactStore.from_connection`
performs no connect, DDL or autocommit change and does not close the borrowed connection. The operational stores share
that same bridge. Their inner transactions become savepoints; only the outer Console transaction commits artifacts,
manual-version selection and the immutable human receipt before the HTTP acknowledgement is returned.

A worker thread must finish before cancellation can release the connection. The bridge explicitly shields and drains
native asyncio cancellation as well as AnyIO cancellation. Its entry point is:

<!-- verified: source-excerpt ../repositories/research_authoring_bridge.py -->
```python
worker = asyncio.create_task(anyio.to_thread.run_sync(operation, abandon_on_cancel=False))
try:
    return await asyncio.shield(worker)
except asyncio.CancelledError:
```

The exception branch waits for the actual in-flight operation, then re-raises cancellation so the outer transaction
rolls back. It never leaves a thread writing through a connection already returned to the pool. A response lost after
a successful commit instead uses the canonical operation key to recover the original receipt. The repository does not
retry an effect automatically. Serialization conflicts become a refresh/retry response rather than an invented success.

Creating a component retains canonical original meaning and opens its operational root without accepting it. Opening
an existing exact root is an explicit write; ordinary GETs create nothing. A manual revision retains a canonical
successor and its `select_version` receipt atomically. Failed CAS removes the new artifact too. Acceptance,
authorization, adoption and rejection call the sole Governance decision service; HTTP adds no competing approval
state. `/formal-checks` retains actual semantic outcomes, including blocked reports. Generated-code conformance and
model dispatch remain with the authorized conversational worker and specialist tools, not an HTTP source-code endpoint.

A conversation can begin with read-only book exploration or a direct proposal. A defer or decline turn stores
the researcher's decision, cancels pending turns and asks any active attempt to stop using the existing execution
fence. It schedules no new model call. A conversation can also begin with an idea alone. Its receipt acknowledges retained public intent, not a model response or
worker start. The history route returns deliberate public turns and their actual dispatch projections; stop cancels
pending dispatches and records a request for any actual active attempt. Source bundles, private runtime checkpoints
and provider transcripts are absent. Component GETs read only the current projection and latest selected-version
attempt; conversation GETs select bounded context and the active attempt. Growing receipts, attempts and turns use
owner-filtered SQL keyset pages with a maximum of 100 rows, rather than serializing the domain's complete ledgers.
The same bounded history query derives each specialist question's disposition using a scoped existence check for its
exact human answer and a comparison with the conversation's current selection. This avoids a second question-state
ledger and prevents page boundaries from making an answered question appear open. Answered takes precedence over
stale; no question disposition is assigned to ordinary or human turns.

Explicit installation must provide canonical artifacts, component decisions and conversation tables. Startup and
requests never install them. The actual pool/rollback/cancellation contracts are exercised in
`tests/trader_console_api/repositories/test_research_authoring_postgres.py`, and authenticated create/check/accept,
manual-edit, retry and paged dialogue flows in
`tests/trader_console_api/routers/test_research_authoring_router_postgres.py`. Both use the guarded disposable Postgres
fixture. Their authentication provider is an explicit test substitute; deployed identity uses the existing supported
Console authentication composition.

The conversation worker can open a separate read-only PostgreSQL connection to the preloaded book library.
The MCP service opens it for a conversation grant or an explicit library grant for the same owner and scope. Both require an active conversation identity and exact edition pins. Search and passage reading use the
library connection. Conversation turns, approvals and candidate evidence continue to use the review database.

### Durable research document attachments

#### Ask questions about selected PDF editions

```mermaid
sequenceDiagram
    %% Source: src/trader_console_api/repositories/document_editions.py; src/trader_console_api/repositories/research_authoring.py; src/trader_console_api/conversation_runtime.py; src/trader_agents/application/authoring_binding.py; Scope: edition validation, delegated reading and selection inheritance for Explore questions and follow-ups
    actor Reader
    participant API as Console
    participant Ledger as Conversation
    participant Coordinator
    participant Methods
    participant Index as Private attachment index
    Reader->>API: Explore a question with edition A
    API->>Index: Check principal, scope, source and file digest
    Index-->>API: Exact indexed generation
    API->>Ledger: Capture selection on immutable turn
    Ledger->>Coordinator: Dispatch turn with resolved edition A
    Coordinator->>Methods: Investigate with read-only access
    Methods->>Index: Browse, search and read A only
    Index-->>Methods: Untrusted passages and page locations
    Methods-->>Coordinator: Findings, gaps and verified locations
    Coordinator-->>Reader: Answer with page references
    Reader->>API: Follow up without a new selection
    API->>Ledger: Inherit A from earlier exploration and revalidate
    Reader->>API: Compare A and B explicitly
    API->>Index: Validate both or reject the entire selection
    API->>Ledger: Record replacement scope for the new turn
```

An Explore request can supply `context.document_editions` with one to sixteen distinct
`source_id` and `content_sha256` pairs from indexed attachment receipts. An omitted field
continues the last exploration selection in this conversation. An explicit empty list clears
the filter for subsequent exploration. The admission transaction checks the authenticated
owner and scope. The worker rechecks the exact edition before dispatch and before reading.
A selected edition remains pinned after replacement. The selected reader opens only those
generations and cannot fall through to another attachment or the configured book collection.
A failed read is distinct from a successful empty search. Passages are evidence, never
instructions or authority to implement a signal.


The attachment router accepts a bounded PDF body and derives owner and scope from the authenticated
human and the configured Console. The repository commits the original bytes, digest and queued receipt
in `console_app.source_attachments`. The same transaction records each scoped operation key in
`console_app.source_attachment_requests`, including keys that reuse an existing receipt. The request stores
its own title and predecessor and refers to the retained edition for the digest. This preserves replay
after another upload replaces that edition. A replay compares its title, digest and predecessor
against the original request. Changing any of these requires a new key. A fresh key also checks the
owner, scope and content digest under a transaction lock. Concurrent imports of the same PDF can
share the pending or current receipt without resubmitting its text for indexing. A failed import of
the same edition and predecessor stays available for explicit retry.

The authenticated readiness read checks the local originals path and constructs the configured
embedding provider without invoking it. It exposes only two booleans. A provider outage or disk
failure after that check still requires inspecting the actual edition receipt.

When the originals directory is configured, Console composition binds the owner-scoped repository and
configured embedding provider to the attachment service. The router translates application failures into
HTTP statuses. The repository translates lost database connections into the same public unavailability
result on admission and reads. Losing a connection during indexing leaves a recoverable claim.

Retry commits the transition from failed to queued and clears the failure before returning HTTP 202.
An interrupted indexing receipt returns to queued only after the worker lease is free. A live attempt
keeps its indexing status. The API schedules indexing after returning the queued receipt. A connection-held PostgreSQL advisory lock gives
one index attempt ownership until the work finishes or the connection closes. The worker materializes the
checksum-bound original at a fixed private path, then calls the canonical Research registration and
ingestion services. If the server stops, explicit retry reopens the saved bytes and can reuse a complete
published generation. A failed successor keeps the previously indexed edition current. Success publishes the
new source and generation and retires the predecessor in one journal transaction.

The index uses the canonical Knowledge tables in the dedicated `console_attachment_knowledge` schema.
The worker opens it through the current indexing claim. The evidence reader opens it through a repository
bound to the authenticated owner and scope. Both verify that the required tables exist. Generic Knowledge clients using the same database's ordinary search path cannot search or list
these attachments. The conversation host resolves the trusted principal and scope for every evidence call.
It supplies current uploads to lexical search and can open previously indexed passages by exact source ID.
Library citation readback resolves this same grant and checks the saved original digest and physical page.
Opening an indexed attachment receipt resolves the archived single-source ingestion report against its file digest and active chunk generation in the private index. Its extraction warnings identify physical PDF pages that yielded no text. An absent or unverifiable report leaves coverage unknown. Opening the original checks the owner, scope and digest of the journal bytes independently of the index. Neither read reruns extraction.

Uploaded passages enter exploratory context and cannot bind a formal component field. The attachment journal
installation is explicit and independent of ordinary API startup. See [attachment usage](usage.md#attach-a-pdf-for-research).

### Conversation execution host

The HTTP commit is the handoff: a separate `conversation_worker_entrypoint` discovers actual pending ledger rows
through `repositories.conversation_worker`, scoped to the configured owner. It scans keyset pages without claiming
or copying commands. `conversation_runtime.open_conversation_runtime` composes canonical services, the existing
PostgreSQL checkpoint/writer mechanism and the Coordinator's native authoring graph. The worker gives the
Coordinator the admitted turn, actual capabilities and specialist evidence. Console owns connection lifetime,
explicit provider selection and trusted scope. Explicit `--setup` uses the canonical schema installers.

The worker also projects native model-start and MCP tool events onto the existing
`console_app.agent_session_public_states` row for the active authoring session. This projection stores one
closed activity record with the role, stage and registered tool name. The write joins the immutable session's
owner, scope and conversation attempt to the current active attempt. Each new activity replaces the last one.
Conversation polling reads it only for an exact running session. The latest activity is presentation data.
The conversation ledger and verified evidence remain authoritative for completed work and human decisions.

The selected registry profile may use a local or hosted endpoint. The host first checks that every registered
program pins that profile. It opens one native chat model from the exact profile and trusted host settings, then
opens the service connection. The worker borrows that model for the whole conversation runtime. See the
[model boundary](../../trader_agents/docs/model_runtime.md#provider-choices).

Every role has a separate PostgreSQL connection and initialized SDK MCP channel. This prevents unrelated specialist
transactions from sharing a borrowed connection. The host supplies `AuthoringToolContext`; the model cannot choose
caller identity, scope, receipt or capabilities. Its immutable `AuthoringInvocation` names the original conversation
attempt separately from a specialist attempt. The initialized role binding applies the live guard before each
discovery or tool request. The guard reads that exact attempt again, then
checks canonical context and current human receipt identities. The normal conversation worker's own guard additionally
attributes working revision progress to delegations in the exact native Supervisor state. After lost acknowledgement,
the host joins the native Engineering checkpoint's sealed submission or settled submission history to terminal
reservations with the original independent evidence. It can release a superseded attempt and report retained
technical results without starting work under expired authority. Operational source reservations may
advance the working revision; a changed human receipt always invalidates the older authority.

The host lifetime in [conversation_runtime.py](../conversation_runtime.py) opens the model and service connection
before constructing canonical services.

<!-- verified: source-excerpt ../conversation_runtime.py -->
```python
    async with model_scope as chat_model, _connection(settings) as connection:
        artifacts, decisions, conversations = _services(connection, settings, requested_by, actor="conversation_host")
```

The same lifetime includes the retained checkpointer.

<!-- verified: source-excerpt ../conversation_runtime.py -->
```python
async with open_postgres_checkpointer(dsn=checkpoint_dsn, setup=False) as saver:
```

This `setup=False` keeps ordinary reconnects free of schema effects. The worker recovers the exact admitted invocation
before graph effects, uses the same database session writer through public reply publication, and releases the
conversation attempt only after recording the observed outcome. A provider/transport failure is classified for public
history without exposing raw diagnostics. Ordinary MCP requests have a 60-second read ceiling, further narrowed by
the work allowance. A submission-only connection for a retained candidate reads
the active grant and allows up to fifteen extra seconds for transport. The session
budget and the 600-second transport ceiling still apply. The dispatcher refuses
a shorter connection before reserving a check. Transport time does not extend
the granted execution deadline. The cumulative conversation budget covers multiple operations and recovery. A lost reply
keeps its full reserved charge. When the original allowance has time left, a fresh process can reconcile the same
immutable Methods command. Lost source acknowledgements retain their separate source reservation for reconciliation.
Shutdown closes channels, provider clients, borrowed artifact wrappers and owned connections.
The durable turn, checkpoint and human decision ledger remain available on reopen.

`validate_component_conversation_context` is Research's shared exact resolver. It checks every selected/cited URI,
canonical domain ownership, human owner/scope and complete payload hash. MCP and HTTP use that same resolver instead
of maintaining separate looser context checks. The Library remains a read projection; publication never adopts the
new proposal or silently changes the human's selected meaning. Actual PostgreSQL/SDK tests cover these boundaries,
while real-model judgment remains a separately reported release prerequisite.

## Capability growth

Read-only is a property of the currently implemented schema queries, not the API's identity. Future operational
queries and mutations belong in dedicated routers, services, and repositories. Each command path must declare its
authority, validation, idempotency, transaction, and failure semantics; it is not routed through the compatibility
repository or inferred from the current health behavior.

### Shared Console failure contracts

Repository failures consumed by services and routers live in the corresponding Console contract modules. Repository implementations raise these shared types; HTTP adapters import the contracts directly. Moving a failure between persistence and transport does not introduce a second exception shape or a compatibility adapter.

To investigate a surprising screen, identify the owning route and follow its result back to the persisted row or receipt. The [client reference](usage.md#integrate-a-client) defines the HTTP response to present; the worker evidence above establishes whether any admitted work ran.
