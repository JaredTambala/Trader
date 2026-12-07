# Environment And Local Services

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

This repository uses local env files for machine-specific runtime settings. Do not commit populated env files.

The maintained Console frontend is installed from `apps/trader-console/package-lock.json`. There is no Python
`ui` extra or dependency group; Reflex and Plotly are not required for the Next.js/ECharts application.

## `local.env`

`local.env` is read by the local MCP research server and Data Agent LLM policy runtime. It is ignored by git.

Treat `local.env` as control-plane configuration. It should contain MCP transport, tool registration policy, runtime
permission gates, and agent/LLM settings. It should not contain broker, Postgres, or Alpaca secrets that are consumed
by trader runtime YAML files.

Do not try to make `local.env` and `.env` share responsibility for the same runtime. Duplicated-looking values are fine
when they preserve separation of concerns. Prefer explicit duplication over hidden coupling between MCP startup and
tool execution.

Create it from the tracked template:

<!-- verified: integration:configuration tests/trader/config/test_config.py tests/trader_agents/application_runtime/test_session_pins.py -->
```bash
cp env.template local.env
```

Then edit `local.env` for your machine.

## Safe Defaults

The template keeps mutating or external capabilities disabled:

- `TRADER_MCP_ALLOW_BROKER_MUTATION=false`
- `TRADER_MCP_ALLOW_RAW_SQL=false`
- `TRADER_MCP_ALLOW_SYMBOL_PROVIDER_DISCOVERY=false`
- `TRADER_MCP_ALLOW_DATA_LOADING=false`
- `TRADER_MCP_ALLOW_BACKTESTS=false`

Keep broker mutation and raw SQL disabled. Enable provider symbol discovery or data loading only for a bounded local workflow where you understand the side effects.

## Agent LLM

### Engineering's isolated coding workspace

Engineering's candidate checks require a working Docker connection from the environment running Trader, plus an
immutable image containing Python, pytest and Ruff. On Windows with Trader in WSL, starting Docker Desktop alone is
insufficient: enable the actual distribution under Settings → Resources → WSL Integration. A Windows Docker client
working successfully does not prove the Linux client can mount the Linux candidate directory. See the
[Docker WSL setup reference](https://docs.docker.com/desktop/features/wsl/).

The host explicitly sets `TRADER_MCP_ALLOW_CODING_WORKSPACE`, `TRADER_MCP_CODING_WORKSPACE_ROOT`,
`TRADER_MCP_CODING_REPOSITORY_ROOT`, `TRADER_MCP_CODING_REPOSITORY_REVISION` and `TRADER_MCP_CODING_CONTAINER_IMAGE`.
The repository root is the frozen, inspectable source snapshot; the separate workspace root contains disposable
candidate files. The image must use `repository@sha256:<digest>`, not a mutable tag. Missing configuration leaves
coding unavailable; there is no fallback to executing generated code on the host.

Before real Engineering qualification, run `tests/cross_package/qualification/test_agentic_sandbox_qualification.py`
with `TRADER_VERIFICATION_PROFILE=controlled_agentic_research_v1`, `TRADER_VERIFICATION_RETAIN_PHASE=AGENTIC_SANDBOX`
and the explicit image setting. Its real-container checks verify compile/lint tool execution, unprivileged identity, absent host secrets,
read-only files, no external network, resource bounds, cleanup after deadlines and excessive output, and refusal to
fall back to host execution. This proves the coding boundary only; the subsequent independent component validator
and actual model-driven authoring journey have their own acceptance gates. The deployed image digest and check
results belong in the campaign evidence, rather than becoming a machine-specific repository default. Build the image
from the frozen source revision: a successfully isolated older image can still lack the component interfaces that
new source requires. Check the required imports in that exact image before model-driven Engineering work.

### Local code-server investigation

The researcher opens the candidate directory in a browser editor and runs Python in its integrated terminal. The
editor uses the same Python base image as the coding runner. Its writable mounts contain the selected investigation
and a separate private editor home. Keep the editor home outside the candidate directory so packaging a candidate
cannot collect the editor password. Files survive container replacement on these two local mounts.

The [Compose service](../containers/research-workspace/compose.yaml) targets Linux/amd64 with Docker Compose and a
systemd user session in WSL. For a new investigation, create two private directories owned by the WSL user. Set
`TRADER_CODING_IMAGE` to the installed Trader coding image's repository and digest, `RESEARCH_CANDIDATE_DIR` to
the absolute path the author writes to, and `RESEARCH_EDITOR_HOME` to the other directory. The default UID and GID
are 1000. Override `RESEARCH_UID` and `RESEARCH_GID` for a different owner. These four identity/path settings and
the image reference can live in a private Compose environment file.

For the volume demonstration, the project is `trader-volume-pilot` and the environment file is
`.trader-development/volume-workspace/compose.env`. From the repository root launch
`docker compose -p trader-volume-pilot --env-file .trader-development/volume-workspace/compose.env -f containers/research-workspace/compose.yaml up -d --build`.
The first build fetches the upstream code-server archive and verifies its SHA-256 digest. Execution remains local.
The editor listens on `editor.sock` inside its private home and has no container network. With the absolute
editor-home path set in the shell as `RESEARCH_EDITOR_HOME`, run
`systemd-run --user --unit=trader-volume-pilot-http --socket-property=ListenStream=127.0.0.1:18843 /lib/systemd/systemd-socket-proxyd "$RESEARCH_EDITOR_HOME/editor.sock"`
once per user-session start. This relays the Windows localhost connection to the Unix socket. A second editor needs
its own directories, project name, service name and loopback port.

For standalone operator access, open `http://127.0.0.1:18843/?folder=/workspace`. The default generated login password is in
`.config/code-server/config.yaml` under the private editor home. Open **Terminal → New Terminal**. The terminal
starts in the candidate directory and uses the container's Python. Interactive runs help diagnose the current working
copy. Independent admission uses a separately identified source snapshot and its fixed cases.

To embed that editor, set the API's `TRADER_CONSOLE_RESEARCH_EDITOR_PORTS` to a JSON object mapping the
research conversation's exact ID to its editor's loopback port. Give each investigation a distinct port. In the Console web process, set
`TRADER_EDITOR_CONSOLE_ORIGIN` to the exact browser origin and `TRADER_CONSOLE_API_ORIGIN` to the API origin.
Both must be local HTTP addresses with an explicit port, such as `http://127.0.0.1:18950` for the web process.
Set `TRADER_EDITOR_TARGETS` to a JSON map of editor ports to host paths. A single entry looks like
`{"18843":{"socket":"/home/operator/editors/one/editor.sock","passwordFile":"/home/operator/private/editor-one"}}`.
The password file contains the existing native editor password. Keep it readable only by the Console operator
(mode 0600), outside version control and all container mounts. Keep native password authentication enabled.
Give each editor its own service password and, if supplying a hashed password, a separately salted Argon2
verifier. The Console sign-in is a separate credential. A different salt alone cannot protect a shared
password if an editor discloses it.

Dedicate each running editor, port and workspace to one investigation. When retiring it, stop the editor
and close its connections. Give the replacement a fresh workspace, service password, verifier and unused port.
If the port must be reused, first remove its binding and restart the Console web process to invalidate
outstanding launches. Retire the old editor before exposing the replacement at that port. Changing the
conversation binding alone leaves existing native editor sessions active.

Sign in to the Console and choose **Code workspace**. The web server checks the conversation through the API,
then exchanges a single-use, 30-second ticket on the assigned editor host. Only the web process reads the
password. It signs in through the editor's Unix socket and sets a browser cookie scoped to that editor host
with a one-hour browser lifetime. Expiry limits how long the browser keeps the cookie. Stopping the old editor
and replacing its credential also invalidates the old native session when reassigning a port. Use a local browser that supports partitioned cookies and resolves `*.localhost` to loopback.
This setup was verified in Chromium. The ticket exchange runs in one web process, so a restart invalidates
outstanding tickets. **Editor options → Reload editor** starts a fresh exchange. **Open in new tab** uses
the same sign-in. Opening an editor does not authorize an Engineering run.

For a live worker, configure the conversation worker with the same port map and set
`TRADER_CONSOLE_RESEARCH_EDITOR_SOURCE_ROOT` to an absolute directory outside its private coding workspace.
Create a directory beneath it named for the exact conversation ID. Set `RESEARCH_AUTHORED_DIR` to that
directory in the editor’s Compose environment. Add `-f containers/research-workspace/authored.yaml` after the
base Compose file when starting the editor. The worker needs its usual approved coding capability and pinned
check image. The API and editor by themselves do not start an agent.

During authorized implementation, open **authored** in the editor. Each candidate revision has its own
directory. Its `candidate` folder contains the files written through the coding tools. The mount is read-only.
For a numerical revision with independent cases, the editor shows the exact definition directory under **authored**. That directory contains `review.json`, the terminal replay command `rerun.py`, and one candidate directory per attempt. From the revision directory, run `./rerun.py` or `python rerun.py` as the editor user. Both print the definition and source digests and the result of every case. For the volume investigation the worker policy allows 48 tool calls and 24 mutations per turn, which cover workspace creation, writing, packaging, submission and verification. The separate human grant bounds the number and duration of source checks. By default it checks the most recently opened attempt. Pass an earlier workspace ID with `--workspace` to replay that candidate.
Run tests there for inspection, or copy the files into the writable investigation folder to try a change.
The dialogue shows the most recent reported action and time for each participating agent while the attempt
runs. A queued turn can wait before the first agent reports. The conversation retains the outcome after it ends.

Stop the browser listener with `systemctl --user stop trader-volume-pilot-http.socket trader-volume-pilot-http.service`
and repeat the Compose command with `down` in place of `up -d --build`. Both local directories remain available for
the next start.

### Model connection

The active development profile uses an exact digest of local Ollama `lfm2.5:8b`. The package profile, environment, and
served model must agree. `local.env` may contain:

<!-- verified: integration:local-model tests/trader_agents/model_runtime/test_local_model_behavior.py -->
```bash
TRADER_AGENTS_LLM_PROVIDER=ollama
TRADER_AGENTS_LLM_MODEL=lfm2.5:8b
TRADER_AGENTS_LLM_BASE_URL=http://localhost:11434
TRADER_AGENTS_LLM_TIMEOUT_SECONDS=120
```

Runtime composition fails before checkpoint execution if the required values or exact served digest do not match the
admitted profile. Credentials stay in the provider client and are not persisted in checkpoints or traces.

## MCP Data Config

The MCP server configuration is separate from the tool execution configuration.

The MCP server itself owns only:

- transport and environment label
- registered tool names and descriptions
- artifact root
- safety gates for disabled capabilities

Data tools may also need a trader runtime YAML when they execute. `TRADER_MCP_TRADER_CONFIG_PATH` points to that YAML when MCP data tools should use a real configured event store:

<!-- verified: integration:configuration tests/trader/config/test_config.py tests/trader_agents/application_runtime/test_session_pins.py -->
```bash
TRADER_MCP_TRADER_CONFIG_PATH=configs/example.yaml
```

Leave it empty for tests or no-op local MCP behavior. Tests may override these values in their process environment.

If that YAML contains substitutions such as `${PG_PORT}` or `${ALPACA_API_KEY}`, set `TRADER_MCP_TOOL_ENV_PATH` to the
runtime dotenv file used to expand those values:

<!-- verified: integration:configuration tests/trader/config/test_config.py tests/trader_agents/application_runtime/test_session_pins.py -->
```bash
TRADER_MCP_TOOL_ENV_PATH=.env
```

That file is loaded only when an affected tool builds the trader YAML. It is not required for MCP server startup,
tool registration, `mcp_health`, or `mcp_get_config`.

Execution code should not know whether it was called by MCP, a script, a test, or an agent graph. It should receive
typed inputs, explicit dependencies, and explicit policy. The caller may prepare those dependencies differently, but
the execution service should not read control-plane settings such as `TRADER_MCP_TRANSPORT`.

A bad trader YAML must not prevent the MCP server from starting, listing tools, or returning `mcp_health` / `mcp_get_config`. It should fail only when an affected tool executes, and that failure should be returned as a structured tool envelope.

## Runtime `.env`

For the [local Python replay](workflows/getting_started.md), both sample scripts expand `PG_HOST`, `PG_PORT`, `PG_DB`, `PG_USER` and `PG_PASSWORD` from the calling environment or repository-root `.env`. The Compose server uses its own defaults for database, user and password. Set the client to the same values and published port. The replay tutorial includes the complete clean-checkout commands.

The core trading runtime also supports a separate `.env` for values expanded by YAML configs, such as Postgres and Alpaca credentials. `.env` is also ignored by git and should not be confused with `local.env`.

## Disposable Postgres for development tests

For concurrent worktrees, follow the [shared development server procedure](development_harness.md#run-parallel-work-on-one-local-postgresql-server).
It uses the same extracted binaries with a restricted login for each application and test database.

Development persistence tests can use an explicitly owned local cluster without borrowing an operator database or
claiming frozen-release qualification. In standalone mode the `development_postgres_settings` fixture selects only the private
manifest named by `TRADER_DEVELOPMENT_PG_MANIFEST`. Missing selection skips; invalid selection fails. The existing
`PG_TEST_*` release fixtures retain their separate guard.

On Ubuntu 22.04, PostgreSQL 14 packages can be downloaded and extracted under ignored artifacts without a system
installation. The following preparation was exercised with the Ubuntu 14.24 packages. Use the downloaded package
set for this platform; the helper requires real `initdb`, `postgres` and `pg_ctl` executables and does not replace them
with a simulated database. The runtime and guard are checked by
`tests/cross_package/qualification/test_development_postgres.py`.

<!-- verified: integration:development-postgres tests/cross_package/qualification/test_development_postgres.py -->
```bash
mkdir -p artifacts/m1/pgsql
cd artifacts/m1/pgsql
apt-get download postgresql-14 postgresql-client-14 libpq5
for package in ./*.deb; do
  dpkg-deb -x "$package" extracted
done
```

From the repository root, provision a new run directory. Existing run directories are refused. Setup uses a random
database/role, SCRAM credentials, a private Unix socket directory and TCP bound only to `127.0.0.1`. It records the
actual cluster system identifier and process identity. Its JSON output contains no password; the private manifest is
mode 0600 and must not be copied into chat or committed.

<!-- verified: integration:development-postgres tests/cross_package/qualification/test_development_postgres.py -->
```bash
uv run python -m tests.cross_package.qualification.support.development_postgres provision \
  --binary-directory "$PWD/artifacts/m1/pgsql/extracted/usr/lib/postgresql/14/bin" \
  --root "$PWD/artifacts/m1/pgsql/run-example"
export TRADER_DEVELOPMENT_PG_MANIFEST="$PWD/artifacts/m1/pgsql/run-example/runtime.json"
uv run python -m tests.cross_package.qualification.support.development_postgres inspect \
  --manifest "$TRADER_DEVELOPMENT_PG_MANIFEST"
uv run pytest tests/cross_package/qualification/test_development_postgres.py \
  tests/trader_research/governance/test_postgres_conversations.py \
  tests/trader_research/methodology/test_postgres_components.py -q
uv run python -m tests.cross_package.qualification.support.development_postgres stop \
  --manifest "$TRADER_DEVELOPMENT_PG_MANIFEST"
```

The guard rejects another server, directory, role, database, process or marker, and rejects a frozen-release marker in
this development cluster. Tests keep their own schema boundaries and recheck the selected connection before cleanup.
Shutdown verifies the same identity and stops only the owned process. Stopped manifests cannot authorize later writes;
provision a fresh run for a new test session. Downloaded binaries and stopped cluster files remain local ignored
artifacts for inspection or explicit removal. This workflow does not change global services or the runtime `.env`.

## Research notebooks in VS Code

Research notebooks read their complete Postgres connection string from `TRADER_RESEARCH_DSN` in the kernel
environment. For a local VS Code kernel, add that variable to the repository's ignored `.env` file. The Python
extension loads the file selected by the workspace setting `python.envFile`, whose default is
`${workspaceFolder}/.env`. Keep the connection string out of notebook cells and tracked settings.

Open the Trader repository folder in VS Code and select its `.venv` Python kernel. After changing the environment
file, restart the notebook kernel and run the cells from the beginning. A running kernel retains the environment
it received at startup. A connection supplied when launching a separate Jupyter server belongs to that server's
kernels; a VS Code local kernel needs its own configured environment.

The [research tutorial](_packages/trader_research/tutorial.md#explore-session-returns-in-jupyter) describes the
retained snapshot and calendar settings used after the database connection is available.

## Verification isolation

Guarded Postgres verification uses the explicit `PG_TEST_*`, `PG_OPERATOR_*`, `PG_OPTUNA_TEST_*`, and
`PG_CHECKPOINT_TEST_*` families documented by the qualification procedure. Those tests never read the legacy/operator
`PG_HOST` family as a fallback. Locale and exact role/database ownership are part of the verification profile.

Provisioning is an explicit operator action. From the repository root, run
`uv run python -m tests.cross_package.qualification.support.postgres_verification provision --reset` only against the
dedicated verification database named by the complete guarded profile.

## Console database access

The Console read contract does not provision a service principal, PostgreSQL roles, grants, credentials, or
database-wide access policy. During local development, its migration DSN may use the existing developer database
identity. Run installation explicitly; API startup never runs it. The installer includes a bounded, transactional
version 9 scope-layout upgrade; review the [producer migration behavior](_packages/trader/event_store.md#upgrading-an-installed-version-9-scope)
before upgrading an existing deployment. External dependent objects block that upgrade and remain intact on rollback:

<!-- verified: integration:postgres tests/trader/event_store/test_console_read_contract.py -->
```bash
export TRADER_CONSOLE_MIGRATION_DSN='postgresql://migration-owner:secret@127.0.0.1:5432/trader'
uv run trader-console-read-contract install
unset TRADER_CONSOLE_MIGRATION_DSN
```

`TRADER_CONSOLE_DATABASE_URL` is the API/deployment extension point. It may initially contain a local DSN. A later
deployment can resolve it from a secret manager, managed identity, database proxy, or environment-specific IAM adapter
without changing repository queries or the producer-owned schema. The current compatibility queries use short
read-only transactions regardless of how the connection is authenticated. This is not a package-wide restriction on
future command operations.

Verify the installed relation shapes and compatibility metadata with any identity intended to perform Console reads:

<!-- verified: integration:postgres tests/trader/event_store/test_console_read_contract.py -->
```bash
export TRADER_CONSOLE_DATABASE_URL='postgresql://developer:secret@127.0.0.1:5432/trader'
uv run trader-console-read-contract verify
unset TRADER_CONSOLE_DATABASE_URL
```

Verification reads catalogs and contract metadata only. It does not assess roles or claim that production IAM exists.
It fails on missing relations, column drift, or an incompatible contract version.

Before changing a database, use the impact report to see which declared consumers require the release. The offline form
needs no database or credentials; the connected form uses only the explicit Console database DSN and performs no write:

<!-- verified: integration:console tests/trader/event_store/test_console_contract_status.py -->
```bash
uv run python -m trader.event_store.console_read_contract status --offline
TRADER_CONSOLE_DATABASE_URL='postgresql://reader:secret@127.0.0.1:5432/trader' \
  uv run python -m trader.event_store.console_read_contract status
```

The report describes the version-1 API requirement and the producer's pending releases. It is a preflight explanation,
not deployment discovery or a registry of external products; each database consumer separately validates the relations
it declares and refreshes its own metadata after an explicit migration.

Start one local API process for one isolated scope after verification succeeds:

<!-- verified: integration:console tests/trader_console_api/application/test_lifecycle_and_health.py -->
```bash
export TRADER_CONSOLE_SCOPE_ID='paper-primary'
export TRADER_CONSOLE_SCOPE_DISPLAY_NAME='Primary paper account'
export TRADER_CONSOLE_SCOPE_ENVIRONMENT='paper'
export TRADER_CONSOLE_BROKER_ACCOUNT_DISPLAY_LABEL='Paper A'
uv run trader-console-api
```

The default listener is `127.0.0.1:8001`. Startup opens one bounded pool and admits only a compatible database schema.
`/health/live` reports process liveness; `/health/ready` rechecks schema compatibility in a fresh read-only
transaction. Neither route claims trading health, brokerage-account verification, or production authorization. Pool
size, acquisition/open/close timeouts, statement timeout, and presentation timezone are listed in the Console API
[usage reference](_packages/trader_console_api/usage.md).

### Existing local Trader data

The dedicated Console demo is intentionally empty. To inspect the existing local Trader market data, install the current
producer-owned read contract explicitly against the local `trader` database, then configure the API with
`TRADER_CONSOLE_DATABASE_URL=postgresql://trader:traderpass@127.0.0.1:5432/trader`,
`TRADER_CONSOLE_SCOPE_ID=trader-local`, `TRADER_CONSOLE_SCOPE_DISPLAY_NAME='Trader local data'`, and
`TRADER_CONSOLE_SCOPE_ENVIRONMENT=backtest`. Start `uv run trader-console-api` and the separate frontend; `/data`
then discovers the published `console_read` stock/crypto datasets and bounded OHLCV bars. This path reads the
producer-owned views only and does not copy, truncate, or otherwise mutate market-data rows. Keep the synthetic demo
available for isolated outage and compatibility exercises.

Run the contract verifier before replacing a working API process. The supported installer now upgrades the exact
version 9 `backtest_scope` layout transactionally to the canonical version 11 layout, rebuilding only its checked
producer-owned dependent views and retaining existing owners and grants. Unknown layouts or external dependencies
remain explicit blockers: retain the previous database/API, resolve the named dependency, and retry the installer.
Do not drop the schema or use `CASCADE` to force an upgrade. API liveness alone does not prove that the selected database
is compatible; check readiness and the published dataset inventory.

The local upgrade was verified on 25 October 2026: the `trader` database now publishes contract 11, with all
77,956,963 crypto bars and 1,579,151 stock bars retained. Exact source counts and relation identities matched before
and after; bar-row fingerprints used a deterministic bounded sample, while other source relations were fully hashed.
The normal API on `127.0.0.1:29976` admits scope `trader-local`, and the rebuilt frontend on `127.0.0.1:25059` targets
it. Browser navigation and hard refresh showed the real dataset catalog and OHLCV chart; public inventory reports
178 datasets and both experiment/run lists and existing comparison definitions return HTTP 200. Local schema-only
backup, source evidence, HTTP responses and browser screenshots are retained under `artifacts/console_scope_migration/`.

This verifies the producer upgrade and public market-data reads, with explicit remaining deployment gaps. Saved
data scopes require separate Console-owned storage: HTTP 503 `saved_data_scope_storage_unavailable` means the
selected database lacks the expected table shape. Use the explicit
`python -m trader_console_api.repositories.saved_data_scopes_schema install` command with the selected
`TRADER_CONSOLE_DATABASE_URL`, then run the same module with `status`. Installation is additive and safe to repeat;
it preserves existing scopes and does not create Data manifests or quality evidence. Follow the API
[saved-scope instructions](_packages/trader_console_api/usage.md#saved-exact-data-scopes) for the verified command.
Check `GET /api/data-scopes?limit=100&offset=0` through the selected API afterward. An empty HTTP 200 list proves
storage availability; saving and reopening a qualified scope additionally requires matching, existing Data evidence.
Do not manufacture manifest or quality references to turn a storage check into a research qualification claim.
On 25 October 2026 the supported installer and repeat installation both succeeded against `trader`, with `status`
confirming version 1 after each. Existing relation identities, owners and grants, and the full existing Console-owned
record counts and hashes matched before and after. The normal API's readiness, context and saved-scope list all
returned HTTP 200 for `trader-local`; the saved-scope list was empty. The producer evidence projection existed but returned no rows,
so this setup did not create a scope with invented evidence references. Installer and preservation evidence is retained
under `artifacts/console_saved_scope_setup/`.
One full real-run detail request exceeded a 45-second client limit, so full backtest
review and eligible comparison save/reopen are not qualified by this deployment check. These follow-ups belong to
the linked local deployment work rather than the producer migration. The previous isolated API on port 29975 remains
available for separate synthetic testing; the frontend now uses the real-data API.

The normal API entrypoint supports explicitly configured local human authentication. Configure the
[local provider](_packages/trader_console_api/usage.md#supported-local-human-authentication) before using protected
hypothesis, candidate, protocol or operator workflows; public dataset reads retain their local behavior.
Do not point the manual research test launcher or its fixed demo principal at the real database. Authentication
alone does not install the separate research bindings or qualify a complete human research journey.

Producer read views and Console-owned persistence are separate installation steps. The supported comparison installer
is `python -m trader_console_api.repositories.comparison_schema install`, using only the explicitly selected
`TRADER_CONSOLE_DATABASE_URL`; `status` checks the table shape. It is additive and safe to repeat, preserving existing
comparison definitions and producer data. Follow the API [comparison storage instructions](_packages/trader_console_api/usage.md#saved-comparison-views)
for installation and HTTP verification. A successful storage status does not establish API compatibility, eligible
comparison evidence, or a successful save/reopen journey; verify those through the selected API after its read contract
is admitted.

Rollback is an owner action and removes only the Console schema. It refuses to cross an unknown version boundary:

<!-- verified: integration:postgres tests/trader/event_store/test_console_read_contract.py -->
```bash
export TRADER_CONSOLE_MIGRATION_DSN='postgresql://migration-owner:secret@127.0.0.1:5432/trader'
uv run trader-console-read-contract rollback --confirm-version 2
unset TRADER_CONSOLE_MIGRATION_DSN
```

## Installation profiles

One distribution ships all seven package namespaces and their docs. The base installation supports core replay,
stock/crypto provider adapters and deterministic research services. It retains Alpaca, PostgreSQL, Pydantic, YAML and
environment loading; it does not install graph agents, PDF extraction or transport servers.

| Extra | Capability |
| --- | --- |
| `console` | FastAPI/uvicorn human API and backtest workers |
| `mcp` | MCP transport over deterministic research |
| `agents` | MCP plus LangGraph and PostgreSQL checkpoint integration |
| `knowledge` | PDF text extraction; plain text/Markdown works in base |
| `optimization` | Optuna integration |
| `ml` | MLflow prediction adapter |
| `full` | All maintained integrations above |

Use `uv sync --dev --extra full --group docs` for repository development and the full test suite. Feature installs use
`uv sync --extra console`, for example; later `uv run` commands must retain the selected extra, or use `--no-sync`
against that configured environment. The frontend still has its own npm lockfile. Missing optional integrations fail
with an installation instruction at their package or operation boundary; no fallback simulates the missing capability.

CI builds the wheel and runs `tests/cross_package/documentation/support/verify_installation_profiles.py` in fresh
environments for base and each extra, including a real empty replay without agent/PDF dependencies. Shipped docs are
checked separately. Runtime servers, external brokers, model loading and database roles still need their own configured
services; an import/install smoke is not those integration qualifications.

The normal API now supports [explicit local human sign-in](_packages/trader_console_api/usage.md#supported-local-human-authentication).
Generate `.env.console-auth` once for exact principal `human:jared`, scope `trader-local`, API origin
`http://127.0.0.1:29976` and frontend origin `http://127.0.0.1:25059`; load it alongside the existing database/scope
environment before launching the normal API. This file is private, mode `0600`, and ignored by Git. Open Connection
and choose **Sign in**; username `jared` and its generated password resolve the exact configured human rather than a
fixed demo identity. Keep the same file on restart. Protected routes still fail closed without valid credentials;
remote/multiuser deployment remains outside this local composition. The actual Chromium native Basic challenge,
authentication cache, exact identity status and reload were checked against these origins.

The separate hypothesis storage prerequisite was resolved on 25 October 2026. Canonical Research storage already
contained ten genuine Data loading artifacts; Console's hypothesis ownership bindings were absent. The supported
`trader_console_api.repositories.hypothesis_briefs_schema` installer, followed by `status`, repeat installation and
another `status`, added the bindings to the intended `trader` database. All pre-existing relation identities, owners
and grants, and full Research/Console record counts and hashes matched afterward. Follow the
[hypothesis storage instructions](_packages/trader_console_api/usage.md#human-hypothesis-and-candidate-evidence)
for the separate storage owners and availability check.

The normal authenticated API returns HTTP 200 with an empty hypothesis list for `human:jared` in `trader-local`.
The frontend's `/research` page and hard refresh show the genuine empty state with no browser errors. Evidence is
retained under `artifacts/console_hypothesis_setup/`. No authored brief or research approval was inserted into this
database to demonstrate availability; save/reopen behavior is checked separately in a disposable PostgreSQL database.
These checks establish hypothesis availability only; see the remaining deployment qualification limits below.

The human decision workspace additionally requires Research-owned next-decision projection storage in the selected
database. Explicitly install `PostgresResearchArtifactStore` with `ensure_schema=True`, verify the exact projection
catalog, repeat installation and verification, then authenticate and read the decision basis and bounded history.
Preserve existing records, relation identities, owners and grants. Follow the
[Research owner setup](_packages/trader_research/artifacts_and_persistence.md#explicit-postgresql-storage-setup)
and [Console availability checks](_packages/trader_console_api/usage.md#human-next-decision-record).

HTTP 200 with an unavailable basis and empty history is valid when a producer run lacks canonical Research evidence.
The workspace displays the missing-evidence reason and keeps **Record decision** disabled; installation must not
invent a run, scientific review, approval or human decision. Full run-detail reads can still take substantially longer
than bounded list or comparison reads. Whole-window chart navigation and the full scientific research journey require
separate qualification.
