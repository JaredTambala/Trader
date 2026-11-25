# Repository And Test Architecture

This document defines the permanent ownership model for Trader's source and test directories. Directory structure
communicates ownership; test level, execution cost, and external-service requirements are expressed separately through
module narratives, fixtures, and pytest markers.

Default pytest discovery is restricted to `tests/`; retained qualification artifacts and local scripts are not test
modules. Diagnostic test module basenames remain unique under the default import mode.

The repository completed its transition from 147 flat test modules containing 908 test functions. The flat layout and
its migration registers no longer exist. The final architecture is enforced directly from the checked-out tree.

## Source Hierarchy

Every source path follows the same decision sequence:

1. **Owning package:** the package accountable for the behavior or contract.
2. **Bounded context or control responsibility:** the domain capability or lifecycle responsibility within that
   package.
3. **Cohesive component:** a module or subpackage whose contents change for the same reason.

This is a placement rule, not a requirement that every package have the same depth. A small package should remain flat
while its modules share one responsibility. Empty taxonomic directories are not architecture.

### Package organizing principles

| Package | Internal organizing principle | Accepted dependency direction |
| --- | --- | --- |
| `trader` | Core platform contexts: backtesting, brokers, configuration, cycles, event storage, identifiers, market data, operators, portfolios, predictions, and runtime | Must not depend on maintained implementations, research, MCP, agents, or MLflow |
| `trader_standard` | Maintained prediction, risk, and strategy implementations | Depends on `trader` contracts |
| `trader_research` | Research contexts: foundation, governance, data, knowledge, methodology, coding, experiments, and research ML | Depends on `trader` and may compose `trader_standard` |
| `trader_mlflow` | Optional MLflow inference adapter | Depends on `trader` prediction contracts |
| `trader_mcp` | Protocol, catalogue/policy, capability tools, runtime composition, and observability | Adapts `trader_research`; its named composition root may construct documented providers |
| `trader_agents` | Contracts/state, model runtime, MCP policy and use, coordination, specialists, checkpointing, observability, and application runtime | Uses platform capabilities through `trader_mcp` |
| `trader_console_api` | HTTP routers, application services, repositories, API contracts, scope policy, and lifecycle | Router → service → repository; the current health/compatibility slice imports no Trader package, while future capabilities receive operation-specific boundaries |

Names describe enduring responsibilities. Work-item IDs, delivery checkpoints, dates, `new`, `legacy`, `misc`,
`common`, and undifferentiated `utils` are not bounded contexts.

### Console ownership

`trader_console_api` is a package owner. Its Python tests live under `tests/trader_console_api/` in the `application`,
`contracts`, `repositories`, `routers`, `scopes`, or `services` context that owns the asserted behavior. The permanent
repository verifier includes this owner and its closed context vocabulary.

Frontend unit, component, accessibility, and browser tests belong with `apps/trader-console/`. A test belongs under
`tests/cross_package/workflows/` only when the Python API/frontend seam or a complete multi-process workflow is itself
the subject. Node 24.20.0 and npm 11.19.0 are pinned by the application, and frontend CI uses its committed
`package-lock.json` with `npm ci` before lint, type checking, tests, contract-drift verification, and the production
build.

`trader_console_api` owns Pydantic and OpenAPI contract tests. The frontend owns generation and consumption of the
TypeScript client. Cross-package tests own only the reproducibility seam between the checked OpenAPI artifact and the
generated client. HTTP backtest submission and review tests belong to Console and its cross-package workflows;
the retired in-memory core web API and its fake-worker tests have been removed.

The producer-owned `console_read` view contract remains under `trader` event-store ownership. Its deterministic tests
live in `tests/trader/event_store/`; its guarded PostgreSQL test uses the standard `PG_TEST_*` owner to prove stable
relation names, allowlisted projections, compatibility metadata, and rollback. API transaction and future IAM policy
belong to `trader_console_api` and deployment tests rather than this producer migration.

## Dependency Direction

```text
trader_standard ------> trader <------ trader_mlflow
       ^                  ^
       |                  |
       +------ trader_research
                      ^
                      |
                  trader_mcp
                      ^
                      |
                 trader_agents

trader --publishes SQL contract--> console_read <--reads-- trader_console_api
```

An outer application composition root may import concrete implementations to construct a process. That exception does
not authorize protocol adapters, domain services, or agent logic to import across arbitrary package boundaries. The
composition module must be identifiable, documented, and covered by a dependency test.

Three explicit boundaries deserve particular attention:

- Research knowledge persistence lives under `trader_research.infrastructure.postgres.knowledge`; core does not own
  or export its schema, records, or store.
- The provider-neutral inference adapter profile lives in `trader.predictions`; research and `trader_mlflow` both
  depend inward on it.
- Concrete MCP process construction lives in `trader_mcp.runtime.composition`. Protocol registration and capability
  adapters consume typed runtime dependencies and cannot import concrete providers directly.

An MCP-to-Agents dependency is prohibited. Agents call MCP; MCP never imports agent code.

## Test Ownership

A test belongs to the package whose behavior it asserts. Importing a lower-level dependency to construct inputs or
exercise a public contract does not transfer ownership to that dependency.

Use this placement procedure:

1. State the behavior or contract that would be broken if the test failed.
2. Name the package that owns that behavior.
3. Select the package's bounded context or control responsibility.
4. Name the cohesive subject in the module filename.
5. Record the test level and collaborator reality in the module narrative.
6. Apply markers for Postgres, local-model, container, compiler, notebook, or subprocess requirements.

Use `tests/cross_package` only when the seam itself is the subject and no single package owns the assertion. Calling
two packages in one test is not enough. Accepted cross-package contexts are:

- `boundaries`: dependency direction and repository architecture;
- `documentation`: executable learning material, links, and distribution contents;
- `workflows`: behavior whose subject is a complete multi-package flow; and
- `qualification`: explicitly guarded release and controlled-environment gates.

## Test Tree

```text
tests/
  trader/
    <core-context>/
  trader_standard/
    <implementation-family>/
  trader_research/
    <research-context>/
  trader_mlflow/
    inference/
  trader_mcp/
    <protocol-or-capability-context>/
  trader_agents/
    <control-responsibility>/
  trader_console_api/
    <application|contracts|repositories|routers|scopes|services>/
  cross_package/
    boundaries/
    documentation/
    workflows/
    qualification/
  support/
```

The approved top-level context vocabulary is:

| Owner | Contexts |
| --- | --- |
| `trader` | `backtest`, `broker`, `config`, `cycle`, `event_store`, `identifiers`, `market_data`, `operator`, `portfolio`, `predictions`, `runtime` |
| `trader_standard` | `predictions`, `risk`, `strategies` |
| `trader_research` | `coding`, `data`, `experiments`, `foundation`, `governance`, `knowledge`, `methodology`, `ml` |
| `trader_mlflow` | `inference` |
| `trader_mcp` | `catalogue_policy`, `observability`, `protocol`, `runtime`, and capability families below `tools/` |
| `trader_agents` | `application_runtime`, `checkpointing`, `contracts_state`, `coordination`, `mcp`, `model_runtime`, `observability`, `specialists` |
| `trader_console_api` | `application`, `contracts`, `repositories`, `routers`, `scopes`, `services` |
| `cross_package` | `boundaries`, `documentation`, `workflows`, `qualification` |

Package-specific helpers and fixture data live below their owning package and context. A support directory may sit
beside the tests that consume it. It is not itself a test-level or ownership axis.

### Root exceptions

The test root contains exactly four shared assets:

- `tests/__init__.py` enables explicit imports across the test tree;
- `tests/conftest.py` provides guarded fixtures used by multiple package owners;
- `tests/support/__init__.py` exposes the deliberately shared support namespace; and
- `tests/support/duckdb_store.py` provides the complete in-process EventStore double used by core, maintained
  implementations, research, MCP, agents, and cross-package workflows.

No root-level `test_*.py` module or `tests/fixtures` directory is permitted. A new root support asset requires evidence
of multiple independent package owners and a corresponding architecture change; convenience alone is insufficient.

## Narrative Contract

Every test module explains five facts in its module docstring:

- `Subject`: the production behavior and owning boundary;
- `Level`: unit, contract, adapter integration, workflow, or qualification;
- `Collaborators`: which collaborators are real, fake, stubbed, or external;
- `Guarantees`: the observable behavior protected by the module; and
- `Non-goals`: behavior the module deliberately does not prove.

A compact module narrative can use this form:

```text
"""Contract tests for coordinator routing to the Data specialist.

Subject: Coordinator ownership of one specialist handoff.
Level: In-process contract.
Collaborators: Real graph nodes with a fake MCP transport and fixed model output.
Guarantees: Correlated calls, returned evidence, and terminal status are observable.
Non-goals: Postgres recovery, live providers, parallel specialists, and model quality.
"""
```

Each test docstring states the causal scenario, observable result, and why the result matters to the contract. It must
add information beyond the function name. Test names use `test_<subject>_<condition>_<outcome>` when that reads
naturally.

Fixtures and helpers use domain names. Names such as `data`, `result`, and `helper` are acceptable only when their
scope makes their meaning unambiguous.

### Cohesion review

File size is a review signal, not a splitting algorithm. A module containing more than 20 tests or 800 lines requires
an explicit `Cohesion rationale:` in its module docstring. The rationale explains why the tests protect one contract
and benefit from remaining together. Mixed subjects split along production boundaries even when the file is smaller.

One deliberate large qualification split keeps the collected Postgres optimisation evidence-graph contract in
`tests/cross_package/qualification/test_postgres_optimization_evidence_graph.py` and its reusable graph builder in the
non-collected sibling `optimization_evidence_graph_support.py`. The helper is not a second owner; it supports the same
qualification context and is reused by determinism checks.

## Change Protocol

When adding or reorganizing tests:

1. Identify the owner and context from the asserted production contract.
2. Place the module directly under that owner/context, using a deeper responsibility subdirectory only when needed.
3. Keep assertion changes separate from physical relocation wherever practical.
4. Add the module narrative and contract-focused test docstrings before review.
5. Localize helpers and fixture data unless at least two package owners genuinely share them.
6. Update the owning package documentation when the work exposes or changes a boundary.
7. Update every active verifier, shell command, subprocess module path, and CI consumer in the same change.
8. Run the focused behavior, repository architecture, documentation, lint, and appropriately broader checks.

Execution requirements never determine directory placement. A Postgres test remains with the package contract it
protects; `pytest.mark.postgres` and its collaborator narrative state the environmental requirement.

## Permanent Enforcement

`tests/cross_package/boundaries/test_repository_test_architecture.py` enforces the checked-out architecture without a
legacy allowance or allocation manifest. It rejects:

- files or directories outside the closed root vocabulary;
- root-level tests and unapproved shared support;
- test modules without exactly one approved owner/context prefix;
- delivery-code directory names;
- missing module narrative fields or weak individual-test docstrings;
- oversized modules without a cohesion rationale;
- concrete-provider imports outside the MCP composition root; and
- Agent or MCP source modules outside their responsibility taxonomies.

The broader boundary suite verifies package dependency direction, core/maintained extension seams, SQL isolation, and
retired architecture surfaces. Documentation contracts verify package learning material, links, examples, notebooks,
and distribution contents.

Generic CI runs `pytest -m 'not postgres'`. Postgres cases require the guarded `PG_TEST_*` identity and are executed
explicitly against package/workflow paths or through their controlled qualification profile; a convenience CI database
with legacy `PG_*` variables is not a valid substitute.

Development integration has a separate explicit fixture, `development_postgres_settings`. It reads only
`TRADER_DEVELOPMENT_PG_MANIFEST`, never `PG_TEST_*`, legacy `PG_*` or operator credentials. The provisioning helper in
`tests/cross_package/qualification/support/development_postgres.py` creates an owned disposable local cluster, unique
database and non-superuser role, private random credentials and an admin-owned `development_control.runtime_identity`
marker. This marker makes no claim about frozen product bytes or release qualification. Existing `postgres_settings`
and frozen-release admission remain unchanged.

Before connection admission, the helper checks the private manifest permissions, current Unix owner, exact live
Postgres executable/PID and data directory. It then checks actual loopback address/port, database, role, UTC,
data directory, cluster system identifier, server version and run marker. A missing opt-in skips the development tests;
a supplied unsafe or stale identity fails. Tests write in UUID-named disposable schemas and call
`assert_selected_development_connection(connection)` immediately before dropping them. It never silently reconnects to
a different database. Guard failures have negative tests and the positive path uses a real server.

The conversation and component persistence tests use this fixture to verify restart, concurrent writes, immutable
history and rollback while the source tree is changing. They remain marked `postgres`. Results are development
integration evidence, not frozen-release evidence. See the
[local development database procedure](environment.md#disposable-postgres-for-development-tests) for provisioning,
inspection and shutdown. The helper leaves its private cluster files after shutdown for explicit local cleanup; they
are ignored artifacts, not committed credentials.

The local multi-track development harness can provision one disposable PostgreSQL database per worktree with
`tools/development_harness.py provision-db <track>`. A check that declares `requires_database: true` receives the
derived `PG_TEST_DB` only after that database exists, so concurrent worktrees do not share runtime tables. The
per-worktree database is the isolation boundary because parts of the current producer contract explicitly reference
the `public` schema.

The Console demo workflows are an explicit exception to the shared database identity: `CONSOLE_DEMO_TESTS=1` and
`CONSOLE_BROWSER_TESTS=1` provision a unique Docker Compose project, random loopback port and test-owned volume using
the demo's fixed local database identity. They never consume `PG_*` or `PG_TEST_*` credentials. Process/database
orchestration lives under `tests/cross_package/workflows/`; TypeScript unit tests and Playwright browser assertions
live under `apps/trader-console/tests/`. See the [demo](_examples/console_demo/README.md) and
[frontend](_packages/trader_console/README.md) for the executable checks and prerequisites.

The UJ-09 execution-to-decision campaign in
`tests/cross_package/qualification/test_uj09_postgres_browser_campaign.py` uses only its explicit `UJ09_PG_*`
profile. That profile must identify a disposable test database and a role allowed to create databases. Each run
creates a randomly named database, installs the producer's `public` tables and `console_read` views, and drops only
that owned database afterwards. Database isolation is necessary because the Console producer contract explicitly
references `public`; a search-path-only schema would not isolate the complete workflow. The campaign executes the
real MCP/worker producer and actual API/browser write, then reopens the same decision revisions in new processes.
It never seeds independent scientific reports. `UJ09_REQUIRED=1` fails on missing configuration; required CI installs
the pinned frontend toolchain and Chromium and retains the exact checkout/source digest, API-contract digest,
canonical evidence and recovery verifier. Negative HTTP payloads are separate from the positive producer chain.
The campaign selects its browser spec with `UJ09_BROWSER_CAMPAIGN=1`; ordinary Console scenarios skip that spec.
`UJ09_REQUIRED=1` also selects it, so missing run IDs, receipt paths or a valid create/reopen phase fail rather than skip.

With the pinned Node/npm toolchain, frontend dependencies and Chromium installed, configure every `UJ09_PG_HOST`,
`UJ09_PG_PORT`, `UJ09_PG_DB`, `UJ09_PG_USER` and `UJ09_PG_PASSWORD` value explicitly before running:

<!-- verified: integration:local tests/cross_package/qualification/test_uj09_postgres_browser_campaign.py -->
```bash
UJ09_REQUIRED=1 uv run pytest tests/cross_package/qualification/test_uj09_postgres_browser_campaign.py -m postgres -q
```

This architecture governs ownership and verification structure. It does not change product behavior, public APIs, or
the meaning of test assertions.


The persisted specialist Console campaign in
`tests/cross_package/qualification/test_specialist_console_postgres_browser.py`
uses an explicit `SPECIALIST_CONSOLE_PG_*` disposable database profile, creates its
own unique database, and launches real API, Next.js and Chromium processes. With
`SPECIALIST_CONSOLE_REQUIRED=1`, missing inputs fail instead of skipping. Its
verifier retains complete source-file hashes including untracked sources, the
canonical identity-tamper matrix, and fresh-process/browser reopen evidence.
The `uj09-qualification` CI job also runs this separate specialist seam and retains
its verifier. No live-model or scientific qualification is implied.

## Shared logging boundary

`trader_logging` is a distribution-level, standard-library-only module rather than a trading package. Its contract
serves all backend packages without importing any of them. Cross-package boundary tests own its common rendering,
safe fields, process/thread/async correlation and import/handler isolation. Domain-specific logging tests remain
with each producer's existing package/context. The module is shipped explicitly via setuptools `py-modules`.

## Hot-path evidence ownership

`tests/cross_package/qualification/hot_path_campaign.py` exercises real replay, research admission, PostgreSQL and
fresh-process evidence readback across separately selected source trees. The pure equivalence and budget oracle lives
in `hot_path_evidence.py`; deterministic workloads, phase measurements and instrumentation have separate helper modules.
The suite retains five alternating pairs and explicit pass/fail/inconclusive verdicts. Microbenchmarks explain a
result but cannot qualify full-run throughput or durability. See the [core testing guide](_packages/trader/testing.md#hot-path-performance-and-equivalence).

Maintained scalar/observation characterizations and calculation-count checks belong to
`tests/trader_standard/strategies/test_signal_evaluation.py`, with frozen reference inputs/results in its `fixtures`
directory. These parameterized edge cases share one evaluation contract; they are kept together so the same numerical
and failure oracle applies to all maintained signals. Runner timing and log clocks belong to
`tests/trader/backtest/test_elapsed_time.py`. The existing E1–E8 public-extension qualification supplies independent
known-answer economic checks; matching two implementations alone is insufficient.
