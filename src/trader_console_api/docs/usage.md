# Trader Console API Usage Reference

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

## Establish who is connected and what is ready

A Console process serves one configured scope. When a new client opens Connection, it needs three answers. Which environment did this process identify? Can the API answer now? Can it read the expected PostgreSQL schema? A fourth question, whether that environment contains any bars or runs, needs a resource query.

For example, the dedicated demo can return a synthetic context, a live process and a ready database while its dataset list is empty. That is a usable connection. If a previously ready database goes offline, the process can still answer context and report a readiness issue. A program that treats an empty response list and a failed request identically would hide the difference.

### First-screen contract

The authenticated research conversation response includes an optional `editor_port` when the server has
bound a local code-server instance to that exact conversation. The conversation read checks the owner and
scope before returning the binding. The Console web server uses this same read to open the assigned editor. Code-server receives its own local login over its private socket. The Console credentials stay with the API.

The initial journey identifies configured context and connection availability; it does not show sessions, positions
or charts. Fetch `GET /api/context` for the existing `ConsoleScope`, and use the health endpoints below for availability.
All three responses use `Cache-Control: no-store`; context performs no database or broker query.

| Screen value | Response field or condition | Meaning |
| --- | --- | --- |
| Environment / synthetic indicator | `ConsoleScope.environment` | `paper`, `backtest`, or explicitly `synthetic_demo`. |
| Account | `broker_account_display_label`, `broker_account_binding` | Optional configured display text, never verified broker identity. A missing paper label stays unspecified; non-paper binding is not applicable. |
| API available | Successful response, or `/health/live` | Only process reachability. A network failure has no API JSON body. |
| Database schema available | `/health/ready` HTTP 200 | The configured database is reachable and compatible, not that trading is healthy. |
| Database unavailable/incompatible | `/health/ready` HTTP 503 with `issues` | Keep context visible and show the reason; Retry repeats the check. |

The context response includes `scope_id`, `display_name`, `environment`, `data_source_kind`, `isolation_kind`,
`broker_account_display_label`, `broker_account_binding`, and `presentation_timezone`. It contains no connection URL,
provider account reference, credentials or Trader principal. The environment itself is the synthetic indicator; there
is no redundant boolean. Configuration fields are not broker attestation.

For example, a synthetic context has `environment: "synthetic_demo"`, `broker_account_display_label: null` and
`broker_account_binding: "not_applicable"`. A database outage returns the existing `ReadinessResponse`:

```json
{"status":"unavailable","scope_id":"demo","contract_version":null,"issues":["database_unavailable"]}
```

Incompatibility uses the same HTTP 503 shape with compatibility issue codes such as `database_schema_too_old`.
The client should retain and display an unknown issue code safely rather than treat it as success. Loading and network
errors are client states; they are not fabricated API responses. If startup fails, no context is available to fetch.

### Health endpoints

| Endpoint | Success | Failure meaning |
| --- | --- | --- |
| `GET /health/live` | HTTP 200, process is responding | No database or trading check is performed. |
| `GET /health/ready` | HTTP 200, database schema is reachable and compatible | HTTP 503 for database loss or incompatible metadata/catalog after startup. |

Responses are non-cacheable. No endpoint accepts a DSN, schema, table name, scope override, account mapping,
environment, or capability from the client.

### Startup behavior

The lifespan creates and opens exactly one bounded pool, then inspects the compatibility row and exact stable relation
columns in one short read-only transaction. Missing metadata, an older incompatible contract, or column drift aborts
startup. The API never installs or repairs `console_read`.

The read-only transaction belongs to these queries. Implemented command services have separate authority and transaction contracts. For example, a named experiment execution writes a durable command under its authenticated scope.

### Dedicated local demo

The [demo walkthrough](../../../examples/console_demo/README.md) runs PostgreSQL on loopback port 55432 and the API
on 8001, independently of the existing Trader database. Bootstrap and compatibility repairs are explicit producer
commands outside API startup. Its `console-demo` scope is `synthetic_demo`, without a brokerage-account label or
trading rows. The frontend proxies `/api/context`, `/api/market-data/datasets`, `/api/market-data/bars`,
`/health/live` and `/health/ready`; CORS is not needed.

### Existing local Trader database

For real local market-data exploration, install the current producer-owned `console_read` contract explicitly against
the existing Trader database before starting the API. Configure `TRADER_CONSOLE_DATABASE_URL` with the local Trader
DSN, use scope `trader-local` with environment `backtest`, and start the API with `uv run trader-console-api`.
The `/data` workflow then reads the published stock view and returns bounded OHLCV rows from the existing
database. The API does not connect to raw Trader tables, copy data into the demo database, or repair the contract at
startup. Keep the dedicated demo for synthetic and failure-state checks.

Backtest review reads the producer-owned projections for both experiment-linked runs and standalone `BacktestRunner`
runs. Standalone runs are grouped under `standalone_backtests`; their lifecycle, indicator, signal, order, fill, and
position evidence remains visible even when no aggregate metrics snapshot or replay scope was published. Equity,
performance and exposure are reconstructed from persisted initial state, fills, fees and market bars; missing scope or
benchmark identity remains explicitly unavailable.

### Connect the local person

Choose a deployment before configuring the process. The operator supplies the database and environment. A local human signs in through the supported loopback composition. A client's account label, environment name or successful health check grants no command permission.

### Entry point

`trader-console-api [--host HOST] [--port PORT]` launches Uvicorn with the `create_app` factory. It binds to
`127.0.0.1:8001` by default. The supported local human authentication below requires an exact loopback binding. Remote authentication remains deployment-owned.

### Required environment

| Variable | Meaning |
| --- | --- |
| `TRADER_CONSOLE_DATABASE_URL` | Local DSN baseline consumed by the default pool factory. |
| `TRADER_CONSOLE_SCOPE_ID` | Stable, server-owned scope identifier. |
| `TRADER_CONSOLE_SCOPE_ENVIRONMENT` | One of `paper`, `backtest`, or `synthetic_demo`. |

Optional values are `TRADER_CONSOLE_SCOPE_DISPLAY_NAME`, `TRADER_CONSOLE_BROKER_ACCOUNT_DISPLAY_LABEL`, and
`TRADER_CONSOLE_PRESENTATION_TIMEZONE`. The brokerage label applies only to paper scopes and is safe display text, not
a provider account reference.

Pool and query bounds may be adjusted server-side with:

| Variable | Default | Accepted bound |
| --- | ---: | ---: |
| `TRADER_CONSOLE_POOL_MIN_SIZE` | 1 | 1–16 |
| `TRADER_CONSOLE_POOL_MAX_SIZE` | 4 | 1–32 and not below the minimum |
| `TRADER_CONSOLE_POOL_TIMEOUT_SECONDS` | 3 | greater than 0, at most 60 |
| `TRADER_CONSOLE_POOL_OPEN_TIMEOUT_SECONDS` | 10 | greater than 0, at most 120 |
| `TRADER_CONSOLE_POOL_CLOSE_TIMEOUT_SECONDS` | 5 | greater than 0, at most 60 |
| `TRADER_CONSOLE_STATEMENT_TIMEOUT_MS` | 10000 | 100–60000 |

### Application factory

`create_app(settings=None, *, pool_factory=create_connection_pool, authentication_provider=None)` returns the FastAPI
application. Passing settings avoids process-environment access in tests and alternate composition roots. A custom pool
factory owns later connection authentication; an injected `AuthenticationProvider` supplies Trader principals to the implemented human and operator
routes. Supplying all `TRADER_CONSOLE_LOCAL_AUTH_*` settings composes the supported local provider in the normal CLI and factory; without them protected routes remain closed. Fixed demo/test principals are confined to their isolated fixtures. The current health and public-context routes intentionally do not invoke it and are local-development
surfaces, not authenticated remote deployment.

The composition root wires routers to application services and repositories. HTTP code does not execute SQL, and
repository code does not construct HTTP responses.

### Supported local human authentication

For one trusted local operator, the normal entrypoint supports HTTP Basic authentication. Generate a private
credential once, then load that same file before each API restart. Choose the real human identity explicitly;
`human:jared` maps to browser username `jared`, and `operator:alice` maps to `alice`. The exact namespaced principal
is retained by the existing human services. There is no fixed identity, test principal or automatically inserted
frontend credential. The password is a generated 256-bit random secret, and the new file is mode `0600`; setup
refuses to overwrite it. Keep it outside version control.

<!-- verified: integration:console tests/trader_console_api/application/test_local_authentication.py -->
```bash
uv run python -c "from pathlib import Path; from trader_console_api.authentication import write_local_auth_environment; write_local_auth_environment(Path('.env.console-auth'), principal_id='human:jared', scope_id='trader-local', api_origin='http://127.0.0.1:29976', browser_origin='http://127.0.0.1:25059')"
source .env.console-auth
uv run trader-console-api --host 127.0.0.1 --port 29976
```

Supply the database and normal scope settings first. The credential scope must exactly equal
`TRADER_CONSOLE_SCOPE_ID`. The CLI API host and port must equal the credential's API origin. Partial settings,
agent/MCP principals, empty passwords, non-printable or non-ASCII password characters, whitespace,
remote origins and scope mismatches fail at startup.

| Variable | Meaning |
| --- | --- |
| `TRADER_CONSOLE_LOCAL_AUTH_PRINCIPAL_ID` | Exact `human:` or `operator:` identity; suffix is the default Basic username. |
| `TRADER_CONSOLE_LOCAL_AUTH_USERNAME` | Optional browser login name for the configured principal. |
| `TRADER_CONSOLE_LOCAL_AUTH_PASSWORD` | Private local password: nonempty printable ASCII without spaces. Setup generates a random value by default. |
| `TRADER_CONSOLE_LOCAL_AUTH_SCOPE_ID` | Exact server-configured scope allowed by this credential. |
| `TRADER_CONSOLE_LOCAL_AUTH_API_ORIGIN` | Exact HTTP loopback API origin including port, without trailing slash. |
| `TRADER_CONSOLE_LOCAL_AUTH_BROWSER_ORIGIN` | Exact HTTP loopback frontend origin including port, without trailing slash. |

Open **Connection → Sign in** on the configured frontend. The browser opens its native username/password dialog;
enter the configured login name and the password from the private file. A successful challenge returns to Connection,
which displays the exact principal and scope. No password is stored in application JavaScript or sent to another
site. `GET /api/authentication` checks current identity without opening a dialog; `?sign_in=true` explicitly requests
the Basic challenge and redirects to `/` after success. All identity responses are `no-store`.

To choose a local password, edit `TRADER_CONSOLE_LOCAL_AUTH_PASSWORD` in the private environment file and restart
the API with that file loaded. Changing the login name preserves the principal that owns the research history. Sign in again if the browser
has cached the previous credential.

The existing protected research/review/operator routes authenticate each request and keep their owner and scope
checks. Missing/malformed/wrong credentials return `401`; foreign Host or Origin, `Origin: null` and cross-site
browser fetch metadata return `403`, even with valid cached credentials. Forwarded identity/host headers supply no
authority. Nonbrowser clients may omit Origin and fetch metadata; they still need the credential and exact Host.
Public data/context/health routes retain their existing local behavior, so this is a loopback single-user composition,
not a remotely secured Console deployment or a multiuser account system.

HTTP Basic credentials live in the browser's authentication cache. There is no reliable application logout button:
close all browser windows and use a fresh browser session to end cached sign-in. Reusing the same private file across
API restarts preserves the credential. To revoke it, deliberately replace the file and restart the API; the old
password then fails. Neither a browser session nor this provider grants research approval or broker authority.
The browser challenge/cache/reload proof is `apps/trader-console/tests/e2e/local-authentication.spec.ts`; run it only
against an explicitly configured local deployment with the matching `CONSOLE_AUTH_*` credential environment.

## Integrate a client

Start with one operation a user can recognise. A Connection screen that checks the database calls `GET /health/ready`. In the [checked-in OpenAPI artifact](../../../contracts/trader-console/openapi.json), follow `paths → /health/ready → get → responses`. Both `200` and `503` point through `application/json → schema → $ref` to `#/components/schemas/ReadinessResponse`. Read the fields of that component before implementing the screen. For a successful response show availability for the configured scope. For a 503 show the returned issues. On a transport failure the client has no server payload to interpret.

The router implements the status distinction at the HTTP boundary:

<!-- verified: source-excerpt ../routers/health.py -->
```python
    payload = await service.readiness()
    if payload.status == "unavailable":
        return JSONResponse(
            status_code=503,
            content=payload.model_dump(mode="json"),
            headers={"Cache-Control": "no-store"},
        )
```

Apply the same reading to a command. Identify the request schema, required authority, response status and returned identity. Then find the read operation for that identity. A durable submission receipt is enough to reopen progress. The producer result needs its own evidence.

### Read an adopted signal for a study

Read `GET /api/library/components/{definition_id}/adoptions/{receipt_id}` as the signed-in researcher. Use the definition and adoption receipt from Library. The response uses the component detail shape with the implementation and technical report selected by that receipt. An ordinary definition read continues to describe the most recent check. Use the evidence endpoint for the selected report to page its saved case results. A receipt from another definition, researcher or scope is unavailable. An inconsistent evidence pin prevents the handoff from opening.

## OpenAPI export

Run from the repository root. Neither command requires a database, environment settings or external credentials.
The second command fails without modifying the artifact if it is missing or stale; the package test runs this drift
assertion as part of the normal test suite. The [frontend](../../../apps/trader-console/README.md) owns TypeScript
generation and its non-mutating drift check against this artifact.

<!-- verified: integration:console tests/trader_console_api/contracts/test_openapi.py -->
```bash
uv run python -m trader_console_api.openapi --output contracts/trader-console/openapi.json
uv run python -m trader_console_api.openapi --output contracts/trader-console/openapi.json --check
```

### Read data, prepare a definition and follow an ordinary run

Follow the retained objects in order. Read inventory, qualify the selected scope, and choose an admitted implementation. Preflight explains how Trader resolved the inputs. The named experiment gives the resulting execution a place you can reopen. The comparison and observation references explain what a human can retain after publication.

### Data resources

The current resource slice is deliberately bounded and consumes only the producer-owned `console_read` views. Every
collection returns `items` plus `page {limit, offset, total, has_more}`. General collection limits are server-validated
(1–5000); the market-data bars endpoint accepts up to 50,000 rows per window. All resource responses are
`Cache-Control: no-store`.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/market-data/datasets?limit=&offset=` | Discover available equity symbol, timeframe and source slices. The response also carries `discovery` capability evidence. |
| `GET /api/market-data/bars?asset_class=&symbol=&timeframe=&source=&start=&end=&limit=&offset=` | Return ordered OHLCV bars; `start` and `end` are ISO timestamps. |
| `GET /api/market-data/evidence?asset_class=&symbols=&timeframe=&interval=&bar_type=&provider=&source_policy=&start=&end=` | Resolve Data-owned manifest and quality evidence for one exact scope with explicit qualification state. |
| `GET /api/market-data/snapshots?limit=&offset=` | Authenticated metadata-only discovery of frozen equity captures and retained-calendar availability. |
| `POST /api/market-data/qualifications` | Authenticated durable admission of an exact existing-data qualification command. |
| `GET /api/market-data/qualifications` | Bounded owner/scope command history for recovery after navigation. |
| `GET /api/market-data/qualifications/{qualification_id}/status` | Cheap persisted progress and retained completion; no source revalidation. |
| `GET /api/market-data/qualifications/{qualification_id}` | Reopen an owner-bound receipt and detect canonical/source-content drift. |
| `POST /api/data-scopes` | Save one exact scope and matching manifest/quality references with an idempotency key. |
| `GET /api/data-scopes?limit=&offset=` | List saved exact scopes in the configured Console scope. |
| `GET /api/data-scopes/{saved_scope_id}` | Reopen an exact scope without widening or refreshing it. |
| `POST /api/data-scopes/{saved_scope_id}/revalidate` | Re-read producer evidence and persist `active`, `stale`, or `unavailable`. |
| `POST /api/data-scope-comparisons` | Compare two or more saved scopes while retaining independent evidence and explicit exclusions. |
| `GET /api/experiments?limit=&offset=` | Discover experiment IDs by published backtest-run membership. |
| `GET /api/experiments/{experiment_id}/runs?compatible_with_run_id=&limit=&offset=` | List runs and scope-fingerprint comparison eligibility. |
| `GET /api/runs/{run_id}?section_limit=` | Return one run and bounded performance/evidence sections. |
| `GET /api/runs/{run_id}/chart?start=&end=&max_points=` | Return bounded full-domain or selected-range chart observations with exact coverage and extrema. |
| `GET /api/runs/{run_id}/trades?limit=&offset=` | Return an exact fill page with complete source total, including offsets past the last fill. |
| `GET /api/runs/{run_id}/comparison-evidence?section_limit=` | Return comparison run identity, scope, producer summary, reduced whole-run chart and review evidence. |
| `GET /api/runs/{run_id}/risk-decisions?manager_id=&outcome=&cycle_id=&client_order_id=&limit=&offset=` | Return a bounded, filterable ordered manager-decision trace. |

The dataset response includes a `discovery` object with `catalogue_completeness`
(`complete`, `partial`, `stale`, or `unavailable`), `catalogue_freshness`, `can_discover`, and a separate
`load_capability` (`load_capable`, `discover_only`, or `unavailable`). Existing `console_read` rows prove stored
coverage only, so the default response is `partial` and `discover_only` until Data evidence supplies provider
catalogue and loading receipts. The Console never treats a visible symbol as proof of a complete provider universe.

#### Qualify an existing stored selection

`POST /api/market-data/qualifications` accepts `name`, `asset_class`, normalized `symbols`, `timeframe`, aware inclusive
UTC `start`/`end`, `provider`, optional bar `source`, optional `equity_snapshot_id`, and `idempotency_key`.
The frozen ID is selected through `/snapshots`; it is not a manually entered research artifact reference. Equity
source/feed/adjustment, extraction/security-mapping observations and corporate-action policy are validated from that
capture. `TRADER_CONSOLE_EQUITY_CALENDAR_PATH` configures retained calendar evidence at startup. No request field
accepts credentials, actor, filesystem path, arbitrary SQL, provider-loading intent or positive quality assertions.

Optional `equity_policy` requests study-specific eligibility with explicit `decision_clock` (New York local minute),
`history_minutes`, `maximum_age_seconds`, `normal_sessions_only` and `require_positive_volume`. Omit it for generic
stored-window coverage. The returned `policy` is null when no such decision-window claim was requested.

Admission returns HTTP 202 with a `DataQualificationJob`: `qualification_id`, authenticated `owner`, `scope_id`,
`status` (`queued`, `running`, `completed`, `failed`), named `phase`, attempt count, timestamps, optional item counts,
`error`, `result`, and `idempotent_replay`. The server retains normalized request intent before responding. A repeated
owner/scope/key returns that same command with `idempotent_replay=true`; a changed selection or policy under the key
is HTTP 409. Admission performs no provider request, source hashing or Data assessment. A separately started
`trader-data-qualification-worker` claims the command. Browser navigation or HTTP-process exit cannot cancel it.

Poll `GET /api/market-data/qualifications/{qualification_id}/status` for committed progress. `phase` describes the
current stage; item counts remain null where the producer has no honest measured count. Status reads do not fetch
source bars or claim freshly revalidated evidence. `GET /api/market-data/qualifications?limit=20&offset=0` lists this
human's admitted commands newest first, with `items`, `total`, `limit` and `offset`. Every public read requires the exact
owner and Console scope; foreign commands return HTTP 404. Retained receipts created before durable admission remain
accessible: status projects their actual completed evidence without inserting a fictional command or attempt history.

`completed` means the command committed; its `result.status` carries Data readiness. `result` is the existing receipt
with `manifest`, `quality`, optional `equity_quality`, warnings/limitations, `saved_scope` and exact `handoff`.
Complete coverage permits `qualified`; retained incomplete or excluded findings produce `blocked`. Minute equity
captures use the retained exchange calendar for regular-session coverage. Non-minute captures such as Alpaca `1Hour`
bars are assessed against the exact retained source window and are marked with `coverage_basis="retained_source_window"`;
the qualification does not infer a minute session grid or claim regular-session eligibility. Retain strategy warmup
bars before the requested replay start. Later changed or
missing canonical/input content produces `stale` when explicitly revalidated. The saved-scope vocabulary uses `active`
for qualified evidence and `stale` for both incomplete findings and later drift. Worker `failed` instead means that
computation or retention could not complete; its actionable error is not a fabricated Data result. Raw corporate-action
status remains `unqualified`, and generic coverage never claims scientific suitability.

Frozen minute completeness follows retained exchange sessions, including holidays, DST and early closes. The
continuous cadence report remains nested evidence; overnight closures cannot manufacture a coverage gap. Every
actually selected observation remains pinned by content identity. Bars outside regular sessions retain explicit
coverage limitations. The optional study assessment reports actual exclusions and does not silently relax them.

The command uses the standard bounded pool, at most 20 symbols/three years, and a 1,000,000-row source capture.
Mutable ingestion selections retain their 250,000-row bound. Optional equity policy limits output to 32 symbol/session
assessments. The worker reads source evidence under a repeatable-read snapshot; materialization, hashing and canonical
Data computation run outside the event loop. Its independent heartbeat keeps the lease alive during computation.
An expired pre-completion attempt can be claimed again, up to the configured attempt limit, using the same admitted
qualification identity. No artifact or saved scope exists until final publication.

The final short transaction locks and verifies current worker/attempt ownership, then commits canonical Data artifacts,
the saved scope, immutable receipt and completed job result together. A late obsolete worker cannot publish. A crash
before commit rolls all four back; a crash after commit leaves the completed receipt for exact recovery. Finalization
stops independent heartbeat updates before taking that write snapshot. Failed commands require a deliberately new key
for a fresh attempt; replaying their original key returns the retained failure. No hidden provider retry or automatic
experiment approval occurs.

Install the existing qualification schema explicitly before starting the API or worker; its installer now includes
the command table and preserves existing completion receipts. Both processes need the same Console database URL,
Console scope, and retained calendar path. The worker does not need a backtest YAML configuration. `TRADER_CONSOLE_POOL_MAX_SIZE` must be at least 2
(default 4), because the source snapshot and independent heartbeat use separate connections; the worker rejects a
single-connection pool before opening it.

<!-- verified: integration:console tests/trader_console_api/repositories/test_data_qualification_jobs_postgres.py -->
```bash
uv run python -m trader_console_api.repositories.data_qualifications_schema install
uv run trader-data-qualification-worker
```

`--once` claims at most one command. `TRADER_CONSOLE_QUALIFICATION_WORKER_ID` defaults to
`local-qualification-worker`; `TRADER_CONSOLE_QUALIFICATION_LEASE_SECONDS` defaults to 60,
`TRADER_CONSOLE_QUALIFICATION_MAX_ATTEMPTS` to 3, and `TRADER_CONSOLE_QUALIFICATION_POLL_SECONDS` to 2.
Command storage readiness is reported separately as `data_qualification_jobs`; storage availability does not prove an
idle worker is running. A command remaining queued calls for starting this worker.

`GET /api/market-data/qualifications/{qualification_id}` requires the same authenticated human and Console scope.
It verifies artifact payloads/status and selected source content rather than relying only on a producer view's stored
quality flags. `SavedDataScopeService.get` invokes this revalidation for qualification-owned scopes, so preflight
cannot bypass drift detection by omitting a separate receipt read. Frozen preflight and execution additionally verify
the complete retained parent digest and source, use only retained coverage/warmup, and never fall back to mutable bars.
The selected trading window is qualified; preceding warmup remains separately retained source history.

The installer and complete positive/negative HTTP/PostgreSQL contracts are verified by
`tests/trader_console_api/repositories/test_data_qualifications_postgres.py`. Core replay isolation is verified by
`tests/trader_console_api/services/test_equity_snapshot_replay_postgres.py`; the tutorial explains the normal journey.

#### Saved exact data scopes

The saved-scope boundary persists an immutable handoff containing normalized symbols or universe, asset class, timeframe
and interval, UTC window, source/provider policy, research role, creator, and exact Data manifest and quality artifact
references. It stores references rather than recalculating Data quality. Install the additive table explicitly:

<!-- verified: integration:console tests/trader_console_api/repositories/test_saved_data_scopes_schema.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  uv run python -m trader_console_api.repositories.saved_data_scopes_schema install
```

Reopening returns the original scope and current evidence state. Missing or superseded producer evidence remains
`unavailable` or `stale`; it is never silently refreshed or widened. A missing `console_read.data_scope_evidence`
projection fails closed as `unavailable`.

#### Saved-scope alternatives

`POST /api/data-scope-comparisons` accepts two to eight `saved_scope_ids` and an explicit set of comparison
dimensions. `source` and `window` are allowed by default. All other scope dimensions must match exactly; callers can
restrict the allowed dimensions further when a comparison protocol requires it. The response returns one
`alternatives` item per selected scope, each with its immutable identity and independent `MarketDataEvidenceResponse`,
plus every unordered `pairs` result. A pair is eligible only when all required dimensions match and both evidence
states are usable. Ineligible pairs preserve reasons such as `timeframe_mismatch`, `source_mismatch`,
`window_mismatch`, or `right_evidence_unavailable`; no bars are merged and no provider is silently preferred. Eligible
pairs report bounded numeric coverage deltas and leave quality findings, warnings, and provenance in their respective
alternative records.

The evidence endpoint binds the complete asset class, symbol set, timeframe/interval/bar type, UTC window, provider
and source-policy scope before returning manifest/quality artifact identity, coverage, findings, warnings and
provenance. An absent exact pair is `unavailable`; `complete`, `partial`, `stale`, `warning`, and `empty` remain
distinct producer states.

The run detail response keeps sections separate (`performance`, `comparison_summary`, `exposure`, `scope`, `equity_curve`, `comparison_curves`, `trades`,
`positions`, `assumptions`, `warnings`, `provenance`, `indicator_series`, `signal_markers`, `risk_composition`, `risk_summary`,
`risk_decisions`, `review_evidence`, `signals`, `orders`, `fills`, and `evidence_coverage`).
Producer reconstruction applies the selected run before its account timeline is built; comparison reads evaluate
performance only for their selected cohort. Run detail maps comparison availability from its already loaded comparison
summary, avoiding a second reconstruction for the run header. Indicator metadata is parsed once per retained event,
and the producer's run/clock index supports bounded ordered event reads. Deploy these query improvements and their
source index with an explicit producer read-contract reinstall; the API does not repair installed views. The normal
ten-second per-statement budget still applies to every section. A section limit bounds returned rows, while summary
metrics continue to use the full selected run. Detail arrays remain supported bounded prefixes; they are not full-run
chart or fill navigation. Each bounded array has a `section_coverage` entry: `returned_count`, `limit`, `has_more`,
and nullable `source_total`. The repository reads at most one extra row: totals are exact when complete and explicitly
unknown when truncated. This coverage describes the published projection, not whether the producer retained every
possible kind of research evidence. The browser requests 100 ancillary rows and uses the dedicated chart/fill paths.
`indicator_series` is the exact persisted observation stream for the run. Each point carries producer-declared `pane`,
`scale_group`, `unit`, and `series_kind` fields: `price` series are eligible for the OHLC pane, while secondary panes
use their declared scale group. `signal_markers.event_ts` comes from the recorded decision cycle, so markers bind to
the event timestamp rather than wall-clock insertion time. Missing or unknown display metadata stays explicit; the API
does not recompute indicators from market bars.

Risk sections are producer-owned evidence. `risk_composition` is the ordered manager chain with catalogue version,
fingerprint, manager identity, and typed parameters. `risk_summary` reports whether risk evidence was recorded and
counts approved, transformed, rejected, and blocked decisions. `risk_decisions` is bounded and ordered by decision
time, cycle, and manager position; each row retains the manager reason and normalized before/after order fields. The
dedicated risk-decision route accepts manager, outcome, cycle, and client-order filters with limit/offset pagination, so
the review can inspect a long trace without loading it into one run-detail payload.
`unavailable` means the run predates the risk evidence contract or did not publish it. The API does not infer a risk
block from a broker rejection or an absent fill.

#### Whole-run charts and exact fills

`GET /api/runs/{run_id}/chart` defaults to `max_points=1000`, accepting 100–5,000. Optional `start` and `end`
are inclusive ISO timestamps with explicit UTC offsets; naive or reversed bounds return 422. The response contains
`run_id`, `points` and `coverage`. A point retains the original `point_index`, precise `ts`, raw strategy/benchmark
equity, normalized growth, drawdown and per-series `segments`. All six values come from producer views; neither
selection nor zoom recalculates the account. Growth and drawdown retain their full-run bases before range selection.

`coverage.source_total` counts the complete published equity domain; `source_count` counts original observations in
the selected range; `returned_count` counts displayed observations. `full_start`/`full_end` and
`range_start`/`range_end` carry actual source `point_index` and timestamp, with null boundaries for empty domains.
`series_extrema` gives exact nullable `min` and `max` for each series in the selected range. Counts are exact even
when no points match. A null timestamp remains part of the unfiltered source domain but cannot match a bounded time
range. Missing comparison scope leaves normalized/drawdown values null; it does not erase raw equity.

The declared reduction is `bucket_first_last_extrema`. Small ranges within the display budget retain every row.
Larger ranges use at most `floor(max_points / 14)` consecutive buckets by source ordinal. Each bucket selects its
first and last rows and one deterministic minimum/maximum row for each of the six series, then deduplicates by source
index. At most 14 original rows per bucket cross the API boundary. Values are never averaged or rounded. This
preserves actual first/last values and global extrema while allowing intermediate observations to be omitted; the
chart is an overview rather than an export or proof of every local oscillation.

Each series' segment counter increases at null values or missing timestamps in the full source stream before reduction. Renderers
break a line when its counter changes, even if the null row was omitted. They use timestamp coordinates, retain
same-timestamp observations by index, and distinguish a zero value from a null. Independent reduced runs do not
acquire gaps merely because their selected timestamps differ. The browser keeps a full-run overview and makes a
fresh bounded request when an inclusive UTC range or zoom window is applied; **Full run** reloads the domain.

`GET /api/runs/{run_id}/trades` defaults to 50 rows, accepting 1–100, with a non-negative `offset`. `items` are exact
published fill rows, ordered by producer `trade_index` and deterministic row fields. The producer assigns direct
indices using fill timestamp, client order and stable source fill ID; snapshot arrays retain their ordinal. Equal
fill timestamps therefore remain distinct. `page.total` is an independent exact count, including an empty page after
the last fill; `has_more` is derived from that count. The table's **First**, **Previous**, **Next** and **Last** controls
reach every fill while bounding the page height. Each response uses one repeatable-read, read-only snapshot for
identity, counts and observations. Completed runs have stable pages; refreshing an active/partial run can change page
membership when new evidence arrives, so pages are not a cross-request frozen export.

The performance summary keeps fill counts and closed-trade statistics separate. A fill is one execution event; a
closed trade is a position reduction or closure. `strategy_trade_count`, hit rate, profit factor, expectancy and
realized P&L describe the closed-trade population when the producer published accounting metrics. An opening or
position-adding fill has a null per-fill `realized_pnl`; a closing quantity carries its realized result. Total return
comes from marked account equity and therefore includes open-position P&L and execution costs. The benchmark curve
is a frictionless equal-weight buy-and-hold account marked on the same timestamps, independent of strategy fills and
pending orders. A matched execution/cost comparison requires the matched-account workflow.

The dedicated comparison-evidence resource has five fields: `run`, `scope`, `comparison_summary`, `chart` and
`review_evidence`. Its chart uses the same whole-domain reduction and a 1,000-point display budget. `section_limit`
defaults to 1,000 and accepts 1–5,000 for retained review rows only. The workspace verifies eligibility and scope before
rendering and uses the chart endpoint for range changes. This replaces the earlier prefix-curve consumer. It does not
load full-detail indicator, trade or lifecycle streams. Unknown runs return 404; database failures return 503 with
`Cache-Control: no-store`. All queries retain the normal statement budget and producer read-view boundary.

Direct behavior is verified by `tests/trader_console_api/repositories/test_run_review_postgres.py`,
`tests/trader/event_store/test_console_trade_order_postgres.py` and
`tests/trader_console_api/routers/test_run_review_router.py`; the frontend owns range, gap and paging interaction tests.

Listing and saved-view admission use the producer's current comparison membership rule: an experiment-member run
with a non-null scope fingerprint has a comparison projection even when performance is unavailable. The canonical
comparison view left-joins performance, so these availability checks do not reconstruct it. PostgreSQL regression
checks keep the shortcut aligned with that rule, including foreign experiment and target-scope exclusions.

### Backtest definition and preflight

The Console exposes the maintained strategy and risk choices before a definition is persisted or queued. The catalogue
is an explicit, versioned allowlist; callers cannot provide import paths or arbitrary classes. Each profile advertises
typed parameters, bounds, supported asset classes/timeframes, lookback requirements, and (for risk) manager IDs and
reason codes.

Maintained implementations have a separate explicit human admission command. After **Connection → Sign in**, read
`GET /api/backtests/maintained-implementations` to inspect the finite installed choices: Bollinger re-entry,
maximum orders per run, and maximum position value per symbol. Discovery returns the current catalogue version,
content-addressed implementation version, adapter source SHA-256, complete source-manifest SHA-256, and actual retained
validation findings. It creates no artifacts. An unadmitted choice has no executable lineage.

For the selected `kind` (`strategy` or `risk_manager`) and `profile_id`, submit
`POST /api/backtests/maintained-implementations/{kind}/{profile_id}/admissions` with `idempotency_key`,
`catalogue_version`, `expected_implementation_version_id`, and `expected_source_hash` copied from discovery. The server
selects source and factories, invokes the canonical Research registration and kind-specific validation services, then
atomically retains their actual artifacts, projections and owner/scope receipt. Unknown fields, source code, imports
and actor overrides are rejected. The command has a 30-second application budget and returns `201`; an exact repeat
returns `200` and the same admission with `idempotent_replay=true`. Reusing the key with another request or submitting
an installed version that changed returns `409`. Missing explicit receipt storage returns `503`; run the module
`trader_console_api.repositories.implementation_admissions_schema` with action `install` under the explicit
`TRADER_CONSOLE_DATABASE_URL`, as with the other Console schema installers. Startup never installs it implicitly.

The receipt contains the complete actual `validation_report` and a source-free `lineage` only after passed admission.
Current strategy validation is a deterministic no-data smoke fixture (zero orders is expected); risk validation retains
its real bounded decision count. These findings prove interface/admission behavior, not the trading hypothesis or
scientific fitness. Chosen parameter values are validated separately during normal preflight and candidate creation.
Reopen `GET /api/backtests/implementation-admissions/{admission_id}` to revalidate the exact owner's receipt. Another
owner/scope receives `404`; altered canonical reports or installed maintained source cause `409` and require deliberate
inspection/readmission rather than automatic repair. No experiment approval is created by implementation admission.

Every authoring draft carries `strategy_implementation_lineage` and `risk_implementation_lineage`, populated from the
returned genuine admissions. They name the profile, exact implementation version, source SHA-256, validation-report
ID and summary, and authoring decision. `specification_id` is optional: implementation admission alone does not create
a strategy/risk specification; existing separately authored specification references remain inspectable. The normal
application composes a pooled read-only canonical resolver which checks both reports and the entire current maintained
source identity, rather than trusting a browser's passed summary. The separate worker repeats those checks before
constructing either executable. Missing or drifted evidence blocks preflight/execution. Saved definitions retain their
original exact lineage and must be deliberately revised when installed code changes.

Researchers can still produce canonical custom admissions through
[`submit_python_revision`](../../trader_research/docs/tutorial.md#check-an-editable-revision-against-your-own-inputs).
The generic `ResearchArtifactLineageResolver` resolves those passed reports for custom Research consumers; the normal
maintained definition flow uses `MaintainedResearchArtifactLineageResolver` and its finite catalogue. The custom seam
is verified by `tests/cross_package/workflows/test_python_revision_lineage.py`.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/backtests/maintained-implementations` | Inspect current finite installed source identities and actual admission findings. |
| `POST /api/backtests/maintained-implementations/{kind}/{profile_id}/admissions` | Explicit human exact-version canonical validation and atomic receipt. |
| `GET /api/backtests/implementation-admissions/{admission_id}` | Reopen owner/scope admission and reject source/report drift. |
| `GET /api/backtests/catalogue` | Return the current strategy/risk profile catalogue and its version. |
| `POST /api/backtests/preflight` | Validate the exact saved data-scope handoff, profile versions, admitted implementation/admission lineage, parameters, coverage/warmup and resource budgets, then return a definition fingerprint. |

Preflight requires `data_scope` with the saved scope ID, fingerprint, symbols or universe, asset class, timeframe,
UTC window, provider/source policy, and manifest/quality artifact references. It resolves that ID in the server-owned
Console scope and rejects client drift, stale evidence, unavailable evidence, and missing scopes with actionable
`data_scope_mismatch`, `data_scope_stale`, or `data_scope_unavailable` issues. Coverage remains a bounded check on the
selected symbols; it never replaces the selected manifest or quality evidence with a new aggregate scope. A valid
response includes an immutable `normalized_definition` retaining the handoff, per-symbol `coverage` checks, and a
SHA-256 `definition_fingerprint`; it has no persistence, command, worker, or producer side effect.

To persist a valid preflight draft, install the additive definition table explicitly; API startup and requests never
run DDL:

<!-- verified: integration:console tests/trader_console_api/repositories/test_backtest_definitions_schema.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  uv run python -m trader_console_api.repositories.backtest_definitions_schema install
```

The definition routes store only normalized Console intent and keep earlier revisions immutable:

| Endpoint | Purpose |
| --- | --- |
| `POST /api/backtests/definitions` | Preflight and create a first revision. |
| `GET /api/backtests/definitions?limit=&offset=` | List the latest revision for each definition in the server-owned scope. |
| `GET /api/backtests/definitions/{definition_id}` | Fetch the latest revision. |
| `POST /api/backtests/definitions/{definition_id}/revisions` | Preflight and append a new revision. |

Create and revision requests return HTTP 422 with the typed preflight response when validation fails, 409 when the
content fingerprint conflicts in this scope, and 503 when the explicitly installed table or database is unavailable.
The definition ID and scope are server-owned; clients cannot choose a database or write producer evidence. Durable
execution commands are a separate follow-on boundary.

The first durable command boundary records a submit request and makes it observable across API restarts. Install its
additive table after definition storage:

<!-- verified: integration:console tests/trader_console_api/repositories/test_backtest_executions_schema.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  uv run python -m trader_console_api.repositories.backtest_executions_schema install
```

| Endpoint | Purpose |
| --- | --- |
| `POST /api/backtests/executions` | Idempotently create one `queued` command for a persisted definition. |
| `GET /api/backtests/executions/{execution_id}` | Read durable command status and progress fields. |
| `GET /api/backtests/executions?limit=&offset=` | List bounded command history. |

The submit body contains a server-owned `definition_id` and caller-provided `idempotency_key`. A duplicate key in the
same scope returns the existing command. A separately started worker claims it, updates progress and the lease,
invokes the canonical `BacktestRunner`, and records a terminal or reconciliation-required outcome.

The repository also provides `BacktestExecutionWorker`, which claims one command with a bounded lease, reserves a
deterministic run ID, accepts progress callbacks, and independently renews its lease every third of the configured
lease duration while the executor runs. Source verification and replay preparation can therefore exceed one lease
without requiring an early replay cycle. Independent renewals repeat the latest actual measured counts (initially zero
with unknown total); timer and callback writes are serialized. Heartbeat loss prevents a successful executor result
from becoming completed. The timer stops before the terminal receipt write. The worker records `completed`, `partial`,
`failed`, or `reconciliation_required` outcomes through an injected executor port. The worker does not substitute a fake executor:
the deployment composition must provide the adapter that resolves the exact catalogue versions and invokes the
internal-broker `BacktestRunner`. The maintained adapter writes a canonical producer configuration snapshot
(`strategy`, `market_data`, `logging.persist`, and `backtest`) and, for a PostgreSQL worker, persists the typed
`BacktestResult` metrics snapshot after the runner completes. This keeps scope identity, benchmark and assumptions,
performance, curves, fills, positions, and warning evidence available when the review is reopened after worker
completion.

For a local worker process, set `TRADER_CONSOLE_BACKTEST_CONFIG_PATH` to the core Trader YAML configuration and run:

<!-- verified: integration:console tests/trader_console_api/application/test_worker_entrypoint.py -->
```bash
TRADER_CONSOLE_BACKTEST_CONFIG_PATH=./config/local.yaml \
  uv run trader-console-worker
```

Use `--once` to claim at most one queued command. The worker requires the definition and execution tables to have been
installed explicitly; it does not run DDL at startup. `TRADER_CONSOLE_WORKER_ID`,
`TRADER_CONSOLE_WORKER_LEASE_SECONDS`, `TRADER_CONSOLE_WORKER_MAX_ATTEMPTS`, and
`TRADER_CONSOLE_WORKER_POLL_SECONDS` are bounded worker settings. An expired lease with a reserved run is marked
`reconciliation_required`; an unreserved command is requeued until its bounded retry count is exhausted.
The worker also requires a successful lease renewal and terminal receipt write. If either loses ownership, it exits
without claiming success; a fresh worker inspection reconciles an expired reserved run instead of replaying it.
To recover an expired reserved command, start the normal worker so its existing claim pass marks that command
`reconciliation_required`. Inspect the retained command and producer run evidence before deliberately submitting a
new execution key or using the experiment's explicit rerun action. Keep the original reservation and evidence; exact
retry returns the same command, and neither lease reset nor automatic replay is supported. A fresh command receives
its own deterministic run identity.

A producer run or durable-result failure after execution starts likewise requires reconciliation, because persisted
events may already exist. A failure before producer execution can be recorded as `failed`, while a producer result
with failed cycles remains `partial` and retains its warnings.

The research-owned execution boundary is exposed as `ResearchJobWorker`. Its injected adapter receives one admitted
backtest `ResearchJob` and must resolve the pinned execution request into the canonical `BacktestRunner`; the worker
receives a deterministic run ID derived from the admitted request and does not accept arbitrary callables, strategy source, or broker credentials. The job store renews a bounded lease and
retains only typed child artifact refs and bounded issues. If the lease or terminal receipt cannot be retained, the
worker does not claim success; a fresh worker calls the store's expired-lease reconciliation pass, which records
`reconciliation_required` without replaying the producer.

The integrated UJ-08 path composes `ApprovedExperimentBacktestExecutor` above
that worker. It rereads the canonical `experiment_job_request`, proposal, and
approved protocol from the research artifact store, checks the request digest,
approval digest, actor, code/environment pins, and all upstream input hashes,
then calls `BacktestRunnerResearchProducer`. The producer rereads the pinned
implementation and Data evidence, builds passed canonical strategy/risk/backtest
specifications, and executes them through `run_backtest_specification` with the
worker's stable run ID and lease progress callback. The receipt names actual
specification IDs, implementation versions, and logical Data identity. Cost
names/units must have an explicit supported mapping; conflicting or unsupported
costs block before execution. A successful producer must
return a resolvable receipt whose run identity matches the admitted job;
otherwise the worker retains a typed partial or reconciliation blocker. The
adapter never accepts a copied protocol, arbitrary strategy source, broker
credentials, or an unverified child reference.
Cancellation is a durable terminal lifecycle command: a cancelled queued job
cannot be claimed later, while lease loss, partial output, and terminal failure
remain explicit reconciliation or failure states.

<!-- verified: integration:local tests/cross_package/qualification/test_uj08_integrated_campaign.py -->
```bash
uv run pytest tests/cross_package/qualification/test_uj08_integrated_campaign.py -q
```

The public Postgres campaign is a required CI qualification. It runs with
`UJ08_PG_*` settings against a disposable database whose name ends in `_test`,
creates a unique schema for the fixture, and drops that schema during cleanup.
Running it locally uses the same command with those five settings exported and
the `postgres` marker selected:

<!-- verified: integration:local tests/cross_package/qualification/test_uj08_postgres_campaign.py -->
```bash
UJ08_REQUIRED=1 UJ08_PG_HOST=127.0.0.1 UJ08_PG_PORT=5432 \
UJ08_PG_DB=trader_uj08_test UJ08_PG_USER=trader UJ08_PG_PASSWORD=traderpass \
  uv run pytest tests/cross_package/qualification/test_uj08_postgres_campaign.py -m postgres -q
```

This campaign uses actual stdio MCP, the canonical runner and specifications,
Postgres jobs/artifacts/checkpoints, and a fresh interpreter for both session
resume and complete evidence reconstruction. Scripted model responses qualify
lifecycle mechanics only. Concurrent Evaluation/Robustness preflights retain
missing-producer blockers and a blocked terminal outcome; no independent
scientific report is implied. Fault cases inject producer responses over real
job persistence. Required CI cannot skip its database profile or concurrent
claim test. Session pause/resume does not suspend a running backtest.

#### Complete data-to-backtest qualification

The qualified Console journey is deliberately ordered: select a bounded dataset in `/data`, inspect its Data-owned
manifest and quality evidence, save the exact scope, follow **Author backtest with this scope**, run authoring
preflight, persist the immutable definition, submit its durable execution command, and open the published run review.
The browser qualification captures the POST bodies and checks that the saved scope fingerprint, provider/source
policy, UTC window, manifest reference, and quality reference are unchanged in both preflight and definition
persistence. The review fixture carries the same scope ID and fingerprint into the published run context.

The journey fails closed when the saved scope cannot be reopened, evidence is stale or unavailable, or authoring
changes any scope field. These blockers are shown as actionable preflight issues; a failed preflight cannot create a
definition or execution command. Replay/bar-content identity remains producer-owned by GAP-06-03 and is consumed by
the backtest execution boundary rather than recomputed by the Console.

### Registered Python strategy selection

`GET /api/strategy-candidates/implementations?kind=strategy&limit=20&offset=0` also serves ordinary authoring.
Admitted managed options include server-derived `lineage`, `execution_profile` and `resource_bounds` alongside
their existing parameter schema/selection. Unavailable admission retains blockers. Source, module names, runtime
profiles and resource overrides are never accepted from the browser; trusted-local options are disabled.

In **New backtest → Registered Python strategy**, select an exact version and edit its scalar fields. The picker
retains canonical defaults/lineage and shows source/version/admission and pinned limits through bounded discovery
pages. **Run preflight** initializes the real factory in isolation, reads its scope/lookback, closes it and applies
the normal Data, warmup and resource checks. Definitions use `registered:{implementation_version_id}` and the fixed
`registered-python-1` adapter version. Fabricated keys or mismatched source/version/report fail canonical resolution.

Save and submit into the selected named experiment normally. The same worker, accounting and authorized review
publish these runs. Risk remains the maintained admitted path; ordinary registered prediction bindings are not yet
composed. Missing Linux/Bubblewrap, changed pinned environment and invalid output retain existing failure authority.
See the [registration tutorial](tutorial.md#register-a-repository-python-strategy-for-console). Admission and mechanics
evidence do not establish profitability or independent scientific review.

### Named experiments and command membership

The authenticated `/api/named-experiments` resource stores human research intent independently of published runs.
It supports empty experiments, so a name and optional question can survive a restart before any backtest exists.
Existing `/api/experiments` remains the producer-derived discovery resource. The separate existing worker now
publishes the command's retained experiment membership and actual result into the existing review projections.
Browser selection/run-again controls are documented separately as they become available.

| Request | Input | Outcome |
| --- | --- | --- |
| `POST /api/named-experiments` | `name`, optional `question`, `idempotency_key` | Generated `experiment_id`, server `scope_id`, authenticated `owner`, revision 1 and timestamps. Exact creation retry returns that identity, including later edits; changed creation input under the same owner/key returns 409. |
| `GET /api/named-experiments?limit=20&offset=0` | Bounded page | Only the authenticated owner's experiments, including empty ones. |
| `GET /api/named-experiments/{experiment_id}` | Generated identity | Current metadata; another owner or server scope receives 404. |
| `PUT /api/named-experiments/{experiment_id}` | `name`, optional `question`, `expected_revision` | Replace editable metadata and increment revision. Concurrent/stale revision returns 409; reopen before retrying. |

Names/questions are trimmed; an empty optional question becomes absent. Clients cannot supply owner, server scope,
generated identity, revision on create, or timestamps. Missing authentication returns 401; nonhuman principals fail
403. Storage is explicitly installed, never created by requests. Run the named experiment installer module's `install`
action (`trader_console_api.repositories.named_experiments_schema`) using `TRADER_CONSOLE_DATABASE_URL`; the existing
`trader_console_api.repositories.backtest_executions_schema` installer also installs metadata and upgrades command
storage with nullable membership and a scoped foreign key. Both installers' `status` action checks exact column shape.
Reinstall preserves existing commands/results/source bars. No historical owner or membership is inferred.

To admit a run into a named experiment, add its `experiment_id` to the existing
`POST /api/backtests/executions` payload beside `definition_id` and `idempotency_key`. The authenticated owner must own
both the selected experiment and the exact saved Data scope retained by that definition. Each run retains its own
Data pins, so one experiment can contain different windows or symbols. The service retains the selected latest
immutable definition revision/fingerprint and experiment membership in the durable command. It does not duplicate
configuration or producer results. Without `experiment_id`, existing standalone submission remains supported.

An exact retry resolves its existing scoped key before the latest definition: even after a later definition revision,
it returns the original receipt. Changing definition or experiment under that key returns 409. Use a fresh key for a
deliberate rerun with the same saved definition. `GET /api/backtests/executions?experiment_id={experiment_id}` returns
only commands in that owned experiment; ordinary list/get hide other owners' named commands. Anonymous local reads
retain standalone history without leaking named identities or counts. A queued membership receipt alone is not
published run evidence: the worker revalidates current implementation admission, publishes membership before starting
the producer, persists its existing completion-checked metrics, and then publishes the actual terminal result.
A known producer failure can finish as `failed`. An interrupted producer or an uncertain durable result requires
reconciliation against the reserved run ID. If the result is already durable and only the final membership update fails,
the worker reports the completed or partial outcome with a warning. Reopen the existing run before considering any retry.
When canonical completion evidence and the exact deterministic `run_id` are later verified, the existing command repository
supports one fenced reconciliation update to `completed` without a lease or producer replay. The verifier must inspect the
configured event store first; run identity, scope, status and one-way command transition are checked in the update. An
expired lease with a reserved run retains the same rule. Pre-execution source/admission drift fails
before the core runner starts. Producer start/finish metadata does not create Research approval or scientific artifacts.

Named producer evidence uses the same owner and configured scope checks as metadata. Authenticated resource requests
must supply the deployment's normal Authorization credential. Anonymous and foreign-owner/scope requests omit named
experiments from discovery aggregates and counts, receive no membership rows, and receive 404 for direct detail,
whole-run chart, exact trades, risk trace, comparison evidence and saved comparison access. Historical standalone
producer groups remain readable. The explicit metadata installation is required for all experiment/run reads; missing
ownership storage returns 503 with an installation explanation, including when producer rows outlive that storage.

The guarded PostgreSQL suite compares two named Bollinger/risk runs and a same-definition rerun with direct
Core orders, fills, positions, equity and metrics. It also defines checks for fresh API readback, missing metadata,
foreign access, source drift and lease loss. Its shared seed expects a retired bar table and currently stops
before those checks on a fresh contract 13 database. The [publication verification notes](architecture.md#minimum-named-experiment-integration)
identify the affected suite and the focused executor checks for partial and uncertain outcomes.

#### Run again or create a variation

Each execution card in `/experiments/{experiment_id}` offers **Run again** and **Create variation**. Both open the
existing authoring form with the same experiment and exact source configuration. Neither action submits a command.
The form displays the source execution/run and differences in strategy/risk parameters, admitted source, Data scope,
capital, costs, assumptions, benchmark and resource limits. Selecting another saved Data scope retains those settings
as a draft and re-fetches the exact new scope; ordinary preflight still decides whether that combination is valid.

`GET /api/backtests/definitions/{definition_id}?revision=N` reopens the source's exact immutable revision. Omitting
`revision` preserves the existing latest-revision read. New `POST /api/backtests/executions` requests can carry
`definition_revision` to freeze the chosen revision and `source_execution_id` to retain the source command link.
The source must be a named execution in the configured scope whose experiment belongs to the authenticated owner;
missing, foreign-owner and standalone sources fail 404. Selecting a different owned target experiment is deliberate;
the default remains the source experiment. No existing command or producer result is moved.

An explicit same-settings queue action uses a fresh key and the existing definition revision after fresh preflight.
A parameter change saves a new immutable definition through the existing service. The resulting command records the
source link without mutating the source's definition/evidence hashes. Retrying an interrupted command preserves its
key, revision, source and experiment; a changed explicit pin or source under that key returns 409. The browser disables
editing while that receipt is uncertain and reopens its existing server definition for retry. Opening another copy
link cannot overwrite an unresolved submission. Refreshing a variation restores its edited setup rather than copying
the source again. The explicit execution installer adds nullable source membership and a scoped self foreign key;
existing records retain a null source, and startup performs no migration.

### Runtime request and worker diagnostics

The API and its three worker entrypoints use the common `trader_logging` human/JSON stderr envelope. Choose
`--log-level` and `--log-format` explicitly, or set `TRADER_LOG_LEVEL` / `TRADER_LOG_FORMAT`; explicit flags win,
then environment, then INFO/human. Embedded composition can pass `runtime_logger` to `create_app` or use
`console_logging(logger)` from `trader_console_api.diagnostics` around worker calls. Configuration does not install
handlers on library import. The supported API entrypoint disables Uvicorn's separate access renderer and projects
remaining server failures safely, so it does not duplicate request logs or print raw exception prose. An external
ASGI host must configure equivalent access/error handling itself.

Each HTTP response carries a server-generated `X-Request-ID`. Request diagnostics contain that identity, method,
registered route template, status and elapsed wall time. They omit raw URLs, query parameters, request/response
bodies, headers and exception text. Supplied request-ID headers are not trusted. Unhandled failures before response
headers produce a static JSON 500 response; failures after headers remain failed requests without claiming a new
response was sent. Cancellation remains cancellation, not a successful response.

`console.job.admitted` links that request to its durable saved-backtest, research-job or agent-command receipt after
transaction completion. An idempotent submission may return an existing receipt; this event does not imply a new
job was created. Worker events join on `job_id`, add claim `attempt_id`, and name `run_id` when the producer identity
is reserved. The request and worker are separate operations joined by the job identity; no schema change or extra
correlation database is required.

`console.job.claimed`, `.executing`, `.heartbeat` and `.finished` describe actual worker transitions. Successful
heartbeat observations follow persistence and are limited to one INFO event per five seconds per claim; DEBUG
shows each renewal. The durable heartbeat and progress update frequency is unchanged. Final receipt events are
emitted only after their transaction succeeds. Lost leases, producer ambiguity and failed terminal writes remain
explicit failures. Worker cancellation does not prove that a producer thread stopped or that a cancellation receipt
was persisted: inspect the durable lease and execution evidence before retrying. Agent-session command outcomes
retain their separate authority and public state rules.

Saved-backtest and approved-research executors propagate the same application sink and job/run context into their
producer threads and core/research diagnostics. Persisted job progress remains the UI's authoritative source.
This adds operational visibility, not a browser log viewer, broader Console strategy authoring, or scientific
acceptance for E1–E8.

Executable checks: `tests/trader_console_api/application/test_console_request_diagnostics.py` and
`tests/trader_console_api/services/test_console_worker_diagnostics.py` cover request admission, concurrent
requests/jobs, thread correlation, safe errors, cancellation, heartbeat budgets and failed transaction exits.

#### Computed progress and durable backtest completion

`processed_cycles` in execution-command progress counts computed decisions and may reach the total before storage
finishes. It is not a saved-results percentage. The worker only completes after core returns and the PostgreSQL
metrics publisher verifies `BacktestCompletion` and commits its snapshot. Publication failures retain the existing
`reconciliation_required` behavior. The core logs expose queued/committed group sequences and lag; no new browser
progress widget or read-view schema is introduced. See the core
[publication contract](../../trader/docs/backtesting.md#deferred-evidence-and-successful-results).


The normal `trader-console-worker` remains available when its queue is empty, sleeping for the configured bounded
poll interval. `--once` processes at most one available command and exits on an empty queue. Worker admission rereads
both canonical strategy/risk reports and current maintained source before any producer starts; a valid browser summary
cannot substitute for missing database evidence.

### Saved comparison views

Comparison definitions are scoped to the configured process scope and one experiment. Install the additive Console
table explicitly before using save/load commands; API startup and requests never create it:

<!-- verified: integration:console tests/trader_console_api/repositories/test_comparison_schema.py -->
```bash
TRADER_CONSOLE_DATABASE_URL='postgresql://developer:secret@127.0.0.1:5432/trader' \
  uv run python -m trader_console_api.repositories.comparison_schema install
TRADER_CONSOLE_DATABASE_URL='postgresql://developer:secret@127.0.0.1:5432/trader' \
  uv run python -m trader_console_api.repositories.comparison_schema status
```

The command uses only the explicit DSN and creates `console_app.comparison_views` when installing. It does not alter
producer-owned `console_read` objects. The bounded API surface is:

| Endpoint | Purpose |
| --- | --- |
| `POST /api/experiments/{experiment_id}/comparison-views/preview` | Evaluate a draft without saving it. |
| `GET /api/experiments/{experiment_id}/comparison-views?limit=&offset=` | List saved definitions. |
| `POST /api/experiments/{experiment_id}/comparison-views` | Save a new definition and return its live evaluation. |
| `GET /api/experiments/{experiment_id}/comparison-views/{view_id}` | Load a definition and reevaluate its evidence. |
| `PUT /api/experiments/{experiment_id}/comparison-views/{view_id}` | Replace a definition with `expected_revision`. |

Save rejects run IDs that are not members of the experiment. Empty and one-run definitions are valid drafts. A replace
whose revision is stale returns HTTP 409. Missing application storage returns HTTP 503 with
`comparison_storage_unavailable`; no request performs schema installation.

#### Exact configuration in comparison evidence

The existing `/api/runs/{run_id}/comparison-evidence` response includes optional `configuration`, reusing the complete
`BacktestDefinitionRevision` contract. It is the original revision and fingerprint pinned by the executed command,
not the latest editable choice. The read resolves exact scope/run/experiment membership and authenticated named
owner before joining immutable definition ID, revision and fingerprint in the same read-only snapshot. Missing
Console binding or historical provenance returns null; ordinary historical producer reads do not grant access to
another owner's stored configuration. No new endpoint, table, stored verdict or analytics pipeline is introduced.

The frontend compares explicit settings and declared strategy/risk parameter keys, including those from excluded
runs, while charts/metrics still require the canonical eligibility verdict. `/comparisons?experiment_id=…&view_id=…`
reopens the existing saved selection. Changed parameters do not themselves exclude a run. The canonical scope covers
retained replay and lookback bars, source identity, benchmark and accounting assumptions: a multiplier variation with
the same basis compares, while a period change can alter history and legitimately change that basis. A differing
scope remains `scope_mismatch`; unavailable historical fingerprints remain unavailable.

`tests/trader_console_api/repositories/test_experiment_variations_postgres.py` verifies actual maintained-worker
parameter variations, cost-basis exclusion, original-revision retention after a later edit, saved-view reopen and
foreign-owner denial in a guarded database. This proves reuse of the existing scientific basis, not profitability,
independent confirmation or interchangeable replay windows.

### Ordinary human run observations

Ordinary notes are separate from governed `/next-decisions` scientific commands. Sign in as the named experiment
owner. The API derives owner and configured scope and resolves the durable command's actual experiment and run;
no agent artifact, independent assessment or successful producer publication is required to retain a failure note.
Historical standalone reads do not grant ownership for creating new notes.

| Endpoint | Behavior |
| --- | --- |
| `GET /api/runs/{run_id}/observations?limit=20&offset=0` | Resolve the owner-authorized named execution and return its current command plus a page of notes. |
| `POST /api/runs/{run_id}/observations` | Append human prose to that exact command/run. |
| `GET /api/named-experiments/{experiment_id}/executions/{execution_id}/observations` | Reopen observations even when no producer run was created. |
| `POST /api/named-experiments/{experiment_id}/executions/{execution_id}/observations` | Append a failure or ordinary observation after validating exact membership. |

The request has `observation` (1–5,000 characters), optional `next_action` (at most 2,000 characters), required
`expected_run_id` (the displayed actual run ID or explicit null), and `idempotency_key`. Leading/trailing prose
whitespace is trimmed. Reusing an unchanged key/payload returns the original immutable record; changed text or a
changed command run identity returns 409. Refresh the observation context before saving against a newly assigned
run. The server locks the execution row through the write, so worker publication cannot switch run identity between
validation and storage. Notes retain the actual nullable run identity at write; a later run assignment does not
rewrite an earlier failure note. No request field can set actor, execution outcome or scientific assessment.

Reads return `execution`, `items` and `page`; notes are newest first, with limits 1–100 (default 20). A 404 hides
foreign owner/scope/membership or unowned historical runs, 401/403 rejects absent/nonhuman authority, and 503 reports
missing/incompatible storage or database unavailability. All responses are no-store.

Explicitly install additive observation storage after named experiment and backtest execution storage. It references
those existing identities and writes only `console_app.run_observations`; it never initializes producer or Research
storage. The normal API does not install tables at request time.

<!-- verified: integration:console tests/trader_console_api/repositories/test_run_observations_postgres.py -->
```bash
uv run python -m trader_console_api.repositories.run_observations_schema install
uv run python -m trader_console_api.repositories.run_observations_schema status
```

The guarded PostgreSQL HTTP test above checks failed/no-producer reopen, exact retry, changed-run conflicts, note
pagination, owner/scope/experiment isolation and rejection of supplied actor fields. The frontend's component tests
prove presentation and retry handling separately; neither is a scientific approval or a live-broker qualification.

### Record a formal research or operational decision

A formal hypothesis begins a separate authority chain. Follow the exact candidate and protocol revision to approval, then consult the execution operation for the approved candidate. Paper commands and agent-session intents each have their own admission checks. Read the relevant operation before enabling its control.

### Human hypothesis and candidate evidence

These routes require an injected `AuthenticationProvider` returning the exact `human:` or `operator:` principal.
The local synthetic demo supplies its named demo operator; the default API without an authentication provider fails
closed. This is not a remotely deployed authentication qualification.

| Endpoint | Outcome |
| --- | --- |
| `POST /api/hypothesis-briefs` | Append an explicit `draft`, `proposed` or `accepted` immutable revision; an exact retry returns the existing record. |
| `GET /api/hypothesis-briefs?limit=20&offset=0` | Bounded latest revisions belonging to the current human and server scope. |
| `GET /api/hypothesis-briefs/{brief_id}?revision=1` | Exact historical revision and its digest-pinned downstream handoff; omit revision for latest. |
| `GET /api/strategy-candidates/{candidate_id}` | Exact candidate, brief, implementation/specification validation and compatibility evidence. |

Brief requests contain the question, mechanism, falsifier, intended scope, typed Data requirements, strategy/risk
intent, expected evidence, assumptions and decision rules. The client preserves `brief_id` and `revision` for retries;
a successor increments the revision and names the prior canonical `artifact_id` in `supersedes_id`. The API derives
actor and requester from authentication. Acceptance must be explicit and does not approve an experiment. Responses
carry `hypothesis_brief`, `downstream_handoff` and `idempotent_replay`. A changed retry or invalid lineage returns 409;
invalid scientific intent returns 422; missing ownership does not reveal another person's private brief.

Install `trader_console_api.repositories.hypothesis_briefs_schema` explicitly using its `install` command and the
server-owned `TRADER_CONSOLE_DATABASE_URL`, after the Research owner has installed canonical artifact storage. Its
`status` command checks the binding shape. PostgreSQL installation, rollback and reopened handoffs are verified by
`tests/trader_console_api/repositories/test_hypothesis_briefs_postgres.py`.

The Console installer creates only `console_app.hypothesis_brief_revisions`; a successful binding `status` does not
check canonical Research storage. Inspect `public.research_artifacts` separately before installation. If it is absent,
the Research deployment owner initializes it through
`trader_research.infrastructure.postgres.PostgresResearchArtifactStore` with explicit schema installation enabled.
Do not drop an existing artifact store or recreate its records to repair a Console binding.
After installation, repeat `install` and `status`, then authenticate and request the bounded list above. HTTP 200
with `items: []` is the valid initial state for a human with no briefs; it establishes storage availability without
creating research intent or approval. Saving and reopening a brief requires the human's actual authored question.
The PostgreSQL test named above verifies immutable save/reopen and fresh-process handoffs in an isolated test database.

### Candidate construction and prospective design

`GET /api/strategy-candidates/implementations?kind=strategy&limit=20&offset=0` discovers bounded admitted strategy
versions; use `kind=risk_manager` for risk controls. Each selectable entry includes exact source/validation digests,
parameters and declared capabilities. Unavailable admission remains visible with blockers. No source code executes
from discovery. The browser supports scalar declared parameters and ordered risk managers; unsupported parameter
shapes require a separately supported authoring surface.

`POST /api/strategy-candidates/comparisons` takes the exact accepted `brief_handoff`, saved `data_scope`, admitted
strategy and risk selections, and explicit strategy/risk compatibility requirements. Unknown capabilities or portfolio
mode cannot pass. The immutable comparison ID/hash and inputs are retained under the current human and Console scope.
`GET /api/strategy-candidates/comparisons/{comparison_id}` revalidates the same evidence on reopening. Creating a
candidate is a separate `POST /api/strategy-candidates` carrying `comparison_id`, `comparison_payload_sha256` and
`next_decision`. The command rechecks all inputs and atomically persists canonical specifications, independent
validation and the candidate. Exact retries retain its identity. This path implements exact reuse of admitted
versions; it does not generate or adapt code. Canonical reads still preserve other construction decisions.

The first manual candidate supports one exact accepted single-symbol Data requirement and an active saved Data scope. Successful
producer evidence maps to active; partial/stale evidence remains stale, and absent or unsupported evidence is
unavailable with a reason. The scope fingerprint is immutable. Candidate references pin both the Data manifest and
quality report; neither metadata similarity nor the newest available snapshot can substitute for them.

`POST /api/strategy-candidates/{candidate_id}/protocol-proposals` creates an unapproved prospective design. Supply the
shown candidate and brief hashes, the exact saved Data handoff, stable idempotency key, initial cash/currency,
commission per order, slippage basis points, maximum bars, deterministic seed, `max_runs=1` and explicit
`claim_scope=exploratory_single_backtest`. Question, falsifier, strategy and risk parameters derive from accepted
canonical inputs. The response returns the proposal ID, design digest and review path. Source-filtered Data is rejected
because the canonical replay runner cannot yet honor that filter; select and qualify an explicitly unfiltered scope
instead of silently widening an existing selection. No optimization, holdout or confirmatory inference is claimed.

Install `candidate_authoring_schema` and `protocol_proposals_schema` from
`trader_console_api.repositories` explicitly before these commands. They create only Console comparison/idempotency
bindings; canonical Research artifact storage remains separately owned. API startup performs no migration.

### Prospective protocol approval

`GET /api/protocol-proposals/{proposal_id}` returns the prospective design, owner, exact `pins`, permitted decisions
and any retained decision. `POST /api/protocol-proposals/{proposal_id}/decisions` takes those exact pins, an
`idempotency_key`, `decision` (`approve`, `deny` or `revise`) and human `rationale`. Reusing a key with changed content
conflicts. Approval records the canonical approved protocol, denial records a blocked protocol, and revision requests
retain only a request for a new proposal. None executes an experiment. Changing the design requires a new proposal
and new approval; neither a generic session resume nor an old receipt authorizes it.

The explicit `trader_console_api.repositories.protocol_reviews_schema` installer owns only the Console ledger;
canonical Research storage remains a prerequisite. PostgreSQL/API replay, linked-session ownership and atomic
protocol/receipt rollback are checked in `tests/trader_console_api/repositories/test_protocol_reviews_postgres.py`.
These human APIs return `Cache-Control: no-store`; missing authentication is 401, denied authority 403, absent records
404, changed or incompatible evidence 409, and unavailable storage 503.

### Execute the exact approved candidate

`POST /api/strategy-candidates/{candidate_id}/executions` requires the displayed candidate hash, proposal ID/hash and
approved protocol ID/hash. The server supplies the authenticated human and trusted deployment identities. Configure
`TRADER_CONSOLE_RESEARCH_CODE_IDENTITY` and `TRADER_CONSOLE_RESEARCH_ENVIRONMENT_IDENTITY` in the API composition and
pass the identical nonempty identities to `ApprovedExperimentBacktestExecutor`. Missing pins return 503; a worker with
different pins rejects the request. Install `candidate_executions_schema` explicitly. No browser can choose these pins.

Admission atomically retains the canonical `experiment_job_request`, existing durable `ResearchJob`, and scope/owner
binding. A new admission returns 201, an exact replay 200. Approval does not submit a job, and submission does not start
an in-process worker. `GET /api/strategy-candidates/{candidate_id}/executions/{job_id}` returns its exact lifecycle,
attempt, warnings/blockers and produced artifact references. Review the linked canonical run only when it exists;
queued, partial, failed, ambiguous and reconciliation-required states are not successful research conclusions. The
worker revalidates the candidate, approval, Data and admission before invoking the actual maintained backtest producer.
The maintained-catalogue `/api/backtests/executions` path remains a separate supported user journey.

The maintained worker entry point is `trader_console_api.research_worker_entrypoint`. It uses the same explicit Console
configuration and trusted Research identities as the API, canonical artifact/job stores and the actual BacktestRunner
producer. It composes no external broker or feed and does not install Console or Research schemas. The core event
store retains its existing owned-schema initialization behavior. The worker supports bounded one-claim execution:

<!-- verified: integration:console tests/cross_package/workflows/test_candidate_execution_worker.py -->
```bash
PYTHONPATH=src uv run python -m trader_console_api.research_worker_entrypoint --once
```

Omit `--once` for the separate polling process. `TRADER_CONSOLE_WORKER_ID`, `TRADER_CONSOLE_WORKER_LEASE_SECONDS`,
`TRADER_CONSOLE_WORKER_POLL_SECONDS` and `TRADER_CONSOLE_WORKER_MAX_ATTEMPTS` configure its lease/poll bounds.
The human protocol's `max_runs=1` limits the experiment count to one job; the approved `max_bars` bounds replay.
The worker must compile these distinct budgets without truncating a multi-bar experiment to one cycle.

A genuinely produced manual run additionally publishes a canonical workflow plan and outcome with explicit missing
Evaluation/Adversarial blockers. Scientific review remains `not_assessed`; the existing human decision boundary allows
reject or bounded refine on that exact blocked basis. It does not fabricate independent reports, imply scientific
approval, or authorize paper trading. Failed/partial execution cannot be relabelled a completed research result.

#### Human next-decision record

Before opening this workspace, the Research owner must explicitly install canonical artifacts and their typed
projections in the selected database. Construct
`trader_research.infrastructure.postgres.PostgresResearchArtifactStore` with the selected database connection and
`ensure_schema=True`, then close it. This supported owner installation includes `public.research_next_decisions`;
Console has no next-decision installer and never repairs it at startup or during a request. See
[Research storage setup](../../trader_research/docs/artifacts_and_persistence.md#explicit-postgresql-storage-setup)
for installation scope, preservation checks and failure recovery.

Verify the projection against `COLUMNS` and `CATALOG_SQL` in
`trader_console_api.repositories.next_research_decisions_schema`, repeat the owner installation, and verify again.
Authenticate the configured human and request both the decision basis and bounded next-decision list below.
A missing or incompatible projection returns `next_decision_storage_unavailable`; HTTP 200 with an unavailable basis
or empty history instead means storage is usable but the required canonical evidence or human decision is absent.
For example, an existing producer run without a canonical Research `backtest_run` returns
`Canonical run artifact is unavailable`, no evidence and no permitted outcomes. The browser shows that reason and
keeps **Record decision** disabled. Installation must not invent a canonical run, review, approval or human decision.
PostgreSQL persistence/reopen behavior is verified separately by
`tests/trader_console_api/repositories/test_postgres_blocked_decisions.py` in a guarded disposable database.

The review workspace first loads `GET /api/runs/{run_id}/decision-basis` with the authenticated human
principal. This read resolves the canonical run, a uniquely linked workflow outcome and protocol, or genuine
review artifacts explicitly linked to the run. It returns exact payload-pinned Data, implementation and available
review references, assumptions, limitations and permitted outcomes. Missing evidence is `unavailable`;
ambiguous, malformed or changed evidence is `incompatible`. Neither state exposes decision actions. The UI
shows these identities and hashes without asking the human to reconstruct artifact IDs or owners.

A canonical blocked outcome with no independent reviews remains `not_assessed`. Its complete blockers stay visible,
and the UI permits only reject or bounded refine. An actual canonical session link is retained; an absent session
or graph is displayed as unavailable. Existing scientific evidence, including negative results, retains its own
claim scope and review identity. Execution success does not establish scientific acceptance.

`POST /api/runs/{run_id}/next-decisions` accepts the displayed basis unchanged, a human rationale and limitations.
Refine and continue additionally require a bounded successor with exact Data/implementation references, a forward
evaluation window, a maximum run count and success criteria. Command validation rereads canonical evidence;
a changed hash or failed authority blocks the command. The UI then disables submission until the human refreshes
persisted evidence and reviews the durable history. Read resolution uses read-only transactions; command validation
provides the final atomic evidence check. No projection table is added.

For an agent-session review, the command may also carry `session_review` with the exact session ID/digest, retained
graph digest, and named review-node revisions. Each named node must match one cited review artifact; those references
and every cited run, Data, implementation, and review reference must pin a canonical payload or source hash. The
response retains the link inside the immutable decision digest.

For blocked terminal evidence, supply `blocked_evidence` containing `outcome_ref`, complete structured `blockers`,
optional explicitly linked `session_ref`, and `scientific_review_status: not_assessed`. Use empty `review_refs` and omit
`session_review`. Every cited reference must carry a canonical `payload_sha256`; the API validates the exact terminal,
protocol, Data/quality, strategy and risk chain before accepting it. Altered blockers and valid but unrelated inputs
fail closed. A bounded successor retains the unresolved basis and grants no execution or deployment authority.

The request's `source_run_ref` must identify the route's run. The service resolves every reference from the research
artifact store, compares pinned payload/source hashes, checks the published run scope, and rejects missing, stale,
incompatible, or cross-run review evidence with a typed blocker. Only an authenticated `human:` or `operator:`
principal can record a decision; an agent or MCP identity receives HTTP 403. The complete immutable artifact is stored
in `research_artifacts` and its query projection in `research_next_decisions`.

`GET /api/runs/{run_id}/next-decisions` returns the latest revision for each decision stream, while
`GET /api/runs/{run_id}/next-decisions/{decision_id}` reopens the latest or an exact `revision`. Revision numbers are
contiguous and later records must name the immediately preceding `supersedes_artifact_id`; the original revision is
never edited. The response carries operator/time, rationale, exact references, limitations, and any bounded successor.
These records guide research only and never imply deployment, paper admission, or profitability.
The API re-reads the canonical review's session and revision for a session-linked command. The retained graph file is
verified by the qualification composition, not loaded by the Console command; a product graph read/command surface is
still required for the complete UJ-09 interface.

`review_evidence` is a fixed three-part projection of Evaluation, multiple-testing, and Adversarial/robustness
artifacts. Each item carries its producer identity, artifact digest, claim scope, data roles, limitations, blockers,
and an explicit `complete`, `partial`, `negative`, `missing`, `incompatible`, `stale`, or `blocked` status. When
retained graph evidence exists it also carries session/graph digests, branch, revision, and the exact node key.
Optimisation-derived Evaluation and
robustness artifacts remain labelled as optimisation context and cannot set `independent_confirmation`; the Console
never recomputes producer statistics or turns exploratory selection into confirmation. Multiple-testing reports that
are not persisted and linked to the run stay `missing` with an actionable reason.

The API does not invent experiment metadata that is absent from the current contract. Saved comparison views contain
only user-authored intent; their selected run IDs, metric keys and series keys are reread against current evidence on
each load. Excluded selections remain visible with a reason such as `missing_scope_fingerprint`,
`no_comparison_projection`, or `scope_mismatch`.
An absent run is `404 {"code":"run_not_found","message":"..."}`; a database loss is
`503 {"code":"database_unavailable","message":"Console database is unavailable"}`.

### Paper operations

The paper operations workspace is read-only. It calls `GET /api/paper/runtime` and renders the latest published
session, market-data freshness, portfolio positions, open orders, fills, risk outcomes, incidents, and account
binding. Every section includes an evidence status and timestamp. `configured` account binding is configuration only;
it is not a verified broker identity. Missing producer projections for reconciliation attempts and halt state are
returned as `unavailable` with an explanation rather than inferred from `/health/ready`.

The endpoint uses the server-owned scope and a bounded read-only transaction. It accepts no broker, database, session,
or mutation selector. A database outage returns HTTP 503 with `database_unavailable`; stale or partial runtime evidence
remains HTTP 200 so the Console can show the operational limitation.

### Paper operator commands

The paper-operations workspace submits only commands that carry an approved immutable paper-candidate admission. The
request is authenticated through the injected `AuthenticationProvider`; the resulting principal must use the explicit
`human:` or `operator:` namespace. Agents, MCP identities, unauthenticated requests, non-paper scopes, missing or
expired admissions, revoked candidates, and broker/account or scope mismatches fail closed.

`POST /api/paper/commands` accepts `command` (`start`, `pause`, `stop`, `set_halt`, `clear_halt`, or `reconcile`),
`admission_id`, `idempotency_key`, and an optional `reason`. The response is an audited receipt. A repeated key with
the same request returns the original receipt; a material replay returns HTTP 409. Commands are initially
`requested`, then the running core service records `completed`, `failed`, or `ambiguous` as it consumes the queue.
`ambiguous` is reserved for reconciliation outcomes that cannot establish remote broker state. The bounded audit
routes are `GET /api/paper/commands` and `GET /api/paper/commands/{command_id}`.

Install the command ledger explicitly before using these routes:

<!-- verified: integration:console tests/trader_console_api/repositories/test_paper_operator_commands_schema.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  uv run python -m trader_console_api.repositories.paper_operator_commands_schema install
```

### Agent research sessions

The agent workspace reads the canonical public session and decision projections and requires the authenticated human
owner. Install the additive command-intent table explicitly; producer-owned research projections are installed by the
research artifact store:

<!-- verified: integration:console tests/trader_console_api/repositories/test_agent_sessions_schema.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  uv run python -m trader_console_api.repositories.agent_sessions_schema install
```

Open an exact workspace in the browser at `/agents/{session_id}` or call the read route directly:

<!-- verified: integration:console tests/trader_console_api/routers/test_agent_sessions_router.py -->
```bash
curl --fail http://127.0.0.1:8001/api/agent-sessions/session-1
```

The response contains the immutable session identity, objective, allowlisted scope facts, budget ceilings and use,
specialist/branch progress, public transition summaries, and exact canonical evidence references. Prompts, model
completions, hidden reasoning, raw tool payloads, credentials, source code, and arbitrary metadata are structurally
absent. Missing or incompatible producer projections return HTTP 503 rather than a guessed status.
Each branch includes a specialist outcome (`running`, `complete`, `partial`, `failed`, `blocked`, `stale`, or
`unavailable`) and may include a typed handoff with an owner, digest, blockers, and exact artifact references. Every
reference exposes its revision when one is retained plus an explicit availability state; the browser shows stale,
missing, incompatible, and unavailable evidence without linking it as qualified. A missing revision is rendered as
unavailable, never guessed from the event sequence.
The `available_commands` field is the same command set used by the API and browser. Before a public runtime inspection
it contains only `inspect`; an inspected running session admits `interrupt` and `cancel`, an inspected pending operator
boundary admits `resume` and `cancel`, and terminal or blocked sessions admit only `inspect`. An invalid-state command
returns HTTP 409. Receipt, session-row, runtime-state, model, and program identities must match before any of these
controls are offered.

Human lifecycle intents use an authenticated operator provider and are durable/idempotent by scope plus key:

<!-- verified: integration:console tests/trader_console_api/routers/test_agent_sessions_router.py -->
```bash
curl --fail -X POST http://127.0.0.1:8001/api/agent-sessions/session-1/commands \
  -H 'content-type: application/json' \
  -d '{"command":"interrupt","idempotency_key":"session-1-interrupt-1","reason":"Review the evidence."}'
```

`inspect`, `interrupt`, `resume`, and `cancel` are durable intent records. Run the separate worker to apply them:

<!-- verified: integration:console tests/trader_console_api/services/test_agent_session_worker.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  TRADER_AGENT_SESSION_WORKER_ID=agent-worker-1 \
  uv run trader-agent-session-worker --once
```

The worker claims with `SKIP LOCKED`, renews its lease while the runtime is active, and writes a fresh redacted
`agent_public_state` snapshot after `completed`. A lost runtime response becomes `ambiguous` and is never replayed
automatically; inspect the session before taking a new action. `resume` requires both `approved` and
`operator_answer`, and all commands re-check the immutable owner. Agent/MCP principals, non-owners, terminal-session
mutations, and material idempotency replays fail closed.

For an approved `resume` with `pending_interrupt.result_request_ids`, send the selected `result_request_id`
from that list, even for one result. Omit it for a decline or an ordinary clarification. Repeat the same
selection on delivery retries. A different selection requires a new command for the current review.

Persisted specialist handoffs display their exact payload SHA-256 and optional
source hash, with `reused`, `adapted`, `authored` or `failed_admission` construction
mode when the canonical receipt publishes it. These labels describe the producer's
retained outcome; artifact availability is not a scientific qualification. A
missing provenance pin or incompatible canonical record cannot be shown as
available. The owning operator can refresh after evidence changes; missing, stale
and incompatible artifacts remain explicit, and corrupted receipt projections fail
closed with a storage-unavailable response.

The non-skipping persisted specialist campaign is
`tests/cross_package/qualification/test_specialist_console_postgres_browser.py`.
It requires `SPECIALIST_CONSOLE_REQUIRED=1` and all `SPECIALIST_CONSOLE_PG_*`
connection settings naming an exclusively disposable `_test` database whose role
can create a fresh database. It runs actual canonical producers, the API and
Chromium, retains mixed branch outcomes, rejects identity tampering, and reopens
exact evidence after process restart. `SPECIALIST_CONSOLE_EVIDENCE_PATH` chooses
the retained verifier destination. Authentication and public branch decisions are
explicit test composition; no real-model or deployment-authentication acceptance
is claimed.

New Console backtest definitions use the completed-bar close with no execution delay. The unimplemented `next_bar`
selection and timestamp-only latency control have been removed; request validation accepts only `full_fill` and
zero `latency_ms`. Historical result reads preserve their recorded assumptions. Saved definitions with unsupported
assumptions must be explicitly revised before new execution; they are not silently converted. Actual delayed-open
policies are available through the core Python runner, not yet through this authoring form.

### Workflow availability

`GET /health/workflows` reports installed storage prerequisites separately from `/health/live` and `/health/ready`.
It reads the existing installer column contracts in read-only transactions, including qualification, saved scopes,
implementation admission, named experiments, configurations, execution commands, observations and optional formal
research/agent/paper storage. An unavailable entry names its explicit installer. No health request installs storage.
An available storage entry still requires each command's normal authentication, evidence and configuration checks.

Worker activity comes from scoped backtest execution leases: a current running lease is observed activity; expired
leases and queued counts are reported as evidence. With no current lease, worker status is **unknown**. The command
ledger cannot distinguish an idle worker from a stopped process. Queueing remains available when queue storage is
installed; start `trader-console-worker` to consume commands. Optional research and paper storage availability does
not prove their workers or broker connections are running.

The Connection page displays these checks. Command controls check only their prerequisites: a missing protocol
ledger does not disable ordinary backtests. Missing or failed checks disable affected controls with a refresh action;
data browsing and published evidence remain outside those command controls. Checks are advisory observations;
the server revalidates every command even when the screen most recently reported available.

### Work with component versions and conversations

Library searches return versions to inspect. Editing a component, retaining a human decision and adding a public turn are separate operations. The final section follows the host that consumes a turn and identifies the evidence for resumption after a worker restart.

### Reusable-component Library

For a supported signal, detail includes `signal_caller.required` from its definition and
`recorded` from the selected implementation. Adoption selects the exact saved version.
Before adoption, the latest check selects the version. A null `check` means there is no
separate caller verdict. A historical pass with a different interface remains readable.

The working view exposes `accepted_formal_report_sha256` from the current meaning receipt. When a fresh formal check changes the reference evidence, review and accept the new report before granting Engineering permission.

The component working view includes `remaining_checks`. A null value means Trader cannot confirm a grant for this definition. A positive value counts unused checks under that grant. A failed check still consumes a slot. Consult the attempt history to compare submissions before making a separate adoption decision.

New coding grants and adoption decisions for signals require a definition over completed OHLCV bars. Request a Methods successor for a saved definition with precomputed inputs. The existing definition, receipts, and results can still be read from Library.

The `independent_numerical_cases` flag identifies a revision whose passed formal report used the independent numerical suite. A researcher can request a new formal check on an existing definition and accept that evidence before authorizing Engineering. Starting Engineering queues an execute turn with the exact selected reference and current authorization. Each history item includes the latest attempt status for its own turn. When an execute turn fails before any source check, the Console can retry under the same grant using a new request key derived from the failed turn. Concurrent retries share that key.

The detail response for a numerical signal includes `numerical_examples` keyed by calculation variant. Each row
contains the named inputs, raw value, score and availability for that exact version. Comparing variants uses
this read-only projection. A revision and a human meaning receipt still use the existing component command routes.

Authenticated human reads enter through `/api/library/components`. `GET` accepts `search` (name or purpose),
`kind` (`signal`, `composite`, `allocation`), `formal` and `technical` (`unchecked`, `passed`, `blocked`), and
`human` (`undecided`, `adopted`, `rejected`). `sort` is `newest` or `name`; `limit` defaults to 30 and cannot exceed
100. Unknown fields are rejected, so request-supplied owner or scope cannot widen access.

The response contains `items` and `next_cursor`. Continue with the same filters, sort and limit and the returned
cursor. Keep earlier cursors if a client offers previous-page navigation. Clear the cursor on search/filter changes
or refresh. Pages retain page one's committed facts, including human decisions; later commits appear only on a new
collection. This includes transactions that were already running when page one was read. A cursor grants no access:
every request authenticates again, and cursors from another owner, scope or query fail closed.

`GET /api/library/components/{definition_id}` reopens exact canonical meaning, formal/technical blockers and the
latest check/decision references. `GET /api/library/components/{definition_id}/history` applies the same bounded
page contract to the whole predecessor lineage, including superseded or unaccepted successors. Neither endpoint
substitutes a newer definition. Historical technical evidence, human adoption and scientific quality are separate;
all Library items remain scientifically unassessed. Source code and model payloads are not returned.

To check a rule, request `GET /api/library/components/{definition_id}/sources` with the same human identity.
For example, a distance calculation can be Trader's proposal while its smoothing weight is the researcher's
choice. Read each saved value, origin and reference. A missing origin remains unknown. A claimed source
without verifiable evidence stays marked as such. Notes can describe a book without establishing that it
defines the score. Source check never accepts or changes the definition.

Omit `book_links` from manual create and revision requests. On revision the service
inherits the readings from `base_ref`, just as the workspace preview does. Supplying
the field yourself returns HTTP 422. Ask the advisor to select a new reading when
the source changes.

Some definitions record an exact field assertion from an indexed text or Markdown file. To read one,
keep the original at its registered absolute path and select the existing component corpus grant with
`TRADER_MCP_COMPONENT_CORPUS_PATH`. An available citation with no `note_index` identifies the original
by its file digest and gives the starting line. The assertion must match the saved field and occur once
in the original. The preview accepts UTF-8 originals up to 8 MB and assertions up to 4,000 characters.
For a draft based on a textbook, set the API and worker to the same exploratory selection
and `TRADER_CONSOLE_BOOK_LIBRARY_DSN`. A citation with `document_start` opens the registered PDF
at that physical page. Request
`GET /api/library/components/{definition_id}/sources/{citation_id}/document` to read the
complete original as `application/pdf`. A passage-only grant cannot use this route.
Withdrawing the grant prevents the next open. It cannot recall bytes already delivered to a reader.
A reading supplies context and cannot establish field support.

For a retrospective link limited to one location, the operator sets `TRADER_CONSOLE_SOURCE_REVIEW_PATH` to the
absolute path of a private JSON file outside the checkout. This route reads an existing original alongside the grant named
`<sha256>.pdf` or `<sha256>.docx`. Use only trusted local originals. The top-level keys are
`requested_by` (the exact human principal), `scope_id` and `passages`. Each passage contains these fields.

| Key | Meaning |
| --- | --- |
| `definition_id`, `note_index` | Exact saved component and zero-based position in its `evidence_notes`. |
| `field` | Optional saved field name. Omit it for context shared across the definition. |
| `title`, `edition`, `sha256` | Display title, edition label and lowercase SHA-256 of the complete original. |
| `format`, `number` | `pdf` and a one-based document page, or `docx` and a one-based top-level body paragraph. |

For instance, if a book prints “3” on its fifteenth PDF page, use `15`. Each revision can link up to
16 passages. Each document is limited to 64 MB. This local preview requires a POSIX filesystem. Both PDF routes
require the `knowledge` extra. Only single-page previews require Ghostscript at `/usr/bin/gs`. Word previews show plain text. Paragraphs
containing equations or drawings, tables and older binary Word files are outside this preview.

Read `GET /api/library/components/{definition_id}/sources/{citation_id}` using the selected citation's ID.
A link with a `note_index` supplies context chosen by the operator. Opening it verifies the edition and
location only. The response carries the selected IDs and a PNG in `image_base64` or the original passage
in `text`. A withdrawn link returns 404. An inaccessible or changed original returns 409. The
[HTTP example](../../../tests/trader_console_api/routers/test_component_sources.py) creates two synthetic
documents and demonstrates these reads with an isolated human identity.

To reopen an adopted version in its original conversation, pass the detail response's
`originating_conversation_id` alongside the definition ID. The conversation is visible to the same owner in the
same scope. Its Engineering reply or system reply to a saved check identifies the implementation and report named in the adoption receipt.
If that evidence cannot identify a single conversation, the field is null. The adopted version remains readable.

For an unchecked definition authored by Quantitative Methods, detail returns the conversation whose specialist delegation produced that exact definition. The checked workspace stays empty. A citation or a later validation cannot supply the draft origin. Before adoption a checked revision uses the latest implementation and report. If `checked_workspace_id` is present, use the originating conversation’s editor port and open `authored/{definition_id}/{checked_workspace_id}/candidate/implementation.py` beneath the container workspace. A null folder means there is no verified editor target. Never substitute the latest attempt folder.

`GET /api/library/components/{definition_id}/evidence/{artifact_id}` reads one exact formal report,
reference-case manifest or implementation validation report, selected by the required `artifact_type` query.
`offset` starts at zero and `limit` is 1–20. The response separates report `metadata`, complete `cases` and a
`page` receipt. Reference cases retain full inputs and expected outputs; technical cases retain full actual outputs,
expected/input digests, classified failures and blockers. Worker diagnostics and raw exception messages are excluded.
Follow `offset + len(cases)` when `has_more` is true: the one-megabyte transport bound can shorten a page without
splitting a case. Wrong-definition or foreign evidence returns 404; malformed or individually oversized evidence
returns 409. Reopening evidence never runs a check or changes authority.

To reopen a historical check from a conversation, use `GET /api/library/components/formal-reports/{artifact_id}`.
The response includes the checked definition reference, report reference, validator outcome and blockers.
Compare the returned report URI and content digest with the citation on the public turn.

Each item includes `lineage_root_id`, derived from canonical predecessors. This is the working ID when a human
authoring record exists. It identifies the root without claiming that work was opened, meaning accepted or a
successor selected; those operational facts come from the authoring service.

Install the Research artifact and component-decision schema explicitly before using these routes. They perform
only read-only transactions. Absent evidence returns 404 without revealing another owner; invalid cursors or
incompatible retained evidence return 409; missing database/schema returns 503. All responses disable caching.
Real query, authorization and late-commit examples are exercised by
`tests/trader_console_api/repositories/test_component_library_postgres.py`.

### Research authoring and public conversation API

To open fresh investigations on a local Linux host, give each spare editor a key such as
`slot_one`. Set `TRADER_CONSOLE_RESEARCH_EDITOR_OWNER` to the authenticated principal ID.
In `TRADER_CONSOLE_RESEARCH_EDITOR_PORTS` and `TRADER_CONSOLE_RESEARCH_EDITOR_WORKSPACES`,
map the key to a unique loopback port and a private writable directory respectively. Mount
the empty directory `slot_one` beneath `TRADER_CONSOLE_RESEARCH_EDITOR_SOURCE_ROOT` as
`/workspace/authored` read-only. Use the same settings for the worker and API.
See the [local setup](../../../docs/environment.md) for editor login and network isolation.

Start a new conversation. Code workspace opens the assigned editor. Reopening the conversation
uses the same files. Each new conversation consumes one available slot. Keep its mounts,
`.investigation.json` and port together across restarts. If the pool is full, add another
empty slot, restart the API and worker, then retry Engineering. Never repoint an occupied slot.
An editor binding gives the agent no permission to run checks.

For local numerical drafts, configure `TRADER_CONSOLE_RESEARCH_EDITOR_WORKSPACES` as a JSON map from
conversation ID to the absolute host directory mounted writable at `/workspace`. Use the same IDs as the
editor ports, keep the authored source root separate and set `TRADER_CONSOLE_RESEARCH_DRAFT_IMAGE` to the
installed, digest-pinned local check image. The API process needs access to the local Docker runner.

POST to `/api/research/conversations/{conversation_id}/signal-draft` with the working ID, exact base
reference and action. `open` creates or resumes the copy. `preview` reads the two saved files.
Send the returned fingerprint with `check` or `prepare`. On conflict, review the latest preview.
Submit the prepared meaning to the ordinary revision endpoint with the reason and expected revision.

All `/api/research` routes require the authenticated owning human and the server-configured scope. Requests cannot set
actor, owner or scope, and responses disable caching. Install the existing Research artifact, component-decision and
conversation schemas explicitly before serving these routes; requests never create tables. The new routes reuse the
existing Console pool and the canonical Research services.

| Route | Input and result |
| --- | --- |
| `POST /components` | `ComponentCreateRequest` carries one canonical Methodology proposal in `definition`; returns unaccepted current working state. |
| `POST /components/open` | Exact initial `definition_ref`; opens the existing lineage root without accepting or resetting it. |
| `GET /components/{working_id}` | Bounded current meaning, revision, separate human receipt IDs and latest selected-version attempt. |
| `POST /components/{working_id}/revisions` | `operation_key`, `expected_revision`, exact `base_ref`, complete successor `definition` and `rationale`; commits successor and selection together. |
| `POST /components/{working_id}/formal-checks` | Recheck an exact recorded `definition_ref`. Returns the recomputed passed or blocked outcome and its case reference when present. An identical result keeps the original evidence and producer, including when Methods ran the first check. |
| `POST /components/{working_id}/decisions` | Canonical `ComponentDecisionCommand`; separate meaning acceptance, bounded work grant, revoke, exact checked adopt/reject or version selection. |
| `GET /components/{working_id}/receipts` | `after_revision` and `limit` (1–100); immutable human decisions with `next_after_revision`. |
| `GET /components/{working_id}/attempts` | Same page contract; original reservations and actual current completed/failed/ambiguous outcomes. |
| `POST /conversations` | Canonical `TurnCommand` with `propose`, revision zero and an operation key; an idea needs no selected component. |
| `GET /conversations/{conversation_id}` | Actual current revision, exact context and active attempt; no complete-history arrays. |
| `POST /conversations/{conversation_id}/turns` | Public intent, expected revision, stable operation key, public text and exact context; answers bind their actual question reference. |
| `GET /conversations/{conversation_id}/turns` | `after_sequence` and `limit` (1–100); ordered public turns, actual dispatch dispositions, server-derived `question_status` and `next_after_sequence`. |

For a numerical build that exhausted its repair allowance, the operator may
grant a single new check as the next decision on the same accepted definition.
Send a `check_retained` turn with that definition selected and the exact rejected
implementation and report in `context.evidence_refs`, in that order. The worker
checks the original packaged bytes and retains a new report. A changed selection,
missing package or mismatched grant blocks the recheck.

Use the `check_retained` turn intent to check the saved package from the selected definition’s last failed build after a pre-dispatch deadline refusal. Send the current conversation revision and exact selected definition. The worker resolves the compiled package and existing human grant. Its public reply carries the independently checked version and report.

For a numerical correction interrupted after writing, the same intent resolves a closed single-file write from the verified Engineering checkpoint. The caller supplies neither a file path nor code. The worker checks the digest, author, predecessor and authority before isolated compilation and submission.

A client can select this intent without supplying a package ID or source. Trader binds those from the closed attempt.

<!-- verified: doctest -->
```pycon
>>> from trader_research.governance import PublicIntent
>>> PublicIntent.CHECK_RETAINED.value
'check_retained'
```

The table's route paths follow `/api/research`. The human decision actions are `accept_meaning`, `authorize_work`,
`adopt`, `reject`, `select_version` and `revoke_authority`. Acceptance requires an exact passed formal report; a grant
supplies finite `AuthoringBudget`. Adoption requires the actual independently checked implementation/report and
completed reservation. No request can replace those with a success flag. A manual change clears the prior meaning and
grant's applicability; the old receipts remain inspectable.

Reuse the identical operation key and body to recover a lost acknowledgement. Changing either the intended command
or its expected revision under that key conflicts; deliberate new work gets a new key. A current-state view alongside
a retry receipt may have advanced since that receipt. Public conversation `ready` means retained intent is ready for
Coordinator interpretation; it does not mean a worker has run. Technical source checks arrive through the authorized
conversational worker, and no browser route accepts Python bundles or marks attempts complete.

For specialist question turns, `question_status` is `open`, `answered` or `stale`; other turns carry null. The query
checks canonical answer turns across the conversation and compares the current exact selection, so an answer on a
later page still closes an earlier question. This disposition does not enlarge the returned page or permit the browser
to infer an answer from its local transcript. An already answered question remains answered after a selection change.

Missing authentication returns 401, a non-human principal 403, another owner's or unavailable evidence 404, stale
revision/changed retry/insufficient exact authority 409, malformed input 422, and missing/incompatible storage 503.
Cancellation drains in-flight synchronous database work before rollback and pool release. No automatic retry or
adoption follows from reconnecting. See the [human authoring tutorial](tutorial.md#start-an-idea-and-review-its-exact-meaning)
and [canonical decision/recovery contract](../../trader_research/docs/artifacts_and_persistence.md#component-decision-receipts-and-authoring-recovery).

### Attach a PDF for research

Configure `TRADER_CONSOLE_SOURCE_ATTACHMENT_ROOT` as a private, persistent directory on the
API and conversation worker. Both use the same Console application database. Before enabling
uploads, install pgvector in that database's `public` schema, install the `knowledge` extra and run
`python -m trader_console_api.repositories.source_attachments_schema` against the Console
configuration. Rerun the installer when upgrading an existing attachment store. It prepares the private
Knowledge tables and records the original operation key for each saved receipt. An older store cannot
recover additional keys that were never recorded for duplicate uploads.
Keep the directory at the same path and retain it with the database so citations can reopen
the originals. Configure the API's usual `TRADER_RESEARCH_EMBEDDINGS_PROVIDER` and matching
`TRADER_RESEARCH_EMBEDDINGS_MODEL` for indexing. For a local OpenAI-compatible embedding
endpoint, set the provider to `openai_compatible` and supply `TRADER_RESEARCH_EMBEDDINGS_BASE_URL`.
Select a model served by that endpoint and restart the API after configuration changes.
Choose a local embedding endpoint for PDF text that should stay
on the workstation. Searching these attachments uses the existing lexical index in fresh
conversations.

| Authenticated request | Result |
| --- | --- |
| `GET /api/research/source-attachments/readiness` | Checks permissions for the originals directory or its nearest existing parent and validates embedding configuration locally. Returns `originals_writable` and `embeddings_configured`. It neither verifies a remote service nor proves successful indexing. An unconfigured attachment service responds with HTTP 503. |
| `POST /api/research/source-attachments?operation_key=…&title=…` with a raw `application/pdf` body | HTTP 202 and a receipt for a PDF up to 32 MiB. Retain the operation key and resend the same request if the response is lost. |
| `GET /api/research/source-attachments/{attachment_id}` | The current status, original SHA-256 and indexed source ID. On an indexed edition, `pages_without_text` lists one-based physical PDF pages from the matching extraction report. An empty list means no such warnings were recorded. A null value means the coverage could not be verified. |
| `GET /api/research/source-attachments/{attachment_id}/document` | The authenticated owner’s exact original PDF, checked against its receipt digest. Available for failed and previous editions as well. |
| `GET /api/research/source-attachments?source_id=…` | Restrict the current owner’s scoped history to an exact source ID. For cited PDFs, match the stored SHA-256 with the citation before reading the attachment. An inaccessible edition returns an empty list. |
| `GET /api/research/source-attachments?q=…&offset=0&limit=50` | The same owner's receipts, filtered by a literal title substring. Follow `next_offset` while present. |
| `POST /api/research/source-attachments/{attachment_id}/retry` | HTTP 202 with a queued receipt for a failed or interrupted upload. Active or completed work retains its status. Poll the same receipt. |
| Upload with a new key and `replaces_attachment_id` | Prepare a successor to the specified current edition. Discovery switches on successful indexing. Archived citations keep the original edition. |

In **Library**, choose **Add document** to begin. **Library sources** and the conversation's **Source attachments** share a collection. The receipt's `attachment_id` opens the authenticated PDF. Use its `source_id` and `content_sha256` to identify the indexed edition. A new admission of identical bytes in this scope reuses the current edition and its existing title. If indexing settings were missing, restore them and retry the original receipt.

A receipt progresses from `queued` through `indexing` to `indexed` or `failed`. An
image-only PDF fails with a readable explanation because indexing needs extractable text.
If the server stops during indexing, reopen the saved receipt and retry it after restart.
A changed request with the same key gives 409. A different owner receives 404 for an
attachment or original it cannot access. By default, ordinary evidence search checks the
16 newest current attachments. Pass selected source IDs for other current attachments.

The [authenticated HTTP walkthrough](../../../tests/trader_console_api/routers/test_source_attachments_postgres.py)
uses PostgreSQL and two newly generated PDF editions. It exercises retry after a lost worker lease
and the original document read after replacing an edition.

### Explore books and choose an idea

To ask about one uploaded PDF, copy `source_id` and `content_sha256` from its indexed
receipt into an object in the `context.document_editions` array of the Explore command.
Use `POST /api/research/conversations` to start with a question such as “How does the
author define momentum?” Keep the same conversation ID for follow-ups.

- Omit the field to continue using the same edition after restart or replacement.
- Specify the complete new list to compare editions. An empty list restores general discovery.
- A missing or unauthorised pin rejects the whole selection with HTTP 404. A successful
  search without matching text leaves the question unsupported. No alternative book is
  substituted for a selected edition.

The selected reader uses hybrid retrieval when the worker has a configured query embedding
provider and otherwise searches indexed text lexically. Use the same embedding model used
at ingestion for vector retrieval. See the [two-edition HTTP example](../../../tests/trader_console_api/application/test_selected_document_questions_postgres.py).


Start a conversation with `intent=explore` and an open question about the permitted books. The
Coordinator delegates source questions to Methods, which can read the permitted books. Public replies contain the shortlist in
`text` and verified read locations in `book_links`. A follow-up `explore` can revisit the shortlist when
another book is available. Use `propose` to name the idea to hand to Methods or to start with your own
specific proposal. The proposal request authorises definition work. An exploration only permits investigation.

Use `defer` or `decline` on an existing conversation to retain the decision and cancel pending work.
Both use the ordinary revision, retry and stop behavior. They create no new worker attempt. Keep the
conversation ID to explore later or select a different idea. The component's meaning acceptance and
implementation authorization remain separate decisions.

### Serve research conversations

The signed-in Console saves a human turn before a separate worker picks it up. **Saved · awaiting dispatch**
means that the turn is waiting in its owner’s queue. Starting code-server or opening its tab does not consume it.
Install the `console` and `agents` extras in the worker interpreter. Include `knowledge` to read PDFs.
The agent installation supplies NumPy, pandas and SciPy for capturing the numerical environment of an Engineering submission.
Before serving the queue, run the conversation worker with `--show-pending` and the same `--policy` as the
deployment. It prints the owner, scope, model profile, per-turn resource limits, and up to 100 eligible conversation
IDs. Its `numerical_environment` field reports those three installed versions and the Trader code digest.
If a required package is missing, the preview names it and still shows which turns are waiting. Restore the
worker environment before submitting a candidate for an implementation check. This read makes no provider call. On a copied review database, use a repeated `--hold-conversation ID` for
unrelated historical conversations in both the preview and the actual worker command. New conversations in the
selected owner and scope are then eligible even when they have no editor. An editor binding only selects where
to inspect files. For the Nemotron pilot, select `openrouter-nemotron3-ultra-free-medium-native-v3` in the
worker policy and supply the OpenRouter credential to the worker as `TRADER_AGENTS_LLM_API_KEY`. The editor
and test container continue to run locally. The queue preview reports configured limits without validating
the provider credential or estimating charges.

For a textbook discussion, set `TRADER_CONSOLE_BOOK_LIBRARY_DSN` on the worker to the preloaded knowledge
database and configure the matching query embedding provider in its MCP environment file. Point
`TRADER_MCP_COMPONENT_CORPUS_PATH` there at an operator-managed grant with `purpose` set to
`exploratory_book`, the exact `conversation_id`, `requested_by`, `scope_id`, and `sources`.
To reuse those editions in fresh conversations, explicitly select `researcher_book_library` as the
purpose and omit `conversation_id`. Keep the exact owner, scope and sources. Removing the conversation
from an `exploratory_book` grant alone fails validation. Use the same grant and library connection on
the API so Source check can revalidate each citation. Book readings supply context. The researcher
still reviews the formula and its interpretation separately.

Each source entry carries `source_id`, `file_sha256` and `generation_sha256`. In that conversation, ask the
Supervisor for the page that supports a claim. Methods reads the passage and returns its location. The researcher's subsequent meaning and coding
decisions belong to the component workflow.

`python -m trader_console_api.conversation_worker_entrypoint` is the separate host for saved research turns. It reads
the existing conversation ledger, calls `ConversationAuthoringWorker.run_pending`, and publishes deliberate public
replies. It does not create a second queue or run inside the HTTP request. Normal startup never installs schemas.

Configure the same `TRADER_CONSOLE_DATABASE_URL`, `TRADER_CONSOLE_SCOPE_ID` and `TRADER_CONSOLE_SCOPE_ENVIRONMENT`
as the API. `TRADER_CONVERSATION_OWNER` must be the actual authenticated human principal. Set the dedicated
`TRADER_AGENTS_CHECKPOINT_DSN` explicitly; it is not inferred from the Console connection. Use `--setup` as an explicit
deployment step to install canonical artifact, decision, conversation and checkpoint tables, plus the Console's
latest public activity store. Start execution separately.
This idempotent installer neither submits research nor grants human decisions. Existing incompatible
state is not silently translated.

Execution requires `--policy PATH`, a JSON object with exactly `model_profile_id`, `validator_sha256`, `budget` and
`python_quality_guide`. The model must exist in the host registry. Local and hosted endpoints are supported. The validator
must match installed independent reference source. The quality guide is the same explicit instruction/reference
used by the research session. `budget` requires all seven canonical `AgentBudget` ceilings: model calls, tool calls,
tokens, duration, mutations, revisions and concurrency. There are no implicit model or approval defaults. The file is
at most 64 KiB. `--env-file PATH` selects existing MCP capability and coding-workspace configuration; its default is
`local.env`. Source work additionally requires the real human meaning/work receipts and configured isolated coding
tools. An environment capability flag cannot grant those decisions.

The host binds the policy's selected model to every role through the shared Agents programme factory. An injected
registry with a different specialist profile is rejected before database/provider connections. The explicitly
selectable Qwen 27B evaluation profile pins its 22 GPU layers and 60-second residency in typed profile data; selection
does not qualify it or replace the existing LFM default elsewhere. Direct OpenAI is explicitly selectable as
`openai-gpt61-sol-medium-json-v1`; the trusted process environment supplies `TRADER_AGENTS_LLM_API_KEY`.
Use the launcher's `uv run --env-file .env` to load that secret; the worker's own `--env-file` remains MCP configuration.
Local digest and hosted response-identity checks remain provider-specific; unknown profiles and failures never
fall back to another provider. See [model setup](../../trader_agents/docs/usage.md#direct-openai-configuration).

`--once` scans currently pending conversations through bounded keyset pages and exits. Without it, the host waits
`--poll-seconds` between passes (default 2; range 0.1–300). Multiple processes rely on existing conversation claims and
the PostgreSQL session writer. A competing writer or human revision is reread on a later pass. A stopped or ambiguous
attempt retains its actual evidence and cannot be treated as a successful new dispatch. `--log-level` and
`--log-format` use the existing redacted worker diagnostics. Interrupting the host closes its owned connections;
restart uses the saved exact attempt and checkpoint rather than creating a replacement command.

While an attempt is running, poll `GET /api/research/conversations/{conversation_id}` for the latest admitted
specialist or tool activity. Its optional `activity` contains a `role`, `stage` and, for a tool event, `tool_name`.
The Console shows this in the current attempt's status panel. Historical reads use the conversation and its paged
turns to show attributed questions, replies and exact evidence. Opening that history does not start the runtime.

`open_conversation_runtime` is the equivalent application composition boundary. It binds owner/scope and opens a
separate initialized MCP connection for each role. Before every tool it checks the original active attempt, stop
request, exact context and human receipts again. Selected and cited component references share one canonical resolver
across HTTP and MCP; foreign or changed evidence cannot enter through an evidence-only context. Decision graphs
receive service ports and MCP clients, never a PostgreSQL handle. Engineering verification can inject a scripted
native chat model. The actual graph, MCP connection and source evidence checks still run in that composition.

While an attempt is running, `agent_activities` returns the last observed event per participating role,
newest first. Each event carries its time, role, stage and an optional authorized tool name. The worker
checks the owner, scope and active session before recording an event. When an attempt ends the activity
list clears and the dialogue retains its outcome. Source inspection uses the same conversation binding
as the editor. See the [local setup](../../../docs/environment.md) for the worker and editor mounts.

Startup parsing, hosted composition and consistent role/profile binding are exercised by
`tests/trader_console_api/application/test_conversation_worker_configuration.py`. The real PostgreSQL/MCP walkthrough
in `test_conversation_runtime_postgres.py` verifies proposal creation, exact evidence, stop/replacement fencing,
owner-scoped discovery and reopening in a fresh host without another model/tool effect. The installed local models
have not passed the separate [judgment gate](../../trader_agents/docs/qualification.md); production conversational
acceptance remains open.

When qualifying a client change, compare its rendered state with the OpenAPI operation above and its real dependency. A mocked 503 can prove that the screen displays the reported issue. The [query path](architecture.md#follow-a-query-through-the-application) explains what a running database check can establish, and the [submission tutorial](tutorial.md#submit-work-and-observe-its-outcome) follows the corresponding evidence for a command.
