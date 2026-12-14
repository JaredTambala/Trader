# Trader Console

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A human-facing application for configured environment/account context, read-only evidence exploration, and bounded local
backtest authoring/execution. It is deliberately separate from the Python API package: the two share the checked
OpenAPI artifact and run as separate processes.

## Connect to a local Console

To see Trader's configured environment, start the Python API and the Next.js frontend as two separate processes, then open **Connection**. Choose the database that fits your task before starting either process.

| What you want to do | Environment to start |
| --- | --- |
| See the first screen and learn what a successful connection proves | The [dedicated demo runbook](../../examples/console_demo/README.md) creates an isolated synthetic fixture and owns its cleanup and recovery. |
| Explore bars and run an experiment against existing local data | Follow the [existing-database setup](../../docs/environment.md#existing-local-trader-data), including producer-owned schema admission and local human authentication. |

The first tutorial ends when you can explain a ready, empty environment. You can then [choose data](#choose-data-and-prepare-an-experiment), [follow an execution](#follow-execution-and-interpret-the-result), or [inspect the chart and run contracts](#chart-run-and-comparison-contracts).

## Reopen the inputs for a signal study

Choose **Next-study handoff** on an adopted signal in Library or Signal research. The bookmark retains the decision, its exact implementation check, input requirements and source links. The [researcher guide](docs/formal/index.md#prepare-a-study-from-an-adopted-signal) walks through the evidence and the proposed question.

## Ask about a PDF

In **Signal research**, type a question and choose **Add document** or **Choose from Library**.
For a saved source, open its receipt and choose **Use this edition**. Selecting a PDF switches the draft
to **Explore books**. Check the edition and wait for **Indexed**, then press **Send**. If indexing fails,
choose **Retry indexing**. If indexing was interrupted, select **Resume interrupted indexing**. The draft stays unsent. To start a separate investigation, open the saved
edition in **Library** and choose **Ask about this document**.

The [document walkthrough](docs/formal/index.md#ask-about-a-document) explains follow-ups, scope and citations.
For the controlled browser check use a fresh, disposable development PostgreSQL database with pgvector,
the Console dependencies and Playwright Chromium installed. Select its development manifest and run
`CONSOLE_BROWSER_TESTS=1 python -m pytest tests/cross_package/workflows/test_document_question_browser.py`
from the repository root. The test builds the Console, installs the read contract and exercises a simulated
embedding outage and controlled model replies against real document storage.

## Attach a research source

Choose **Library → Add document** to import a PDF. Open **Library sources** to find an edition by title, check indexing or retry a failed import. **Source attachments** in the signed-in Research dialogue opens the same collection. Reopening a saved source reads the attachment from the authenticated API. The [researcher guide](docs/formal/index.md#attach-and-find-a-source) walks through attaching and replacing an edition.

The signed-in browser check runs with `npm run test:e2e -- tests/e2e/source-attachments-real.spec.ts`. Point `CONSOLE_TEST_WEB_ORIGIN` at a disposable Console serving the attachment API and `CONSOLE_SOURCE_ATTACHMENT_RUNTIME` at its private directory containing `browser-auth.private.json`. Set `CONSOLE_SOURCE_ATTACHMENT_OTHER_ORIGIN` and `CONSOLE_SOURCE_ATTACHMENT_OTHER_RUNTIME` for a second signed-in researcher on the same test database to exercise restricted access. The check creates synthetic editions and uses the fixture’s local embedding provider.

## Inspect the basis for a definition

From Library open the saved component in Research review. Choose **Source check** beside
its name to see the recorded choices and linked passages. This reads the selected revision
without modifying a draft, a test result or an approval. Opening a book loads the full PDF once through the
same-origin API. Scroll or jump locally and return to the cited page. A passage-only link
shows just the permitted excerpt. See the [researcher guide](docs/formal/index.md#check-where-a-rule-came-from).

## Start the screen

In a research conversation with a [configured investigation editor](../../docs/environment.md#local-code-server-investigation),
choose **Code workspace** to open the local files and integrated terminal alongside the conversation. Signing in
to the local Console also opens the assigned editor, including when you choose **Open in new tab**. Use
**Research review** to return to the definition. Copy the address while the editor is open to return directly to
that view. A saved conversation without an assigned editor displays a disabled **Code workspace** control and
explains why. Its research definition remains available.

First start the [dedicated demo database and API](../../examples/console_demo/README.md). Use Node **24.20.0** and
npm **11.19.0** from a user-local installation; do not replace system Node. From the app directory, `.nvmrc` supplies
the version to an existing nvm installation. Install the Node version with `nvm install` if necessary, then activate
it with `nvm use`. If necessary, run `npm install --global npm@11.19.0` **after** activating nvm; this updates only
that user-local Node installation. Verify `node --version` and `npm --version` before installing dependencies.

To explore the existing local Trader database instead, follow the [real-data API configuration](../../docs/environment.md#existing-local-trader-data)
before starting this frontend. The frontend calls the Console API over HTTP. The API reads the core-owned `console_read` views under its database role. For protected human workflows, configure the
[supported local provider](../../src/trader_console_api/docs/usage.md#supported-local-human-authentication), then choose
**Connection → Sign in**. Enter the configured username suffix and generated private password in the browser's native
dialog. A direct Signal research or Capital allocation link also offers **Sign in** on the page.
It uses the same browser challenge, stays at the original address and reloads the authorised
selection. If you cancel, choose **Sign in** again. Connection displays the exact principal/scope. The browser remembers credentials across reloads; close all
browser windows to end cached sign-in. No frontend environment variable automatically authenticates a visitor.

<!-- verified: integration:console tests/cross_package/workflows/test_console_browser.py -->
```bash
cd apps/trader-console
npm ci
npm run dev
```

Open `http://127.0.0.1:3000`. The frontend and API stay in separate foreground processes.
`npm run build` and `npm start` provide the production-build local check. Both development and start bind to loopback.
A production server must keep the `.next` output it started with. Stop that app's existing `next start` process before
running `npm run build`, then start it again from the same directory after the build succeeds. Do not run browser
qualification builds against a directory served by another process. Replacing `.next` while an old process is still
serving can leave HTML referring to removed chunk files and crash routes on navigation or hard refresh. After a restart,
verify the intended API origin, navigate each route and hard refresh it; readiness alone does not check browser assets.
Record `.next/BUILD_ID`, the listening process and the API origin with local verification evidence.

The committed app-local lockfile pins the tested dependencies. ESLint 9 is retained for compatibility with Next's
React lint plugin; moving to ESLint 10 currently requires compatible plugin updates.

### Read the Connection screen

Open **Tools and operations → Connection**. The environment and account label come from the server-configured scope. **API availability** tells you the process responded. **Database readiness** checks that the process can read the expected schema. A successful empty inventory means the selected environment returned no matching datasets. Keep the environment identity visible if the database check fails, read the reported issue and retry the check. A network failure delivers no API report.

On a 390px-wide viewport the current Connection page can extend past the visible edge. Scroll horizontally to reach clipped content, or use a wider viewport to inspect the full connection panel.

For a protected task, sign in and confirm that Connection displays the expected human principal and scope. A configured paper account label establishes configuration only. It supplies neither broker verification nor permission to submit work. For the isolated demo, a synthetic environment, live API, ready database and empty inventory are a valid stopping point. To stop or recreate the fixture, use the [demo runbook](../../examples/console_demo/README.md).

## Choose data and prepare an experiment

Choose **Data** when you need to establish what a backtest will consume. Suppose you want to replay a retained equity window. Locate the dataset, inspect the available dates and choose the precise capture, symbols, timeframe and UTC window in the qualification form. Browsing a chart helps you choose. Its visible zoom and page bounds do not become the experiment's inputs.

Qualification queues work. Retain the command identity, inspect its progress and reopen the saved scope when the worker finishes. Check the dates, source, counts and limitations in the retained evidence. A scope that cannot be revalidated stays blocked. From a compatible saved scope, open the setup for a named experiment. Admit the implementation, inspect the preflight result and save the exact definition before queueing. Below, follow the same scope through the Data pane, experiment setup and implementation controls.

## Qualify and reopen existing data

Sign in through Connection. In **Data**, select a stock dataset, then choose **Check and save dataset**. The qualification form accepts up to twenty stock symbols, a timeframe and an increasing UTC window. Choose **Run checks and save** to submit that exact selection. The suggested scope name follows those choices; an explicit
name remains yours. Qualification has its own dates: chart selection, paging and zoom do not change the scope or its
retained handoff. The chart still loads bounded 50,000-row browsing pages.

The form discovers retained capture metadata and stored datasets. A unique compatible equity capture is selected
automatically; multiple compatible captures require an explicit **Retained source and available dates** choice.
Availability is checked against declared capture bounds before submission. Captures remain separate: the form never
merges them, silently shortens the window or substitutes a smaller symbol cohort. Discovery must finish before resolving
an automatic choice; **Load more source captures** and the chart catalogue's load-more control extend their respective
metadata pages. Metadata availability does not establish coverage or fitness; the worker supplies actual evidence.
Provider, feed, adjustment, identity and calendar facts remain visible. Missing evidence is **Not assessed**.

For example, select SPY and QQQ, `1Min`, and `2024-01-01T00:00` through `2025-01-01T00:00` UTC. An existing compatible
capture can supply that full window independently of the chart page. A requested 2025 window is unavailable when the
capture ends at 2025-01-01; the form disables submission and retains the requested dates. A single stored stock dataset is also eligible for the ordinary selection path. The current browser form fixes the asset class to stock. Combining datasets cannot create a frozen equity capture.

**Include retained extended-hours observations** starts unchecked. It is an explicit acknowledgement that every
selected observation, including extended hours, stays in the exact scope. It does not filter observations or waive
actual regular-session gaps, duplicate observations or other quality findings. The receipt repeats the retained
acknowledgement and producer-owned counts. Calendar coverage, extended-hours observations and generic continuous
cadence diagnostics remain separate evidence; the browser does not turn report incompleteness into a blanket pass.

Generic stored coverage is the default assessment. **Add explicit equity session and decision-window eligibility
checks** separately requests a declared New York decision minute, trailing history, maximum observation age, normal
session requirement and positive-volume policy. The visible initial values are 11:30, sixty minutes and sixty seconds;
none is sent unless those optional checks are selected. Optional eligibility is bounded to 32 symbol sessions; the form
shows a conservative weekday estimate before exchange holidays and warns when it exceeds the bound; the server checks
the exact retained-calendar session count. Turn it off
to request full-scope regular-session coverage without study-specific eligibility. The receipt repeats the assessed policy. Whole-session sample
eligibility and decision-time data readiness remain separate evidence, and neither authorizes trading.

The returned receipt shows the producer status, exact symbols/window, per-symbol observations/expected/missing/gap and
zero-activity counts, actual session defect totals and exclusion reasons when assessed, source/calendar/action facts,
and all returned warnings and limitations. Source-aware equity coverage uses the retained regular-session calendar: expected observations exclude exchange
closures, while actual missing/duplicate/zero-activity intervals remain findings. Session tables page fifty rows at a
time. The original fixed-interval report remains under optional **Continuous-cadence diagnostics** and cannot replace
calendar coverage. Generic fixed-interval gaps for other data can include non-trading periods. Whole-session research
sample eligibility and decision-time readiness still require the explicit optional policy. Full producer reports and artifact identity remain optional
inspection details. No warning is converted into a frontend pass or fabricated approval.

Stored dataset qualification selects one symbol. Frozen equity qualification supports an explicit cohort of 1–20 symbols
from one capture; mixed sources and timeframes cannot be combined into one scope. **Search saved datasets** in the Saved datasets view filters the
loaded scopes by name, symbol, timeframe, provider/source, UTC window or evidence status. Each list entry displays those
facts before reopening; **Load more saved datasets** extends discovery when the first hundred do not include the scope.
Search does not change the retained selection or qualify new data.

**Run checks and save** returns an accepted durable command, immediately recording
`/data?qualification_id=…` in the URL. The panel shows the real phase, attempt and available timestamps/counts;
unavailable progress has no inferred percentage. Queued, running, failed and completed command outcomes remain distinct
from qualified, blocked and stale evidence. Refresh that URL to resume status after navigation or API restart.
**Qualification history** lists owner/scope-authorized retained commands, with bounded paging. A transport failure
before the response preserves the complete original payload/key for retry; after reload, **Recover interrupted
submission** resends that exact request. Browser storage failure leaves server history available.

On completion, the retained job result supplies the real evidence references and saved scope. Reopening a listed saved
scope checks its recorded qualification and returned scope identity through the cheap status endpoint. The completed
receipt restores the editable asset class, symbols, timeframe, exact UTC window, name, source, extended-hours
acknowledgement and optional eligibility policy. The chart keeps its independent browsing selection. Editing restored
dates checks availability for that retained cohort and removes the previous handoff until qualification succeeds. A status read
does not rescan or freshly validate source content. **Revalidate retained source now**, under **Saved source metadata**, explicitly requests that heavier
operation; authoring/preflight retains its independent source-integrity checks. Unknown saved-scope URLs resolve the
saved scope first; historical scopes without a qualification keep their explicit missing-receipt limitation.

The retained receipt's symbols/window are the authoring selection. Editing the qualification form invalidates its
handoff and abandons local polling; accepted work still remains on the server. A late response from an abandoned
selection cannot restore the old receipt. Search and chart browsing leave the retained handoff intact.

**Use in experiment** appears only for active evidence and a qualified receipt. It passes the actual
saved-scope ID to `/backtests/new`, preserving the exact Data scope. Independent strategy/risk implementation admission
and preflight remain separate requirements; qualification does not supply those prerequisites. Blocked/stale receipts remain inspectable and cannot expose a usable authoring link. Corporate-action
completeness, total returns and historical universe membership retain the API's stated limitations.

Focused component/client checks are `tests/data-qualification-panel.test.tsx`, `tests/market-data-workspace.test.tsx`
and `tests/market-data-client.test.ts`. They verify presentation, exact selection, same-request retry, invalidation and
reopening; mocked producer responses do not qualify actual market data. Real API/PostgreSQL/browser evidence is required
before claiming the full journey is delivered.

### Data pane journey

**Create dataset** has three sections in reading order:

1. **Choose data.** Search the inventory (for example `SPY, QQQ`), select symbols, choose a shared timeframe/source,
   then press **Explore selected data**. Keyboard focus moves to **Explore it**. Inventory rows show available
   timeframes, source, first/last UTC observations and bar counts. Search and table paging preserve checked symbols.
2. **Explore it.** The selected cohort appears above the chart. **Preview symbol** switches between its symbols;
   **From (UTC)**, **To (UTC)** and **Apply range** set the window used by both the chart and subsequent checks.
   The chart shows one symbol's candles and volume. **Inspect bar rows** opens its first 25 loaded rows. Chart paging
   and zoom preserve the full dataset window. The initial page previews the first inventory entry; selecting a cohort
   replaces that preview and carries all chosen symbols forward.
3. **Check and save.** Review the symbols, source, timeframe and applied window beside **Check and save dataset**.
   Unapplied date edits disable this action and point back to **Apply range**. The dialog shows the selected symbols
   and dates, a dataset name, and retained-source choices. **Edit symbols and dates** exposes the existing selection
   controls. Choose a capture when several are compatible and acknowledge extended-hours inclusion when required.
   **Run checks and save** submits the existing qualification command. On completion, configuration collapses and
   the result shows coverage, findings, warnings, limitations and **Use in experiment** when eligible. Blocked or
   stale results explain why handoff is unavailable.

**Saved datasets** opens a separate view over the existing saved-scope list. Search by name, symbols, timeframe,
provider/source, dates or evidence status. **Open dataset** restores its qualification in the same dialog; closing
returns to the saved list. **Compare saved datasets** expands the existing source/window comparison controls.
Switching back to **Create dataset** retains inventory checkboxes and the browsing window. A saved dataset's receipt
and its experiment link always describe the retained selection, even when the chart was browsing different data.

Supporting details have explicit owners: **Inventory status** contains catalogue freshness and provider loading
capabilities; **Inspect bar rows** belongs to the chart; **Source evidence for the preview** describes only the
preview symbol and applied window; **Source metadata**, **Saved source metadata**, full reports and exact identifiers
remain available inside qualification. Preview evidence does not establish cohort qualification. Qualification findings
and blockers remain visible in the returned result.

#### Selection and recovery implementation

[DatasetInventory](src/features/market-data/dataset-inventory.tsx) reads existing `MarketDataset` records from
`GET /api/market-data/datasets`, 500 records per API page and twelve symbols per displayed table page. A partial
inventory notice remains visible; **Load more datasets** extends search coverage. Shared series require identical
asset class, timeframe and source. Their common window uses the latest first timestamp and earliest last timestamp;
unknown or disjoint bounds disable exploration. Range presets use this same intersection. These bounds express
availability; qualification checks missing observations, sessions and the retained capture.

[MarketDataWorkspace](src/features/market-data/market-data-workspace.tsx) receives the cohort through `exploreSelection`,
stores its symbols and applied dates, and loads one preview symbol at a time. Switching that preview preserves the
qualification form instance. An explicit inventory exploration or applied date change clears previous saved-scope and
qualification URL references and seeds a new form. Closing the dialog without changing the selection retains its draft.

The Create and Saved views stay mounted while hidden, so changing views preserves local selections. `openSavedDataset`
sets the existing `saved_scope_id` URL parameter and remounts `DataQualificationPanel` to invoke its existing exact-scope
recovery. No additional backend endpoint, storage model or qualification command is introduced. Opening **Check and save
dataset** after reviewing a saved dataset starts from the browsing selection and clears the old handoff.

`qualification_id` and `saved_scope_id` deep links open the dialog after catalogue discovery settles. The panel follows
retained jobs, validates returned identities and restores recorded input fields. Unknown saved scopes retain their
existing lookup path. Failed requests keep retry actions; source and qualification errors do not become successful
results. An incomplete saved list offers **Load more saved datasets**. Unsaved inventory checkboxes remain local page
state; qualified/saved selections and retained commands have URL-based recovery.

Behavior checks are in `tests/dataset-inventory.test.tsx`, `tests/market-data-workspace.test.tsx` and
`tests/data-qualification-panel.test.tsx`. They cover source compatibility, intersection bounds, the three-section order,
disclosure visibility, SPY/QQQ handoff, unapplied dates, preview/view retention, saved search/comparison and validated
reopen. `tests/e2e/market-data.spec.ts` exercises the rendered chart, bounded paging and disclosures in Chromium;
`tests/e2e/data-to-backtest.spec.ts` covers qualification and the experiment handoff.

## Create an experiment and resume run setup

`/experiments` lists the signed-in human's named experiments, including those with no runs, and creates a name with
an optional question. No research brief is required. `/experiments/{experiment_id}` reopens the workspace and lists
queued, running and terminal execution commands through the existing filtered command API. The name/question comes
from Console metadata; progress, failure and actual run identity come from the durable command. **Execution details**
reopens polling; **Review execution** carries experiment/execution identity and an actual producer run ID when one
exists. A failed command without a published run keeps its explicit failure state rather than acquiring a fabricated
result. Refresh and bounded previous/next controls keep reads explicit.

From Market data, **Use in experiment** preserves its exact `saved_scope_id` in `/backtests/new`. Select an experiment
by name or expand **Create a new experiment** above the existing authoring form. Creation errors preserve input and
reuse the same request key for an unchanged retry. A workspace's **Configure or resume a run** opens that experiment's
setup; when no scope is selected, authoring lists retained Data scopes by name with links to select one. The existing
strategy/risk admission, typed parameters, capital/positions, costs and preflight sections are reused. Submission
requires a selected experiment and retains scope, experiment and execution identifiers in the URL.

Unsubmitted settings are stored only in this browser, separately for authenticated human, configured server scope
and experiment. The key in [draft-storage.ts](src/features/backtest-authoring/draft-storage.ts) makes that boundary explicit:

<!-- verified: source-excerpt src/features/backtest-authoring/draft-storage.ts -->
```typescript
  return `trader-console:run-draft:v1:${JSON.stringify([principal, scope, experimentId || "standalone", experimentId ? null : savedScopeId])}`;
```

The stored setup is ordinary configuration, never credentials or execution authority. Reopening fetches the exact saved
Data scope and current catalogue again. Authoring gives each metadata read a fresh fifteen-second budget and retained-source scope verification its own fresh
sixty-five-second budget, so earlier discovery cannot expire a later verification. Matching profile versions retain parameters and admitted source references;
fresh server preflight still checks their current validity. Missing/changed scope or catalogue versions explain why
settings were reset. Malformed/old storage is reset explicitly; unavailable browser storage leaves the current form
usable with a clear resume limitation. Choosing another experiment with an existing setup loads that setup before
writing it, so selection cannot overwrite unfinished work in the other workspace.

No preflight-passed, saved-ready or submit-ready flag is trusted from browser storage. A retained definition identity
is fetched from the server and reused only after fresh preflight returns the same fingerprint; unchanged setups do
not create duplicate definitions. An interrupted submit stores only its original definition/key intent, reopens the
server definition and offers **Retry existing submission**. Editing and experiment changes stay disabled until its
receipt is recovered. A confirmed submission clears that pending intent; **Configure another run in this experiment**
opens a fresh setup while preserving the previous command's membership and results.

```mermaid
flowchart LR
    %% Source: apps/trader-console/src/features/backtest-authoring/backtest-authoring-workspace.tsx, apps/trader-console/src/features/experiments/experiment-workspace.tsx; Scope: named experiment setup, submission and recovery
    D[Exact saved Data scope] --> S[Named experiment run setup]
    S --> B[Browser draft by human and scope]
    B --> P[Fresh catalogue, Data and preflight checks]
    P --> F[Existing immutable definition]
    F --> C[Existing execution command with experiment membership]
    C --> W[Experiment progress and review links]
```

`tests/experiment-workspace.test.tsx`, `tests/backtest-authoring-workspace.test.tsx` and `tests/console-shell.test.tsx`
check named creation/retry, scoped status links, retained exact handoff, draft identity separation, malformed storage,
server-definition reuse, pending-command reload and keyboard-addressable navigation. These component/API doubles do
not claim a real producer or browser journey; the coordinating integration check supplies that evidence.

### Build pane journey

Build reuses the existing catalogue and preflight components. The stepper gives the researcher a short order for the
decisions without hiding the underlying form or creating a second definition model:

```tsx
<BuildStepper
  activeStep={activeStep}
  onSelect={selectStep}
  hasScope={Boolean(draft.data_scope)}
  hasLineage={Boolean(draft.strategy_implementation_lineage && draft.risk_implementation_lineage)}
  hasPreflight={Boolean(preflightResult?.valid)}
  hasDefinition={Boolean(definition)}
/>
```

The four steps are **Scope**, **Strategy and risk**, **Execution**, and **Validate and save**. The experiment picker and
saved-scope summary remain above the steps, so the current experiment and Data handoff stay visible while strategy and
risk parameters are changed. Implementation admission remains required before preflight. Preflight explains blockers;
only a valid preflight enables saving the immutable definition, and only a saved definition enables queueing a run.

## Select and validate maintained implementations

On `/backtests/new`, Bollinger and maximum-orders are selected initially when published. No-op profiles remain
visible but disabled because they have no maintained admission. Choose another maintained risk profile when needed.
The parameter editors use the published catalogue defaults, descriptions and bounds; browser validity prevents
fractional integers and out-of-range values from reaching preflight. Each profile displays its supported asset classes,
timeframes and ordered risk-manager composition. A saved scope mismatch immediately explains how to choose a
compatible profile or qualify another scope in Market data. The catalogue order is fixed; the form does not create
custom risk chains. Capital, typed starting positions and benchmark have their own section. Position symbols come
from the saved scope, quantity can be signed, and average starting price is optional. Costs expose the existing fixed
per-order fee, proportional fee, minimum combined fee and slippage; these remain the existing execution assumptions.
Server preflight still owns exact symbol compatibility, coverage and period-dependent warmup. A warmup failure
explains how to qualify sufficient history or reduce the period and rerun preflight, without widening the saved scope. Each **Validate and admit** action
runs the canonical implementation checks against the exact server-owned version and source displayed in its panel.
The panel shows the real validator/fixture result, blockers and warnings; optional inspection reveals the full report
and immutable references. Admission is implementation evidence and does not approve an experiment.

The normal path has no lineage JSON field. A successful explicit action copies the returned typed lineage directly
into the preflight request and saved immutable definition. Changing a profile, reloading its source choices or starting
another validation clears that evidence and invalidates preflight/save readiness. Parameter changes also invalidate
preflight/save, while preserving the independent exact implementation identity. A failed or blocked action cannot
supply usable lineage. Source/version conflicts require reloading current choices and validating again. Interrupted
commands retain the same payload and idempotency key for deliberate retry; leaving the panel aborts pending work and
late responses cannot restore abandoned evidence. Discovery uses a ten-second deadline and validation uses thirty
seconds. The three explicit admission routes are forwarded through the existing same-origin API proxy.

The candidate screen offers the same maintained selection and validation before its existing admitted-version
choices. After success it reopens candidate discovery and selects that exact admitted version automatically, retaining
its real report hashes. Hypothesis requirements, Data compatibility, comparison and separate protocol approval keep
their existing gates. Unavailable candidate discovery remains an actionable error rather than an inferred admission.

The frontend tests in `tests/maintained-implementation-panel.test.tsx` and
`tests/backtest-authoring-workspace.test.tsx` cover result presentation, exact lineage handoff, drift, same-command retry
and stale responses. These component doubles do not qualify actual canonical admission or replay; delivery also
requires the real authenticated API/PostgreSQL/browser journey.

At this point a saved definition is available within the experiment. A successful preflight establishes what the worker would receive. Choose **Queue backtest** only when you intend to create an execution, and keep its receipt so you can return to the same work.

## Workflow availability before commands

Connection displays `/health/workflows` storage checks and observed execution leases. Data qualification, formal
research and run setup check their own prerequisites before enabling commands; an unavailable optional protocol
store does not prevent ordinary experiment execution. A failed check disables the affected controls and offers
**Refresh availability**. Browsing controls and retained results remain separate.

A current execution lease proves worker activity. An idle worker has no lease, so its status is **unknown** until
work is observed. **Queue backtest** submits durable work; a separately started worker consumes it. These checks
provide actionable status and do not replace API validation. `tests/workflow-gate.test.tsx` exercises missing
storage, failed checks, recovery and the distinction between an unobserved worker and an unavailable queue.

Experiment variation setup wraps retained source identifiers within narrow screens; keyboard links retain the exact source run.

## Follow execution and interpret the result

Return to the named experiment after submitting a definition. Its execution URL contains `execution_id`. Opening it restores the **Run** stage inside that experiment. The global shell's **Backtesting** workspace opens published evidence. You can therefore return to an unfinished command without submitting it again.

Read the receipt first. Queued means the API accepted the command. A worker claim and attempt identify work in progress. Follow the actual result link when the command completes; it identifies the producer run to inspect. If polling stops or a tab closes, reopen the same execution and refresh its status. An ambiguous worker outcome needs reconciliation against retained evidence before a person attempts another run.

### Run pane journey

The experiment workspace opens a durable execution as the **Run** stage when its URL contains `execution_id`. The
stage reads the retained command receipt instead of resubmitting the immutable definition. Active executions poll every
two seconds; the user can refresh, stop polling, or resume polling. The view shows bounded cycle progress, attempt,
worker claim, definition revision, warnings and terminal errors, then links a completed execution to Review.

```tsx
<RunPane
  execution={selectedExecution}
  polling={polling}
  onRefresh={refreshExecution}
  onStop={() => setPolling(false)}
  onResume={() => setPolling(true)}
/>
```

The exact execution, definition and run references remain available through the shared identity inspector. Refreshing or
opening a copied execution URL restores the same experiment context; it does not create another submission.
**Open run review** carries the run and execution IDs, the execution’s experiment ID, and the selected saved scope
through the existing workspace URL serializer. Review and its stage links therefore retain the same context on reload.

## Review results and retain observations

`/backtests` places scoped performance, exposure, costs, warnings, whole-range charts and exact fills before the
risk trace and governed scientific evidence. Tiny nonzero returns retain precision; unavailable producer metrics
explain the missing basis rather than displaying a fabricated zero. Existing full-range chart controls, exact fill
paging, configuration and provenance remain reachable.

**Observations and next actions** saves ordinary human prose for the authenticated named experiment owner. The API
resolves exact experiment/execution/run membership; no artifact entry or independent research assessment is needed.
Experiment execution links carry `experiment_id` and `execution_id`, optionally the actual `run_id`. A failed execution
without a producer result still opens its command outcome and notes; **No producer run recorded** never becomes a
success claim. A direct published run link resolves its owner-bound command through the observations API. Historical
standalone reads do not grant note ownership.

Notes reopen from additive persisted storage. Interrupted saves retain the same payload and key for **Retry same
observation**. **Refresh observation context** preserves unsaved prose while explicitly adopting a changed actual
run identity. Switching execution clears the previous form. Note paging returns twenty records at a time. These are
human observations, separate from governed scientific decisions; missing independent assessment remains missing.
The existing [API installer and contract](../../src/trader_console_api/docs/usage.md#ordinary-human-run-observations)
describe storage setup and owner/scope checks. Component checks are `tests/run-observations-panel.test.tsx` and
`tests/backtest-review-workspace.test.tsx`; the API's guarded PostgreSQL check verifies real persistence and authority.

### Run again and create a variation

Every experiment execution offers **Run again** and **Create variation**. These open the source's exact saved
definition revision in the existing editable form and retain the same experiment by default. The source is resolved
through its authenticated command, and the setup shows differences in strategy/risk parameters, Data, admitted source,
costs, assumptions and capital. A different saved Data scope can be selected explicitly without widening the source.
Fresh preflight is required. The same configuration reuses its existing immutable definition; a changed configuration
uses the normal save path. **Queue backtest** is the only action that creates another command, with a fresh key, exact
revision and durable `source_execution_id`; source definitions and results are never edited.

The copy action is consumed once in the URL, so refreshing an edited variation resumes its changes. Any pending
submission takes priority over a newly opened copy link and keeps the original key/source/revision until recovery.
The workspace's **Compare runs** link carries its exact experiment. Component tests cover source copying, parameter
differences, unchanged-definition reuse, explicit queueing and preservation of an uncertain request; real PostgreSQL
tests separately verify immutable source records, explicit revision pins and source ownership rejection.

### Compare pane journey

Compare stays anchored to the selected experiment. It loads the experiment's runs and saved comparison views, lets the
user edit a bounded definition, previews eligibility, and explains every excluded run before saving a named view. The
comparison chart and metric table contain only evidence admitted by the server evaluation. Each run label links back to
its Review pane; the exact run and scope references remain available through the identity inspector.

```tsx
<a href={`/backtests?experiment_id=${experimentId}&run_id=${runId}`}>
  Open source run review
</a>
```

Saving a view updates the deep link with both `experiment_id` and `view_id`, so a refresh reopens the same definition,
selection, eligibility state and evidence context.

`/research`, labelled **Formal research** in navigation, records the original question, mechanism, falsifier, intended scope, typed Data requirements, strategy/risk
intent and outcome decision rules. A saved proposed revision must be explicitly accepted before it becomes accepted
intent. Every edit appends a new proposed revision; historical URLs remain immutable and cannot be edited or accepted
in place. The owner can reopen the latest or an exact revision, and interrupted saves retain the same payload and
identity for deliberate retry. The form preserves every Data requirement and custom decision rule on revision. It
consumes the generated hypothesis contracts and does not invent an authenticated actor or qualify the requested data.

`/research/protocols/{proposal_id}` displays a prospective experiment for the exact human owner. Approve, deny and
request-revision commands carry the displayed pins and a rationale. Missing or changed evidence blocks a decision;
ambiguous responses can be recovered with the same request. A revised design requires a new proposal and approval.
This screen never executes the experiment or grants broker authority.

`/research/candidates/new` selects an exact accepted brief, saved Data and admitted strategy/risk versions. Compatibility
is retained before candidate creation. `/research/candidates/{candidate_id}` shows pinned lineage and authors one
exploratory proposal with explicit costs and budget, links to human approval, and submits the exact approved candidate
to a separately running Research worker. The URL retains proposal/job identity; queued and failed jobs remain explicit,
and the canonical run link appears only when produced. The hypothesis screen explains the one-requirement, one-symbol execution limit before authoring. It retains broader
hypotheses for editing but omits their candidate handoff. Direct candidate URLs recheck that limit before loading
implementation choices; multi-symbol saved scopes are disabled. Ordinary runs start at **Experiments**, where
hypothesis acceptance and protocol approval are not prerequisites. Existing governed execution still requires its
exact approved protocol. This path supports exact reuse, one single-symbol Data requirement and
unfiltered replay; no model generation, holdout or significance claim is implied. Its actual integration check is
`tests/cross_package/workflows/test_console_manual_research_journey.py`.

At review, check what the chart covers and whether the exact fills or optional review evidence are present. An ordinary observation records a person's interpretation of this run. A formal scientific decision needs separate evidence and authority. For a comparison, inspect eligibility for each run and retain any exclusion when saving the view. Reopening the experiment, execution and saved comparison should return to the same identities.

## Configuration and architecture

The frontend is an independent npm package with its own lockfile/build/process; the API is a Python package under
`src/trader_console_api`, included in the Trader Python distribution. They share this repository and an OpenAPI
artifact, not application code or a runtime process. The Python package build does not include this frontend.

`TRADER_CONSOLE_API_ORIGIN` is a **server-only** HTTP(S) origin, default `http://127.0.0.1:8001` (see `.env.example`).
Next rewrites exactly `/api/context`, `/api/market-data/datasets`, `/api/market-data/bars`, `/api/market-data/evidence`, `/api/market-data/snapshots`, `/api/market-data/qualifications` and its receipt/status routes, `/api/data-scopes`, `/api/agent-sessions/:session_id`, `/api/agent-sessions/:session_id/commands`, and `/api/paper/commands` plus its detail routes, and
its saved-scope/revalidation routes, the experiment/run review, next-decision,
and comparison-view resources, hypothesis, candidate/comparison/proposal/execution and protocol-decision resources, `/health/live`, and `/health/ready` to that origin. Restart development, or rebuild
the production app, after changing it. No browser-supplied upstream, wildcard proxy, extra gateway or CORS policy exists.
The rewrite transport has a global seventy-second forwarding ceiling, allowing the API’s sixty-second retained-source
verification workflow to return through Next. This transport ceiling does not extend ordinary browser read deadlines
or API/SQL budgets. A production rebuild/restart is required when changing it. Independent backtest preflight still
requires its own successful evidence; this transport setting does not qualify that downstream workflow.
This unauthenticated setup is for local development, not remote exposure.

The root route renders `features/connection`; `/data` renders `features/market-data`; `/backtests` renders
`features/backtest-review`; `/comparisons` renders `features/comparisons`. CSS Modules and global CSS
variables provide the visual shell. Both features use `openapi-fetch` with generated types from the API's checked
schema; no response models are copied into the frontend. Ordinary Console reads use independent ten-second deadlines,
abort stale work on unmount, and expose API errors without inventing values. Bars are loaded in bounded 50,000-row
windows: the chart's inside/slider data zoom works across the loaded window, while explicit previous/next controls
make the remaining dataset visible without pretending a large result is complete. Empty ranges, unavailable datasets,
and unavailable bars are explicit states. Data qualification submission and status retrieval each use ten-second
requests. A durable server command continues after navigation; the panel polls its cheap status every two seconds
without rescanning the capture. Explicit retained-source revalidation has a separate sixty-second budget. Browser
recovery stores only the submitted public request under authenticated principal/scope identity and preserves its
idempotency key. Selection edits invalidate the displayed handoff; chart browsing remains independent. No shared state
framework is introduced.

`/agents/{session_id}` renders the API's redacted public session projection: identity and runtime pins, agenda,
budgets, specialist and blocker progress, recovery checkpoint, and terminal evidence lineage. Each specialist branch
also exposes a typed outcome and handoff artifact revisions, hashes, and availability states, so refresh and recovery
retain exact evidence identity. Its controls use the
API-provided `available_commands`; a missing inspection or terminal state disables invalid lifecycle actions. The
API independently enforces the same policy and the agent runtime rechecks state when consuming an intent.

`synthetic_demo` is explicitly labelled **Synthetic demo**; backtest and demo broker bindings show **Not applicable**.
A paper account with no display label shows **Not specified**, never a fabricated alias or verification claim.
Database errors retain configured context. If refreshing context fails, retained context is marked as last known.
A fresh page without API access shows unavailable context and unknown environment. Known schema issues have readable
guidance; unknown codes remain escaped text. A typed HTTP 503 is handled separately from a network/proxy failure.

## Workbench visual foundations

The shared UI follows the approved Astryx-referenced research prototypes: a neutral working canvas, darker application
chrome, structural panes and readable controls. The [global tokens](src/app/globals.css) use `#262626` for the canvas,
`#1b1b1b` for chrome, `#333333` for raised controls, `#3b3b3b` for selection, `#f1f1f1` for primary text and `#b4b4b4`
for secondary text. Segoe UI and platform sans-serif fallbacks match the prototype's system-font fallback without
requiring an external font request. Body/control text is 14px, secondary text 13px and pane titles 17px. Semantic
blue, purple, amber, green and red are reserved for charts, focus and named states; selection remains neutral.

[WorkbenchPane, WorkbenchButton, WorkbenchField, WorkbenchToolbar and WorkbenchStatus](src/features/workbench/workbench.tsx)
provide the shared presentation vocabulary. A pane has a title/action row, scrollable body, optional inspector and
footer. It supplies structure without adding nested cards or explanatory eyebrow labels. Field labels stay visible,
disabled actions stay disabled, and state text conveys meaning even without colour. The parent feature continues to
own request state and server authority; these primitives neither approve work nor maintain a duplicate domain model.

[CollectionTable](src/features/workbench/collection-table.tsx) supplies a labelled bounded scrolling region, sticky
headers, controlled sort callbacks, filter slots and paging controls. Its caller supplies the visible `tbody` groups,
record count and page receipt. A sort click requests the new ordering; it does not reorder data or invent another
page locally. Loading disables paging, errors retain an explicit failure state, and empty success has its own action
text. The Data inventory now uses this shared surface while keeping its existing loaded-inventory search, twelve-symbol
pages and selections across pages. Future service-paged collections use the same surface with their own server query
and exact-version response; the presentation component never claims a partial loaded inventory is complete.

[JourneyDialog](src/features/shell/journey-dialog.tsx) uses the native modal dialog API for focus containment and Escape.
Closing returns focus to the opener, including a parent-driven close. Its title and optional useful description replace
the old decorative eyebrow. [IdentityInspector](src/features/shell/identity-inspector.tsx) keeps exact identities behind
one readable disclosure; a denied clipboard operation reports the failure and leaves the value selectable. Production
requires the supported browser's native dialog methods; jsdom substitutes live only in test setup.

The [chart palette](src/features/workbench/chart-palette.ts) gives candles distinct positive/negative colours, purple
signal markers and differentiated comparison series. Labels, benchmark line styles and underlying values continue to
provide meaning independently of colour. Focus rings cover controls, links, disclosures and scrollable table regions;
coarse pointers receive larger shared controls, and reduced-motion preferences are respected globally.

`tests/workbench.test.tsx`, `tests/identity-inspector.test.tsx` and the existing inventory tests verify control/state
behavior. `tests/e2e/workbench-primitives.spec.ts` runs with `CONSOLE_UI_TESTS=1` against a running Console and explicit
synthetic HTTP fixtures; it checks real Chromium scrolling, sticky headers, paging/selection, focus containment,
Escape/return focus, narrow-screen overflow and captures screenshots. Set `CONSOLE_UI_ARTIFACTS` to retain them outside
the default `test-results/workbench` directory. This is visual/control qualification, not API, data-fitness or agent
acceptance evidence. The complete authoring workspaces and their live service integration are separate delivery items.

The root screen is a dark, responsive connection view. `/data` presents **Choose data → Explore it → Check and save**.
Choose symbols and a shared timeframe/source from stored inventory, inspect OHLCV prices and volume for one preview
symbol, then check and save the full selection through the qualification dialog. Raw bar rows and preview source
evidence are expandable details. **Saved datasets** is a separate view for searching, reopening and comparing retained
selections. Qualification uses the existing stored-data or frozen equity path to create manifest/quality evidence and
save the exact scope. Reopening preserves the recorded window and provider policy and displays active, stale or
unavailable evidence with its findings. From a selected saved scope, “Use in experiment”
opens `/backtests/new?saved_scope_id=…`; authoring carries the exact symbols/universe, asset class, timeframe, UTC window,
provider policy, and manifest/quality references into a typed preflight handoff. Stale, unavailable, missing, or changed
evidence remains an actionable blocker. `/backtests` selects an experiment and run, then opens a focused Review pane. The lead
summary keeps strategy and benchmark return, realised P&L, closed-trade count, hit rate, profit factor, fees, slippage,
warnings and terminal status together; charts remain bounded by the chart budget, trades are paged, and positions,
lifecycle, signal/risk evidence, observations and provenance stay discoverable through evidence tabs and the identity
inspector. The pane preserves producer accounting semantics: closed-trade metrics are separate from fill counts, and
total return includes marked equity and execution costs. `/backtests/new`
provides the local catalogue-driven authoring flow: preflight a UTC replay, save an immutable definition, submit one
durable execution command, and observe bounded progress until the terminal state. `/comparisons` builds and loads named
views over runs in one experiment, keeps incompatible selections visible with server-provided reasons, and renders
only currently eligible evidence in synchronized UTC charts and metric tables. ECharts is used only as a generic
renderer; the review pages read persisted evidence and derive presentation from API responses.

The producer-backed execution qualification runs that authoring command through a separate local worker and reopens the
result on `/backtests` with the exact data-scope identity, persisted assumptions, fills, warnings, review artifacts,
and comparison state. The review panel reads an authenticated, server-verified decision basis through the same-origin API. It carries
the displayed canonical hashes and references into the human command, without manual artifact-ID entry. Blocked
workflow evidence with absent independent reviews remains **Not assessed**, with only reject or bounded refine
actions. Missing or incompatible evidence remains visible and blocks the command. A stale or failed submission
requires an explicit evidence refresh; persisted receipts and decision history survive reopening. Failed and ambiguous worker campaigns, plus replay-bar
identity, remain separate qualification boundaries.

`/paper` renders the current paper runtime evidence and a human operator command panel. Commands require an approved
admission ID and are queued through the API with an audit receipt; the workspace shows whether the running process has
accepted, completed, failed, or marked reconciliation ambiguous. The browser never supplies a database, broker, or
scope override.

The connection, market-data, experiment, backtest-review, backtest-authoring and comparison pages share one responsive `ConsoleShell` sidebar. It
provides the same keyboard-accessible routes and marks the active workflow with `aria-current="page"`; on narrow
screens the links form a horizontally scrollable navigation row. The complete Connection page also overflows at a 390px viewport, so check page and navigation widths separately. Supporting
work stays anchored to its parent journey: on `/data`, exploration remains the page task and qualification or saved-scope
recovery opens in an accessible modal wizard. The wizard preserves the exact selection and deep-link behavior while
returning the user to the exploration context. Build uses the existing strategy/risk stepper; each pane documents its own controls below.

### Shared workspace context and route ownership

The shared shell now has distinct entries for **Data**, **Signal research**, **Capital allocation**, **Strategy
composition**, **Backtesting**, **Compare** and **Library**. Build and Run are no longer global destinations. The named experiment workspace still renders its local Run stage when an execution URL carries `execution_id`. An execution stays within the composition route until its result opens in Backtesting. Connection,
Formal research, bounded Agent sessions and Paper operations remain discoverable under **Tools and operations**,
including on narrow screens. Their existing authority boundaries remain unchanged.

| Canonical entry | Owning surface and current delivery |
| --- | --- |
| `/data` | Existing market-data workspace: inventory, candlesticks, qualification and saved datasets. Its later presentation replacement takes over this route. |
| `/signals` | Signal and composite-signal research: actual continuing dialogue, scoped meaning review, separate human decisions and retained checks. Domain-specific meaning fields plug into the shared review surface. |
| `/allocation` | Capital-allocation research using the same actual conversation, review and recovery contracts; allocator meaning remains owned by its domain pane. |
| `/library` | Owner-scoped component search, check/decision filters, stable server paging, complete version history and exact-version reopening into the owning authoring view. |
| `/backtests/new` | Supported catalogue-driven strategy/risk composition, immutable save, submission and execution progress. The future signal/allocator composition replaces this page in place. |
| `/backtests` | Existing run review, accounting, charts and evidence. The replacement investigation view takes over this entry. |
| `/comparisons` | Existing saved run comparisons; replacement comparison presentation takes over this entry. |
| `/experiments`, `/experiments/[experimentId]` | Supported named experiment collection/detail, grouped under Strategy composition. These remain domain navigation rather than a duplicate shell action. |
| `/research`, `/research/candidates/new`, `/research/candidates/[candidateId]`, `/research/protocols/[proposalId]` | Supported formal hypothesis/candidate/protocol workflow. It is a separate capability from reusable component authoring. |
| `/agents`, `/agents/[sessionId]` | Existing bounded agent-attempt inspection/control; these are not continuing conversations. |
| `/paper`, `/` | Paper operations and environment/connection respectively. |

New authoring pages consume [AuthoringWorkspaceFrame](src/features/shell/authoring-workspace-frame.tsx): the title and
action row stay outside the scrolling working area, while a supplied conversation has its own collapsible pane. At
narrow widths the conversation moves below the working area. The frame takes actual feature content through
`children`, `actions` and `conversation`; it does not simulate agent replies, collections or commands. Downstream
work supplies each domain's meaning pane directly. No parallel authoring route or second shell is introduced.

[WorkspaceContext](src/features/shell/workspace-context.ts) is selection state only. `conversation_id` is the durable
investigation container for this authoring slice; a bounded agent session has a separate identity. `definition_id`
selects one content-addressed configured definition, including its pinned configuration and children. There is no
mutable “latest” version alias. The existing `saved_scope_id`, `experiment_id`, `execution_id`, `run_id` and
`view_id` remain supported for their current workflows.

```typescript
const context = parseWorkspaceContext(window.location.search);
const allocationLink = workspaceHref("allocation", context);
```

Only those recognized selection parameters cross workspace boundaries. Blank, duplicate, overlong or control-character
values are discarded; names, actor/scope overrides, arbitrary filters and supposed approval state are never copied.
The URL does not grant access or constitute a command. The owning authenticated service must resolve an exact definition,
check its scope, and return its canonical artifact reference and full payload digest before any mutation. A missing,
denied or stale record remains a feature-level loading/error condition.

The shell uses Next's `useSearchParams` and `usePathname` inside a Suspense boundary. Link navigation, native
`pushState`/`replaceState`, refresh and Back/Forward therefore update the same selection. Navigating does not mutate
a running attempt's captured context. No browser storage or second domain-state cache is added.

[ConsoleShell](src/features/shell/console-shell.tsx) accepts a `ResolvedWorkspaceSelection` display projection from the
owning workspace: conversation identity/title and definition identity/name/kind. It shows each supplied name only when
the identity still matches the current URL, so a delayed read for an older selection cannot rename the new selection.
The exact-version designation refers to the immutable definition, not a fabricated version number. Until resolved,
the header says “Definition selected — Details not loaded”. Query-supplied names are not displayed. The current
unavailable authoring routes do not resolve names or claim service integration.

`tests/workspace-context.test.ts` and `tests/console-shell.test.tsx` cover route ownership, URL round-trips and stale
display suppression. `tests/e2e/workbench-context.spec.ts`, enabled by `CONSOLE_UI_TESTS=1`, checks actual browser
direct links, refresh, Back/Forward, same-route version changes, keyboard focus and 390px layout. It makes no authoring
API calls. Data and backtest browser campaigns retain their separate fixture/service qualification boundaries.

Exact identifiers are available through the shell's single **Inspect exact identity** disclosure. The main rail shows
human-readable state; the inspector exposes the same values used by the URLs and offers copy actions:

```tsx
<IdentityInspector entries={[
  { label: "Execution", value: context.executionId ?? "" },
  { label: "Run", value: context.runId ?? "" },
]} />
```

The component renders nothing when there is no identity to inspect. It does not shorten, regenerate or persist an
identifier, and it does not change the route query. This keeps audit identity available without making UUIDs the primary
content of the workflow.

The same rule is applied inside the four working panes. **Data** presents a scope name, symbols, timeframe and evidence
state; manifest, quality, qualification and saved-scope identities are inside the inspector. **Build** presents the
selected scope, preflight readiness, catalogue choices and resource bounds; definition fingerprints and implementation
lineage are available on demand. **Review** presents run status, evidence availability and human-readable outcomes;
execution, run, definition and research-evidence references are inspectable without being repeated in headings or status
lines. **Compare** labels columns and chart series with the selected strategy and exposes the exact run, view and
configuration identities through the same disclosure. This is a presentation change only: API paths, persisted
identities, URL context and server-side eligibility remain unchanged.

For example, a review evidence block keeps its product-facing summary separate from its audit identity:

```tsx
<div><dt>Source run</dt><dd>Available in the identity inspector</dd></div>
<IdentityInspector entries={[{ label: "Source run", value: evidence.source_run_ref.artifact_id }]} />
```

The inspector is deliberately the single escape hatch for exact values. It supports copying an identifier when a
contributor needs to follow an API request or report a persisted record, while the normal journey stays readable.

### Inspect a specialist screen

A component may have independently recorded technical, formal and human decisions. Follow the search result to its exact version before changing a detail or rendering a decision. The Library and research workspaces below show why a selected version, a retained conversation and the authenticated actor must each keep their own identity through a page change or reload.

## Component Library

Open **Library** to browse signals, composite signals and allocation methods. Apply name/purpose search, type, meaning
check, implementation check and human-decision filters; ordering is newest first or name A–Z. All filters and ordering
run on the server across the whole collection. Thirty versions occupy each bounded scrolling page. **Next page** carries
the server snapshot cursor, **First page** starts a fresh collection, and browser Back/Forward restores the URL's page
and filters. Refresh also restarts paging so newly committed evidence appears. The footer reports the visible page
count without inventing a total for a cursor-based collection.

Select a name to inspect its exact retained meaning, separate formal/technical/human states, blockers and independently
paged reference/actual check outputs. **Version history** traverses the canonical predecessor lineage, including failed,
rejected and superseded versions. A newer version never silently replaces the selected one. **Open in Signal research**
or **Open in Capital allocation** restores that exact definition in its owning workspace; an unrelated conversation is
not attached to it. Technical identities remain behind the existing inspector. A later failed implementation can coexist
with an earlier human adoption, and the detail pane says when the adoption applies to different code. No Library action
adopts, dispatches work or upgrades scientific status.

The URL owns collection/selection state; authenticated no-store reads own names, evidence and access. Abortable reads
clear stale rows on a query change or denial. No local filtering of a partial collection, mutable latest-version alias
or second definition store is used. `tests/component-library.test.tsx` verifies query, exact navigation and failure
behavior. `tests/e2e/component-library-real.spec.ts` creates45 meanings and a successor through actual authenticated
HTTP in the guarded disposable schema, then verifies late-commit exclusion, reload/Back/Forward, filter and exact
history reopening, keyboard scrolling and narrow-screen overflow. It shares the research browser fixture above and
does not simulate API responses or model output. Screenshots are optional through `CONSOLE_RESEARCH_SCREENSHOTS`.

In a research conversation, select the component and choose **Check saved candidate** if its last Engineering build packaged the source but timed out before check dispatch. The system reply links the independent result. Open **Review** and use **Adopt checked version** when you want that exact implementation available for reuse.

A model can stop after writing a correction and before handing it over for checking. In that case **Check saved candidate** verifies the closed write against the same grant, compiles a private copy and runs the checks. A missing or changed file cannot be submitted this way.

### Continuing dialogue and exact component review

`ResearchAuthoringWorkspace` connects the Signal and Capital allocation entries to the real authenticated authoring
API. A new investigation begins with the user's public idea and no fabricated component. The conversation pane shows
only retained public turns, attributed specialist questions and actual dispatch/attempt state. A saved `ready` turn is
labelled **Saved · awaiting dispatch**; it is never presented as a running model or a completed check. The explicit
intent selector separates exploration, explanation, proposed changes and requests to run already authorized work.
Enter keeps a newline; Ctrl/Cmd+Enter submits. Answer actions carry the actual specialist's exact question reference.
The server supplies open/answered/stale status even when an answer is on another page.
**Add signal ingredient** opens the existing filterable, paged Library picker. The selected list preserves order;
removing and re-adding a signal moves it to the end. Sending attaches those exact version hashes as conversation
evidence, without accepting meaning or adopting an implementation. Failed saves retain the selection. Answers and
stop requests retain their original context rather than substituting the composer's ingredients.
The real browser test `dialogue retains exact ordered Library ingredients after removal and refresh` verifies
keyboard submission and persisted readback through HTTP and PostgreSQL.
Turn labels map the actual public `AgentRole` identities and `human`; tool-context authority names are not role aliases.
An agent's proposed definition appears as **Review definition** on its actual public reply. This action uses that
reply's evidence reference even when the conversation has no selected component, keeps the same conversation open,
and resolves the exact owned definition for review. Opening it does not accept meaning or retarget active work.
Choose **View formal report** on the reply to read the validator’s recorded outcome and blockers.
The report keeps its original identity when the definition is checked again. **Inspect exact identity**
shows the saved report and its content digest.

The working pane resolves the selected definition through the owned Library detail and then reads its canonical
lineage-root working state. Reading opens nothing. **Open for review** explicitly establishes a missing operational
root. Historical selections require an explicit current-version decision before editing or receiving new acceptance.
Meaning acceptance, finite work permission and exact checked implementation adoption are separate facts and controls.
A green technical check alone never marks an implementation adopted. Rejection and adoption carry the particular
implementation/report pins supplied by the owned service. Stop records intent and waits for the actual observed outcome;
changing the selected definition does not retarget an already running attempt.

Domain panes use `renderDefinition(DefinitionWorkspaceContext)` to display their canonical semantic fields and edit
forms. The shared context supplies `detail`, `working`, `editing`, `busy`, `saveDefinition` and `cancelEdit`.
`saveDefinition` creates an original meaning or submits the canonical atomic successor/CAS command; it does not mutate
an existing version in place. There is no product JSON editor or duplicate approval state. The shared review's Edit
control appears only when a domain renderer is supplied and the viewed version is current.

`CheckEvidence` opens immutable definition checks, complete independent reference cases and actual implementation
outputs on demand through the bounded Library evidence endpoint. It never rechecks on read. Cases have independently
scrolling rows, paging and an explicitly labelled filter for the current page. Individual inputs, expected results,
actual outputs and classified failure receipts are expandable; exact identities stay in the inspector. The API owns
page size and returns whole cases even when its byte bound reduces a page. There is no source-code or provider-trace
payload in this surface.

Every command is constructed once. Before posting, its public body and operation key are retained in this tab's session
storage, keyed by the authenticated human and scope. A missing reply preserves an **outcome uncertain** recovery action;
**Retry saved command** reuses the identical body rather than launching new work. Definitive client/authority conflicts
clear that retry and require a fresh decision against refreshed state. A completed acknowledgement clears the retained
command. Storage failure prevents submission because recovery could not be guaranteed. Session storage contains no
credentials, generated source or model transcript. Reopening and five-second visible-tab reads retrieve actual retained
state; they never dispatch a model or adopt a result.

`tests/research-authoring.test.tsx` and `tests/research-recovery.test.tsx` cover exact review pins, permission bounds,
question attribution, historical selection, keyboard composition and duplicate/lost-response recovery with typed service
fixtures. `tests/e2e/research-dialogue-real.spec.ts` is the actual HTTP/Postgres browser qualification. Its repeatable
`scripts/research-browser-api.py` fixture requires `TRADER_DEVELOPMENT_PG_MANIFEST`, imports repository test fixtures with
`PYTHONPATH` set to the repository root, and accepts `--runtime-dir`, `--api-port`, `--web-port` and optional `--checked`.
It creates one guarded disposable schema, real services and normal local Basic authentication. `--checked` runs actual
managed allocator checks; its explicit synthetic operator permissions are engineering fixtures, not user approval.
The API fixture deliberately excludes global runtime health views. The normal application wiring has separate API
startup/contract tests. Stopping the fixture closes its pool but retains its schema and private credential file.
Restarting with the same runtime directory verifies its stored ownership marker and resumes the same records without
rerunning source checks. Explicit `--cleanup` verifies that marker before dropping only the owned schema and removing
its private credentials. An older directory without that ownership manifest is refused; it is never silently adopted.
For concurrent development, a frozen application source copy can supply `PYTHONPATH`'s first entry, followed by the
repository root for its guarded database harness. Qualification evidence records that source snapshot separately;
it does not claim that later source changes have been checked.

The browser spec consumes `CONSOLE_RESEARCH_RUNTIME`, `CONSOLE_TEST_WEB_ORIGIN` and optional
`CONSOLE_RESEARCH_SCREENSHOTS`. Tracing is disabled so authentication details cannot enter evidence. One interception
intentionally drops a real committed HTTP reply; all persisted behavior and returned records come from the actual API.
It also verifies separate acceptance/grant state, actual checked rejection/adoption, refresh recovery and keyboard focus.
Model-backed Supervisor/specialist dispatch has its own execution qualification; no scripted assistant reply is
substituted for it in this shared surface.

### Inspect and revise signals and allocation methods

Select a numerical signal version in Library and choose **Open in Signal research**. For a Methods draft, Library reopens the conversation that produced that revision. Choose **Code workspace** to inspect its working `definition.py` before authorizing Engineering.
When its investigation has a connected local editor and one matching file, **Code workspace** opens
`implementation.py` directly in code-server. **Saved version** opens the adopted file.
While Engineering has permission and its work awaits adoption, the workspace opens the Engineering revision.
Select **Working draft** from the version menu to edit your own copy. Switching to **Research review**
keeps the same draft open in the editor.

After authorization, the status beneath the tabs follows the start request for the selected revision
and grant. It shows when the worker starts and what the agent last did. If the run stops before any
implementation check, inspect **Agent report** when available. **Retry Engineering** resubmits under
the existing grant only when the earlier start failed. Switching views or refreshing never retries.

If the worker stopped after a failed check, **Correct and recheck** asks Engineering to diagnose
the saved failure and write a new candidate. The action requires a confirmed check left on this
grant. Both candidates remain available. The revision's rerun command follows the latest workspace.
Append `--workspace` and the folder name to replay one submission. A passing check leaves adoption to you.

1. Edit `raw` or `score` in `definition.py`. For a daily EMA with yesterday’s EMA supplied,
   changing `(3 * close + 7 * prior_ema) / 10` to `(2 * close + 8 * prior_ema) / 10`
   reduces today's weight to 20%. Save and return to **Research review** to see the new expected values.
2. Choose **Run checks**. For a close of 110 and prior EMA of 100, the expected EMA is now 102.
   Python that still uses 30% returns 103. Edit `implementation.py`, save and check again.
   A changed file makes the previous comparison out of date. Expand **Independent cases** for individual results.
3. To keep the proposal, enter your reason and select **Save as new revision**. Review its meaning and
   authorize Engineering afresh. You can leave the Python to Engineering, or supply edited Python as its
   starting candidate. Select **Saved version** from the version menu to inspect the adopted rule.
   Your saved draft stays on disk.

To request a different interpretation or source in conversation, select the saved version and propose a change.
Unsaved editor text and draft check results stay outside the conversation. The original decision and citations remain available.

For a numerical signal, open **Review definition** in the conversation. **Compare calculations** previews the
same worked observations under each proposed formula. Expand a row to inspect its inputs. To keep a different
choice, open the definition for review, choose **Edit definition**, and save a new version with a reason.
Run **Check definition** on that version before **Accept meaning**. The visible figures are worked examples.
Historical data availability and predictive performance require their own evidence.

For a selected numerical definition, **Check for independent cases** checks that exact revision. Turnover uses its separately worked answers. Other supported calculations show the independent reference’s comparison rule and cases, including missing inputs and late observations. Inspect **Reference cases**, enter a decision note and choose **Accept meaning**. The second decision shows an editable coding authorization note and the check limits. Choose **Authorize Engineering and start** in either view to save the grant and queue that exact revision in the current conversation. Code workspace shows the saved permission state before offering the replay command. The embedded local editor can request clipboard access when you paste. If the browser blocks clipboard access in frames, choose **Open in new tab** from **Editor options** (⋯) to open the same container. Expand **Implementation and test command** in **Saved version** or **Engineering revision** to see the revision folder and terminal command. Engineering writes `implementation.py` in the candidate directory. Run the displayed command in the editor terminal, or run `./rerun.py` from the revision folder. Both print the source digest and each case result. The research conversation retains Engineering’s own check and the separate adoption decision.

Signal research begins with the idea-first conversation. After you send your first message, the Console opens the saved
conversation and returns keyboard focus to **Message**. Once a retained proposal is selected, **Meaning** shows its
research purpose, exact constituent versions, declared weights or signed return formula, universe, horizon and missing-input
policy. The input/output disclosure explains the observation clock, required history and numeric policy. An incomplete
proposal stays visibly unresolved. **Examples** loads independently retained reference cases; it never evaluates a signal
in JavaScript. A composite's table keeps each child's raw values and ranked scores beside the resulting combined score.
Opposing valid contributions may produce zero, while missing required input shows an unavailable snapshot without a
consumable score table. Child names are resolved through scoped Library reads and checked against their exact pins.

Capital allocation uses **Rules** and **Target examples**. Its rules distinguish eligibility, selection, sizing, caps,
tie-breaking and cash treatment. Examples show the retained score, eligibility and selection decision, weight before the
cap, cap reduction, target fraction and reason for every asset. A complete input with no positive scores legitimately
produces all cash. Missing input or an infeasible requirement produces no target book; neither is presented as an order
to liquidate positions. Equal and proportional sizing remain separate meanings that can be compared in later research.
The allocation method describes a compatible score contract without embedding one particular signal producer.

Both views label synthetic engineering cases and separate independent expected behavior from actual managed implementation
outputs. Select **Actual implementation outputs** only when a retained technical report exists, then inspect each repeat
execution. Case pages come from the bounded exact Library evidence endpoint; instrument tables filter and page the complete
selected case in groups of twelve within their own keyboard-scrollable surface. Currency fractions are formatted from
retained decimal text, without recomputing portfolio arithmetic. These examples establish deterministic implementation
behavior, not empirical profitability or permission to trade.

**Edit definition** exposes domain fields for the current selected version: signal lookback and direction, composite
constituents and weights, or allocation sizing, position limit and cap, plus the shared universe/horizon and rationale.
The constituent picker searches and pages the actual Library and retains exact selected pins. The supported completed-close,
missing-input, precision and cash policies are explicit beside the fields. Saving sends one atomic immutable successor
command, records changed material fields as operator-specified, and resets applicable acceptance and permission. Check that
new definition before accepting its meaning. A blocked definition remains inspectable and editable; repairing it creates
another version while the earlier proposal and rejection evidence remain intact. The browser supplies neither generated
implementation code nor a second meaning model.

`tests/component-definition.test.tsx` checks the frozen momentum/reversal/composite and allocator examples, exact formatting,
unavailable-versus-all-cash behavior, paged instruments and structured revision origins. The real browser qualification in
`tests/e2e/research-dialogue-real.spec.ts` also creates a bad composite weighting, retains its blocked check, repairs it to
equal weights, and reopens the unchanged predecessor. Its allocation walkthrough creates a proportional successor and
checks normal, one-positive, none-positive, missing and infeasible cases through the actual HTTP/domain/Postgres path.

## Chart, run and comparison contracts

The chart adapter maps each API bar to `[timestamp, open, close, low, high]` for the ECharts candlestick series and
`[timestamp, volume]` for its linked volume pane. Crosshair, UTC axis labels, horizontal inside zoom and the visible
slider are intentional exploration affordances. Zoom filters the visible window so the price and volume y-axes rescale
to the selected bars. A backtest review can pass the API's typed `indicator_series` and `signal_markers` into the same
adapter: producer-declared price series overlay OHLC, declared secondary series get separate scale groups, and markers
use recorded event timestamps. Unknown or missing display metadata is left out of plotted panes rather than inferred.

The backtest review's **Claims and limitations** panel presents producer-owned Evaluation, multiple-testing, and
Adversarial/robustness evidence with explicit available, missing, incompatible, and blocked states. It shows exact
artifact identity, claim scope, protected-data roles, limitations and blockers. Optimisation-derived reports remain
labelled as exploratory context and cannot be displayed as independent confirmation.

The backtest review keeps run identity, scope and replay dates visible above every metric and curve. Missing scope
identity remains visible in the run context, while metrics are shown when the persisted runtime evidence supports a
reconstructed result. Completed, partial, failed and zero-trade statuses remain distinct. Chart and trade navigation use independent bounded endpoints. The initial `/api/runs/{run_id}/chart` response spans
the full run and displays at most 1,000 original source observations selected by first/last and per-series extrema.
Its coverage identifies exact full-run and selected boundaries, source counts and exact extrema, alongside the
unrounded first and last strategy/benchmark equity values. Source-order buckets retain original values without averaging. The full-run overview
stays visible while the UTC range form or percentage window controls request a freshly reduced chart window. Summary
metrics and normalization/drawdown retain the full-run basis. Explicit nulls, unavailable timestamps and source segment changes break lines;
equal timestamps remain separate ordered observations, and differing reduced timestamps do not introduce gaps.
Trades load `/api/runs/{run_id}/trades` in 50-row pages. First, previous, next and last controls show the exact displayed
range and total, making the final fill reachable without loading all trades. Each row includes its fill index,
client order identity, timestamp, quantity, price and fee. **Full run** resets a chart range. Ancillary detail sections request
`section_limit=100`; their coverage shows returned rows, limit and whether additional evidence remains. Empty evidence
is labelled instead of replaced with inferred values.
The Risk controls panel shows the ordered manager chain, typed parameters, a composition fingerprint, summary counts,
and a paged decision trace. Reviewers can filter by manager, outcome, cycle, and client order; each row keeps its manager
reason and before/after quantity. Cycle and client-order cells link back to the run with those filters selected, so a
decision can be shared as a stable review URL. The panel labels explicit risk blocks, broker rejections, no-signal runs,
and orders without fills separately. Older runs display an explicit unavailable state; a missing fill alone is never
labelled a risk block.

The comparison workspace stores only the saved definition through the API. It resets stale evidence when the draft
changes, requires a server preview before rendering, filters curves and metrics to eligible runs, and displays every
selected exclusion reason. Empty and one-run states remain usable while compatible runs are unavailable or incomplete.
Selected in-experiment runs load `/api/runs/{run_id}/comparison-evidence`, whose closed response contains run identity,
scope, producer comparison metrics, a typed full-run chart, review evidence and an optional exact executed definition
revision. The configuration table shows actual changed strategy/risk parameters, source pins, data window/provider,
capital, benchmark, cost assumptions and resource bounds, including settings on excluded runs. Only eligible runs
enter result charts and metrics. Historical runs without an owner-authorized Console command/revision binding retain
an explicit unavailable configuration; no source identity or fingerprint is invented.

Experiment links pass `/comparisons?experiment_id=…`; choosing or saving a view retains its `view_id` in the URL.
The selected named experiment reuses its authenticated metadata lookup for the display name; an unavailable optional
name lookup does not block historical run selection or replace the recorded experiment identity. Reload
and restart reopen that exact selection through the existing saved-view API, rather than choosing the first experiment.
Parameter changes are not blanket exclusions: same-period Bollinger multiplier variations compare when canonical
scopes match. A period change may load different lookback history and change the scope fingerprint. Changed window,
source, benchmark or accounting basis stays excluded when the canonical scopes differ. The screen explains this
limitation rather than rewriting scope fingerprints. Actual worker/reopen evidence is
`tests/trader_console_api/repositories/test_experiment_variations_postgres.py`; frontend selection/difference behavior
is covered by `tests/comparison-workspace.test.tsx`. This keeps the existing ten-second browser deadline while
avoiding the unrelated indicator, trade and lifecycle sections used by full backtest review. The comparison client
keeps at most two evidence requests in flight and rechecks run/experiment/scope identity before rendering. Comparison ranges request the same chart endpoint for each admitted run with at most two requests in flight. Each
run and series retains its own timestamp/segment array, so no timestamp union drops duplicates or creates gaps between
independently reduced runs. Full `/backtests` review retains its other bounded evidence sections. The comparison
endpoint's `section_limit` bounds review evidence; chart responses retain a separate 1,000-point budget.


Vitest/Testing Library cover the component and HTTP adapter, including loading, missing labels, failure bodies,
manual retry, keyboard use, cancellation and timeout. Browser assertions live in `tests/e2e`: the market-data journey
and agent-session workspace have isolated route-mocked checks, while the connection journey and cross-package workflow
exercise the real API/database boundary. Their server/database orchestration belongs to the repository's cross-package
workflow. From the repository root, with the pinned Node toolchain on PATH:

The complete core qualification is the single workspace journey: Data qualification and saved-scope handoff, named
experiment authoring, strategy/risk admission, preflight, immutable definition, Run, Review, an explicit repeated run,
and Compare. Route-mocked checks preserve the boundary contracts in
`tests/e2e/data-to-backtest.spec.ts` and `tests/e2e/comparisons.spec.ts`; they do not stand in for producer execution.
The real API/PostgreSQL/browser receipt comes from the cross-package workflow below and the maintained backtest
qualification workflow. On 2026-10-27 the local Playwright attempt was blocked before test collection because the
active `node` was v12.22.9; Playwright requires Node 20 or newer. Do not record that attempt as a passing browser
qualification.

<!-- verified: integration:console tests/cross_package/workflows/test_console_browser.py -->
```bash
CONSOLE_BROWSER_TESTS=1 uv run pytest tests/cross_package/workflows/test_console_browser.py -q
```

This workflow builds against temporary ports, provisions its own PostgreSQL container, and starts the actual API and
production Next server. The Playwright suite defines desktop, narrow-screen, schema-loss, database-loss and stopped-API cases. The current first-screen run stops in the healthy group: its desktop heading selector is ambiguous and the 390px page overflows. Exercise the later failure cases independently when diagnosing connection behaviour. It removes its own processes, container and volume afterward. It rebuilds `.next` for its temporary API origin;
run `npm run build` again before subsequently using `npm start` against your normal local API. `npm run dev` is unaffected.
Screenshots/traces under `test-results/` are ignored and supplement, rather than replace, assertions. CI runs this
workflow and the explicit database workflow in addition to lint, type checking, unit tests and contract checks.

The `/agents/{session_id}` workspace retains each persisted specialist handoff's
construction mode and exact payload hash. Availability is checked against canonical
records on each refresh. Missing, stale and incompatible evidence remains visible;
an inspected running delegation cannot erase a completed handoff for the same
attempt. The dedicated `specialist-evidence.spec.ts` is driven by the real
PostgreSQL/API campaign in `test_specialist_console_postgres_browser.py`; it does
not intercept browser requests. Its deterministic branch fixtures qualify the
persisted presentation seam, not model choice or construction-path behavior.

The maintained-catalogue outcome matrix is
`tests/cross_package/workflows/test_console_backtest_qualification.py`, enabled with
`BACKTEST_QUALIFICATION_REQUIRED=1` and guarded `PG_TEST_*` settings. It includes actual browser authoring, invalid
preflight, queued polling, eight worker outcomes and API/browser restart. Risk transformation/early rejection use
declared core-pipeline fixtures; known partial/failed adapters retain no fabricated run. Synthetic/internal-broker
evidence does not qualify external Alpaca or full-window live BTC/USD comparability.

New Console backtest definitions use the completed-bar close with no execution delay. The unimplemented `next_bar`
selection and timestamp-only latency control have been removed; request validation accepts only `full_fill` and
zero `latency_ms`. Historical result reads preserve their recorded assumptions. Saved definitions with unsupported
assumptions must be explicitly revised before new execution; they are not silently converted. Actual delayed-open
policies are available through the core Python runner, not yet through this authoring form.
