# Trader Console API

Install the `console` extra for this integration (`uv sync --extra console`), or `full` for the complete development/runtime toolset.

`trader_console_api` is Trader's outward-facing HTTP application boundary, initially serving the Trader Console and
intended to grow into the primary human-facing way to interact with Trader. One process currently serves one
server-configured `ConsoleScope` and owns one bounded Psycopg connection pool.

The current application provides:

- authenticated reusable-component meaning, formal checking, exact human decisions and continuing public conversation commands through `/api/research`, with atomic revision receipts and bounded histories;

- authenticated, bounded reusable-component Library search and exact-version/history reads, with separate formal,
  technical and human-decision evidence and stable pagination across concurrent inserts;
- authenticated human hypothesis authoring, immutable revisions and exact downstream brief handoffs;
- source-free, owner-authorized candidate reads with revalidated implementation and admission lineage;
- explicit prospective protocol reads and human approve, deny or revision-request receipts, without execution;
- immutable scope and process configuration;
- injectable database-connection and request-principal composition points, plus explicit loopback human HTTP Basic sign-in in the normal entrypoint;
- read-only transactions for the currently implemented schema queries;
- startup admission against database compatibility metadata and exact relation shape;
- separate `/health/live` and `/health/ready` endpoints;
- `/api/context` for the first screen's configured environment/account, with an offline OpenAPI export; and
- general data resources for OHLCV datasets/bars, experiment/run discovery, and bounded backtest evidence detail; and
- an authenticated explicit maintained implementation admission command with real canonical Research reports, exact installed-source pins and owner-bound idempotent receipts; and
- an allowlisted strategy/risk catalogue plus side-effect-free backtest preflight with normalized definitions,
  coverage, warmup, budget, and warning evidence; and
- source-free selection of exact admitted registered Python strategies through existing managed isolation; and
- explicit Console-owned immutable definition storage with bounded list/get/revision routes (installed separately); and
- authenticated named experiment metadata with optimistic edits, immutable command membership and existing-worker producer publication; and
- durable execution command records with idempotent submit and bounded status/list reads; and
- an injected worker seam with lease claims, deterministic run IDs, heartbeats, terminal outcomes and explicit ambiguity
  reconciliation, composed with the canonical BacktestRunner in the separate worker process; and
- a typed ResearchJob worker seam for approved experiment handoffs, with bounded leases, typed child evidence, and
  expired-lease reconciliation that prevents duplicate producer runs; the worker composition includes a concrete
  `BacktestRunnerResearchProducer` that resolves pinned protocol inputs and retains a canonical `backtest_run`; and
- a `trader-console-worker` entrypoint that binds the explicit core YAML config and polls the local queue; and
- saved comparison-view definitions bound to one experiment and scope, with live eligibility explanations; and
- saved data-scope alternative comparisons that retain independent evidence and explicit compatibility exclusions; and
- a read-only `/api/paper/runtime` projection for paper session, freshness, portfolio, orders, fills, risk, and
  explicitly unavailable reconciliation/halt evidence; and
- an authenticated `/api/paper/commands` boundary for human-authorized, admission-validated, idempotent paper
  start/pause/stop/halt/reconcile requests with durable audit receipts; and
- a redacted `/api/agent-sessions/{session_id}` workspace for human-owned session evidence and durable
  state-admitted interrupt/resume/cancel/inspect intents, applied by the separately composed
  `trader-agent-session-worker`; and
- an authenticated persisted decision-basis read that carries exact run, Data, implementation and terminal evidence
  into the human review workspace, including explicit unassessed blockers and permitted reject/refine actions; and
- human next-decision commands that can retain exact agent-session graph and review-revision links in an immutable
  research decision, while checking canonical review session/revision metadata and pinned hashes; and
- dependency checks keep resource/read paths free of Trader execution, broker, research, MCP, Agent, and MLflow code;
  the paper-command adapter imports only the typed core operator-control boundary and never constructs a broker.

The manual research path additionally discovers exact admitted versions, retains scoped compatibility comparisons,
creates candidates and unapproved exploratory proposals, and admits an explicitly approved candidate to the existing
durable ResearchJob service. The browser cannot supply actor, deployment identity or approval. A separately composed
worker executes the pinned request. See the tutorial for this complete sequence and its supported scope.

Request handling follows an explicit `routers` → `services` → `repositories` direction. Routers translate HTTP,
services orchestrate application outcomes, and repositories own persistence and transaction policy.

The current slice exposes public configuration, health, database compatibility, local resource queries, the paper
operations read model, and Console-owned comparison-definition commands. Paper operator routes invoke the injected
authentication provider and require explicit human/operator principal namespaces; resource routes retain historical local-development reads while requiring exact owner/scope authority for named experiment evidence. The separate frontend consumes the comparison, evidence, and paper operations APIs.

The [stored-data qualification journey](docs/tutorial.md#4-qualify-existing-data-and-reopen-its-exact-scope) turns an
authenticated selection into a durable qualification command, real Data artifacts and an automatically saved exact scope.
The separate `trader-data-qualification-worker` publishes completion atomically; owner-bound status/list reads recover
progress after navigation or process restart. Frozen equity qualification
preserves source/calendar/action identity, and preflight/execution use the pinned immutable capture. Generic coverage
and optional study eligibility remain separate; raw action completeness is explicit.

The run-review paths expose a bounded whole-run chart, inclusive UTC range selection, exact fill pagination and
explicit ancillary coverage. Original first/last values and extrema survive declared reduction; producer metrics and
accounting stay authoritative. The same surface serves equity study child runs and crypto runs. See the
[whole-run chart and fill contract](docs/usage.md#whole-run-charts-and-exact-fills).

## Documentation

The separate [conversation worker](docs/usage.md#serve-research-conversations) consumes the same retained public
turns shown in Signals and Capital allocation. It composes the existing Supervisor, real specialist MCP sessions,
canonical Research stores and PostgreSQL checkpoints. It requires an explicit local or hosted model and finite host policy;
selectable profiles remain subject to qualification. Saving a turn or passing scripted integration tests does not imply
that the real-model acceptance gate has passed.

- [Run the dedicated demo](../../examples/console_demo/README.md)
- [Console frontend](../../apps/trader-console/README.md)
- [Architecture](docs/architecture.md)
- [Tutorial](docs/tutorial.md)
- [Usage reference](docs/usage.md)

The [runtime diagnostic guide](docs/usage.md#runtime-request-and-worker-diagnostics) follows a Console request
through its durable job and producer run. API and worker commands share human/JSON stderr settings; persisted
progress remains authoritative, with no new browser log viewer.

For the existing local database, configure [supported local human authentication](docs/usage.md#supported-local-human-authentication)
and choose **Connection → Sign in**. The browser retains the exact configured human identity; missing credentials
keep protected workflows closed. This single-user loopback composition does not secure a remote deployment.
