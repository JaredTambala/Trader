# Trader System Architecture

Trader runs locally. Seven Python packages ship in one distribution, while market-data ingestion, trading, the Console API and research workers have distinct process lifetimes. The most important boundary is who can change a portfolio. A notebook or a specialist can ask for a historical experiment. The execution service owns admission and broker submission for a running trading account.

## From market data to a portfolio

**Today, a stored bar can wake the paper executor.** The ingestion process persists the observation in PostgreSQL and sends a notification. The executor reads eligible market context and the account state, gathers the strategy output, checks risk and reserves the cash or shares needed by admitted orders. Control is checked again before a broker call. A partial fill advances the account only by the newly confirmed quantity. An outstanding order continues to reserve capacity for its unfilled part. If the external account cannot be established at startup, the service blocks trading. [Execution and reconciliation](_packages/trader/runtime_hot_path_and_reconciliation.md)

The maintained target strategy nets desired holdings against positions and defers symbols with pending orders. A mandate violation can reject the proposed book with its original targets intact. The accepted design also allows risk to reduce a target before sizing orders, or to intervene between rebalances under the configured policy. Those behaviours need their own qualification. [Rebalance calculation](../src/trader_standard/strategies/target_rebalance.py) · [Mandate cases](../tests/trader/portfolio/test_portfolio_mandate.py)

**Replay shares the decision cycle with the paper service.** A backtest advances on historical information availability and uses an internal broker under the declared price and cost assumptions. The paper service receives reports from Alpaca. A calculation can run asynchronously, but one coordinator gathers the result before its account owner applies risk and orders. From the same starting state, strategy, settings, ordered observations and fills, both modes should produce the same order instructions. A different broker fill changes the account the strategy sees at its next decision. [Runtime and execution modes](_packages/trader/runtime.md)

**The funded and scaled deployment is a design target.** After explicit funded activation, the engine should manage orders automatically for that strategy’s distinct portfolio at one brokerage. A paper instance can then run beside it for comparison. Independent portfolio owners and bounded local compute workers are the proposed way to share one machine with research jobs. Preventing competing processes from owning the same deployment, protecting trading capacity under research load and qualifying remote recovery require further work. [Product boundaries](product_state.md#how-the-accepted-vision-maps-to-the-implementation) · [Accepted operating model](product_intent.md#accepted-product-direction)

## Dependency map

The Python packages have the following inward dependencies:

```text
trader_agents -> trader_mcp -> trader_research -> trader, trader_standard
trader_standard -> trader
trader_mlflow -> trader.predictions
```

Research infrastructure can compose the optional MLflow adapter. Core defines the prediction profile shared by Research and MLflow. Agent tools reach deterministic research services through MCP. The browser and its API use a separate application boundary.

```text
Read a published run
  Console -> HTTP API -> query service and repository -> console_read views
  Trader event store -> publishes run, trade and metric evidence in those views

Submit an ordinary backtest
  Console -> HTTP API -> command service and repository -> console_app.backtest_executions
  trader-console-worker -> claims the queued command -> core BacktestRunner
  core -> publishes run evidence; worker -> records the execution outcome
```

A run read names an existing producer run. The API returns the visible rows in the configured scope. A submission instead names an immutable definition revision. The command service stores the request or returns its existing idempotent command. An HTTP 202 response lets the caller poll that execution ID. The separately started worker owns the lease, replay and terminal write. If the receipt is still queued, there may be no run to review yet. The [Console API walkthrough](_packages/trader_console_api/tutorial.md#submit-work-and-observe-its-outcome) shows both the command and the later producer identity. The [managed research journey](workflows/managed_research_operations.md#3-let-console-and-agents-request-durable-work) follows the separate approved-protocol path.

The one deliberate outer dependency exception is `trader_mcp.runtime.composition`: it constructs the MCP process's
concrete stores, providers, optional adapters, and maintained implementations. Protocol registration and capability
adapters consume its typed dependency bundle and cannot import those concrete surfaces directly.

## Console Application Boundary

The Console architecture contains `trader_console_api` as a seventh bounded package under `src/` and
`apps/trader-console/` as a separate Next.js application. They run as separate processes; the local frontend rewrites
supported API paths, including context, health, market data and experiment commands, to a server-configured origin. A deployment gateway and
remote IAM remain later work.

`trader_console_api` owns the outward-facing HTTP application boundary: request and response contracts, scope and
authorization policy, application services, repositories, OpenAPI, and lifecycle. It is intended to become the
primary human-facing mechanism for querying and commanding Trader. One process currently serves one server-configured
scope and owns one lifespan-managed bounded connection pool. The implemented health and schema-compatibility slice
reads approved database surfaces directly and imports no Trader execution, research, MCP, Agent, MLflow, or broker
dependency. Tests enforce that current slice without imposing the same dependency or mutation policy on future API
features.

Inside the package, dependency direction is `routers` → `services` → `repositories`. The composition root wires those
layers and owns lifespan resources; routers contain HTTP translation only, services orchestrate outcomes, and
repositories own persistence access and transaction policy. Compatibility queries use PostgreSQL read-only transactions. The execution command service uses a write transaction to record admitted work. Additional commands require their own authority and operation-specific tests.

The authenticated existing-data qualification command crosses the public Research Data boundary explicitly. It supplies
exact bounded stored records, stages genuine canonical artifacts, then atomically retains them with a Console-owned
scope and owner-bound completion receipt. Source bars and frozen parent captures stay unchanged. The saved-scope
resolver revalidates canonical/content identity for downstream preflight; frozen coverage and worker replay verify the
retained parent and consume its exact observations. The [owning architecture](_packages/trader_console_api/architecture.md#human-qualification-of-existing-data)
describes transaction/failure behavior, source/calendar identity and bounded operation policy. Health and ordinary
resource reads retain their existing dependency and read-only constraints.

The core event-store owner publishes those approved surfaces as versioned ordinary views in the `console_read` schema.
Their relation names remain stable while compatibility metadata carries the version. An explicit producer migration
process owns installation and rollback but does not provision roles, credentials, grants, or database-wide policy.
Runtime and API startup never install or repair this schema. API configuration and the deployment boundary expose the
later IAM integration point; current local schema queries rely on bounded read-only transactions rather than premature RBAC.
The app factory accepts a pool factory and a request-principal provider. Protected routes apply the configured principal and scope. Checking schema readiness requires no broker access.

The current contract also publishes typed backtest evidence relations (`backtest_runs`, performance, exposure, equity-curve,
trade, position, assumption, warning, provenance, lifecycle, comparison, `indicator_series`, `signal_markers`, and
ordered risk composition/summary/decision projections). They retain original
experiment/run identifiers for the external observational layer. Consumer SQL does not parse serialized metrics payloads;
the producer contract performs that projection. The Console API maps these views to bounded dataset, bar, experiment/run
discovery and run-detail resources; this does not imply that backtest evidence is trading advice.

The Console also exposes a versioned, allowlisted strategy/risk catalogue and a side-effect-free backtest preflight
surface. Preflight normalizes typed parameters and UTC timestamps, checks published bar coverage, strategy warmup and
resource budgets, and returns a content fingerprint plus field-level warnings/errors. It does not persist a definition
or enqueue execution. To request a run, save the validated definition, then submit its immutable revision through the command service described below.

Saving the backtest definition records what the operator intends to run. An explicit installer creates
`console_app.backtest_definitions`; API create/revision requests require successful preflight, append JSONB revisions,
and return server-owned IDs plus content fingerprints. The table is separate from producer evidence and from the
durable execution command record; startup performs no DDL.

The command record now has its own additive `console_app.backtest_executions` table, scoped idempotency key, immutable
definition revision/fingerprint snapshot, and bounded status/list routes. The separately composed worker binds the
maintained catalogue to `BacktestRunner`, retains durable results and records terminal or reconciliation outcomes.

The worker lifecycle seam is now implemented as an injected `BacktestExecutor` port: claims are lease-owned,
run identity is deterministic from execution content, heartbeats are coarse and durable, and ambiguous adapter
outcomes become `reconciliation_required`; unreserved lease retries are bounded before the same terminal state is
used. `BacktestDefinitionExecutor` binds this port to the canonical `BacktestRunner` and internal broker.
The [execution consolidation design](_packages/trader_console_api/architecture.md#execution-consolidation-design)
defines the implemented shared resolved-run boundary and backtest worker loop while preserving the two admission/evidence owners.
Both operational entrypoints use these owners; Console leases fence writes by attempt and expiry, while Research
leases retain their unique token. Reserved expired work requires reconciliation rather than automatic replay.

The packaged `trader-console-worker` entrypoint is the local composition root for this adapter. It loads an explicit
core Trader YAML configuration, opens the Console database pool, and polls the durable command repository; API startup
does not own worker threads or runtime configuration.

Contract release 4 adds `backtest_scope`, a typed projection for replay-data identity, benchmark construction, initial
state, execution assumptions, and separate strategy/parameter variant fingerprints. Release 5 adds typed cohort rows and
per-run normalized comparison curves. Comparison consumers must match the scope fingerprint and select variant
dimensions explicitly; legacy snapshots remain readable but unavailable for cohort admission.

Contract release 6 adds producer-declared indicator series and decision-cycle-bound signal markers. Price overlays,
secondary pane groups, units, and rendering kinds are carried as typed evidence; the frontend does not infer them from
names or recompute them from OHLCV bars.

Contract release 9 adds typed risk composition, summary and ordered per-manager decision evidence. The producer records
the configured manager chain and deterministic fingerprint for every run, then records approvals, transformations and
rejections with reason codes and normalized before/after order fields. The Console keeps risk blocks distinct from
broker rejections, no-signal/no-fill outcomes, and legacy runs where risk evidence is unavailable.

Release impact is declared in the producer package and exposed through a non-mutating contract status report. Releases 4–9 above explain when those projections appeared. The current API declares consumer version `13` and checks its required relation and column manifest against the installed producer contract. Missing resources or an incompatible contract prevent readiness. External database
consumers keep their own relation manifests and validate them during their setup, so a future additive producer release
does not automatically make every consumer migrate.

The frontend owns routes, presentation, accessibility, interaction state, polling, and authenticated cache
partitioning. Its approved baseline is Node 24.20.0 LTS, npm 11.19.0, Next.js 16 App Router, TypeScript, ESLint, and
Turbopack. It owns an app-local `package-lock.json`; CI installs with `npm ci`. The repository does not gain a
JavaScript workspace until more than one JavaScript package requires shared workspace management.

The manual research route crosses these boundaries explicitly: Console human brief/selection → Research candidate and
unapproved prospective design → Console human approval → canonical ResearchJob → separately composed backtest worker
→ canonical run and honest blocked scientific outcome → human next decision. Scope-owned Console bindings retain
idempotency and ownership; Research owns semantic identities, admission and approval. The browser cannot supply actor
or trusted deployment pins. This single-symbol exploratory path does not grant agents new authority, imply scientific
confirmation, or start paper trading.

The API owns the checked OpenAPI artifact at `contracts/trader-console/openapi.json`. The frontend owns generated code
under `apps/trader-console/src/generated/`; generated files are not hand-edited. Offline API schema export and artifact
drift tests, generated frontend types and full-stack CI checks are implemented. The first screen's API contract uses
configured `/api/context` plus the existing health responses. The current `/data` workflow additionally consumes
typed OHLCV dataset/bar resources through the same database boundary, without expanding IAM responsibilities; the
frontend renders those bars with a generic ECharts adapter and does not add chart semantics to Trader core.
The maintained HTTP execution boundary is `trader_console_api`. The obsolete in-memory backtest API has been removed.
The retired Reflex/Plotly installation groups are removed; the maintained frontend uses its own locked Node dependencies.

## Superset Observation Boundary

The Apache Superset evaluation is a separate local application, not another Console package. `examples/superset_demo/`
owns only its Compose topology, pinned image, private local credentials, isolated fixtures, database reader grants, and
Superset asset setup. Its writable metadata PostgreSQL store is separate from the Trader PostgreSQL store. Superset
connects directly to producer-owned PostgreSQL tables and typed `console_read` views through a dedicated database role;
the Superset UI's read-only settings are not treated as authorization.

This is a strict integration boundary:

- Trader core, backtesting, research, MCP, and the Console API do not import Superset, call Superset MCP, emit
  dashboard metadata, or add Superset-specific publication callbacks.
- PostgreSQL tables and producer-owned, allowlisted views are the sole integration contract. A new view is justified by
  a general Trader evidence/query need and must remain useful to database consumers other than Superset; it is not a
  dashboard-shaped escape hatch.
- The Superset demo may seed an isolated database, register datasets, and create charts or dashboards. Those actions are
  demo/deployment setup, not Trader runtime behavior and not a new backtest execution path.
- If a run is absent from a Superset view, the fix belongs in the domain evidence persistence contract, the database
  projection, or the external demo configuration. It must not be fixed by coupling `BacktestRunner` or another Trader
  hot-path component to Superset.

The current demo holds a synthetic fixture and typed `backtest_*` projections, then creates a single-run review
dashboard through the pinned Superset 6.1.0 built-in MCP service. That demonstrates direct database consumption only; it
does not make Superset a source of truth, a Trader service, or a required dependency. Shared run and observation-time
filters are applied through Superset's dashboard REST contract because the pinned MCP dashboard schema does not expose
native filter metadata. The user-reviewed decision is limited adoption: Superset remains useful for broad database
exploration and summary dashboards, but it is not the primary OHLCV/candlestick or backtest-review surface. The stack
remains local and disposable; dedicated workflow work belongs to the separate Console API and frontend.

## Trader Console workflow boundary

The current workflow tranche builds workflow-led visibility in `trader_console_api` and `apps/trader-console`, which
remain separate packages and processes. The API maps producer-owned PostgreSQL projections into bounded HTTP resources
and OpenAPI; the frontend consumes generated types and owns chart interaction and presentation. Console-owned comparison
definitions persist only view intent and are evaluated against producer evidence when read. The `/data` OHLCV
exploration workflow is delivered with generic candlestick/volume rendering, UTC navigation and bounded source-row
windows. The `/comparisons` workspace now builds views within one `experiments.experiment_id` grouping. An experiment groups related `experiment_runs`; each
run points to a canonical `runs.run_id`. Comparison views select compatible runs and never mutate canonical evidence.

The frontend must not infer joins from timestamps or table names, and it must not query PostgreSQL directly. Missing
producer evidence is a contract gap to be resolved at the data/projection boundary. High-cardinality bars are served
through explicit time-window and row limits, with downsampling/windowing treated as a query contract rather than a
chart-side workaround. Superset remains outside this workflow boundary.

## State authorities

| State | Authority |
| --- | --- |
| Stored market-data bars, run and cycle records, local order and fill evidence, account snapshots, metrics and halt state | Trader’s PostgreSQL event store retains the local record. Historical replay uses the declared simulated broker and account. |
| External brokerage account, positions, orders and fills | The brokerage is authoritative for its account. The local store retains what the executor observed, when it observed it, and which decisions followed. |
| Research artifacts, sessions, evidence, and accepted public decisions | canonical research Postgres store |
| In-progress agent execution position | separate LangGraph Postgres checkpoint store |
| Model and agent observation/evaluation projections | MLflow, non-authoritative unless a specific artifact contract says otherwise |
| Candidate source under construction | isolated disposable coding workspace until packaged/admitted |

An agent checkpoint is not research evidence. An MLflow trace is not a canonical decision. A filesystem export is not
the canonical backtest record. Every transition between these stores uses a typed identity and validation boundary.

## Execution paths

For source-level sequencing, process/thread ownership, SQL/broker calls and failure boundaries, use the canonical
[hot-path walkthrough](_packages/trader/runtime_hot_path_and_reconciliation.md#hot-path-overview). Its modality table
distinguishes run-owned replay from standalone cycles and external paper service behavior.

The trading hot path is market data to strategy, risk, broker, portfolio, and event evidence. It contains no LLM or
research agent. Backtest replay loads its requested bars once and passes a typed `RecentBarReader` through the core
strategy boundary; ordinary runtime cycles leave that reader unset and retain event-store history reads. The research
capability path may invoke deterministic backtests but cannot mutate a live/paper broker.
The agent path adds model interpretation and routing above role-scoped MCP tools; it never imports runtime internals.

Strategy computation gathers a complete decision before ordered host risk admission. Core owns detached account
snapshots, commitments and version validation; research adapters preserve manager identity and carry only immutable
bounded context into isolated Python workers. Replay retains one admission/history owner across its decisions.
Backtest and service runs own one core cycle coordinator. It reuses the asynchronous compute loop and immutable
strategy/risk metadata, gathers each decision, then performs admission and broker/account transitions in order on
the account-owning thread. Custom asynchronous strategy computation remains supported. Each cycle receives fresh
decision inputs and diagnostic context; run-owned resources close before successful terminal evidence is published.
Research specifications retain the selected core account admission policy in their canonical identity and pass it
through the resolved execution boundary. MCP adapts that selection without owning a second accounting model.
External paper service startup and reconciliation establish scoped account/history baselines before dispatch; confirmed paper updates advance that account and its reservations. A confirmed pre-send intent under buffered persistence and recovery of ambiguous external sends remain separate qualification boundaries. See [paper intent durability](_packages/trader/execution.md#proposed-paper-intent-durability-barrier). Package-level details belong in
the [strategy/risk contract](_packages/trader/strategy_and_risk.md) and
[runtime architecture](_packages/trader/runtime_hot_path_and_reconciliation.md).

## Safety and evidence principles

- Normalize configuration, provider payloads, database rows, MCP envelopes, and model JSON at their boundary.
- Keep deterministic decisions separate from effects such as clocks, persistence, network calls, Docker, and models.
- Preserve immutable input/output identity and append-only lineage.
- Fail closed on missing authority, evidence, state reconciliation, model validity, or budget.
- Keep protected evaluation data out of authoring and tuning context.
- Require operator action for scope expansion, approvals, and any future paper-candidate promotion.

## Contract and adapter principle

Strongly typed contracts protect every process, trust, package-ownership, persistence, recovery, and external API
boundary. A boundary contract states the accepted input, normalized output, authority, side effects, identity and
provenance, version or digest, idempotency, and fail-closed behavior needed to validate or recover the transition.

Each meaning has one canonical semantic owner. `trader_research` owns research-domain semantics; `trader_mcp` and the
Console application boundary adapt those semantics to MCP, HTTP, and storage representations; `trader_agents` consumes
the admitted public contracts. Adapters may validate, authorize, serialize, and project bounded data, but they must not
recalculate domain truth or create a competing model of the same artifact.

This principle does not require a type for every internal helper. Same-package code can use ordinary typed functions
and value objects when no trust, ownership, persistence, or recovery boundary is crossed. New contracts require a
concrete boundary or failure mode and focused tests for malformed data, authority, provenance, identity drift, replay,
recovery, and degraded states where relevant.

## Hard-cutover principle

The authorized reusable-component workbench follows this ownership direction: core owns pure signal/allocation
input/output values; `trader_standard` owns maintained calculations; Research Methodology owns one immutable
meaning/configuration and formal validation; Experiments owns isolated code/admission; Governance owns public
conversation and human decisions. HTTP and MCP adapt those services, and genuine role-scoped agents consume MCP.
An implementation brief is a projection of the canonical definition plus exact validation/acceptance references,
not another editable meaning store. The concrete authoring and turn contracts are in the
[Engineering](_plans/agent_designs/strategy_engineering.md#canonical-reusable-component-boundary) and
[Coordinator](_plans/agent_designs/research_coordinator.md#public-conversation-and-turn-contract) records.
This is the authorized implementation boundary; product-state evidence determines which parts are delivered.

When Trader replaces an internal process, contract, schema, import surface, or persisted state, the replacement is a
hard cutover by default. Active callers, tests, fixtures, and documentation move together, and obsolete modules,
readers, aliases, fallback paths, and dual-write behavior are removed. This keeps one executable meaning and prevents
old state from silently re-entering a new trust or evidence boundary.

Compatibility is retained only for an explicitly supported product-versioning contract or a bounded migration approved
in a work item or canonical design. That exception must identify the current consumer or migration scope, owner,
removal condition, and fail-closed tests. Preserving old code merely because it might be useful later is not a reason
to add a compatibility surface.

For internal topology, use the owning package's architecture page. For what is currently implemented and qualified, use
[Product State](product_state.md).

## Repository And Test Ownership

Source directories follow package ownership, then bounded context or control responsibility, then cohesive component.
Tests follow the package and context whose behavior they assert; execution requirements such as Postgres and local
models are markers rather than directory axes. Genuine dependency seams, system workflows, documentation validation,
and release qualification live under the cross-package test boundary.

The complete placement rules, narrative contract, dependency exceptions, and staged migration protocol are defined in
[Repository and Test Architecture](test_architecture.md).


## Qualified equity research extension path

The public library path now composes retained raw equity captures/session/action evidence, cutoff-bound inputs,
execution-consistent labels and supplied forecast retention with maintained target strategies and one simulated account funded with the backtest’s declared starting capital. Core owns netting, mandates, exact recorded-open/basket execution, actions, financing/conditional loans,
terminal handling and daily/matched results. Research owns deterministic label/forecast artifacts; their shared
window value lives in Foundation. The [E1–E8 matrix](_packages/trader/backtesting.md#qualified-e1e8-public-extension-profiles)
records bounded PostgreSQL extension qualification. Fitted study producers and Console authoring remain separate;
no new agent identity or alternate execution engine is required by this path.

## Backend runtime logging contract

All backend applications share the following operational contract. The distribution-level `trader_logging` module
owns its standard-library-only envelope, rendering, configuration and scoped correlation. It imports no Trader
package: importing a logger must not load brokers, research services or optional agents. Domain-specific event
producers remain in their owning packages. This is diagnostic infrastructure, not a new execution or persistence layer.
The initial contract precedes producer migration; existing logs remain operational until their owning migration.

### Envelope and meaning

Each event has `schema_version=1`, UTC `timestamp` (wall time), uppercase `level`, stable dotted `event`, static
human-readable `message`, `component`, `correlation`, and `fields`. Correlation accepts operation/attempt, run,
study/trial, request/job, cycle/decision, order/basket, artifact, session/branch/delegation/call and process identifiers.
An operation ID identifies an invocation, a run ID identifies retained execution, and an attempt ID identifies a retry;
these are not interchangeable. Historical `decision_ts` and `fill_ts` belong in fields and never replace wall time.
Only applicable identifiers are present; generic lifecycle messages need not invent trading identities.

INFO explains started/resolved/progress/completed/reused operations and meaningful outcomes. DEBUG explains individual
cycles and calls. WARNING means unexpected recoverable degradation, ERROR means a failed operation, CRITICAL means
process-level failure. Expected rejection/no-trade is an outcome, not automatically a warning. Strategy intent is
reported only when the strategy supplies admitted diagnostics; otherwise state that no reason was supplied.
Event families use domain names such as `backtest.started`, `research.completed`, `worker.failed`, `risk.rejected`
and `execution.filled`. Producers own their exact catalogue and typed field allowlists. Existing agent event names,
identity semantics and field-level safe projections remain authoritative for agent actions.

Messages are static producer-owned descriptions. Variable values go in explicitly allowlisted scalar fields (null,
boolean, finite number or bounded text), not interpolated config, source, exception strings or arbitrary object reprs.
Maximums: 32 fields, 512 characters per value, 256 for the message, 128 per identifier, and 16 KiB encoded event.
Deny sensitive keys, including credentials, DSNs, tokens, source code, prompts and raw payloads, even when allowlisted.
This is not a universal secret detector: producers must never designate untrusted free text as safe. Exceptions use
stable safe error codes and classifications; raw exceptions and worker streams are not forwarded.

### Delivery, context and configuration

Human text and JSON lines render the same envelope. Both escape control characters to prevent forged lines; human
text quotes message/fields and retains identifiers. Production output is stderr. CLI stdout remains result-only and
MCP stdout remains protocol-only. Embedded callers may supply their own stream. No library import configures logging.
Application composition constructs one emitter and passes it to producers; there are no global handlers to duplicate.
Core runtime/broker/cycle/storage and optional inference producers now emit explicit safe projections; do not redirect arbitrary third-party text through the safe emitter.

Settings precedence is explicit application/CLI arguments, then `TRADER_LOG_LEVEL` / `TRADER_LOG_FORMAT`, then INFO /
human. Levels are DEBUG, INFO, WARNING, ERROR, CRITICAL; formats are human and json. Invalid settings fail at startup.
Existing YAML `logging.level` is passed as an explicit argument by migrated applications. `LOG_LEVEL`,
`TRADER_AGENTS_LOG_*` and `TRADER_MCP_LOG_*` are removed with their callers, tests and examples in producer migrations;
the shared resolver does not silently translate them. Domain settings such as MCP server role are retained.

Context is scoped with ContextVar and restored on exit, including exceptions. Async child tasks inherit a snapshot;
thread pools must explicitly capture and bind context. Process boundaries pass an allowlisted plain-data snapshot and
replace inherited context on receipt; child processes do not get credentials or arbitrary environment values. No
cross-process total event order is claimed. Link causal outcomes by IDs rather than sorting concurrent wall clocks.
No operation may change global logger levels to silence another operation. Backtest global suppression has been removed; core replay uses scoped diagnostic state.

Diagnostic emission must not alter trading/research outcomes. Invalid runtime events or sink exceptions return a
failure indication and trigger at most one fixed safe fallback warning per emitter on the fallback stderr stream.
Never include the original payload in the fallback. If both sinks fail, increment a locally inspectable failure count;
no recursion, retries, database writes or exception propagation. Explicit constructor/configuration validation still
fails early. KeyboardInterrupt/SystemExit are not swallowed. Persistence success is logged only after commit.

### Volume and qualification budgets

Producer migrations emit progress no more than once per five wall seconds per operation plus the final update.
INFO aggregates repetitive no-trade/cycle outcomes and reports counts, including suppressed detail. Full per-cycle
DEBUG is explicitly selected for a bounded run/window. Never suppress terminal/failure events as progress. Avoid
large universe lists: report counts and retained artifact IDs. Define a representative 100,000-decision no-trade run
for qualification: INFO line count is bounded by elapsed-time progress intervals plus lifecycle/outcome summaries,
not bar count. Compare disabled versus INFO execution with repeated median timings; the qualification target is
at most 5% overhead excluding sink I/O, with measured sink costs reported separately. Budget failures require a fix
or an explicit documented PO decision before the final qualification gate passes.

### Existing producer inventory and migration decisions

| Surface | Existing evidence | Decision |
| --- | --- | --- |
| Backtest core/data/portfolio/results | Start, assumptions, empty-input warnings, seeded account, read counts and performance summary; present before consolidation (7370c00) | Keep semantics; convert with run IDs; add causal outcomes; replace global `_cycle_log_suppression` |
| Cycle adapters/core/pipeline/stream/portfolio/recording/state | Fetch/freshness, halt, cycle completion, portfolio and recording warnings | Keep useful warnings and outcomes; aggregate repetitive INFO; correlate decision and order |
| Broker core/internal; portfolio core/persistence | Submission, missing price and account messages | Keep outcomes; replace raw payload/exception output with safe fields; emit committed fills after transaction |
| Market-data domain/ingestion/queries/quality | Provider, backfill, streaming, replay, stored quality and freshness logs | Convert without losing crypto/streaming coverage; use batch counts and bounded progress |
| Runtime service/metrics/notifications/orders; operator scripts | Lifecycle, recovery, notification and reconciliation messages | Keep operational facts; remove repeated basicConfig only as each entrypoint adopts shared configuration |
| Maintained strategies/signals | Signal/count/strategy messages | Preserve useful diagnostics through host decision events; remove duplicate narration only after equivalent coverage |
| Research execution/admission/isolated workers | Silent service phases; captured bounded worker diagnostics; Python journey final receipt | Add host-owned lifecycle and safe diagnostics; never stream raw worker output |
| Console API/job workers | HTTP server output, persisted heartbeat/progress | Keep persisted status; add request/job/run correlation; prevent framework handler duplicates |
| Agent observability | Typed versioned events, safe projections, private human/JSON sink and CLI settings | Reuse domain contract; consolidate renderer/settings without copying raw model content |
| MCP observability | Bounded lifecycle sink, process role, protocol-safe stderr | Preserve protocol separation/role; consolidate envelope/rendering/settings |
| Optional MLflow | Agent trace projection and model-loading/inference adapters | Preserve trace identities and inference behavior; add safe lifecycle projection; no mandatory MLflow dependency |

No external log-text parser or versioned human-text format was found in the inspected entrypoints/docs. Agent public
event schemas, CLI final JSON, MCP JSON-RPC and durable records are supported contracts: migration must preserve their
semantics and verify consumers before removing exports. Shared formatting does not authorise schema breakage. Existing
agent/MCP console renderers and package-specific settings have now been removed with their callers. Typed agent
events and trace projections remain domain contracts; their console projection uses the shared scalar envelope.
Per-call MCP metadata carries bounded diagnostic IDs independently of tool schemas and execution authority.

### Qualification evidence and exemptions

The executable gate combines independently retained evidence with actual rendered output:

| Requirement | Executable owner / independent oracle |
| --- | --- |
| Public author/admit/run/edit/reuse/reopen, human and JSON | `tests/cross_package/workflows/test_python_research_journey_postgres.py`: real Bubblewrap workers, Postgres receipts, fill arithmetic and fresh-process reopen |
| Per-symbol and complete-basket fills, rejection, missing open, rollback, two concurrent runs | `tests/cross_package/qualification/test_observable_research_postgres.py`: fresh Postgres connections compared with emitted fill quantities/prices/fees |
| Worker timeout, cancellation, crash, output/memory limits, secret exclusion | `tests/trader_research/experiments/test_worker_diagnostics_linux.py`: actual processes and terminal failure receipts |
| Missing data and retained exclusion counts | `tests/trader_research/data/test_research_data_diagnostics.py`: actual coverage/quality service results |
| Sink failure and scoped context | Core replay, worker, research and `tests/cross_package/boundaries/test_runtime_logging.py` |
| Console heartbeat, terminal-write failures and MCP stdout | Console diagnostic suites and `tests/cross_package/workflows/test_mcp_runtime_diagnostics.py` |
| 100,000 decisions, bounded output, three alternating timing pairs | `tests/cross_package/qualification/test_observable_research_scale.py`, explicitly enabled by `TRADER_QUALIFY_LOG_SCALE=1` |

The scale test uses synthetic immutable bars and a no-op store to isolate runner/logging cost. It does not measure
Postgres throughput or claim historical-data suitability. It retains actual JSON lines, elapsed and measured sink
write/flush times, and median INFO-versus-CRITICAL overhead. CRITICAL is the documented disabled ordinary-diagnostics
baseline; both paths retain instrumentation and perform identical decisions. The 5% budget includes formatting and
excludes measured sink I/O. In-memory sink cost is reported separately and does not predict production filesystem
latency. Run timing qualification without competing workloads when interpreting a marginal result.

The recorded Linux/Python 3.12 qualification executed three alternating pairs of 100,000 decisions.
Median execution excluding measured sink I/O was 47.432 seconds at CRITICAL and 47.516 seconds at INFO
(0.18% overhead, within the 5% budget); INFO emitted 18–21 lines per run with identical no-trade/account outcomes.
The first attempt alongside other verification workloads measured 13.5% and was rejected. Both attempts are retained
in local qualification evidence; the passing timing run had no competing qualification jobs. This is an engineering
measurement on the development host, not a production latency guarantee. Re-run it when changing hot-path diagnostics.

All Trader-owned inventoried producers use the shared emitter. The MCP SDK's standard-library handler is an explicit
adapter projecting only a static transport-failure event; it is not a competing renderer. Uvicorn application
composition similarly installs the safe Console handler and disables duplicate access logging. Optional MLflow, HTTP/network
libraries, Python warnings and caller-rendered exception tracebacks are third-party/caller output, not Trader-owned
structured events. Their text is neither imported into safe diagnostic fields nor evidence that a run committed.
Library exceptions keep their existing API contracts; this standard does not install global exception hooks.

### Shared emitter usage

The shared primitive and inventoried producer migrations are implemented. Application composition creates
`RuntimeLogger` once and passes it to host-owned adapters. `resolve_config` is the only environment-reading function;
constructors use explicit defaults. `emit` returns False on rejected data or failed delivery, with a one-time safe
fallback and inspectable `failure_count`. Use producer-owned static messages and explicit safe field allowlists.
The following example is verified by
`tests/cross_package/boundaries/test_runtime_logging.py::test_documented_example_executes` and the documentation suite.

<!-- verified: doctest -->
```pycon
>>> import io, json
>>> from trader_logging import LogConfig, RuntimeLogger, bind_context, capture_context
>>> output = io.StringIO()
>>> log = RuntimeLogger("research.example", LogConfig(format="json"), output)
>>> with bind_context(operation_id="op-example", run_id="run-example"):
...     delivered = log.emit("research.started", "Research execution started", fields={"symbol_count": 2}, allowed_fields=frozenset({"symbol_count"}))
...     handoff = capture_context()
>>> delivered
True
>>> json.loads(output.getvalue())["correlation"]["run_id"]
'run-example'
>>> with bind_context(handoff, replace=True, process_id="worker-example"):
...     capture_context()["operation_id"]
'op-example'
>>> capture_context()
{}
```

At a process seam, transmit `capture_context()` as ordinary JSON and bind it using `replace=True`; do not transmit
arbitrary environment or logger instances. At a thread seam, capture before submission and bind inside the callable.
Async tasks inherit their creation context; later changes in a parent do not rewrite existing child contexts.
The shared module does not rate-limit domain events: producer migrations own progress aggregation and final counts.

## Durable backtest publication boundary

Core owns `BacktestCompletion`, the run's initial evidence-stream binding, its required committed prefix and successful
lifecycle marker. Research verifies that receipt before saving or reusing a canonical passed result. The Console
worker's aggregate-metrics publisher checks the same receipt before its command can complete. Core, research and
Console retain separate commits; interruption between them requires reconciliation, never implicit replay.

Computed progress/lease callbacks are not durability authority. Core logs expose computed cycles separately from
accepted/committed groups and writer health. PostgreSQL partial inspection uses one statement snapshot of the run and
stream watermark. Existing Console command progress remains computed cycles; its terminal status still follows
successful result publication. No UI or read-view schema change is needed for this boundary. Details and executable
qualification belong to [core backtesting](_packages/trader/backtesting.md#deferred-evidence-and-successful-results)
and [research persistence](_packages/trader_research/artifacts_and_persistence.md#backtest-completion-and-separate-artifact-publication).


The [integrated research release qualification](_packages/trader/testing.md#integrated-research-release-qualification) exercises these boundaries together: managed authoring/admission, deterministic execution, ordered account mutation, asynchronous evidence writing and durable publication. Original raw hashes and authenticated comparison hashes are retained separately so new policy/completion metadata cannot conceal changed economics. This qualification adds no production boundary or compatibility path; [indicative development measurements](_packages/trader/testing.md#indicative-integrated-development-evidence) now cover complete order-heavy and admitted-Python runs. Exhaustive release qualification is deferred at the PO’s direction.

## Behavioural diagrams

The architecture map is easier to review alongside the concrete boundaries and lifecycles it describes. The source-backed
examples below are included from editable Mermaid files; each file names the implementation source and scope in comments.

### Component boundaries

--8<-- "diagrams/components_boundaries.mmd"

### Runtime decision sequence

--8<-- "diagrams/sequence_runtime_cycle.mmd"

### Console execution state

--8<-- "diagrams/state_console_execution.mmd"

### Research evidence flow

--8<-- "diagrams/flow_research_evidence.mmd"

See [behavioural diagram conventions](diagrams/README.md) for selection, authoring, and review rules.
