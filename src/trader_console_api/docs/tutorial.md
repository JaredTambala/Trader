# Trader Console API Tutorial

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

The API requires the producer-owned `console_read` schema in a local isolated database. It starts no trading runtime
and performs no schema migration. For the first Console screen, start with the dedicated
[demo walkthrough](../../../examples/console_demo/README.md), then the
[frontend instructions](../../../apps/trader-console/README.md). The steps below cover independent API configuration.

## Submit work and observe its outcome

Follow one ordinary named experiment from existing bars to a published run. You will encounter three durable identities: the **saved Data scope** fixes the input, the **execution command** records what you asked Trader to do, and the **producer run** identifies the result. Keep each when it first appears. They answer different questions after a browser or worker restart.

Choose the deployment first. Use the dedicated demo for a first connection. To run against your own data, follow the existing-database sign-in below and check that the required storage and workers are available. A successful readiness response admits the schema used by the API. Data qualification, ordinary execution and optional formal research each have their own prerequisites.

## Sign in against the existing local database

Configure the [supported local human provider](usage.md#supported-local-human-authentication), then start the API
and frontend with their exact configured loopback origins. Open **Connection**, choose **Sign in**, and enter your
configured username suffix and generated private password. Confirm that Connection shows your exact `human:` or
`operator:` principal and scope before opening Experiments. Refreshing or restarting the API with the same credential
file retains the same owner identity. Closing all browser windows ends cached browser sign-in; rotating the private
password and restarting the API revokes the old credential. Missing Data evidence still blocks research handoffs.

This normal-entrypoint journey uses your configured local identity. The dedicated demo remains an isolated fixture.
The real browser authentication challenge and protected read checks are in
`apps/trader-console/tests/e2e/local-authentication.spec.ts`.

## Use the Console for an ordinary experiment

The main workflow keeps a question or aim and its runs together. Each run retains its own data, strategy, risk and
cost settings; the experiment name does not fix those settings for later runs.

1. Open **Market data**. Under **Choose data**, select symbols and a shared timeframe/source, then **Explore selected data**.
   Under **Explore it**, inspect prices and volume, edit the UTC dates and **Apply range**. **Check and save dataset**
   opens the qualification dialog with the complete selection. Choose its retained source, then **Run checks and save**.
   Review the findings and choose **Use in experiment**. **Saved datasets** reopens the same selection later; its
   comparison controls are expandable. Raw chart rows and preview source evidence are optional disclosures.
2. Select or create a named experiment. Configure a maintained strategy or a registered Python version, risk controls,
   capital, starting positions and costs. Validate maintained source with the displayed admission buttons.
3. Choose **Run preflight**, review warnings, and **Save immutable definition**. **Queue backtest** creates a durable
   command; the separate Console worker executes it. Progress and failures remain visible in the experiment workspace.
4. Open **Review execution** for results, whole-run charts and exact fills. Save an **Observation** and optional next
   action against that execution. These notes require no independent scientific assessment.
5. Choose **Create variation** from the experiment, change a setting, inspect **Changes from source**, and validate
   again. **Run again** starts from the same settings. Both require an explicit new submission and preserve the source run.
6. Choose **Compare runs**, select a reference and compatible runs, inspect the exact configuration differences and
   save the comparison view. Reopen the experiment, review links and saved view after restarting the application.

Connection lists storage prerequisites and observed worker activity. Unavailable optional formal-research or agent
storage does not block ordinary experiments. Source verification may take tens of seconds for a large retained
capture; the screen shows progress while it checks the exact source. A successful backtest reports the result under
its configured assumptions. Statistical robustness and independent review require their own evidence.

The [repeat-run guide](#repeat-or-vary-an-experiment-run), [Python strategy registration](#register-a-repository-python-strategy-for-console)
and [observation guide](#retain-an-ordinary-run-observation) explain those steps in detail. The formal workflow below
adds hypothesis acceptance and explicit protocol approval when that is the workflow you choose.

## 1. Describe the isolated scope

The safe scope contract contains presentation and evidence-binding metadata, never database connection details:

<!-- verified: doctest -->
```pycon
>>> from trader_console_api import BrokerAccountBinding, ConsoleEnvironment, ConsoleScope
>>> scope = ConsoleScope(
...     scope_id="paper-primary",
...     display_name="Primary paper account",
...     environment=ConsoleEnvironment.PAPER,
...     broker_account_display_label="Paper A",
...     broker_account_binding=BrokerAccountBinding.CONFIGURED,
... )
>>> scope.scope_id
'paper-primary'
>>> "database_url" in scope.model_dump()
False
```

## 2. Configure one local process

Set the database URL and safe scope identity on the server. The browser never sends these values.

<!-- verified: integration:console tests/trader_console_api/application/test_lifecycle_and_health.py -->
```bash
export TRADER_CONSOLE_DATABASE_URL='postgresql://developer:secret@127.0.0.1:5432/trader'
export TRADER_CONSOLE_SCOPE_ID='paper-primary'
export TRADER_CONSOLE_SCOPE_DISPLAY_NAME='Primary paper account'
export TRADER_CONSOLE_SCOPE_ENVIRONMENT='paper'
export TRADER_CONSOLE_BROKER_ACCOUNT_DISPLAY_LABEL='Paper A'
```

## 3. Start and inspect the service

The default host is loopback and the default port is 8001.

<!-- verified: integration:console tests/trader_console_api/application/test_lifecycle_and_health.py -->
```bash
uv run trader-console-api
curl --fail http://127.0.0.1:8001/health/live
curl --fail http://127.0.0.1:8001/health/ready
curl --fail http://127.0.0.1:8001/api/context
```

Liveness reports only process availability. Readiness rechecks database compatibility inside a new read-only
transaction. That is the current query policy, not a restriction on future API command features. Startup fails clearly
when the producer schema was not installed or is incompatible.

The context endpoint returns the configured environment and optional account label. It does not verify the account
or contact a broker. For a synthetic demo, the environment is explicitly `synthetic_demo` and the broker binding is
`not_applicable`. No label is required. If the database becomes unavailable after startup, context remains available
while readiness returns HTTP 503; retry readiness after recovery. If startup itself fails, the API is unavailable and
cannot supply context. See the [first-screen contract](usage.md#first-screen-contract) for the UI state mapping.

The frontend displays these three endpoints through same-origin Next.js rewrites. Refresh is manual; database
failures do not erase configured context or imply trading health. Its generated types consume the checked
[OpenAPI export](usage.md#openapi-export), which can be produced without installing a database.

To inspect the available data slices and their capability boundary, query the dataset resource:

<!-- verified: integration:console tests/trader_console_api/application/test_lifecycle_and_health.py -->
```bash
curl --fail 'http://127.0.0.1:8001/api/market-data/datasets?limit=100&offset=0'
```

The response's `discovery` object distinguishes catalogue completeness (`complete`, `partial`, `stale`, or
`unavailable`) from `load_capability` (`load_capable`, `discover_only`, or `unavailable`). Existing Console rows prove
stored coverage only; they do not prove that the provider catalogue is complete or that a backfill can run.

Resolve producer qualification evidence for the selected exact scope before saving or handing it to backtest
authoring:

<!-- verified: integration:console tests/trader_console_api/services/test_resource_service_evidence.py -->
```bash
curl --fail 'http://127.0.0.1:8001/api/market-data/evidence?asset_class=stock&symbols=AAPL&timeframe=1Min&interval=1Min&bar_type=trade_bar&start=2026-09-10T09:30:00Z&end=2026-09-10T16:00:00Z'
```

The response keeps complete, partial, stale, warning, empty, and unavailable states explicit and references the
Data-owned manifest and quality artifacts instead of recomputing their findings in the Console API.

The process can now identify itself and answer health checks. The next step establishes what a backtest would consume. Select a bounded window present in this database. If inventory is empty, choose or provision an environment with bars before expecting a publishable result.

## 4. Qualify existing data and reopen its exact scope

Install the two Console command tables explicitly, and configure
`TRADER_CONSOLE_EQUITY_CALENDAR_PATH` with an existing retained exchange-calendar JSON file when using equity captures.
Startup reads that server-selected file; browser requests cannot supply a filesystem path. The normal API still owns
one bounded pool. Qualification adds no provider download or market-data mutation.

<!-- verified: integration:console tests/trader_console_api/repositories/test_data_qualifications_postgres.py -->
```bash
uv run python -m trader_console_api.repositories.saved_data_scopes_schema install
uv run python -m trader_console_api.repositories.data_qualifications_schema install
```

Sign in through **Connection**, then open **Market data**. In **Qualify an exact data scope**, select the asset class,
symbols, timeframe and UTC window. The form resolves a compatible retained source and displays its available dates.
If several sources fit, select one explicitly. For equities, provider, feed, adjustment, security mapping and action
policy come from the retained capture. Ordinary ingestion rows cannot establish those source facts. The browsing
chart remains independent of this selection.

For a full-year scope, choose SPY and QQQ, 1Min, 2024-01-01T00:00Z through 2025-01-01T00:00Z. A compatible retained
capture must cover that declared window. Select **Include retained extended-hours observations** if you intend to
use those observations as well as regular-session data. The scope preserves every selected bar and reports the
coverage of each session; it never silently removes extended hours. Dates beyond the retained source remain unavailable.

Choose **Run checks and save**. Submission returns a durable command identity immediately. A separately
running `trader-data-qualification-worker` verifies the source and computes the Data evidence. The page shows its
phase and resumes after refresh or navigation. A completed command contains the actual qualification result;
completion alone does not imply usable data. Final artifacts, saved scope, receipt and command completion commit
atomically. The browser supplies neither actor nor artifact references, and no provider data is downloaded.

Generic frozen-minute qualification checks the selected window against the retained exchange calendar. Closures do
not become missing intraday observations. Continuous timestamp-cadence findings remain inspectable separately.
Optional session/decision eligibility checks require an explicit policy; the response retains its New York clock,
history, freshness, normal-session and activity requirements. They do not silently impose an 11:30 research question
on every data selection. Raw bars do not qualify corporate-action completeness or total returns.

The completed command contains `qualification_id`, actual `manifest` and `quality`, the automatically created
`saved_scope`, and its exact `handoff`. Cheap status retrieval reopens these retained findings without repeating the
source scan. **Revalidate retained source now** invokes `GET /api/market-data/qualifications/{qualification_id}` to
check canonical artifacts and current source content. Backtest preflight also revalidates the scope. Changed source
observations or calendar identity produce an explicit stale result; the retained selection is never silently replaced.

Choose **Use in experiment** only for active evidence. The handoff keeps the complete selected window,
independent of chart pagination. Frozen execution uses the pinned parent capture; its retained prior bars can satisfy
strategy warmup without changing the selected trading window. Qualification assesses the selected trading window; preceding warmup bars retain their source identity. Selected source-label timestamps remain distinct from strategy availability: an interval-start minute becomes usable one minute later, and the trading-window bounds determine which decision cycles run. Strategy admission, prospective approval and scientific acceptance
remain their own requirements.

Commands support up to 20 symbols and three years within a retained source capture of at most 1,000,000 rows.
Source reads use batches of at most 10,000 payloads; the validated immutable capture still occupies memory proportional
to its size. Frozen selections retain every matching row. Ordinary mutable-ingestion selections retain their 250,000-row
bound. Optional study eligibility is separately limited to 32 symbol/session assessments and is disclosed before
submission. Exact retries recover the same command identity. Worker loss before the final commit permits a fenced
retry; no partial artifact/scope write set is retained.

## 5. Compare saved source or window alternatives

Select at least two saved scope IDs in the market-data workspace, or submit them directly to the read-only comparison
route. Source and window are the only dimensions that may vary by default; asset class, symbols, timeframe, interval,
universe, and research role must remain equal. Each alternative retains its own manifest/quality state, coverage,
findings, and provenance.

<!-- verified: integration:console tests/trader_console_api/services/test_data_scope_comparisons.py -->
```bash
curl --fail -X POST http://127.0.0.1:8001/api/data-scope-comparisons \
  -H 'content-type: application/json' \
  -d '{"saved_scope_ids":["00000000-0000-0000-0000-000000000001","00000000-0000-0000-0000-000000000002"],"comparison_dimensions":["source","window"]}'
```

The response contains every unordered pair. A pair with an incompatible timeframe, an unrequested source/window
difference, or unavailable/stale evidence is returned with `eligible: false` and explicit exclusion reasons. Eligible
pairs expose bounded coverage deltas and separate quality/provenance evidence; the API never merges bars or chooses a
preferred source.

## 6. Preflight and persist a definition

Sign in through **Connection**, open the qualified saved scope and choose **Use in experiment**. Select
**Bollinger Band re-entry** and a maintained risk control, inspect their parameter defaults, then use **Validate and
admit** for each exact installed choice. Review the actual validation findings and source/version identities. A passed
admission fills the exact lineage automatically; an unadmitted/blocked choice keeps execution unavailable. The current
strategy smoke report has no market data and emits zero orders; replay remains the evidence for actual signals,
risk decisions and fills. Admission does not approve an experiment.

The same maintained chooser is available during candidate construction. Admit the desired server-owned choice, select
its exact admitted version, and retain the candidate's separate hypothesis, Data, portfolio/capability requirements and
chosen parameters. Comparison and candidate validation remain explicit later steps. If source changed, refresh the
choice and deliberately admit its new version; old definitions/receipts continue to name their old evidence.

Discover the maintained profiles, submit a typed draft to preflight, then persist it only after the response is valid:

<!-- verified: integration:console tests/trader_console_api/services/test_definition_service.py -->
```bash
curl --fail http://127.0.0.1:8001/api/backtests/catalogue
curl --fail -X POST http://127.0.0.1:8001/api/backtests/preflight \
  -H 'content-type: application/json' \
  -d '{"strategy_profile_id":"noop","risk_profile_id":"noop","asset_class":"stock","symbols":["AAPL"],"timeframe":"1Min","start":"2026-01-01T00:00:00Z","end":"2026-01-01T01:00:00Z","data_scope":{"saved_scope_id":"00000000-0000-0000-0000-000000000001","fingerprint":"<fingerprint returned by the saved-scope response>","asset_class":"stock","symbols":["AAPL"],"universe":null,"timeframe":"1Min","interval":"1Min","start":"2026-01-01T00:00:00Z","end":"2026-01-01T01:00:00Z","source_policy":{"provider":"alpaca","source":"iex","allow_fallback":false},"manifest_artifact_id":"research://postgres/dataset_manifest/manifest-1","quality_artifact_id":"research://postgres/data_quality_report/quality-1","evidence_status":"active","evidence_reason":null}}'
```

The `data_scope` object is an exact typed handoff from the saved-scope response. Authoring rejects a changed
fingerprint or scope fields, stale or unavailable evidence, and a missing saved scope before it queries coverage; it
does not substitute a fresh aggregate coverage result.

Install the Console-owned definition table explicitly before using persistence routes:

<!-- verified: integration:console tests/trader_console_api/repositories/test_backtest_definitions_schema.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  uv run python -m trader_console_api.repositories.backtest_definitions_schema install
```

Then `POST /api/backtests/definitions` creates the first immutable revision. Use the returned definition ID with
`GET /api/backtests/definitions/{definition_id}` or append a new preflighted revision at
`POST /api/backtests/definitions/{definition_id}/revisions`. The worker/execution command is intentionally not part
of this step.

The durable command record is installed separately after definition storage and can then be submitted with an
idempotency key:

<!-- verified: integration:console tests/trader_console_api/repositories/test_backtest_executions_schema.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  uv run python -m trader_console_api.repositories.backtest_executions_schema install
curl --fail -X POST http://127.0.0.1:8001/api/backtests/executions \
  -H 'content-type: application/json' \
  -d '{"definition_id":"00000000-0000-0000-0000-000000000000","idempotency_key":"local-demo-1"}'
```

The command remains `queued` until a separately started worker claims it. Poll
`GET /api/backtests/executions/{execution_id}` for progress and the durable terminal or
reconciliation-required record.

When the core YAML configuration is available, start the local worker in a separate process:

<!-- verified: integration:console tests/trader_console_api/application/test_worker_entrypoint.py -->
```bash
export TRADER_CONSOLE_BACKTEST_CONFIG_PATH=./config/local.yaml
uv run trader-console-worker
```

The worker resolves exact catalogue versions and invokes the canonical internal-broker runner through its injected
adapter. `uv run trader-console-worker --once` is useful for one-command recovery checks.
After a worker restart, an expired reserved run is marked `reconciliation_required`; inspect its producer evidence
before any new submission rather than replaying the same command.

### Complete data-to-backtest journey

The normal Console flow starts at `/data`: select the dataset and UTC window, choose **Run checks and save**,
inspect the real manifest and quality evidence, and choose **Use in experiment**. The authoring page loads the
immutable saved scope and locks its symbols, provider policy, evidence references, and replay window. Run preflight,
save the immutable definition, submit its execution command, and use **Open run review** after a published run is
available.

The handoff is exact across these steps. A changed fingerprint, provider/source policy, time window, manifest or
quality reference, stale evidence state, or missing saved scope produces an actionable preflight blocker and prevents a
definition write. The browser qualification in
`apps/trader-console/tests/e2e/data-to-backtest.spec.ts` exercises the successful journey and the stale-evidence
blocker with deterministic isolated responses.

For a named experiment, use the same saved definition again from its Run or Review context and choose **Run again**.
The second command keeps the experiment membership while pinning its own immutable definition revision and execution
receipt; reopening the execution URL does not submit a duplicate command. Once both runs are published, open
**Compare**, select the runs, preview eligibility, and save the comparison view. The comparison screen retains
server-provided exclusions for incompatible scope or evidence and links each eligible series back to its Review pane.
The deterministic comparison browser check is
`apps/trader-console/tests/e2e/comparisons.spec.ts`; the complete producer-backed qualification is the cross-package
workflow `tests/cross_package/workflows/test_console_browser.py` together with the maintained backtest qualification
workflow. These checks require the pinned Node toolchain and a working PostgreSQL/container environment.

### Walk an hourly SPY/QQQ backtest through the Console

This walkthrough uses an existing hourly Alpaca capture covering 2024, with earlier bars retained for strategy
warmup. Check the inventory before starting; the requested dates must exist in your database.

Start the API, frontend, `trader-data-qualification-worker` and `trader-console-worker` as separate processes. The API
and both workers use the same `TRADER_CONSOLE_DATABASE_URL` and `TRADER_CONSOLE_SCOPE_ID`. Set
`TRADER_CONSOLE_EQUITY_CALENDAR_PATH` to the retained calendar file for the API and qualification worker. Set
`TRADER_CONSOLE_BACKTEST_CONFIG_PATH` for the backtest worker, using a core configuration that persists the run's
orders, fills, positions and strategy evidence. Follow the [worker setup](usage.md)
and [local environment instructions](../../../docs/environment.md#existing-local-trader-data). An idle worker has no
active lease, so the Console can show worker activity as unknown even while its polling process is running.

1. Open **Data**, search `SPY, QQQ`, and check both symbols. Choose `1Hour` and the available Alpaca source under
   **Shared timeframe and source**, then **Explore selected data**.
2. Set **From (UTC)** to `2024-01-01 00:00` and **To (UTC)** to `2025-01-01 00:00`, then **Apply range**. These bounds
   cover the calendar year; the retained bars determine when the strategy can evaluate.
3. Open the qualification wizard. If several captures cover the window, explicitly select the one containing the
   preceding warmup history. Enter a descriptive scope name. For a capture containing extended hours, acknowledge
   **Include retained extended-hours observations** to preserve those observations. Leave optional decision-window
   eligibility unchecked unless the study requires that additional assessment.
4. Choose **Run checks and save**. Wait for the completed receipt, inspect symbol counts and limitations,
   then select **Use in experiment**. Hourly generic qualification does not establish complete regular-session
   minute coverage; read the report's stated interval model. Raw-price corporate-action limitations remain relevant.
5. Select an existing named experiment or create one. For the maintained baseline, choose **Bollinger Band re-entry**
   with `period=20`, `stddev_multiplier=2`, and `target_qty_when_long=1`; select **Maximum position value per symbol**
   with `limit_usd=100000`. Start with 100,000 cash and no holdings. Select **Buy and hold**, a one-basis-point fee and
   one-basis-point slippage; keep fixed/minimum fees at zero. These are demonstration settings, not optimized sizing.
6. Validate and admit the strategy, wait for its admitted receipt, then validate the risk manager. If admission reports
   another validation in progress, wait and retry that request. Run preflight and read its coverage, warmup and
   price-carry-forward warnings. Save the immutable definition only after preflight passes.
7. Choose **Queue backtest** once. The Run pane shows the worker claim, cycle progress and terminal outcome.
   Reloading its execution URL recovers that command. Wait for **Completed** before treating Review as a final result.
8. Open **Review**. Inspect strategy and benchmark return, realised P&L, closed-trade count, hit rate, fees, and
   slippage. Check the equity curve, final fill page, positions and warnings; then reload to verify persisted results.
   A one-share strategy deploys only a small fraction of the starting cash, whereas the buy-and-hold benchmark deploys
   its benchmark capital. Interpret the return comparison with that exposure difference in mind.

This exercise verifies the user workflow and persisted evidence. Assessing whether the strategy is useful requires
separate research on sizing, costs, alternative periods and robustness.

## Retain a named experiment through the API

The HTTP API retains empty named experiments before any producer run exists. Sign in using the configured
human identity, then create `/api/named-experiments` with a short name, optional question and a fresh creation
idempotency key. Retain the returned `experiment_id`; reopening its detail after reconnecting returns the current
metadata. To change the name/question, submit the displayed revision as `expected_revision` to the resource's `PUT`
route. A 409 means another edit won; reopen and review the current text before trying again.

Use the existing qualification, admission, preflight and immutable definition steps above. Add the selected
`experiment_id` when submitting that saved definition to `/api/backtests/executions`. The experiment and definition's
saved Data scope must belong to the signed-in human. Reuse the same command key only to retry the same intent; use a
fresh key to deliberately run the saved definition again. Another definition may pin a different Data window in the
same experiment; comparison still depends on the existing evidence compatibility rules.

Start the configured existing Console worker and reopen the command receipt. It retains the exact definition revision,
Data scope and selected experiment after restart. On completion, follow its actual `run_id` to `/api/runs/{run_id}`;
`/api/experiments/{experiment_id}/runs` now discovers that producer membership. Use the existing whole-run chart,
exact fills, metrics and comparison endpoints. The same saved definition submitted under a new key creates a distinct
run in that experiment. A changed Data window still needs an explicit immutable definition and honest comparison
eligibility; the experiment name does not establish comparable evidence.

Failure and uncertain execution remain visible on the command receipt. A construction failure can publish a failed
membership with no fills; a source/admission rejection can stop before any producer starts. An interrupted producer,
uncertain result publication or expired reserved lease requires reconciliation before any retry decision. Ordinary
named backtests retain missing independent Research approval/evaluation evidence rather than creating those artifacts.

The executable PostgreSQL journey is
`tests/trader_console_api/repositories/test_named_experiment_publication_postgres.py`. Browser delivery is qualified
separately. See the [named experiment reference](usage.md#named-experiments-and-command-membership) for routes,
authorization, explicit installation and retry behavior.

## Follow a queued run through diagnostics

When submitting a saved backtest or approved research candidate, retain the response's `X-Request-ID` and the
returned job/execution ID. The API's `console.job.admitted` event links them. In the worker's stderr, follow the
same `job_id` through claim, execution, heartbeat and terminal receipt. Its `run_id` connects those observations
to the core replay or research lifecycle. Use `--log-format json` for machine-readable events or the default human
format; `--log-level DEBUG` also shows each successful heartbeat. Both settings are available on the API and worker
commands already used in this tutorial.

A quiet INFO interval is not evidence that a job has stalled: renewals below the five-second reporting interval
still persist. Conversely, a cancelled worker task is not proof that its producer stopped. Read the existing job
status/progress endpoints and retained run evidence to decide whether the result completed or needs reconciliation.
For E1–E8 this makes the Console execution path explainable in the same terms as Python. E3 can still produce
observation/exclusion evidence without orders; no successful scientific conclusion is implied by worker completion.

See [runtime diagnostics](usage.md#runtime-request-and-worker-diagnostics) for exact events and privacy boundaries.
The executable request and worker diagnostic tests named there verify this sequence and its failure cases.

### Recover from an accepted command with no visible result

Reopen the exact execution in its named experiment. Compare the receipt's definition revision and saved scope with the ones you intended. If the status is queued, check the separately started execution worker and its configuration. If it is running, inspect its claim, persisted progress and producer identity. An expired or ambiguous claim needs reconciliation against the retained run before another execution is attempted. Refreshing a status view is safe. Submitting with a fresh idempotency key requests distinct work.

Follow the terminal result to the published run only when the receipt identifies it. Then inspect the chart coverage, exact fills and missing evidence. A successful replay can produce no orders. A completed replay alone cannot answer whether the strategy is robust.

## Retain an ordinary run observation

After opening a named experiment execution, choose its review link. Successful and partial producer results keep
performance, charts and exact fills ahead of detailed risk and scientific evidence. Small nonzero percentage returns
retain visible precision. Unavailable metrics show an explanation; the screen never converts missing values to zero.
Review the exact configuration and published warnings alongside the results.

In **Observations and next actions**, enter what you observed and an optional next action, then choose **Save
observation**. This records human prose for the signed-in owner, exact experiment, execution and actual run identity.
The panel can reopen a failed execution with no producer result: its failure and **No producer run recorded** remain
visible, and a failure note does not make that execution successful. Existing notes reopen from persisted storage,
including notes originally written before any run was assigned.

An interrupted save offers **Retry same observation** with the same payload/key. A changed run identity requires
**Refresh observation context**; unsaved prose remains available, and the next deliberate save uses the refreshed
identity. Switch executions to start a separate note context. Historical standalone producer reads do not establish
ownership; use the execution in your named experiment and sign in as its owner.

These observations do not depend on missing agent artifacts and do not supply them. **Claims and limitations** and
scientific/protocol decisions retain their existing explicit assessment and authority requirements. Install the
[ordinary observation storage](usage.md#ordinary-human-run-observations) before using this workflow. The PostgreSQL
HTTP check there verifies persistence and isolation; `tests/run-observations-panel.test.tsx` and
`tests/backtest-review-workspace.test.tsx` in the frontend verify presentation with API doubles.

## Repeat or vary an experiment run

Open an execution in its named experiment workspace. Choose **Run again** to start from the same settings, or
**Create variation** to edit them. The setup reopens the source's exact definition revision and saved Data scope;
the source link remains visible. Change a strategy or risk parameter, costs or another setting, and review the
**Changes from source** section. To deliberately use another window or set of symbols, expand **Choose another saved
Data scope** and select its retained scope. Its current qualification is fetched again and compatibility remains a
fresh preflight requirement.

Run preflight, retain the matching immutable definition, then explicitly choose **Queue backtest**. Same settings
reuse the source definition revision; changed settings use the existing definition save path. Both create an additional
command with a new request key in the selected experiment and a durable source execution link. The original command,
definition and results remain unchanged. Queued status means durable admission, not proof that a worker has started.

A reload before submission resumes edited settings without re-copying the source or reusing a readiness flag. A lost
submission response instead exposes **Retry existing submission**, using the original key and server definition;
editing stays paused until that receipt is recovered. Return to the experiment workspace to inspect both commands,
open each actual run's review, and choose **Compare runs** for the exact experiment. No significance or strategy
approval follows from a completed replay or a parameter difference.

## Maintained-catalogue failure and recovery qualification

`tests/cross_package/workflows/test_console_backtest_qualification.py` exercises the existing `/backtests/new` journey
through actual PostgreSQL, API, a separate worker and production Chromium. The browser authors a maintained Bollinger
definition using actual canonical maintained admission from the HTTP command, rejects invalid parameters, submits and
observes its queued state. The retained matrix distinguishes no-trade, risk block, internal broker rejection and
explicit partial/failed adapter outcomes. The latter produce no invented run summary.
API restart, fresh browsers and an empty worker restart preserve the exact identities and SQL reconciliation.

Risk transformation and ordered early rejection remain direct core-pipeline checks in
`tests/trader/cycle/test_risk.py`; they are not production catalogue substitutions in this campaign. Synthetic bars and an internal broker do not qualify live BTC/USD comparability or
external Alpaca behavior. Existing full-window/cycle-identity release prerequisites remain required for that separate
real-data claim. This matrix complements the manual Research journey rather than asserting model or scientific maturity.

New Console backtest definitions use the completed-bar close with no execution delay. The unimplemented `next_bar`
selection and timestamp-only latency control have been removed; request validation accepts only `full_fill` and
zero `latency_ms`. Historical result reads preserve their recorded assumptions. Saved definitions with unsupported
assumptions must be explicitly revised before new execution; they are not silently converted. Actual delayed-open
policies are available through the core Python runner, not yet through this authoring form.

<a id="8-install-saved-comparison-storage-when-needed"></a>

## Install saved comparison storage when needed

Comparison views are an additive Console-owned feature. Install their table as an explicit operator action after the
producer `console_read` contract is ready:

<!-- verified: integration:console tests/trader_console_api/repositories/test_comparison_schema.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  uv run python -m trader_console_api.repositories.comparison_schema install
```

## Reopen a saved comparison and check its eligible runs

Use the API's comparison-view endpoints from [the usage reference](usage.md#saved-comparison-views). The API stores
the definition only and evaluates selected runs from current published evidence whenever it previews or loads a view.
Open `/comparisons`, select the experiment and saved view, and inspect the eligibility reasons. For each eligible run,
the screen reads `/api/runs/{run_id}/comparison-evidence?section_limit=1000`; its run identity, scope, summary, normalized
whole-run chart and three review-evidence states are enough to render the comparison. The chart declares its
reduction and exact source/display counts. It includes the actual last observation, rather than a first-page prefix.
The request does not load the full backtest's indicator or lifecycle streams. Compare the returned scope with the
eligibility response before trusting a curve; changed membership or scope must remain excluded.

## Read a published run’s chart and exact fills

Start with a producer run ID from a completed execution, a saved comparison or the Backtesting list. You can inspect this run without installing saved comparison storage. Open `/backtests`, select the run and inspect the full-run overview with exact first/last timestamps and
per-series extrema. Apply a UTC range or zoom window to request more detail within the same bounded point budget;
normalization still begins at the original run start. Empty windows retain whole-run coverage and show no selected
observations. Reset the range to return to the complete domain. Counts distinguish original observations from displayed
points, and the aggregation label explains what was retained.

The trades tab opens 50 exact fills. Use **Last** to reach the final fill and compare its timestamp, order identity,
quantity, price and fee with persisted producer evidence. **First**, **Previous** and **Next** navigate the intervening
pages; total fills remain exact on every page. Other evidence tabs explicitly show their bounded prefix coverage and
whether more rows exist. A truncated indicator or lifecycle section is not proof that later evidence is absent.
These controls work for stock study child runs and crypto runs through the same API and interface. A successful run
review does not establish data quality or independent scientific acceptance.

For an existing published run, the equivalent bounded API reads are below. Set `RUN_ID` to that run's canonical ID;
the selected API deployment supplies the database scope. The chart request returns an overview, while the fill request
returns the first 50 exact rows and the complete fill count.

<!-- verified: integration:console tests/trader_console_api/routers/test_run_review_router.py -->
```bash
curl --fail "http://127.0.0.1:8001/api/runs/$RUN_ID/chart?max_points=1000"
curl --fail "http://127.0.0.1:8001/api/runs/$RUN_ID/trades?limit=50&offset=0"
```

Read `coverage` before interpreting the chart and `page.total` before navigating fills. A 404 means the run is absent
from this deployment; a 503 is a failed read, not an empty experiment. The browser makes the same requests through
its same-origin gateway.

## Choose a specialist workflow

Stop after ordinary review if a run and a retained observation answer your question. For an exact repository Python implementation or a full-year equity capture, use the next two procedures. For a prospective research decision, follow the hypothesis and protocol procedure with the required human identity. Its evidence chain and worker differ from the ordinary experiment above.

## Register a repository Python strategy for Console

Author `Strategy.evaluate` against its closed `StrategyContext` in your editor or notebook. Use the existing
[representative Python admission workflow](../../trader_research/docs/tutorial.md#run-your-python-revisions-through-a-real-retained-backtest)
with immutable helper bundles and `linux_bwrap`. The checked example reuses `examples/python_research/strategy.py`
and its helper: its first eligible decision proposes a configurable quantity once.

Supply `TRADER_CONSOLE_DATABASE_URL` for the intended existing Research artifact database, with canonical schema
already installed, then register and validate the repository example:

<!-- verified: integration:postgres tests/trader_console_api/repositories/test_registered_strategy_execution_postgres.py -->
```bash
uv run python -m examples.register_console_strategy
```

The default helper threshold is 105. To register a source revision with a different entry threshold, append
`--threshold 1000`; the finite argument is retained in the helper bundle and canonical version identity. Its known
100-price admission case derives the corresponding explicit order oracle. For a selected real window, compare its
prices with the chosen threshold: zero orders above the cutoff are truthful, rather than execution failure.
The guarded test uses `--threshold 1000` and verifies an actual configured fill.

The command calls the existing `submit_python_revision` with a real representative order oracle and prints exact
version, validation, source hash and actual status. It submits no backtest or broker order. Failed cases/isolation
stop with canonical errors. The registered bundle pins the current installed environment and Trader Python source;
finish code changes before registration. Editing source/helpers or that environment requires a new exact admission.
An old saved selection never follows an editable file silently.

Sign in, choose a saved Data scope and named experiment, then select **Tutorial entry** under **Registered Python
strategy** in New backtest. Set `qty`; its default is four and the guarded journey verifies two. Admit maintained risk
normally, run preflight, inspect the actual scope/lookback, coverage and budgets, then save and submit. Follow the
actual run to inspect fills, equity and metrics. Reopening the definition after restart retains its exact version
and quantity. The named executable check above covers CLI registration, API selection and real managed execution;
normal-stack browser qualification is separate. The browser accepts neither Python source nor server import paths.


## Preflight a full-year retained equity scope

A retained source declares the window it covers even when the exchange is closed at the selected endpoints.
Preflight verifies that source and counts the actual replay observations, including retained warmup.
It derives completion timestamps directly from verified source labels and retains only the requested prior timestamps;
it does not construct the replay bar objects used by the execution engine. This supports
leap years and multiple symbols without charging closed-market minutes against the cycle budget.

<!-- verified: source-excerpt ../services/catalogue.py -->
```python
                estimated_bars = sum(check.bar_count for check in coverage)
                estimated_cycles = estimated_bars
```

The count is a conservative cycle bound because warmup bars and simultaneous universe observations may not each
cause a strategy evaluation. Both the configured bar and cycle limits remain enforced. A limit below the verified
count produces an actionable preflight error. Ordinary mutable ingestion retains its existing time-based budget.

A selected end after the last observation requires the explicit latest-prior price policy. When enabled, preflight
reports the last observation timestamp and retains the full requested window. When disabled, incomplete endpoint
coverage blocks the request. No extra bar is invented, and missing history still fails the strategy warmup check.
These contracts are exercised by `tests/trader_console_api/services/test_equity_snapshot_replay.py`.


### Retain extended-hours observations deliberately

The scope form offers **Include retained extended-hours observations**. This choice preserves every selected bar.
The calendar report still identifies which observations fall outside regular sessions. A scope can proceed under
this choice only when those outside-session observations are its sole generic calendar finding: every expected
regular-session minute must be present, with no duplicate or zero-activity observations. Unknown warnings and
explicit study eligibility requirements still block admission.

<!-- verified: source-excerpt ../services/qualification_findings.py -->
```python
    if not request.accept_extended_hours or not request.equity_snapshot_id or request.equity_policy is not None:
        return False
```

The acknowledgement is retained in the saved source policy and therefore in the scope fingerprint. The canonical
quality report, its `complete` field and warnings remain unchanged. Scope admission means the exact retained input
is usable under the chosen policy; it does not establish statistical suitability, corporate-action completeness
or strategy quality. `tests/trader_console_api/services/test_qualification_findings.py` verifies the narrow acceptance
rule and that unrelated findings remain blocking.

### Choosing formal research deliberately

Start at **Experiments** to configure and execute a backtest and retain observations. **Formal research** opens the
hypothesis → candidate → proposal → explicit approval workflow. Its Console candidate path supports one data
requirement containing one symbol and unfiltered replay. Broader hypotheses remain editable, but the screen explains
that their candidate execution is unavailable before asking for implementation selections. Opening a candidate URL
rechecks the scope. A saved ordinary run or observation grants no protocol approval.

The UI checks are exercised by `tests/hypothesis-workspace.test.tsx`,
`tests/candidate-maintained-selection.test.tsx` and `tests/candidate-experiment.test.tsx` in the Console app.
The API retains the same approval enforcement, checked by
`tests/trader_console_api/services/test_protocol_reviews.py`.

## Optional formal research: record a hypothesis

For an explicitly governed study, open **Formal research** at `/research`. Record a question, expected mechanism
and falsifier, then state the intended universe, UTC window and explicit Data requirements. Preserve strategy/risk
intent, assumptions, expected evidence and the action you would take for supporting, falsified and inconclusive
results. Saving creates a proposed immutable revision. Review it before choosing **Accept saved hypothesis**;
acceptance creates a separately attributable revision and does not approve an experiment.

Use **Your hypotheses** to reopen current research, or **Link to this revision** to return to an exact historical
version. Historical versions are read-only; open the latest before revising. A revised accepted hypothesis is proposed
again until explicitly accepted. If a save response is lost, **Retry same save** uses the exact original request and
identity rather than creating another revision. Missing falsifiers and contradictory scope remain actionable errors.
The full browser/API/PostgreSQL/restart check is
`tests/cross_package/workflows/test_console_hypothesis_journey.py`.

## Optional formal research: approve and execute a protocol

Choose **Create candidate from this revision**. Select one active saved Data scope matching the accepted requirement,
then exact admitted strategy and ordered risk versions. Declare required portfolio mode/capabilities and enter the
supported parameters. **Compare exact selections** retains the compatibility evidence. Read its matches, unknowns
and blockers, explain what decision the experiment should inform, then **Create reviewed candidate**. Changing a
selection invalidates the displayed comparison. An interrupted creation retries the exact request.

The candidate view preserves accepted intent, Data, source/admission and specification identities. Specify initial
cash, commission per order, slippage, seed and maximum bars. Acknowledge the single exploratory claim before choosing
**Create prospective proposal**. The current path requires one single-symbol Data requirement and explicitly unfiltered Data;
source-filtered replay, optimization, protected holdout and scientific confirmation are outside this path.

Choose **Review and decide on this proposal** to inspect question, inputs, assumptions, costs and budget. Supply a
rationale, then approve, deny or request revision. A changed proposal requires a new approval. Return to the candidate,
refresh approval, then deliberately choose **Run this approved candidate**. A separately configured Research worker
must claim the queued job. Refresh the receipt and follow **Review this exact backtest run** when that artifact exists.
The URL retains candidate, proposal and job identities for reopening; an interrupted submission retries those exact pins.
After the actual run, the decision panel keeps independent scientific review **Not assessed** and names the missing
producers. Record **Reject** or a bounded **Refine** successor against this exact basis; reopen the receipt to preserve
what you decided and why. Missing scientific evidence cannot become an implicit approval.

The browser proves manual interaction, deterministic admission and actual execution. Independent scientific review
and controlled model qualification are separate evidence boundaries. A positive backtest is not authorization to trade.
The actual PostgreSQL/API/worker/production-browser check is
`tests/cross_package/workflows/test_console_manual_research_journey.py`; the focused approval/restart check is
`tests/cross_package/workflows/test_console_protocol_review_journey.py`.

### Review and choose the next research action

Open the review page for a published run and inspect the producer-owned Evaluation, multiple-testing, and robustness
cards before recording a decision. The **Choose what happens next** panel requires the qualified Data artifact ID,
implementation artifact ID, rationale, and limitations. Select **Reject** when the evidence does not support the
hypothesis. Select **Refine** or **Continue** only after entering a bounded successor question, UTC evaluation window,
maximum run count, and success criteria. The API resolves these references again when the command is submitted, so a
stale or cross-run artifact is a visible blocker rather than a silently widened experiment.

After recording, refresh the review page: the latest immutable revision reopens with its operator/time, exact run and
Data references, limitations, and successor inputs. Revisions are appended through the API and point to their immediate
predecessor; this panel never starts a backtest, admits paper trading, or implies profitability.
For an agent-session review, a trusted graph composition supplies the session and graph digest plus the exact named
review revisions in `session_review`. The API checks those citations against canonical review records and retains the
link in the decision. The current review panel remains a run review; graph presentation is a separate UJ-09 step.

### Qualify execution through review

The producer-backed qualification uses a disposable Compose database and separate API, worker, and browser processes.
It seeds a deterministic bar fixture, saves one exact scope, authors and submits a definition, runs the real
`trader-console-worker --once` path, and reads the resulting standalone run through `console_read`. The fixture checks
idempotent command replay, persisted scope and assumptions, fills, risk evidence, explicit comparison exclusion, and a
human next-decision record. The browser variant opens that same run through the built Next.js application and records
the decision through the visible review panel.

<!-- verified: integration:console tests/cross_package/workflows/test_console_execution_to_review.py tests/cross_package/workflows/test_console_execution_to_review_browser.py -->
```bash
CONSOLE_EXECUTION_TESTS=1 CONSOLE_EXECUTION_BROWSER_TESTS=1 \
  uv run pytest tests/cross_package/workflows/test_console_execution_to_review.py \
  tests/cross_package/workflows/test_console_execution_to_review_browser.py -q
```

The database, schema installation, and processes are test-owned and removed after the run. Failed, ambiguous, stale,
and unavailable command states remain covered by the focused worker and API suites; this qualification establishes the
successful producer path and its review evidence boundary only.

### When the outcome is blocked

A blocked experiment can also support a human next decision. An API caller supplies `blocked_evidence` with the exact
canonical outcome and full structured blockers, leaves `review_refs` empty, and preserves `scientific_review_status` as
`not_assessed`. Reject records a stopping choice; refine and continue additionally require the bounded successor
contract. The API re-resolves the protocol and all input hashes before recording the immutable choice. This capability
does not claim a successful scientific review or execute the successor.

### Review a persisted experiment and choose the next step

Open the experiment's exact run in `/backtests`. Inspect the qualified Data scope, implementation evidence,
claims and limitations, and the human-decision panel's **Verified persisted evidence** result. Expand **Exact
artifact hashes and revisions** to inspect the references that the command will carry. If canonical evidence is
unavailable or incompatible, refresh it after resolving the reported issue; the panel does not accept manual
replacement IDs.

For an executed experiment blocked on absent independent scientific reviews, inspect each unresolved blocker.
Scientific review remains **Not assessed**. Choose **Reject**, or **Refine** with a question, forward evaluation
window, maximum runs and success criteria. Enter a rationale and limitations, then select **Record decision**.
The resulting persisted receipt includes the operator, time and exact source run. Refresh or reopen the run to
load its decision history. A failed or stale submission requires **Refresh persisted evidence** before another
attempt. Recording a decision does not approve deployment or execute the successor experiment.

<a id="7-inspect-and-govern-an-agent-research-session"></a>

## Inspect and govern an agent research session

The agent workspace is a human-facing read and command boundary over the producer's public session and decision
projections. Install the Console-owned command-intent table after the research artifact store has created its two
producer relations:

<!-- verified: integration:console tests/trader_console_api/repositories/test_agent_sessions_schema.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  uv run python -m trader_console_api.repositories.agent_sessions_schema install
```

Open `/agents/{session_id}` in the Console, or read the same workspace through the API. The response includes the
session identity, objective, allowlisted scope facts, budget counters, specialist progress, public transitions and
exact evidence references. It omits prompts, completions, hidden reasoning, raw tool payloads, credentials and source
code. Only the owning human operator can read or command the session; an agent or MCP principal receives `403`.
For each concurrent specialist branch, review the outcome badge and any handoff owner, digest, blockers, and artifact
revision. Complete, partial, failed, blocked, stale, and unavailable outcomes remain distinct. Artifact links show the
canonical URI, retained revision, source hash, and availability state so a stale or missing handoff cannot be mistaken
for qualified evidence after a refresh.
Review the public agenda, available commands, checkpoint, blocker messages, and terminal evidence lineage in the
workspace. Start with `inspect` if there is no runtime inspection yet. The browser disables commands excluded by
`available_commands`; the API independently rejects them with `409`. Resume becomes available only at a pending
operator boundary and requires an explicit decision and answer.

Submit an operator intent with an idempotency key. The runtime consumes the durable intent and remains the authority that
validates and applies the lifecycle transition:

<!-- verified: integration:console tests/trader_console_api/routers/test_agent_sessions_router.py -->
```bash
curl --fail -X POST http://127.0.0.1:8001/api/agent-sessions/$SESSION_ID/commands \
  -H 'content-type: application/json' \
  -H 'authorization: Bearer <human-operator-token>' \
  -d '{"command":"interrupt","idempotency_key":"pause-1","reason":"Review the latest evidence"}'
```

`inspect` is always read-only. `interrupt`, `resume`, and `cancel` are audited requests. Start the separately composed
worker to apply one or continuously poll commands:

<!-- verified: integration:console tests/trader_console_api/services/test_agent_session_worker.py -->
```bash
TRADER_CONSOLE_DATABASE_URL="$TRADER_CONSOLE_DATABASE_URL" \
  uv run trader-agent-session-worker --once
```

The worker refreshes the public checkpoint projection after a completed command, renews its lease for long runs, and
marks an unobserved runtime result `ambiguous` rather than replaying it. Resume payloads include an explicit
`approved` value and a bounded answer. The command history remains visible through
`GET /api/agent-sessions/{session_id}/commands`.

## Reopen reusable research components

After retaining a signal or allocator, the Library API lets you find its meaning and compare independent evidence
without reopening generated code. Search for momentum with a small page size, then pass `next_cursor` unchanged
with the same query to continue. The Console Library now consumes these contracts for bounded browsing and exact-version
reopening. The model-backed conversational execution loop has its own acceptance gate.

The following example prepares a valid query without needing a running database. It is executed by
`tests/cross_package/documentation/test_package_documentation.py::test_doctest_examples_execute`.

<!-- verified: doctest -->
```pycon
>>> from trader_console_api.component_library_contracts import ComponentLibraryQuery
>>> library_query = ComponentLibraryQuery(search="momentum", kind="signal", sort="name", limit=20)
>>> library_query.model_dump(exclude_none=True)
{'search': 'momentum', 'kind': 'signal', 'sort': 'name', 'limit': 20}
```

Use those fields as query parameters to `GET /api/library/components` after signing in through the supported local
human authentication. Opening an item's `definition_id` returns the same immutable meaning. Its `formal` field
answers whether the meaning passed the independent semantic checks; `technical` answers what the latest checked
implementation did; `human` records the last adoption/rejection decision and identifies its implementation separately.
A failed newer code attempt can coexist with an earlier adopted version. None of these fields establishes profitable
or scientifically supported behavior.

To inspect the reason behind a check, follow its exact reference to
`/api/library/components/{definition_id}/evidence/{artifact_id}` with its `artifact_type`. A formal report exposes the
reference-case manifest pin. Page that manifest to see independent expected behavior, and page the technical report
to see the retained actual outputs for the same named cases. This preserves failed cases for review after restart;
it never reruns the component. Compare the exact definition and expected-output digest before interpreting a result.

Follow `/api/library/components/{definition_id}/history` to compare the immutable predecessor lineage. A
`has_successor` marker means another meaning exists, not that it was accepted. Editing or changing the meaning must
go through the authoring command boundary; these read routes never accept, authorize, adopt or run anything.
Refreshing starts a new snapshot so recently completed work appears. Restarting the API preserves stored definitions
and the cursor's immutable membership; no process-local catalogue is required.

## Start an idea and review its exact meaning

Sign in through the supported local Console authentication. Start a conversation with a public proposal; there is no
need to invent a component or implementation first. This request preparation example uses the actual command type
and is executed by `tests/cross_package/documentation/test_package_documentation.py`.

<!-- verified: doctest -->
```pycon
>>> from trader_research.governance.agentic import PublicIntent, TurnCommand
>>> idea = TurnCommand(operation_key="momentum-reversal-idea", expected_revision=0,
...     intent=PublicIntent.PROPOSE, text="Combine momentum and reversal, then try a capped allocator.")
>>> idea.context.selected_ref is None, idea.intent.value, idea.expected_revision
(True, 'propose', 0)
>>> sorted(idea.model_dump(mode="json"))
['context', 'expected_revision', 'intent', 'operation_key', 'question', 'text']
```

POST that JSON to `/api/research/conversations`. Retain its `conversation_id`, current revision and immutable receipt.
A `ready` disposition means the idea is saved for interpretation. It does not claim a model ran, produced a signal or
authorized work. GET the conversation after navigation or restart; request its public history separately through
`/turns?limit=30`, then use `next_after_sequence` to continue. A new turn uses the current revision and a fresh operation
key. To recover a lost response, resend the exact original command with its original key and revision.

To start from a book instead, choose **Explore books** and ask an open question. Read the first
shortlist and the verified PDF page numbers beside it. After adding a source, keep the same conversation
and ask what it corroborates or changes. **Defer the current idea** and **Decline the current idea**
retain what you decide without starting another worker. When you want a definition, choose
**Propose a definition** and name the idea. Methods receives the selected hypothesis and its chosen readings.
The [conversation discovery qualification](../../../tests/trader_agents/application_runtime/test_conversation_book_discovery.py)
exercises both books and the separate proposal using a scripted provider and real tools.

When Methods or the human has defined a rule, its Library record provides the exact definition and canonical lineage
root. Open that initial root through `POST /api/research/components/open`; this creates operational working state only
when absent. An original human rule may instead enter through `POST /api/research/components`, which delegates the
proposal to Methodology. Run `/formal-checks` for the selected exact meaning. Inspect the actual formal blockers and
synthetic reference cases. A blocked report stays blocked and cannot be accepted merely because the request succeeded.
You can repeat this check on the proposal Methods just returned. When the result matches, Console returns the
same report and case references; the original producer and working revision are preserved.

If the exact rule expresses your intention, send an `accept_meaning` decision naming its formal report. Separately
send `authorize_work` with a finite attempt count and deadline. Both acknowledgements are human facts; neither is an
implementation or adopted result. The conversational worker can consume that grant for actual source/check work.
Only its retained independent checked implementation/report can later enter a distinct `adopt` or `reject` decision.
The HTTP boundary cannot launch source code, fabricate a check or turn a conversation reply into approval.

For a deployable signal, ask Methods to show the calculation from completed OHLCV bars. Check the history length and the expected scores in **Research review**. A repeated synthetic candle appears as individual chronological rows on the saved definition. If a formal check reports the wrong length, revise the named example and check the successor. Under **Source check**, reopen any retained background reading at its bookmarked PDF page before reviewing what the rule itself proposes. After you accept that revision and authorize Engineering, open **Code workspace** to inspect its `Signal` subclass. The implementation check exercises the actual Trader caller. On an older definition with precomputed inputs, ask Methods in the same conversation for a bar-based revision before authorizing work.

To revisit the code, select the exact signal version in **Library** and choose **Open in Signal research**. A matching file opens in the connected local editor. Choose **Research review** to see the definition and results. Without a verified editor target, the drill-down starts in review.

To bring your own paper into a discussion, first
[enable the authenticated attachment API](usage.md#attach-a-pdf-for-research). Submit a text PDF with a title
and keep its receipt. When the receipt is indexed, start a new research session and ask the Supervisor to
find a phrase from the paper and cite the exact page. Open that citation in **Source check** on the resulting
draft. To change the paper, supply the current attachment ID when uploading the new edition. Once the new
edition is indexed, a new search uses it and the first draft still opens its original page. An interrupted
receipt can be reopened and retried after restart.

Before accepting a calculation, open **Source check** in Research review. Suppose you chose a 20%
weight for an exponential moving average. Compare the recorded choice with the saved calculation and
any linked book page. The page might describe the recurrence while Trader proposed the distance score.
You can inspect another citation or return to the same revision without recording a decision.
For older readings, you may see only the original note. See the [Library reference](usage.md#reusable-component-library)
to link an authorised local edition.

If Engineering compiled the candidate but its check exceeded the transport deadline before dispatch, reopen that definition in the same conversation. Choose **Check saved candidate** and send the request. Trader verifies the previous build and the existing grant, then returns the new independent report in the dialogue. The Review panel lets you adopt or reject the checked version.

A model failure can interrupt a numerical correction before packaging. Choose **Check saved candidate** to verify the closed write and use the original grant. Compare the resulting report in Research review with a local rerun in the editor. Adoption is a separate choice.

For a manual edit, submit `/revisions` with the exact base reference, current working revision, complete successor
meaning, rationale and a new operation key. The new definition and selection receipt commit together; a stale edit
rolls both back. The previous meaning/grant no longer applies to the edited rule, while its checked results remain
historical evidence. Read `/receipts` and `/attempts` in bounded pages to review those facts. The real HTTP/database
walkthrough is `tests/trader_console_api/routers/test_research_authoring_router_postgres.py`; full workbench and
real-model qualification remain separate integration gates.

The separately configured conversation worker now supplies the execution part of this path. For an idea-first turn,
the existing Supervisor selects Methods when a mathematical question needs specialist work. Methods can ask an
attributed question or retain an original proposal, run the independent formal checks and return exact evidence.
The Supervisor rereads that evidence before publishing a review response. The selected component can still be empty:
creating a proposal is not a human selection, acceptance or work grant. Open the actual proposal for review, then make
those decisions explicitly. A later answer retains its real question, field, revision and original idea.

Watch the active attempt's status while the worker runs. It shows the latest specialist or tool activity for this
attempt. After completion, reopen the conversation to inspect the attributed turns and exact evidence. The history
and available versions can be reviewed after a worker restart using the same conversation identity.

The test `tests/trader_console_api/application/test_conversation_runtime_postgres.py` runs this complete host path
against real PostgreSQL and initialized MCP streams with explicitly scripted model choices. It closes the first
worker, opens a fresh one and verifies that the already completed proposal is returned without another call. This
establishes the execution/recovery mechanism. It does not establish the judgment of the installed local model, whose
qualification is still open. See [worker configuration](usage.md#serve-research-conversations) before attempting an
actual local-model walkthrough.

<a id="9-shut-down-and-clear-local-secrets"></a>

## Shut down and clear local secrets

Stopping the process closes its one connection pool. Clear the local DSN from the shell afterward:

<!-- verified: integration:console tests/trader_console_api/application/test_lifecycle_and_health.py -->
```bash
unset TRADER_CONSOLE_DATABASE_URL
```

Keep the saved scope, command identity and published run in your experiment record. On a later visit, first reopen the experiment and the command. Their exact links let you inspect or compare an existing run without asking a worker to repeat it.
