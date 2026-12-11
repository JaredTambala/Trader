# Data Research Capability

The Data context resolves a research brief into a multi-asset data scope. It can discover symbols through configured
catalogues, inspect available coverage, summarize quality, request bounded backfill, revalidate the result, and publish
dataset evidence.

The scope is not restricted to one symbol or pair. Every item carries asset class, symbol, timeframe, interval, source,
and research role. Readiness is assessed across the complete required set; a partially ready universe remains explicit.

Provider discovery and loading are separate gated capabilities. A provider may support a catalogue without supporting
backfill for the requested asset/timeframe. Loading uses cost/limit policy and durable operation identity. After an
interruption, the caller reconciles prepared or terminal evidence rather than blindly resubmitting.

Every `data_discover_symbols` report includes `discovery_capability` with four explicit decisions:
`completeness` is `complete`, `partial`, `stale`, or `unavailable`; `freshness` is `fresh`, `stale`, or `unknown`;
`can_discover` reports whether the catalogue query completed; and `load_capability` is `load_capable`,
`discover_only`, or `unavailable`. The root report repeats these fields as `catalogue_completeness`,
`catalogue_freshness`, `can_discover`, `can_load`, and `load_capability` for clients that do not want to unwrap the
grouped object. A visible symbol is therefore never evidence that the provider catalogue is complete or that a bounded
backfill can run. Provider adapters own the observed request state; static provider configuration only constrains the
maximum capability, so a catalogue adapter that has no load evidence remains `discover_only`.

## Data readiness lifecycle

The public operations form a deliberate sequence:

```text
discover symbols -> inspect inventory -> summarize quality
                                      |
                         missing coverage and quality gaps
                                      v
                       costed, approved bounded loading
                                      |
                         revalidate -> publish snapshot
```

Every step carries the complete composite scope: asset class, symbols, timeframe, interval, source, and research role.
Readiness is therefore a property of the requested universe, not a convenient answer for whichever symbol happened to
be available. A load operation must cite its matching plan and remains identifiable if the provider call is interrupted.

The resulting manifest and quality evidence describe what the next context may use. They do not claim that the data is
economically useful, and they do not authorize a backtest with a different scope.

## Asset-aware completeness

Quality evidence preserves the observed bar facts and classifies each absent interval per symbol. Stock session and
exchange closures are separated from listing or delisting bounds; crypto or other continuously quoted assets can mark
provider-omitted illiquid minutes when the provider policy says no-trade bars are omitted. A provider-emitted bar with
zero volume or zero trades remains an observation and is counted as `provider_zero_activity`, never as local loss.
Provider-wide coverage windows are recorded as `provider_coverage_gap`. An interval inside a provider-available window
with no local bar is `local_ingestion_loss`; an interval without qualifying provider evidence remains
`unclassified_gap` and requires review. Each symbol carries classification counts and an actionable disposition such as
`repair_local_ingestion`, `await_provider_coverage`, `accept_sparse_activity`, or `usable`. The report therefore does
not treat every absent wall-clock minute as an ingestion defect.

## Qualified replay identity

`data_summarize_quality` measures integrity on the same raw rows used for coverage. Each symbol's `integrity`
records raw/unique timestamp counts, duplicate instants and excess rows, invalid counts for each OHLCV field,
inconsistent price ranges, negative volume and invalid rows. Fields must be present finite numbers, excluding
booleans. Low must not exceed open or close, and high must not fall below them. Zero volume remains valid.

`integrity_valid` and `complete` are false for absent or invalid observations. Coverage retains its unique-timestamp
meaning: three rows at one instant yield one observed bar, one duplicate timestamp and two excess rows. Duplicate
timestamps across sources are reported, never resolved silently. Warnings identify symbols needing review.

The manifest's OHLCV `fields` describes the record shape; the quality report establishes observed validity.
Neither adds historical warmup outside the requested window. Both store reads and supplied-record qualification
use this assessment. Canonical snapshots retain the measured findings, including incomplete evidence, without
correcting rows. Regression contracts live in `tests/trader_research/data/test_bar_integrity.py` and
`test_quality_service.py` (stored/supplied parity).

The `research.data.quality.assessment` diagnostic reports the combined result and row count for both input paths.
It replaces this research path's former implicit core coverage event, which did not include row integrity.

An inventory manifest also carries `replay_data_identity` when rows are available. This is separate from `dataset_id`:
the dataset ID identifies the normalized query scope, while the replay identity is a `sha256:bar-content-v1` digest over
every returned symbol, timestamp, timeframe, source, and OHLCV field in canonical order. Its typed `source_semantics`
records the provider, requested source policy, observed sources, asset class, symbols, timeframe, and bar type, together
with the UTC `inspected_at` timestamp.

Research backtest execution re-reads the same bounded scope and recomputes this identity before loading the runner. A
changed row, partial reload, source substitution, malformed identity, or scope mismatch raises an explicit identity
failure and prevents execution. The inspection timestamp is evidence of when the rows were qualified; it is not folded
into the content digest, so equivalent reads remain deterministic.

## Equity feasibility scope

The [equity feasibility spike](https://app.notion.com/p/3fae5fade8318195a95dccd741a94aea) froze the following
availability-only scope before strategy performance was computed: 2023-01-03 through 2025-12-31 inclusive, SIP
preferred, SPY development and QQQ external check. The E5 cohort has 25 names in three declared groups:

- Technology / XLK: AAPL, MSFT, NVDA, AVGO, ORCL, CRM, AMD, ADBE, CSCO.
- Financials / XLF: JPM, BAC, GS, MS, WFC, C, SCHW, BLK.
- Healthcare / XLV: UNH, JNJ, MRK, ABBV, PFE, TMO, ABT, AMGN.

E4/E7 and forecast-driven E6/E8 may reuse that fixed cohort; pair formation and modelling are separate research.
E6A uses XLB, XLC, XLE, XLF, XLI, XLK, XLP, XLRE, XLU, XLV and XLY. The combined audit has 38 instruments.
These are present-selected, conditional cohorts and declared sector groupings, not historical market-wide membership
or survivor-bias-free evidence. The broad initial cohort draft was corrected to three sectors before its data were
requested. No model or strategy returns were used to choose the names or dates.

| Study | Data-access finding | Remaining data qualification |
| --- | --- | --- |
| E1 | Selected first feasibility route: full SPY/QQQ minute request completed over all 752 calendar sessions. | Retain exact inputs; derive normal-session eligibility, prior close, last completed boundary prices and executable entry/exit references. Extended-hours bars on early closes are not regular-session evidence. |
| E2 | SPY/QQQ minute data include 11:29 and 11:30 on all 752 dates. | Construct session-aligned completed observations; qualify delayed fills and overnight treatment. Do not substitute clock-hour aggregates. |
| E3 | Same minute access can support session-hour construction. | Qualify complete time-of-day windows, early-close exclusions and sufficient prior sessions before event detection. |
| E4 | All 25 cohort names have daily coverage; minute access and current security IDs are available. | Retain aligned history and actions; historical borrow/fees remain unavailable, so short cases stay conditional. |
| E5 | Three-sector cohort plus SPY/sector benchmarks has complete daily date coverage and minute access. | Full cohort intraday coverage, same-clock observations, actions and source identity need snapshot/quality qualification before fitting. |
| E6 | All 11 sector ETFs have daily date coverage; E5 supplies the forecast-comparison cohort. | Qualify consistent total returns and common-clock risk inputs; short variants retain the borrow limitation. |
| E7 | The fixed equity cohort has daily date coverage and minute access. | Retain total-return history, weekly execution references and exclusions; no broader universe claim. |
| E8 | No separate access blocker beyond its chosen E5/E6 cohort was found. | Same-clock history and execution qualification remain required; decay evidence and the dynamic model are later scientific work. |

Access was verified by authenticated read-only requests, not inferred from advertised subscriptions. No upgrade or
purchase was needed for the successful historical requests. This establishes observed endpoint access, not a promise
of future entitlement, redistribution rights or complete intraday coverage for the portfolio cohort. The capped hourly
request remained incomplete and is explicitly excluded from full-coverage claims. Raw/adjusted bars and retrospective
corporate-action records were accessible; historical announcement/availability completeness and borrow history were
not established. Current asset UUIDs are observed identity evidence, not a point-in-time security master.

The spike retains its exact window, request parameters, HTTP outcomes, response hashes, counts, cohort and blockers
in Notion. The local diagnostic report is `artifacts/qualification/equity_data_feasibility/provider_access.json`;
its SHA-256 is `55514cf06ad7fa2c842e34925b25d490af0ff607866bd39d915145cd3ac7719e`.
This diagnostic is not a canonical research dataset or a replayable snapshot, and the temporary inventory process is
not an experiment-execution interface. No source bars or research approvals were written to the operator database.
The next platform capability must retain exact source-aware inputs for ordinary replay.

Provider semantics: [historical bars](https://docs.alpaca.markets/us/reference/stockbars) distinguish feeds,
adjustments, symbol-as-of mapping and pagination; [corporate actions](https://docs.alpaca.markets/us/reference/corporateactions-1)
are queried by processing date and carry no guarantee of immediate announcement availability. Those distinctions
must remain visible in retained data identity and later interpretation.

## Failure and recovery

Malformed scope, unsupported provider capabilities, over-limit or over-cost requests, stale data, and incomplete
coverage are explicit outcomes. A read-only inventory or quality request may be retried against the same scope. A
load first claims its operation identity through an atomic insert of the prepared record. Only the caller that
claims the record may dispatch the provider. A retry checks the operation ID, request hash, requester and actor before replaying a
matching terminal result. For a configured PostgreSQL stock backfill, the prepared record also pins the
actual batch scope and feed. If the terminal acknowledgement is lost, the service can reopen the matching
local receipt even after the provider configuration is removed. A different configured feed conflicts.
`load_result.local_commit_receipt` reports `rows_accepted` and `rows_inserted`.
`load_result.rows_loaded` and the original runner summary’s `rows_written` retain their accepted-row
meaning. Read `load_result.rows_inserted` for the count of newly inserted keys. The provider charge
remains unknown.

For example, the stock writer commits an empty A batch before B inserts twelve bars for the same period.
Reopening A returns `recovered_local_commit` with zero accepted and zero inserted. Its post-load manifest
can show all twelve available rows. This recovery returns the local commit receipt inline and leaves the
research terminal journal untouched. Ordinary terminal replay still returns its saved `data_load_evidence`
reference and the coverage observed at the original run. Read inventory again to see intervening writes. A later batch that receives all twelve existing keys can report twelve
accepted and zero inserted. The real PostgreSQL writer and offline provider exercise these cases in
`test_configured_backfill_recovers_its_own_committed_counts`.

If only the preparation survived, the retry returns
`data_load_reconciliation_required`. Its `dataset_manifest` and `data_quality_report` describe the current
interval. The operation's own effect and cost remain unknown. The service leaves the journal intact and skips
provider dispatch. If inventory is unavailable on retry, the response still identifies the unresolved operation,
with no coverage fields. The same rule applies to historical `recovered_after_interruption` records, which inferred
completion from shared coverage.

For an injected runner without a local commit receipt, A reports zero DEMO bars and loses its terminal write. B writes all twelve bars for the same
plan under a different operation ID. Retrying A shows twelve available bars and an unresolved operation.
Retrying B reopens its original twelve-row result. The runner executes once per ID. The executable example is
`test_overlapping_backfills_do_not_share_completion` in `tests/trader_research/data/test_ensure_loaded.py`.

Public operations are exported from `trader_research.data`: discovery, inventory, quality, loading, and research
snapshot creation. MCP ownership and agent selection are outside this package.

## Verification ownership

Data-context tests live under `tests/trader_research/data/` and separate provider catalogue adaptation, provider-context
and symbol discovery, dataset inventory, quality summarization, readiness/loading, and fresh-connection recovery. The
offline suites use injected catalogues, the shared DuckDB test adapter, and the checked-in sample dataset; they make no
provider network calls. PostgreSQL recovery tests are separately marked. The simultaneous claim check uses a
guarded disposable runtime selected with `TRADER_DEVELOPMENT_PG_MANIFEST`. The terminal-write recovery check can
use the isolated database selected by `TRADER_AGENTS_ARTIFACT_TEST_DSN`. Skipped tests provide no external evidence.

Core event-store behavior and core quality-report file export remain under `tests/trader/`, even when research services
consume those lower-level capabilities. Test ownership follows the asserted production contract, not a generic
historical filename or the presence of a lower-level collaborator.

## Bind qualified evidence to retained equity inputs

`bind_retained_equity_snapshot(manifest, snapshot)` verifies that the capture contains the exact qualified observations and pins `equity_snapshot_id` and `equity_snapshot_source` into a copied manifest. It does not manufacture a quality report or promote completeness. `create_data_research_snapshot` accepts optional `retained_snapshot` and `snapshot_store`: it first computes existing inventory/quality evidence, verifies matching content, retains the capture, and then saves the manifest/report artifacts. Source provenance must be supplied explicitly; it cannot be reconstructed from the older ingestion table's provider string.

`run_backtest_specification(..., snapshot_store=...)` loads the pinned capture, verifies its digest/source and qualified observation identity, then passes it to the core runner. Missing retention or altered source fails closed. Library callers must inject the repository; current Console/MCP composition does not yet supply this optional repository. Existing query bounds still apply to initial inventory/quality creation.

For E1–E3 this preserves the exact minute observations used to construct clock-specific studies. For E4–E8 it preserves cohort source/security/adjustment identity across corrections. Session grids, actions, quality eligibility and short economics remain separate platform requirements.

## Retained session observation grids

`create_session_observation_grid` loads an exact equity snapshot from the supplied repository, applies a complete `ExchangeCalendar`, and persists actual derived values as a Data-owned `session_observation_grid` artifact. It records the full calendar, source snapshot ID, interval conventions, missing constituents and partial-interval counts. `load_session_observation_grid` rechecks the retained grid identity and content digest. Status `captured` means retained producer output, not programme qualification. Both are library services; no new MCP or Console command is registered.

E1 gains explicit minute boundaries and normal-session classification. E2 and E4–E8 gain exact 11:30 completed-reference observability. E3 gains session-aligned full-hour observations with partial/missing bins clearly distinguishable. Cross-session total returns, eligibility policy, runtime availability enforcement and delayed fills remain separate producers.

### Non-minute retained captures

The Console qualification path also accepts a source-retained capture whose
timeframe is `1Hour` (or another non-minute provider interval). The exact
source window is validated for symbol membership, timeframe, provider, UTC
timestamps, and duplicate observations. The resulting report uses
`coverage_basis="retained_source_window"` and leaves regular-session
eligibility explicit; it does not map provider hour labels onto the minute
exchange-session grid. A strategy that needs warmup bars must retain them in
the capture before the requested replay window. For example, a 2024 hourly
study with a 20-bar Bollinger lookback retains December 2023 bars, then
qualifies the 2024 selection against that capture.

Bounded provider verification retained four SPY/QQQ SIP sessions (2023-03-10, 2023-03-13, 2023-07-03 and
2023-07-05) in an isolated test database. The producer emitted 50 complete bins, including eight explicitly partial
final bins, and no missing bins; all eight symbol/session 11:30 references were observed. The calendar retains
752 sessions, 744 normal and eight early closes, and excludes 4 July 2023. Evidence and the reproducible bounded
probe are under `artifacts/qualification/equity_session_grids/`; the report names exact capture/grid IDs. This is
bounded integration evidence, not full-cohort/full-window study qualification or an operator-database migration.

## Persist action-aware return observations

The [session-return notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/session_return_research.ipynb) reads these retained series through
`load_equity_return_series` and loads their raw bars through `PostgresEquitySnapshotStore.load`. It uses their
calendar and corporate-action evidence to calculate session observations, then exposes the regression and scoring
in editable cells. Its inventory and setup are described in the [Jupyter tutorial](tutorial.md#explore-session-returns-in-jupyter).

`create_equity_return_series` loads a retained raw snapshot, builds its complete session grid, applies explicit `CorporateActionEvidence`, and persists actual observations as `equity_return_series`. Its content-derived ID includes raw source/grid evidence, action source/version and knowledge mode. `load_equity_return_series` recomputes that identity after reread. The artifact retains the source grid and complete action evidence, so corrections create distinct series rather than rewriting an earlier interpretation.

E1–E3 gain statistical inputs in which supported splits/dividends are not artificial shocks. E4–E8 gain action-aware multi-session return construction with raw execution prices preserved. This does not qualify the programme's actual action coverage or support merger/spin-off economics. Portfolio cash distributions use the separate core account-action policy; this producer only constructs statistical observations. The service is library-only and adds no agent permission.

## Persist explicit equity eligibility findings

`create_equity_observation_quality` accepts candidate rows, explicit source/calendar/policy and an artifact store. It persists actual assessment findings as `data_quality_report` with `report_kind=equity_observation_eligibility`. `load_equity_observation_quality` recomputes the assessment identity. This variant nests the assessment and does not masquerade as an older inventory quality report or automatically satisfy backtest-specification admission. It adds no MCP/Console tool.

Across E1–E8, researchers can see which symbol/session observations fail, why, and whether defects affect the declared decision window or only retrospective sample suitability. Normal-session and volume requirements can differ by study but must be explicit. Whole-session results must not be used as advance knowledge at a morning decision. The retained report is data evidence; runtime fill eligibility and experiment-specific windows are separate consumers.

The retained four-session SPY/QQQ sample was assessed under both normal-session-only and early-close-allowed
policies. Eight persisted reports contain 16 symbol/session assessments: 14 decision windows are data-eligible;
the two July 3 symbol windows are explicitly excluded only under the normal-session rule. The report retains
post-session boundary bars as outside-session observations. Evidence is
`artifacts/qualification/equity_session_grids/quality_evidence.json`, with its bounded replay script alongside.
This proves explicit policy/exclusion behavior on the retained sample, not complete E1–E8 eligibility qualification.

## Executable holding-return labels

`ExecutableLabelRequest` names a stable security, decision cutoff and exact scheduled exit. The public
`build_executable_label_series` derives the entry with the simulator's `RecordedOpenPolicy` and selects both
raw opens using `RecordedOpenIndex`. `create_executable_label_series` loads a retained capture and persists
actual results; `load_executable_label_series` verifies the complete content identity. The implementation lives
in `data.labels`, separating pure derivation and artifact persistence. Its shared executable-window value lives in Foundation.

Every row records planned entry/exit, selected prices/times, elapsed horizon, gross return and exclusions. Missing,
zero-activity, outside-session and disallowed early-close references remain excluded; they never shift to a later
bar or use a stale valuation. Requests require distinct keys, aware times and positive post-delay horizons.
Calendar coverage, raw source identity, full effective-date corporate-action evidence and normal-session policy
are retained. This uses the account's supported USD split/effective-time dividend rules: a hypothetical initial
long share changes quantity on splits and accumulates cash distributions without reinvestment. Unknown/late action
knowledge, unsupported actions and incomplete action coverage fail closed as they do for the account policy.

`available_at` is the later completion time of the qualifying entry/exit reference bars. Historical volume is only
a retrospective bar-activity proxy; neither this clock nor the retained capture proves contemporaneous provider
revision availability or quoted liquidity. Training must not consume a label before this clock or across a protected
evaluation boundary. Label returns exclude fees, financing and portfolio constraints; use funded account evidence
for net strategy performance. This is an eligible hypothetical holding window, not an assertion that orders filled.

For E1, a 15:30 decision with full-minute delay and 15:59 exit yields the 15:31–15:59 outcome. E2/E4–E8 can supply
same-execution-clock next-session or multiple future exits, including overnight holding and DST. E3's descriptive
statistical series remains `equity_return_series`; an executable adaptation has its own `executable_label_series`
identity. The producer does not fit a model, select horizons or qualify the full programme data.

## Session momentum: association versus executable outcome

`build_session_momentum_labels` composes the existing calendar, minute total-return and executable-window producers
for E1. `create_session_momentum_labels` reads a retained raw snapshot and saves the computed `session_momentum_labels`
artifact; `load_session_momentum_labels` verifies its complete content identity. The public functions live on
`trader_research.data`; no strategy catalogue entry, model fitting or broker is involved.

Each security/session retains three separately timed log returns:

| Variable | Numerator / denominator in the forward total-return index | Available at (New York) |
| --- | --- | --- |
| `x` (primary predictor) | Current 10:00 / immediately preceding session close | 10:00 |
| `z` (prespecified alternative predictor) | Current 15:30 / immediately preceding session close | 15:30 |
| `y` (paper association outcome) | Current session close / current 15:30 | 16:00 |

The exact completed minute supplies each boundary: 10:00 uses the 09:59–10:00 close. The statistical convention
reinvests supported distributions at each completed minute; raw source prices remain unchanged. A split or dividend
changes statistical returns through explicit action evidence. Missing/late action knowledge and incomplete coverage
fail closed. A missing boundary or intervening minute excludes the affected variable with a reason; missing previous
close never falls back to an older session. Every variable has its own `available_at` and exclusions. This is a label
artifact containing future outcomes: a training or decision consumer must enforce these clocks, not expose the whole
row as decision-time information.

Only normal 09:30–16:00 sessions are association-eligible. Early closes remain reported and are excluded from E1,
but their actual close is a legitimate previous close for the next normal session. Holidays and DST come from the
explicit calendar. The first session normally lacks previous-close warmup and has excluded `x`/`z`; its independently
eligible executable outcome may still be retained.

The separate `executable` member delegates to the shared gross holding-label producer: decision 15:30, full-minute
delay, exact raw entry open 15:31 and exit open 15:59. It retains the 28-minute horizon, source references, exclusions
and label maturity (16:00 when the final reference bar completes). It excludes fees/financing and does not assert an
actual fill. Neither `y` nor gains before entry may be credited as this executable return. Use canonical backtests for
funded net results. The producer does not establish full-cohort data quality, out-of-sample efficacy, or model robustness.

## Observe readiness, loading and exclusions

Data services emit `research.data.inventory.*`, `research.data.quality.*`, `research.data.load.*` and
`research.data.snapshot.*` through the core [data diagnostic scope](../../trader/docs/market_data.md#follow-data-acquisition-and-readiness-at-runtime).
A parent operation ID follows nested inventory, quality and provider operations. Application composition can
wrap a request in `data_logging(logger)` to choose its sink; otherwise common human/JSON stderr settings apply.
The service result and evidence schemas are unchanged.

Read the sequence as follows: inventory identifies the dataset/window and row coverage; quality assesses its
completeness; an authorized load announces provider execution; post-load inspection reports the actual stored
coverage; the terminal event reflects the returned application outcome. A provider returning successfully does
not prove complete coverage. `rows_accepted` projects the existing load count and may include existing keys;
`complete=false` remains visible even when the load service returns successfully. Policy rejection and missing
inputs are distinguished by bounded host-owned reason codes. Raw exception prose and request/runner payloads
are excluded. Reusing a terminal journal receipt emits `research.data.load.reused` and does not retry the provider.
A failed evidence write cannot emit a successful retention event.

`research.data.session_grid.retained` binds complete/missing/partial interval counts to the retained snapshot.
`research.data.equity_quality.retained` names the saved report and aggregates eligible decision windows,
retrospectively excluded samples and stale decisions. These counts describe different predicates: retrospective
exclusion must not be interpreted as information available at an earlier decision. E1–E8 gain visible data
readiness; E3 gains an observation/exclusion narrative without invented orders. These diagnostics do not add
new eligibility rules or qualify a fitted experiment.

Executable verification: `tests/trader_research/data/test_research_data_diagnostics.py` checks empty/complete
coverage, provider failure with no automatic retry, receipt reuse, retained stale exclusions and failed evidence
storage. PostgreSQL loading recovery, session-grid and equity-quality tests remain the durable-evidence checks.


## Read retained data in Python

Human-authored notebooks can read existing data through three reusable infrastructure functions.
`inspect_stored_bars(dsn, query)` accepts core's `BarSymbolDiscoveryQuery` and returns a tuple of
`DiscoveredBarSymbol` records, including coverage when requested. `load_equity_snapshot(dsn, snapshot_id)`
returns the exact `EquitySnapshot` after core verifies its retained row count and content identity.
`load_exchange_calendar(path)` reads the JSON representation of `ExchangeCalendar`, retaining its source,
extraction time, date coverage and session opening/closing timestamps.

The database functions are exported from `trader_research.infrastructure.postgres`; the file reader is in
`trader_research.infrastructure.market_data`. They require explicit inputs and return core types without pandas
or scikit-learn dependencies. A researcher can convert discovery records with `dataclasses.asdict` and construct
a DataFrame, or pass the snapshot and calendar to core's session-grid functions. The
[session-return notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/session_return_research.ipynb) executes these calls and keeps its price-return definitions,
training-window selection, scikit-learn `fit`/`predict` calls and scoring visible.

Snapshot reading uses this implementation:

<!-- verified: source-excerpt ../infrastructure/postgres/market_data_reader.py -->
```python
    if not snapshot_id.strip():
        raise ValueError("Select a snapshot_id; no dataset is selected automatically.")
    with psycopg.connect(read_only_research_dsn(dsn)) as connection:
        return PostgresEquitySnapshotStore(connection).load(snapshot_id)
```

An empty ID fails before database access. `read_only_research_dsn` preserves the caller's schema options and
appends read-only transaction policy and a 30-second statement timeout, with a five-second connection timeout.
The connection context closes on success and failure. Neither function installs schemas or creates artifacts.
The inventory adapter also rejects event writes. Missing tables, absent or corrupt snapshots, unreadable calendar
files and invalid calendar fields propagate as errors; no dataset or calendar is silently substituted.

The raw snapshot reader accepts retained equity timeframes and source adjustments generally. Study-specific
requirements belong to the caller: the session-return notebook checks for raw minute bars before deriving returns.
These functions do not certify action coverage, select a model or submit broker orders.

A retained snapshot may intentionally contain only selected minute references. The factor and allocation
notebooks use original 11:29–11:33 New York bars and each session's final minute. Their source metadata and load
manifest describe this sampling. Missing provider minutes remain absent. Formation, decision, fill and valuation
coverage are checked separately; the notebooks expose excluded decisions and never manufacture fill prices.
These snapshots cannot supply full intraday indicators or continuous drawdown measurements. See the
[notebook tutorials](tutorial.md) for their data-selection and account assumptions.

Verification: `tests/trader_research/data/test_research_market_data_readers.py` checks connection policy,
closure on both outcomes, scope forwarding and calendar round trips.
`tests/cross_package/documentation/test_session_return_notebook.py` executes the actual notebook and includes
a guarded PostgreSQL snapshot-loading test. The source excerpt is checked by the package documentation suite.

## Qualify an already-fetched exact selection

`get_data_inventory`, `data_summarize_quality` and `create_data_research_snapshot` accept optional `records` from a
caller-owned repeatable read. Supplied records must match every requested symbol, timeframe, inclusive timestamp
and source filter; no record is silently dropped to make the scope pass. Omitting records preserves the normal
read-only event-store path. Both paths use the same replay content identity and core quality calculations.

An outer command can stage canonical artifacts in an `InMemoryResearchArtifactStore`, validate the complete result,
then persist those records and context-owned projections in its own atomic transaction. The library does not own
HTTP authentication, the Console receipt table, a provider retry or a hidden worker. The Console uses this seam to
qualify stored selections without moving an entire dataset into the browser or manufacturing artifact references.

Frozen evidence pins the existing complete parent snapshot and its full `EquitySnapshotSource`; its manifest digest
covers the selected trading observations. The optional exchange calendar is retained verbatim with its identity.
Source bar label convention controls which regular-session minutes lie inside the selected window. Calendar-aware
session coverage determines frozen-minute completeness; the continuous cadence report remains separately inspectable
so expected overnight, weekend, holiday and early-close gaps cannot become unexplained ingestion loss. Missing actual
in-session minutes and zero-activity observations stay explicit. Generic coverage does not assess a research model.

`equity_policy` requests the existing real equity observation eligibility producer with its explicit decision clock,
history, age, normal-session and activity rules. The canonical quality report retains both findings and reference;
actual exclusions make the requested assessment incomplete. Omission makes no 11:30 or whole-session eligibility
claim. `require_equity_source=True` retains incomplete quality when ordinary equity ingestion cannot establish a
frozen feed/adjustment/calendar identity; it cannot infer those facts from an `alpaca` provider string.

The existing parent may contain prior bars used by a later strategy's warmup. Those observations remain immutable
source history; selection qualification does not claim to have assessed a wider requested window. Raw corporate-action
policy and unqualified completeness remain explicit, and no total-return series or economic action treatment is
invented. Execution through a consumer must independently load the pinned capture and validate source and scope.

For research-sized retained selections, the Console reads the complete parent in ordinal pages of at most 10,000
payloads under one repeatable-read transaction. The one-million-row parent bound still applies, including an extra
row check against inconsistent metadata. Every parent observation is decoded, validated and hashed before selected
rows reach Data; the 250,000-row ingestion selection bound does not apply to this verified frozen branch. Batching
bounds the raw database payload buffer, not the total verified snapshot: the immutable core snapshot and its validation
state still use memory proportional to the bounded parent. Missing or altered rows outside the selected year also
invalidate the capture. No selected rows are sampled or discarded to meet the former limit.

Data computes supplied-record inventory ranges and source counts in one pass. Continuous quality feeds activity
observations lazily into the existing core summary, while calendar coverage retains timestamp occurrence and activity
counts instead of an additional list of complete bars for every minute:

<!-- verified: source-excerpt ../data/equity_coverage.py -->
```python
        timestamp = row.ts.astimezone(UTC)
        indexed[row.symbol][timestamp] += 1
        if _zero_activity(row):
            zero_activity[row.symbol][timestamp] += 1
```

The counts retain repeated zero-activity observations, duplicate counts, missing runs and samples, closure counts and
warning order. Outside-session observations remain in the content identity and replay inputs, with the existing
incomplete coverage finding. These calculation changes do not waive missing regular-session minutes or infer study
eligibility. The optional Console study assessment remains bounded to 32 symbol/session outputs per command.

The implementation passes the same exact records to both Data services:

<!-- verified: source-excerpt ../data/evidence.py -->
```python
    inventory = get_data_inventory(event_store, inventory_request, records=records)
    if not inventory.ok:
        return _upstream_error(inventory)
    quality = data_summarize_quality(event_store, quality_request, records=records)
```

`tests/trader_research/data/test_stored_record_qualification.py` verifies event-store/record parity, scope denial and
truthful source limitations. The Console PostgreSQL qualification tests verify actual canonical persistence,
transaction rollback, owner/scope identity, idempotency, stale detection and fresh-process reopening.
`tests/trader_research/data/test_inventory.py`, `test_quality_service.py` and `test_equity_session_coverage.py` check
exact supplied-record parity and incremental activity findings; `tests/trader/market_data/test_quality_summary.py`
checks single-pass activity iterators against materialized inputs. Console source-read tests separately check bounded
pages and corruption of unselected parent rows.
