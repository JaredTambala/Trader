# Research Capability Tutorial

This tutorial uses dependency-light values to explain how research work becomes evidence. It does not require
Postgres, MCP, an LLM, or a broker. The same sequence applies when a service is later reached through an MCP tool.

The important distinction is between an operation result and the evidence it names:

```text
request -> normalize and validate -> bounded service operation
                                      |              |
                           ApplicationResult   canonical artifact ref
```

The result tells the caller what happened now. The artifact reference tells a later caller which durable record to
re-read and verify.

For bar readiness, inspect inventory, coverage and integrity before retaining the exact pair. If two feeds contribute
rows at the same timestamp, the quality report preserves that conflict even when coverage is full. Resolve the
selection explicitly and qualify it again. After retention, review the saved findings and exact digest.

If a configured PostgreSQL price download loses its acknowledgement, reopen the same approved request and operation
ID. Suppose the response reports twelve accepted bars and zero inserted bars. Those keys already existed.
Inspect the current interval to decide whether you have the prices you need. Keep any unconfirmed provider charge
unknown. The [Data recovery reference](data.md#failure-and-recovery) shows the empty-download case and the result
when the operation has no matching receipt.

The exploratory studies live under `notebooks/research/` in a repository checkout. Their links below open the repository files; they are not included in the installed package. Package API tutorials remain under `src/*/docs/`.

## Explore session returns in Jupyter

The [session-return research notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/session_return_research.ipynb) asks whether an ETF's morning return helps
predict its closing half-hour. It begins with Trader's stored-data inventory and reads an explicitly selected retained
minute dataset. You can inspect the raw bars, session boundaries, exclusions, fitted coefficients and each forecast's
training dates before reviewing forecast errors and plots. The model and comparisons are ordinary notebook cells using scikit-learn's `LinearRegression`.

From the repository root, run `uv sync --group docs --group notebooks`, then
`uv run --group docs --group notebooks jupyter lab notebooks/research/session_return_research.ipynb`.
Use the repository's Python kernel. Set `TRADER_RESEARCH_DSN` in the Jupyter process environment; the notebook keeps
the database read-only. Choose a retained raw `snapshot_id` and `calendar_path` in the parameter cell
(or set `TRADER_SNAPSHOT_ID` and `TRADER_CALENDAR_PATH` before launching), then restart and run the cells in order.
The supplied defaults identify the locally loaded 2023–2024 SPY/QQQ snapshot and calendar.
Other installations must provide their own retained inputs. No sample data replaces missing inputs.

For a local VS Code kernel, configure `TRADER_RESEARCH_DSN` in the ignored workspace `.env` file and restart the
kernel before running the notebook. See [VS Code notebook setup](../../../docs/environment.md#research-notebooks-in-vs-code)
for the environment-file setting and the distinction between local kernels and separately launched Jupyter servers.

The notebook imports `inspect_stored_bars` and `load_equity_snapshot` from
`trader_research.infrastructure.postgres`, and `load_exchange_calendar` from
`trader_research.infrastructure.market_data`. These [reusable readers](data.md#read-retained-data-in-python)
return core records and close connections after each read. pandas conversion remains in the notebook.
The `notebooks` dependency group includes scikit-learn; the export records its installed version.

Trader verifies the raw snapshot and constructs the completed-minute session grid. Notebook cells calculate raw
log price returns and retain exclusions for missing minutes, missing references and early closes. The morning
and pre-close predictors start at the previous session's close: overnight dividend and split price effects remain
in these unadjusted returns. The closing-half-hour outcome stays within the session. This exploratory price-return
analysis needs no corporate-action publication timestamps or qualified return-series artifact. Total-return
research requires the separate [action-aware return preparation](data.md#persist-action-aware-return-observations).

Outputs include common-date model/baseline forecast errors, a scatter plot, cumulative forecast-error differences,
and a local JSON export with source identities and settings. Forecast error is measured in log-return units.
The notebook performs an exploratory association analysis; execution, trading costs, uncertainty estimation and
protected holdout governance require their own steps. Save your edited notebook alongside the exported JSON.

`tests/cross_package/documentation/test_session_return_notebook.py` executes the analysis and export cells with
explicitly synthetic test inputs, checks target availability and future-data independence, and exercises the actual
retained-data loader in an isolated PostgreSQL schema when the guarded test database is configured. The notebook has
no synthetic execution mode. No strategy, runtime or broker contract changes are required by this example.

## Explore multi-session continuation in Jupyter

The [continuation research notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/continuation_research.ipynb) tests a five-session same-clock price rule.
At 11:30 New York it measures the completed price against five exchange sessions earlier. A lagged 60-session
volatility estimate normalizes the score; the first policy uses its sign to choose a fixed long allocation or cash.
The cells expose each feature, target quantity and comparison. SPY and QQQ run in separate accounts.

Use the same notebook environment and retained-data settings described above. This example additionally needs
PostgreSQL schema-creation and write privileges for the backtests. Each account run creates a distinct printed
`continuation_...` schema; its schema name and run ID are exported with the result. Connections close after each
run. Re-execution creates new evidence; the notebook does not delete prior runs.

Performance is shown separately for each asset: formatted return/drawdown and cost/exposure tables, plus
cumulative return, passive-relative return difference, sampled drawdown and pre-trade exposure charts.
Figures are embedded as PNG images and saved beside the result export, including under a noninteractive backend.

The portable strategy runs through `BacktestRunner`, `NoOpRiskManager`, funded-capital admission and the
recorded-open broker. Decisions at 11:30 fill at the exact 11:31 recorded open with declared fees and slippage.
Replay uses original decision/fill/session-close boundary bars in a derived snapshot, whose identity is exported
alongside the full parent identity. Missing boundary bars stop the comparison. Drawdown is sampled at these
boundaries and does not measure all intraday excursions.

Buy-and-hold, cash and a constant fractional passive allocation provide comparisons. The fractional weight is
chosen from eligible development-session target exposure before the scoring period, not from future results.
This is an approximate exposure control; inspect actual exposure in the summary. Raw prices omit dividends and
split adjustments, cash earns zero, final holdings stay open, and costs are illustrative. The result is an
exploratory price-account simulation, with no total-return or statistical-significance claim.

`tests/cross_package/documentation/test_continuation_notebook.py` verifies future-price independence, missing-session
handling, actual core delayed execution and full notebook export using explicit controlled test data. The example
adds no runtime contracts. Volatility scaling, the twenty-session alternative and total-return qualification remain
separate investigations.

## Explore conditional shock responses in Jupyter

The [shock-response notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/shock_response_research.ipynb) asks whether unusually large intraday moves continue
or reverse, and whether high trading activity changes their subsequent returns. It reads the retained raw SPY/QQQ
minute snapshot and calendar using the same environment and read-only readers as the session-return notebook.

Each completed full-hour return is scaled by the preceding 60 sessions at the same clock time. Relative volume
uses the preceding 20-session median. A fixed two-scale shock screen and 1.5-times-volume partition are declared
before analysis. Events require a normal session with room for both one-hour and three-hour responses after a
one-minute entry delay; overlapping events for each asset are suppressed. Missing bins and outcomes remain visible
in the exclusions table.

The notebook compares signed raw price responses against zero and five previously matured same-clock non-events
matched on prior volatility. Positive signed returns mean continuation; negative returns mean reversal. It shows
response distributions, group/date counts, activity contrasts and joint-date moving-block bootstrap intervals.
Groups with fewer than 20 event dates are unresolved. Intervals are conditional on the calculated features and
selected controls and do not correct for all control reuse or research selection.

This event study produces no orders. Delayed open-to-open returns are gross price references with no account,
transaction-cost or total-return claim. Two PNG figures, all hourly observations, matched control dates, exclusions
and summary estimates are retained under `artifacts/shock_response_research`. Source notebooks remain output-free;
save an executed copy for review.

`tests/cross_package/documentation/test_shock_response_notebook.py` checks raw-price arithmetic, lagged estimation,
future-data independence, nonoverlap, matured controls, missing-minute exclusions and complete execution with two
embedded PNGs under a noninteractive plotting backend. Synthetic data exists only in the controlled tests.

## Explore factor-residual reversal in Jupyter

The [factor-residual notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/factor_residual_research.ipynb) asks whether recent equity returns unexplained
by market and sector movements predict subsequent correction. It declares a fixed 22-equity cohort with SPY,
XLK, XLF and XLV as factor references. Set `TRADER_FACTOR_SNAPSHOT_ID` to its retained raw-minute snapshot.
The notebook displays coverage and rejects missing inputs or unreviewed large raw-price moves. A reviewed
price event must match its symbol, date and observed return, and retain its evidence; reviewing a genuine
shock leaves its prices unchanged. BLK is excluded for insufficient same-clock observations; NVDA and AVGO are
excluded for known unhandled splits. This retrospectively chosen cohort supports conclusions about its
included securities; historical market-wide eligibility is not established.

For each decision, scikit-learn fits the latest 60 eligible one-session returns within the preceding 126
sessions. The current coefficients are applied across the entire five-session state window, making the
residual state comparable within that window. Missing prices remain missing; a return spanning a missing
reference is excluded rather than bridged. Decisions require all five exact state returns. A shared
eligibility table excludes a decision from every comparison when any required model or replay reference is
absent, while daily account marks and existing positions are retained. Checking future fill-bar presence is a
retrospective complete-case filter and limits the historical interpretation. Only development labels whose
delayed exit has already occurred enter forecast calibration. The notebook retains the coefficients,
observation cutoffs, residual states, matured labels and forecasts for inspection.

Raw reversal, market-residual reversal and market-plus-sector reversal each run through the same constrained
allocation method and Trader account pipeline. Target weights obey security, gross, sector and estimated-beta
limits, including a common 35% gross-exposure cap. The cap leaves room for temporary buy and short-collateral
reservations during turnover; any rejected order still fails the comparison. The notebook shows how
constraints change desired weights and reconciles orders, costs and account returns. Short positions use
explicitly assumed stock loans at 3% annual cost and 150% collateral; these are conditional research
assumptions, with zero cash interest. Dividend-inclusive accounting and historical borrowing availability
remain outside this example.

The notebook saves its charts, forecasts, allocations and account evidence under
`artifacts/factor_residual_research`. Local checkpoints before allocation and account replay retain the exact
fitted inputs for investigating a failed stage. The final JSON export provides a readable calculation record.

`tests/cross_package/documentation/test_factor_residual_notebook.py`
checks current-fit residual arithmetic, forecast chronology, input failures, actual delayed fills and
independent final-account reconciliation with controlled inputs. Real historical results require the declared
cohort data.

## Compare long-only sector allocations in Jupyter

The [allocation research notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/allocation_research.ipynb) compares equal weights, capped inverse
volatility, capped sample minimum variance and capped Ledoit–Wolf minimum variance over a declared cohort of
eight to twelve sector ETFs. Set `TRADER_ALLOCATION_SNAPSHOT_ID` to a retained raw minute snapshot covering
the whole cohort and `TRADER_CALENDAR_PATH` to its exchange calendar. The proposed eleven ETFs are explicit
notebook settings; missing symbols stop the study with coverage evidence. A fixed 126-session formation window
requires at least 120 jointly observed one-session returns by default. Incomplete rows are omitted within that
horizon, without filling prices, bridging gaps or reaching further back. The strict original policy remains
available with `minimum_formation_observations=126`. Insufficient formation coverage or a missing cohort
rebalance boundary excludes that week equally for all four policies. The exported schedule retains dates,
eligibility, reasons and missing observations; missing return rows never expand the formation window. At least
four common eligible weeks are required by default. Existing positions remain held on excluded weeks, and all
accounts wait in cash until their first eligible investment. Daily close marks remain mandatory.

The model uses the preceding 126-session same-clock return window and rebalances on the first normal exchange
session of each ISO week. NumPy calculates sample covariance, scikit-learn estimates Ledoit–Wolf shrinkage,
and SciPy solves the capped-simplex problems. Each model records its information cutoff, training window,
covariance, conditioning, weights and forecast variance. All security-sleeve weights sum to one; every funded
account invests a common 95% of equity with a 5% execution reserve. This explicitly changes the theoretical
fully invested mandate.

`AllocationPolicy` is a portable universe strategy. `BacktestRunner` supplies the shared account and recorded-
open broker. Sell decisions at 11:30 New York fill at 11:31; buy decisions at 11:32 use the resulting account
and fill at 11:33. This common staged schedule makes sale proceeds available before buy admission. Fees and
slippage are each one basis point per side by default. A rejected order fails the comparison; a cash buffer
cannot guarantee funding under every price gap. Each PostgreSQL `allocation_...` schema, run ID and fill-event
ID is retained in the export. Required evidence includes original 11:29–11:33 bars on rebalance sessions and
final-minute bars on evaluation sessions. Covariance observations require the 11:29 bar on every formation
session.

Formatted account and activity tables and three embedded PNG figures show returns, sampled drawdowns, realised
risk, target weights, conditioning, pre-order exposure, turnover and costs. Variance calibration uses the
frozen sleeve weights over following holding intervals, separately from actual account risk. Raw prices omit
dividends, split cash/share adjustments and cash interest; final holdings remain open. The fixed historical
cohort is a retrospective universe choice. This study estimates risk and implementation behaviour without
claiming alpha or protected-holdout qualification.

`tests/cross_package/documentation/test_allocation_notebook.py` checks an independent analytic minimum-
variance oracle, common feasibility bounds, future-price independence, missing observations, actual core
delayed fills, funded account reconciliation, fill evidence and embedded images using explicitly synthetic
test data.

The execution-availability filter is retrospective complete-case selection: later fill-bar presence is known
from the retained sample. Future prices do not enter covariance estimates, but this coverage filter cannot be
known at the live decision instant. Interpret results for the retained common schedule. The summary reports
intended/eligible/excluded weeks and initial cash-waiting sessions; the four-week threshold is a sample guard,
not evidence of statistical power.

## 1. Produce a transport-neutral outcome

A research application service reports normal data separately from durable artifact references and retains warnings.

<!-- verified: doctest -->
```pycon
>>> from trader_research.foundation import success_result
>>> result = success_result(
...     command="tutorial_inspect_scope",
...     data={"symbols": ["AAPL", "MSFT"]},
...     artifacts={"dataset_manifest": "research://postgres/dataset_manifest/example"},
...     warnings=["illustrative record; no data was loaded"],
... )
>>> result.ok
True
>>> result.to_dict()["operation"]
'tutorial_inspect_scope'
>>> result.to_dict()["data"]["symbols"]
['AAPL', 'MSFT']
```

The result is not an MCP response and does not imply that the reference exists. The concrete service and artifact store
are responsible for canonical persistence.

An application result has five useful questions: did the operation succeed (`ok`), which operation ran, what data was
returned, which durable artifacts were created, and which warnings or structured errors need attention. A successful
result can still carry warnings, and a failed result can carry bounded partial evidence for diagnosis.

## 2. Use stable evidence references

<!-- verified: doctest -->
```pycon
>>> from trader_research.foundation import research_artifact_uri, parse_research_artifact_uri
>>> uri = research_artifact_uri("dataset_manifest", "manifest_aapl_msft")
>>> uri
'research://postgres/dataset_manifest/manifest_aapl_msft'
>>> parse_research_artifact_uri(uri)
('dataset_manifest', 'manifest_aapl_msft')
```

Pass this bounded reference between contexts. The receiver loads the exact artifact from its trusted store and verifies
type, status, scope, and lineage before acting.

## 3. Follow the evidence graph

A typical supplied-strategy workflow is:

```text
implementation version + validation
        + dataset manifest + quality evidence
        + strategy/risk/backtest specifications + validation
        -> canonical backtest run
        -> comparison/optimisation evidence
        -> independent evaluation
```

Knowledge-backed authoring adds registered sources, retrieved evidence, exact claim spans, a validated dossier/brief,
and then the normal coding and admission path. Citations can support implementation intent; they cannot establish
trading efficacy.

The graph is deliberately append-only. If an assumption, implementation, or source changes, create a new identity or
successor artifact. Reusing an identity with different content is an integrity failure, which keeps comparisons
reproducible.

After reviewing an agent session, the human can record a `NextResearchDecision` with a typed `SessionReviewLink`
pointing to the retained session graph digest and exact named review revisions. The cited canonical review records
must carry matching session/revision metadata and a pinned hash. A later refinement appends a new decision revision
and names its immediate predecessor; reopening the old artifact preserves the original rationale and successor scope.

## 4. Choose the public context

- Need usable market data? Start with `trader_research.data`.
- Need source-backed claims? Start with `trader_research.knowledge`.
- Need a strategy implementation? Search and compare the experiment catalogue, then use `trader_research.coding` only
  when authoring or adaptation is required.
- Need a run? Create and validate specifications through `trader_research.experiments` before execution.
- Need a scientific conclusion? Use `trader_research.review`; do not infer it from a run's headline metric.

The contexts compose through stable values and references. For example, Data produces a dataset manifest and quality
report; Experiments consumes those references to create a specification; Review consumes the resulting run without
becoming a second execution engine.

## 5. Move to integration

Direct service integration requires explicit stores and adapters. Agentic use should instead follow the
[`trader_mcp` tutorial](../../trader_mcp/docs/tutorial.md), because that path adds role ownership, side-effect policy,
and a stable wire envelope. The repository [research workflow](../../../docs/workflows/research.md) walks through the
cross-package sequence.

## 6. Inspect outcomes and stop on invalid evidence

Check `ok`, errors, warnings, artifact references, scope, status, and lineage on every result. A successful service call
does not make its scientific conclusion valid. Missing citations, stale or partial data, failed admission, contaminated
evaluation, and unresolved canonical references must remain blockers.

For a read-only operation, retry only within its stated deadline. For a mutation whose response is lost, resolve the
stable operation or artifact identity first. If the store cannot establish whether the mutation was accepted, preserve
the reconciliation-required error instead of issuing a blind second mutation.

Use [Artifacts And Persistence](artifacts_and_persistence.md) for the evidence contract, then continue to the focused
Data, Knowledge, Methodology, Experiments, Review, Coding, or ML guide linked from the package README.

## 7. Record a useful choice while reviews are blocked

When the terminal workflow has unresolved scientific-review producer blockers, resolve its exact canonical references
and construct a `BlockedEvidenceBasis`. Supply it to `build_next_research_decision` with empty `review_refs`. Preserve
the full blocker list, including producer/branch details, and cite the source run, qualified protocol Data and all
admitted strategy/risk implementations. Record a human reject, or append a refine/continue revision with an explicit
evaluation window, run budget and success criteria. This records the next research choice without clearing blockers
or starting the successor. Reopen the exact revision to inspect its unchanged evidence basis.

The producer-shaped executable example in `tests/trader_research/governance/support/blocked_decisions.py` is exercised
by `tests/trader_research/governance/test_blocked_next_decisions.py`; PostgreSQL and fresh-process recovery are verified
by `tests/trader_console_api/repositories/test_postgres_blocked_decisions.py`.

For a session-associated experiment, first create and read the immutable session through the public session services.
Obtain the canonical reference and both payload/session digests, then pass it as `session_ref` when creating the
protocol proposal. Set the workflow requester to the session ID and route material approvals to its operator. Approve
that proposal, register it, and submit its exact refs normally. Carry the protocol's reference unchanged into the
terminal outcome; the worker supplies it in canonical run provenance. Leave it null for deliberately sessionless
research. See [Experiments](experiments.md#session-associated-experiment-execution) for the exact persisted paths.

## 8. Complete a manual exploratory question without a model

Start with the [Console research tutorial](../../trader_console_api/docs/tutorial.md). The human authors and accepts
a falsifiable brief, selects qualified Data and admitted implementations, reviews retained compatibility, then creates
a candidate. Exact refs flow into a prospective single-symbol exploratory proposal. Human approval and job submission
are separate actions; a separately configured Research worker revalidates all pins and executes the maintained runner.
One experiment does not mean one replay bar: the approved bar budget controls the bounded replay.

The real run publishes an explicit blocked scientific outcome when Evaluation/Adversarial producers are unavailable.
The Console offers reject or bounded refine on that basis and reopens the exact decision after restart. No model,
positive review fixture or paper authority is required or implied. The executable full-stack example is
`tests/cross_package/workflows/test_console_manual_research_journey.py`; it uses real admission/Data producers and
market bars as initial ingredients, while the browser creates every human research artifact.

## Preserve the qualified observations

When creating Data evidence for a retained equity study, supply an explicitly sourced `EquitySnapshot` and installed `PostgresEquitySnapshotStore` to `create_data_research_snapshot`. The capture must match the inventory/quality observations. Use the resulting canonical manifest and quality references in the normal backtest specification, then inject the same repository into `run_backtest_specification`. Subsequent executions read the retained inputs even after ingestion corrections. Console/MCP dependency wiring and programme-specific qualification are separate capabilities.

## Derive the session observations

With a retained minute snapshot, normalize the complete calendar response and call `create_session_observation_grid`. Reload the returned grid ID before downstream use. Inspect complete, missing and partial interval counts; do not equate successful capture with sufficient research coverage. Use the exact boundary lookup on the core grid for the shared 11:30 clock, and retain early-close or missing-minute exclusions in the experiment's later eligibility report.

## Retain action evidence with the statistical result

Use `create_equity_return_series` after validating raw input and effective-date action coverage. Read the returned raw close, share multiplier, cash amount and statistical index around each action, then reload the artifact. Keep unsupported action types and missing historical knowledge as named blockers. A retained statistical series does not replace the separate raw capture used by backtests or the separate effective-time account ledger; payable-date settlement remains unsupported.

## Keep the exclusion record

Before accepting a source capture, create and reload its equity observation-quality report. Inspect per-session findings and decision-window age against the study's declared policy. Preserve excluded inputs and reasons when selecting an eligible sample. Do not discard failed quality trials or infer earlier decision permission from an eventually complete chart.

## Define what a forecast is allowed to earn

Before fitting E1, declare its 15:30 decision and 15:59 exit, select full-minute entry delay and derive the executable
labels. Inspect the actual 15:31 entry, the 28-minute horizon, excluded windows and completion-based maturity clock.
For daily studies, supply the next session's matching execution clock explicitly; do not approximate exchange sessions
with 24-hour offsets. Retain and reload the series, then use only matured labels on the allowed side of a temporal
split. Compare a fitted forecast through the actual funded account separately. The numerical and replay example is
`tests/trader_research/data/test_executable_labels.py`; PostgreSQL restart and tamper detection are exercised by
`tests/trader_research/data/test_executable_labels_postgres.py`.

## Compare policies on one forecast stream

Supply explicitly labelled known-answer forecasts first. Retain their exact sequence ID, then load that ID independently
for each policy. At each decision construct `ForecastReplayRequest` with the expected windows, input/risk identities,
execution policy and return semantics. Compare the consumed batch values before interpreting differences between target
policies. Never replace missing dates with the nearest forecast or silently change horizon. The executable example in
`tests/trader_research/experiments/test_supplied_forecasts.py` sends the same +1%/+2% forecasts to proportional and capped
target rules, yielding different targets without changing inputs. The PostgreSQL companion repeats both consumers in a
fresh process. These fixtures establish replay behavior, not estimator accuracy or research results.

## Move from platform evidence to a scientific experiment

The core [E1–E8 extension matrix](../../trader/docs/backtesting.md#qualified-e1e8-public-extension-profiles) links
completed data/label/forecast services to actual account replay and states the missing per-study model/data work.
Use its retained source and artifact examples to build the experiment producer. For E1/E5, fit only on matured labels
within the declared temporal partition. For E6/E8, pin the forecast sequence across policy comparisons. For E3, retain
descriptive event responses without inventing forecast or trading claims. Scientific acceptance still needs the
programme's nulls, dependence-aware uncertainty, full trial history and robustness reruns.

## Start with a plain idea function

Keep the research idea independent of Trader until it needs the execution boundary. A plain function can inspect the
closed multi-asset context and return candidate orders without knowing about event stores, brokers, persistence or risk.
The adapter adds only the stable identity and data declaration required by the host; it does not give the function any
additional authority.

This small in-memory example is deliberately a complete idea: it buys one unit in each symbol whose latest close is
below the universe average. The same returned `Strategy` instance can be supplied to the normal resolved
backtest composition after this local check.

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timezone
>>> from trader.portfolio import PortfolioState
>>> from trader.signals import Bar
>>> from trader.strategies import StrategyContext, StrategyOutput
>>> from trader_research.experiments.implementations import strategy_from_function
>>> now = datetime(2026, 1, 2, tzinfo=timezone.utc)
>>> context = StrategyContext(
...     now, ("AAA", "BBB"), "stocks", "1d", PortfolioState({}, 1_000.0),
...     {"AAA": (Bar(now, 10, 10, 10, 90, 1, None, None),),
...      "BBB": (Bar(now, 10, 10, 10, 110, 1, None, None),)}, 1,
... )
>>> def mean_reversion_idea(value):
...     closes = {symbol: value.windows[symbol][0].close for symbol in value.symbols}
...     mean_close = sum(closes.values()) / len(closes)
...     return StrategyOutput(orders=tuple(
...         {"symbol": symbol, "side": "buy", "qty": 1, "order_type": "market"}
...         for symbol, close in closes.items() if close < mean_close
...     ))
>>> strategy = strategy_from_function(
...     mean_reversion_idea, strategy_id="mean-reversion-v1",
...     evaluation_scope="universe_snapshot", required_lookback=1,
... )
>>> strategy.evaluate(context).orders
({'symbol': 'AAA', 'side': 'buy', 'qty': 1, 'order_type': 'market'},)
>>> strategy.strategy_id
'mean-reversion-v1'
```

The function remains close to the hypothesis: it calculates a cross-sectional score and emits an intent. The host still
owns admission, risk, fills, account state and evidence. The adapter rejects a non-`StrategyContext` input or a result
that is not a `StrategyOutput`, so a typo cannot silently bypass the existing decision contract.

When the idea has a reusable signal calculation, return it as evidence alongside the order. The host assigns the
deterministic event identity, persists the signal and any indicator observations, and adds that identity to matching
orders; the function still cannot write to the event store:

<!-- verified: doctest -->
```pycon
>>> from trader.indicators import IndicatorObservation
>>> from trader.strategies import SignalObservation, StrategyOutput
>>> from datetime import datetime, timezone
>>> signal_ts = datetime(2026, 1, 2, tzinfo=timezone.utc)
>>> signal = SignalObservation(
...     signal_name="mean_reversion",
...     symbol="AAA",
...     evaluation_scope="universe_snapshot",
...     value=-0.25,
...     target_qty=1,
...     provenance={"source": "close-minus-universe-mean"},
...     indicators=(IndicatorObservation("universe_mean", signal_ts, 100.0),),
... )
>>> StrategyOutput(signals=(signal,), orders=({"symbol": "AAA", "side": "buy", "qty": 1},)).signals[0].signal_name
'mean_reversion'
```

The adapter's implementation is intentionally small and inspectable:

<!-- verified: source-excerpt ../experiments/implementations/function_adapter.py -->
```python
    def evaluate(self, context: StrategyContext) -> StrategyOutput:
        """Invoke the idea with the closed context and require its value result."""
        if not isinstance(context, StrategyContext):
            raise TypeError("strategy function requires StrategyContext")
        result = self._evaluate(context)
        if not isinstance(result, StrategyOutput):
            raise TypeError("strategy function must return StrategyOutput")
        return result
```

This is the recommended first step for a new idea. Once the in-memory behavior is understood, pass the returned
strategy into a resolved backtest with an admitted data snapshot, risk policy and execution policy. Later, extract a
reusable `Signal` or feature only when its calculation needs independent provenance or reuse; a universe-level idea is
not forced into one scalar signal per symbol.

### Add reusable inputs only when the idea needs them

When a calculation deserves a name and independent provenance, attach an optional `StrategyInputProvider` to the
research adapter. The provider runs after the host has materialized the bounded context. It returns `StrategyInputs`,
whose values can be scalar, per-symbol mappings, rankings or other bounded JSON data. A universe-level provider can
therefore produce one ranking or allocation matrix for the complete universe without pretending that the result is one
scalar signal per symbol.

The core contract is deliberately value-only:

<!-- verified: source-excerpt ../../trader/strategies/inputs.py -->
```python
@runtime_checkable
class StrategyInputProvider(Protocol):
    """Build optional values from one already materialized strategy context."""

    @property
    def provider_id(self) -> str:
        """Return a stable provider identity."""

    @property
    def evaluation_scope(self) -> str:
        """Return the scope for which this provider was configured."""

    @property
    def required_lookback(self) -> int:
        """Return the bounded bar warmup required by the provider."""

    def build(self, *, context: "StrategyContext") -> StrategyInputs:
        """Return immutable, causal values without storage or broker access."""
```

The adapter validates that provider scope and clocks match the strategy call, combines provider lookbacks with the
strategy lookback, and passes the resulting immutable `context.inputs` to `evaluate`. Managed Python receives the same
values through the existing JSON window transport; provider objects and any host collaborators stay outside the
worker. Providers are optional, so the plain function and existing `Strategy` paths retain their behavior when
no provider is configured.

## Author a custom Python strategy

Write a `Strategy` in your editor. Its `evaluate` method receives closed inputs; the host retains storage, risk
and broker authority. This example deliberately returns no orders so authoring mechanics do not imply a useful signal.
The host provides `context.account`, `context.symbols` and bounded `context.read(...)` history for a real idea.

<!-- verified: doctest -->
```pycon
>>> from trader.strategies import StrategyOutput, Strategy
>>> class MyIdea(Strategy):
...     strategy_id = "my-idea-v1"
...     def evaluate(self, context):
...         return StrategyOutput()
...
>>> MyIdea().strategy_id
'my-idea-v1'
```

The managed example below requires Linux, Bubblewrap and permitted unprivileged user namespaces. It fails explicitly
when that profile is unavailable. `execution_profile="linux_bwrap"` is pinned in the implementation identity and used
both for validation and execution. Registration without a profile records `trusted_local`: that path executes code with
your process authority and is appropriate only for code you trust, not managed isolation.

For multi-file work, use plain sibling module names and absolute imports, for example `from helper import score`.
The numerical profile requires NumPy, pandas and SciPy already installed. Capture the environment only when ready to
register: any change to Trader source or the installed environment requires deliberate readmission. Use explicit local
random generators with the supplied seeds; never rely on process-global random state.

<!-- verified: doctest -->
```pycon
>>> from trader_research.experiments.implementations import PythonSourceBundle, capture_python_environment
>>> source = "from trader.strategies import StrategyOutput, Strategy\nfrom helper import identity\nclass Idea(Strategy):\n    strategy_id = identity\n    def evaluate(self, context):\n        return StrategyOutput()\ndef build_strategy(seeds):\n    return Idea()\n"
>>> bundle = PythonSourceBundle({"idea": source, "helper": 'identity = "my-idea-v1"\n'}, "idea", capture_python_environment(), {"fit": 7})
>>> from trader_research.foundation import InMemoryResearchArtifactStore
>>> from trader_research.experiments.implementations import register_strategy_implementation, validate_strategy_implementation
>>> store = InMemoryResearchArtifactStore()
>>> registered = register_strategy_implementation(name="My idea", version="1", source_code=source, factory_name="build_strategy", runtime_requirements={"python_bundle": bundle.to_dict(), "execution_profile": "linux_bwrap"}, artifact_store=store)
>>> registered.ok
True
>>> admitted = validate_strategy_implementation(implementation_version_id=registered.data["implementation_version"]["implementation_version_id"], artifact_store=store)
>>> admitted.ok
True
```

Use the returned canonical validation reference in the existing strategy and backtest specification workflow. For a
durable study, use the Postgres artifact store. Registration/admission does not itself run the research experiment.
Edit a helper or parameter schema and register a new immutable version; do not replace the old source. Execution
constructs fresh module and strategy state per trial. Restart reconstructs and replays, rather than deserializing an
arbitrary Python object. The numerical execution, tampering and fresh-process checks are in
`tests/trader_research/experiments/test_python_bundles.py`; the ordinary documentation suite executes these examples.


### Check an editable revision against your own inputs

`submit_python_revision` combines immutable bundle registration with representative admission. Define a
`BehaviorCase` with a closed `StrategyContext` and exact expected candidate orders, or a `RiskContext`, proposed
`orders` and expected approved orders. This is an engineering oracle you supply, not evidence of profitability.
The service always uses managed workers; each case runs twice in fresh workers. This self-contained example creates its own bundle
and store. These examples run in `test_doctest_examples_execute` in
`tests/cross_package/documentation/test_package_documentation.py`.

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timezone
>>> from trader.backtest.recent_bars import InMemoryRecentBarReader
>>> from trader.portfolio import PortfolioState
>>> from trader.strategies import materialize_strategy_context
>>> from trader_research.experiments.implementations import BehaviorCase, submit_python_revision
>>> from trader_research.experiments.implementations import PythonSourceBundle, capture_python_environment
>>> from trader_research.foundation import InMemoryResearchArtifactStore
>>> source = "from trader.strategies import Strategy, StrategyOutput\nclass Idea(Strategy):\n    strategy_id = 'my-idea'\n    def evaluate(self, context):\n        return StrategyOutput()\ndef build_strategy():\n    return Idea()\n"
>>> bundle = PythonSourceBundle({"idea": source}, "idea", capture_python_environment(), {"fit": 7})
>>> store = InMemoryResearchArtifactStore()
>>> reader = InMemoryRecentBarReader(bars_by_symbol={"SPY": []}, asset_class="stocks", timeframe="1Min")
>>> context = materialize_strategy_context(decision_ts=datetime(2026, 1, 1, tzinfo=timezone.utc), symbols=["SPY"], asset_class="stocks", timeframe="1Min", lookback=0, reader=reader, account=PortfolioState({}, 100))
>>> revision = submit_python_revision(name="My idea", version="2", implementation_kind="strategy", bundle=bundle, factory_name="build_strategy", behavior_cases=[BehaviorCase("no signal", context, expected_orders=())], artifact_store=store)
>>> revision.ok
True
>>> revision.data["implementation_validation_report"]["fixture"]["behavior_cases"][0]["status"]
'passed'
```

For an edit, create a new `PythonSourceBundle` from the changed files and pass the old
`implementation_version_id` as `previous_implementation_ref`. A failed admission also provides an immutable parent:
inspect `implementation_validation_report.blockers` and `fixture.behavior_cases` for the supplied inputs, expected
orders and actual results, fix the source or incorrect expectation, then resubmit. Source admission failures retain
the cases without running them. Invalid requests that cannot be registered return actionable errors.

A bundle also pins Trader's runtime source digest. After a platform-code upgrade, capture the new environment and
submit a new admitted revision before executing; old environment identities are not silently translated. If your
strategy composes scalar `Signal` helpers, use `signal.evaluate(bars).value` and its `.observations` tuple, or implement
`evaluate` returning `SignalEvaluation` for a custom helper. The previous scalar `compute`/`indicator_values` interface
is removed; `Strategy.evaluate` is the stable authoring method. See the
[custom signal example](../../trader_standard/docs/tutorial.md#evaluate-a-signal-once).

Use `PostgresResearchArtifactStore` for durable revisions. Both successful and failed reports survive restart;
only a passed validation reference can enter specifications and Console's canonical lineage resolver. This adds
Python authoring from an IDE/notebook, not a browser source editor. The entry-threshold and risk-cap edit oracles
are exercised by `tests/trader_research/experiments/test_python_authoring.py`. Full experiment qualification,
real historical backtests and robustness acceptance remain separate from these representative case checks.

### Retain a forecast even when the decision is not to trade

Return `StrategyOutput`, with candidate orders, observations and diagnostics as separate collections. The former
bare order-sequence return is rejected. This engineering example records declared fixture identities, not a fitted E1
model. Real research must retain the referenced fit and inputs through the appropriate research artifact services.

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timezone
>>> from trader.predictions import ObservationProvenance, PredictionObservation
>>> from trader.strategies import StrategyDiagnostic, StrategyOutput
>>> clock = datetime(2026, 1, 1, tzinfo=timezone.utc)
>>> provenance = ObservationProvenance(("SPY",), clock, clock, ("fixture-input-v1",), "fixture-fit-v1")
>>> forecast = PredictionObservation("alpha", "expected_return", 0.002, "28min", symbol="SPY", units="simple_return", uncertainty={"standard_error": 0.001}, provenance=provenance)
>>> result = StrategyOutput(observations=(forecast,), diagnostics=(StrategyDiagnostic("training_rows", 60, "count", "alpha"),))
>>> result.orders
()
>>> StrategyOutput.from_dict(result.to_dict()) == result
True
```

Inside `evaluate`, use the actual `context.as_of_ts` and the producer's information availability. The host rejects
shifted clocks, future information, missing units and expected returns without a fit reference before any evidence
write. A no-trade result still writes `prediction_events`; a diagnostics-only result uses a null observation. The row's
payload names the custom producer and admitted implementation; it does not invent an ML deployment. Predictions carry
subject, horizon, units, uncertainty and input/fit references in `value_payload`. Read these ordinary event records
alongside the run/cycle identity. Orders continue through the normal risk/execution path.

Use `score` or `rank_score` for uncalibrated scores, `rank` with `ordinal` units for positive integer ranks, and
`expected_return` with explicit return units and fit identity for forecasts. A reference records a producer declaration;
this boundary does not certify the estimator, resolve arbitrary references, or demonstrate calibration. E1 still needs
its scientific implementation and supervised execution before complete managed qualification.


### Close a directly instantiated managed strategy

The ordinary validation/backtest services close workers for you. When instantiating from the library, release the
instance in a `finally` block using `close_runtime_instance(strategy)` (also supports managed risk managers). The
function deliberately calls only known host cleanup hooks. This import example is verified by documentation tests:

<!-- verified: doctest -->
```pycon
>>> from trader_research.experiments.implementations import close_runtime_instance
>>> close_runtime_instance(None)
```

The isolated worker receives the same bounded inputs and returns the same StrategyOutput. For successive decisions,
the host sends changed bars and their exact bounded order; each worker starts with a complete window and rejects a
missing or out-of-order update. Account and mature label inputs remain fresh on every call. You do not manage this
cache or change `Strategy.evaluate(StrategyContext)`. The worker cannot read your data
files or database directly. Supply model inputs through the supported host context, and keep fitting within the current
pinned request/lifetime, per-process memory/CPU and output budgets. The complete scientific fit–run–review campaign still requires integrated qualification.


### Bound and stop an unsuccessful idea

Managed defaults allow 30 seconds per callback and 300 seconds for the worker lifetime, with 2 GiB per-process virtual
address space. Dependencies count against that memory limit. A longer fit requires deliberately registering a larger
budget and readmitting it; changing limits changes implementation identity. These limits do not certify scientific
validity or provide aggregate memory isolation for arbitrary subprocess trees.

The normal registration call above accepts `resource_bounds`. For example, the following values are validated before
any researcher source executes. This example is checked by the package documentation doctest.

<!-- verified: doctest -->
```pycon
>>> from trader_research.experiments.implementations.isolation.supervision import ExecutionLimits
>>> limits = ExecutionLimits.from_dict({"request_timeout_seconds": 60, "wall_time_seconds": 600})
>>> limits.memory_bytes
2147483648
>>> from trader_research.experiments.implementations import cancel_runtime_instance
>>> cancel_runtime_instance(None)
```

For an actual running managed instance, call `cancel_runtime_instance(instance)` from the controlling thread and keep
`close_runtime_instance(instance)` in `finally`. Cancellation marks that worker attempt terminal; it cannot be resumed.
A timeout, excessive allocation, output flood or exception also stops the worker. Read the bounded error receipt in the
existing run/cycle evidence: it identifies the attempt and failed operation. Earlier accepted fills remain partial
research evidence, not a completed backtest result. Inspect them before deliberately submitting a new run_id. The
service rejects reuse of an incomplete run identity and never automatically reexecutes the failed callback. Console
cancellation UX and the complete E1 acceptance journey are not introduced by this library primitive.

## Run your Python revisions through a real retained backtest

The [runnable journey](../../../examples/python_research_journey.py) and its
[strategy](../../../examples/python_research/strategy.py) and [risk](../../../examples/python_research/risk.py)
files are the complete example. You can inspect and edit those files in an IDE. `submit_revision` shows how to
capture them with a changed helper module, your representative case and a parent revision. `execute_trial` shows
the public strategy, risk-stack and backtest specification calls; no catalogue entry, MCP agent or core edit is needed.

Install the project's PostgreSQL and numerical dependencies and the supported Linux Bubblewrap runtime. Set
`TRADER_RESEARCH_DSN` in your environment to your development Postgres connection. The example creates a unique
`python_journey_...` schema and retains its artifacts and events; it does not alter your existing market data.
The data is explicitly synthetic, not a qualified SPY/QQQ research cohort. The receipt contains no credentials.

<!-- verified: integration:postgres tests/cross_package/workflows/test_python_research_journey_postgres.py -->
```bash
uv run python examples/python_research_journey.py --output /tmp/python-journey.json
uv run python examples/python_research_journey.py --reopen /tmp/python-journey.json
```

Both commands emit live lifecycle diagnostics on stderr and retain JSON-only stdout. Add `--log-format json` for
structured events or `--log-level DEBUG` for admitted decision diagnostics where the specification enables detail.
Explicit flags override `TRADER_LOG_FORMAT` / `TRADER_LOG_LEVEL`; defaults are human-readable INFO. The frozen-study
entrypoint accepts the same flags. These options do not change the scientific inputs or persisted results. A failed command exits with status 1 and
`research.journey.failed`; it emits no raw traceback or credentials. Inspect the preceding phase events and canonical
service errors when diagnosing a failure.

Follow `research.admission.rejected` and then `research.expected_rejection` for the deliberately incorrect tutorial
expectation. A corrected revision then completes admission. Follow `research.inputs_resolved`, phase timings, core
`backtest.progress`, and finally `research.run_persisted` to distinguish running from safely retained evidence.
A no-entry run reports no-trade counts without inventing a reason the strategy did not supply. Reopen emits
`research.reopen.completed` and artifact references, with no new backtest start. See the
[runtime narrative reference](experiments.md#runtime-research-narrative) for failure and reuse semantics.

Read the journey as a sequence of claims with different authority:

| What you want to know | Observation | What to check before interpreting results |
| --- | --- | --- |
| Was my revision accepted? | Admission rejection/acceptance and worker lifecycle | The retained revision validation, including the supplied behavioral expectations |
| Has execution started or merely waited? | Resolved inputs, replay progress, worker awaiting reply | Waiting proves process presence; the historical decision timestamp shows replay advancement |
| Why was there no trade? | No-trade counts, risk rejection or missing-open exclusion | The actual decision/risk/execution evidence; no-trade alone does not explain custom strategy intent |
| Did a proposed trade really fill? | Eligibility followed by committed fill/basket outcome | Persisted fill time, quantity, price, fee and account state |
| Is the research result saved? | `research.run_persisted` | The canonical result reference; `backtest.completed` alone does not prove research-artifact persistence |
| Did reopening execute anything? | Reopen/reuse with no new replay start | The original run identity and unchanged retained result |

The same journey is qualified with synchronous and buffered evidence, in both human and JSON rendering, by
`tests/cross_package/workflows/test_python_research_journey_postgres.py`. Failure qualification deliberately
rejects a canonical result save after replay: completed execution must then report research failure, with no
`research.run_persisted` claim. Separate real-process tests cover timeout/cancellation; the
[qualification matrix](../../../docs/system_architecture.md#qualification-evidence-and-exemptions)
names the remaining evidence owners. These checks make execution teachable; they do not supply an E1 estimator or
replace out-of-sample robustness work.

The first call rejects an incorrect entry expectation, admits a corrected multi-file revision, then executes a base
trial, a fresh repeat, a no-entry edit and a tighter risk cap. Inspect each receipt's `result.trades`, `equity_curve`
and run identity. The second call starts a fresh interpreter, resolves admission and canonical runs, and checks their
digests without executing the strategy again. Retain the JSON receipt together with its PostgreSQL schema; the JSON
alone is not a replacement artifact store. Re-running the first command creates another independent campaign.

The test uses a full-minute recorded-open delay, 10 bps slippage and a fixed fee of 1 per fill. The purpose is to check
what your code actually caused, including the declared fill clock and account costs. Passing this example qualifies
the authoring/execution mechanism, not alpha, scientific robustness or the E1 programme's label conventions.

## Inspect E1's research target before fitting a model

Run this self-contained example from the repository root. It creates two explicitly synthetic sessions across the
spring DST weekend and computes the actual labels through the public Data facade. No database or provider is needed.

<!-- verified: integration:repository-root tests/trader_research/data/test_session_momentum.py -->
```bash
uv run python examples/session_momentum_labels.py
```

The first day reports missing previous-session warmup. On the second, `variables.x` uses the completed 10:00 price,
`variables.z` uses the completed 15:30 price, and `variables.y` measures the paper's final-half-hour association.
`executable` instead measures only the delayed 15:31 entry to 15:59 exit. The paper's log return is
`log(489.5 / 459.5)` in this fixture; the hypothetical executable simple return is `489 / 461 - 1`.
Inspect each variable's availability clock and exclusions before deciding which observations a fit may consume.

For retained research, supply your qualified snapshot, complete calendar and corporate-action evidence to
`create_session_momentum_labels`; retain its `series_id` and reopen it with `load_session_momentum_labels`.
Keep the association and executable targets separate in subsequent fits and reports. This example demonstrates target
construction, not evidence of momentum in real prices. Frozen protocol, chronological fitting, out-of-sample scoring,
calibration and funded robustness evaluation remain later research steps.

## Freeze the question before executing its declared comparison

Use `examples/frozen_study.py` after the custom-Python journey above. Set `TRADER_RESEARCH_DSN` to your research database
and run from the repository root. The example creates its own retained `frozen_study_*` schema; it does not change
existing datasets or place live orders. It first admits the visible strategy and risk code, then freezes the study
before creating its synthetic input capture. It rejects an attempted cost change, executes the declared comparison,
and prints the protocol, actual canonical run and rejection evidence.

<!-- verified: integration:postgres tests/trader_research/experiments/test_study_protocols_postgres.py -->
```bash
uv run python -m examples.frozen_study
```

Read the `study_design` function to see every explicit choice. Its illustrative dates and proposed 60/20/20 proportions
are editable, not an E1 recommendation or fitted optimum. Replace the toy hypothesis with your research question,
source equation, estimator identity, falsifier, statistic and decision rule; select qualified code and data rather than
claiming this demonstration is a scientific study. The parent/reason amendment API preserves changed decisions.
Reopen a retained protocol using `load_study_protocol` and its returned `protocol_id`; run results reopen through the
existing `get_backtest_results` service. Run provenance retains the exact study binding.

The next stages are chronological fitting and scoring, trial accounting and final-evaluation protection. A frozen
protocol prevents silent changes to the checked run choices; it does not itself test alpha or establish robustness.

When a custom strategy runs inside a core backtest, DEBUG plus `log_cycle_details=True` exposes its admitted numeric
`StrategyDiagnostic` values with cycle identity, even when it proposes no orders. These are supplied measurements,
not inferred explanations. See the [core runtime narrative](../../trader/docs/backtesting.md#follow-a-backtest-while-it-runs).
Revision admission, canonical execution, reuse and reopen now have the
[research lifecycle narrative](experiments.md#runtime-research-narrative). Managed workers now emit
[host lifecycle and waiting events](experiments.md#managed-worker-runtime-narrative). Watch for `worker.ready`, then
`worker.awaiting_reply` during a long callback, and finally completion or a classified terminal failure. A waiting
event means the process is still present; it does not prove useful progress. DEBUG adds individual call events.
The operation and attempt IDs let you follow the same worker through cancellation and timeout. Raw strategy prints
and exception prose are deliberately absent; use admitted numeric diagnostics for researcher-supplied measurements.

### Read the data readiness narrative

Before interpreting a research result, follow `research.data.inventory.coverage` and `data.quality.coverage`:
which dataset/window was inspected, how many rows exist, and whether coverage is complete. If loading is authorized,
`research.data.load.provider_started` precedes the request and a fresh coverage check follows its return. Treat
`complete=false` as an input limitation even when loading itself succeeded. A repeated journaled operation can
report `research.data.load.reused` without another provider call.

For session-aware descriptive work, the retained grid and equity-quality events identify missing/partial intervals,
stale decision windows and excluded samples. Reopen their retained reports for the actual observations and reasons;
logs are a runtime guide, not scientific acceptance. See [data diagnostics](data.md#observe-readiness-loading-and-exclusions).
The executable walkthrough of these outcomes is `tests/trader_research/data/test_research_data_diagnostics.py`.


For custom risk code that needs completed-order history, override `RiskManager.history_requirements()` and return
a tuple of `trader.risk.history.HistoryRequirement` values. Read the selected immutable summaries through
`context.history.terminal` and unresolved orders through `context.history.active`. The host supplies coverage and
decision time; do not fetch history from SQL or retain an unbounded private order list. A manager with a nonzero
requirement cannot run with an ordinary empty `RiskContext`; supplied behavior cases must include a matching history
view. See the [core history example](../../trader/docs/strategy_and_risk.md#bounded-risk-history-values). Re-capture the runtime
environment and readmit bundled code after updating Trader.

Standard risk admission smoke checks now supply a fresh-run history with the manager's declarations. Representative
behavior cases still need explicit matching history when the manager requires it. During replay, `BacktestRunner`
updates the real history and the managed adapter sends only the manager's declared terminal subset plus active orders.
The isolated admission path is verified by `tests/trader_research/experiments/test_managed_risk_history_linux.py`.

### Run the authoring journey with deferred evidence

With the same `TRADER_RESEARCH_DSN` and Linux/Bubblewrap dependencies as the authoring tutorial, add `--buffered`.
The following commands are exercised by the real managed Python/PostgreSQL journey test. The input remains synthetic;
this proves authoring, execution and retained evidence rather than scientific E1 efficacy.

<!-- verified: integration:postgres tests/cross_package/workflows/test_python_research_journey_postgres.py -->
```bash
uv run python examples/python_research_journey.py --buffered --log-format json --output python-journey.json
uv run python examples/python_research_journey.py --reopen python-journey.json --log-format json
```

During replay, `computed_cycles` can reach `total` before `committed_sequence` catches `accepted_sequence`.
`phase=draining` makes that wait explicit. Each returned result includes a `completion` receipt; the second command
verifies that exact receipt against core PostgreSQL in a fresh process and reopens the same canonical artifact.
`backtest.completed` confirms core evidence, while `research.run_persisted` confirms the additional artifact save.
A publication failure produces no saved-result claim and does not authorize an automatic strategy rerun.


### Choose and observe account admission policy

A signal is not enough to define an experiment: you must decide what money the strategy may commit while earlier
orders are still pending. The editable [account-policy journey](../../../examples/research_account_policy_journey.py)
answers that question using the same public author → validate → execute → reopen services as your own Python research.
Its [strategy](../../../examples/research_account_policy/strategy.py) proposes two one-share buys once per fresh run;
its [risk rule](../../../examples/research_account_policy/risk.py) caps individual quantities. Host account admission
then decides whether both proposals can coexist. These files are researcher-owned code, not replacement infrastructure.

From the repository root, with `TRADER_RESEARCH_DSN` and the documented Linux/Bubblewrap dependencies configured:

<!-- verified: integration:postgres tests/cross_package/workflows/test_account_policy_journey_postgres.py -->
```bash
uv run python -m examples.research_account_policy_journey --output account-policy-journey.json --log-format json --log-level DEBUG
uv run python -m examples.research_account_policy_journey --reopen account-policy-journey.json --log-format json
```

The example admits actual managed strategy and risk revisions, retains synthetic prices, creates and validates each
policy-specific experiment, then executes four fresh trials. All start with cash150; known decision price100 reserves
101 per buy including fee1. Orders wait two minutes, spanning an intervening decision, and the actual open is103.

| Trial | Policy | Outcome you should inspect |
| --- | --- | --- |
| funded | `capital="funded"` | One buy reserves101; its competitor is rejected. Fill103 plus fee1 leaves cash46. |
| credit | `capital="credit", credit_limit=60` | Capacity210 admits both pending buys. Two fills costing208 leave cash−58. |
| credit_fee_gap | `capital="credit", credit_limit=57` | Both proposals initially fit; actual delayed prices plus fees cost208, exceeding207. The second fill is rejected, leaving one share and cash46. |
| funded_repeat | Same funded specification, fresh run | One fill again proves the stateful strategy resets between trials. |

Standard `decision.completed` logs count proposal rejections; `execution.rejected` logs the delayed-fill rejection
and `insufficient_cash`. The stdout summary and receipt show each selected policy, actual cash and rejection reasons,
explicitly distinguishing `proposal_admission` from `delayed_fill`. DEBUG also exposes the intervening no-order decisions. Inspect individual `risk_decisions`, proposal/reservation
evidence, actual fills and `runs.config_snapshot.account_admission` in the retained schema for the full explanation.
The second command reloads passed specification validation, exact policy, result hash and committed completion receipt
without executing strategy code again. The example retains its isolated schema so you can inspect these records.

Change the top-level `reservation_policy` passed to `create_backtest_specification` to construct a new immutable
experiment. Revalidate it: a changed policy cannot reuse the old specification ID or validation. Do not put policy
inside general `assumptions`. See the [complete input contract](usage.md#retained-account-admission-policy).

For E1–E2 this separates signal quality from the cash assumptions needed to trade it. E4–E8 reuse the same shared
commitments when multiple assets compete; descriptive E3 does not need orders. Credit here is an admission allowance,
not an interest model. This tiny engineered example demonstrates account behavior and reproducibility, not scientific
robustness, profitable alpha, real-data readiness or conditional-short research support.


The [integrated research release qualification](../../trader/docs/testing.md#integrated-research-release-qualification) follows this public journey with actual PostgreSQL and isolated Python workers in human/JSON logging modes. It checks policy retention, complete durable publication and fresh-process inspection. Separate synthetic scale workloads compare runtime economics with the original implementation; their timing cannot substitute for the scientific hypothesis, robustness and acceptance work in an E1 study. The [indicative integrated results](../../trader/docs/testing.md#indicative-integrated-development-evidence) show about 40% lower full runtime for the synthetic admitted-Python workload, with exact compared economics. This is development evidence; full release qualification is deferred.

## Investigate relative-price correction

The [pairs notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/pairs_research.ipynb)
starts with six declared same-sector pairs and asks whether their relative-price departures predict correction.
It presents relationship diagnostics, forward response measurements and funded trading accounts in that order.
This is an exploratory revision on an already-inspected period; the notebook identifies that limitation before
showing results. No displayed winner is a confirmed strategy.

### Inspect the relationships

Trader loads the retained snapshot. `price_panel` keeps one row per exchange session: completed 11:29 closes are
available at the 11:30 decision, and 11:31 opens supply delayed execution references. Missing observations remain
in place. The notebook plots each pair's price histories and monthly hedge estimates, including pairs without a
complete formation window.

`fit_pair` estimates log-price intercept and hedge from exactly 126 preceding sessions. Its audit separates
unavailable windows from estimated fits and retains every failed rule. A **usable fit** has finite nondegenerate
estimates and a positive hedge in [0.2, 5]. The **original screen** also requires the existing adjusted cointegration
cutoff, stable daily AR estimate and validation checks. The two policies therefore compare the complete statistical
admission rule. A change in their outcomes cannot be attributed solely to the cointegration p-value.

### Measure correction without statistical admission

`pair_observations` freezes the origin's fitted coefficients and measures spread changes after one, three and five
exchange sessions. A later monthly refit cannot redefine either endpoint. Positive signed spread response means
movement in the original mean-reverting direction; distance reduction measures whether the absolute departure
actually shrank. Reporting both exposes overshoots.

The same row retains a fixed-share delayed-open return when the hedge is usable. A unit of initial gross exposure
has weights proportional to `(1, -hedge)`, with direction opposite the original z-score. Entry shares stay fixed to
the horizon. The cost scenario charges both entry and exit notionals plus borrowing on initial short notional over
elapsed calendar days. It is an event-response estimate; actual accounts below calculate daily resizing and realised
borrow charges. Missing endpoints, unusable hedges and horizons beyond the period retain explicit exclusion rows.

The notebook plots responses against fixed initial z-score bins and horizon. It reports counts for every pair,
including unassessed groups. Descriptive 90% intervals use 300 ten-session calendar-block resamples, with common
weights for all pairs on a date. Groups below 20 distinct dates have point estimates without intervals. These
intervals condition on fitted models and do not account for selection across pairs, horizons or bins.

### Compare costed trading policies

Each admission rule drives equal-gross and equal-risk shared accounts. The entry and exit rules remain fixed:
enter at `2 <= |z| < 4`; exit at `|z| < 0.5`, `|z| >= 4`, or five elapsed sessions. Daily sampling can miss an
intraday crossing, and missing common decision bars can delay an exit. Entry coefficients remain frozen.
Up to five pairs are admitted in declared candidate order. Overlapping legs net before common name and sector limits.

Standalone usable-fit accounts show the same rule on each declared pair using pair-specific execution coverage.
Their returns are not additive shared-account attribution: capital allocation, netting and eligible dates differ.
All accounts retain actual fees, slippage, borrowing and terminal liquidation through `account_support.run_account`
and core `BacktestRunner`. A rejected order or failed cycle fails the comparison. The existing
[holdings-to-orders excerpt](#hold-forecasts-fixed-while-comparing-allocators) explains the shared account adapter.

The JSON export keeps formation, exclusions, forward labels, interval summaries, both signal streams, pair-specific
coverage and all account results. The response table is never supplied to the strategy; only causal target weights
reach execution. The two pairs notebook test modules cover causal fits, frozen labels, independent share/cost
arithmetic, missing sessions, summary counts and real long/short execution. Raw prices, retrospective membership,
assumed borrowing and repeated inspection continue to limit the research conclusion.

## Rank an equity cohort by momentum

The [cross-sectional momentum notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/cross_sectional_momentum_research.ipynb)
ranks the retained22-stock cohort using20-session price returns ending one session before each weekly decision.
A60-session alternative is retained alongside it. The top third receives capped inverse-volatility weights;
equal-weight and inverse-volatility full-cohort portfolios supply comparisons on the same eligible dates.
Every account targets45% invested equity, allowing independent orders to be funded before sale proceeds arrive.

Volatility uses at least50 observed one-session returns inside a fixed preceding60-session window. This disclosed
coverage revision was made before account performance: the strict60 rule excluded every intended week. Missing
prices invalidate adjacent returns and never extend the window. The notebook retains the failed strict run,
per-week exclusions, ranks, forward weekly labels, sector target exposures and actual account results.

Rank labels end at the next intended weekly delayed open; accounts retain holdings when that rebalance is skipped.
The notebook now matches actual fills into FIFO purchase/sale lots. It allocates entry and exit fees and slippage
proportionally for partial sales, groups net profit by stock, sector and exchange-session holding period, and requires
the resulting profit to reconcile to final account equity. Stock contribution differences against equal weight sum
to the excess account return. These are arithmetic contributions; they do not isolate a causal momentum effect.

A separate diagnostic compares equal-weight selected and unselected forward returns on complete-cohort weeks.
Its seeded 90% interval resamples four-week blocks of the intended calendar, retaining missing weeks and pairing both
groups within every draw. This explains uncertainty in weekly selection outcomes alongside actual account performance.
The data are raw-price and present-selected; total-return qualification, point-in-time membership and broader robustness
remain necessary before generalising. The executed repository notebook contains the tables, charts and interpretation.
`tests/cross_package/documentation/test_momentum_attribution_notebook.py` checks partial-lot accounting, reconciliation
failures, session counting, complete-cohort exclusions and calendar-block resampling.
`tests/cross_package/documentation/test_cross_sectional_momentum_notebook.py` verifies the skip interval, future-data
independence, shared exclusions, capped targets and actual long-only execution with terminal liquidation.

## Hold forecasts fixed while comparing allocators

The [fixed-forecast allocation notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/fixed_forecast_allocation_research.ipynb)
reads the factor study's exported JSON. Set `TRADER_FACTOR_RESULT_PATH` to that file when using a different retained
result. It checks scoring dates, records a content identity, and extracts only decision time, symbol, forecast and
market beta. Future return labels never enter the allocation function.

Each common date receives a Ledoit–Wolf covariance estimate from at least 60 jointly observed returns within the
preceding 126 sessions. Risk aversion is calibrated once from development forecasts and variances. Three policies
share sector neutrality, beta limits, gross and name caps: projection of forecast-proportional targets, mean–variance,
and mean–variance with trade and borrowing costs. The cost-aware policy receives actual marked pretrade holdings
from the account, so estimated turnover includes price drift and previously executed orders.

The shared [`TargetPortfolio.evaluate`](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/account_support.py)
calculates pretrade weights from actual shares and current prices:

<!-- verified: source-excerpt ../../../notebooks/research/account_support.py -->
```python
        pretrade = held * marks / equity
        weights = np.asarray(self.targets[context.as_of_ts], dtype=float)
        if self.allocator is not None:
            weights = self.allocator(context.as_of_ts, pretrade.copy())
        if weights.shape != marks.shape or not np.isfinite(weights).all():
            raise ValueError("Invalid target weights.")
        delta = equity * weights / marks - held
```

The callback sees a copy of those weights and returns a target vector in the same symbol order. Dividing target
notional by current marks produces desired shares; subtracting held shares produces candidate orders. This makes
transaction-cost estimates depend on actual holdings. Trader then applies risk admission, delayed fills and costs.

The notebook's `allocate_forecast` function returns weights and solver evidence. `account_support.run_account`
passes those targets through the portable strategy contract and core backtester. Failed optimisation, constraint
violations or rejected orders stop the comparison. The account chart includes fees, slippage, elapsed-time borrow
charges and terminal liquidation. Its JSON retains the common input identity, risk inputs, allocation diagnostics,
account evidence and an explicit exploratory conclusion.

Forecast size determines exposure in the optimised policies. Compare turnover and gross exposure alongside return;
a low-risk cash allocation does not establish forecasting skill. The dataset uses raw prices and an inspected period.
`tests/cross_package/documentation/test_fixed_forecast_allocation_notebook.py` checks an analytic two-stock solution,
the cost no-trade region, actual drifted holdings and independence from future labels and prices.

## Assess predictive decay before modelling dynamic allocation

The [signal-decay notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/signal_decay_research.ipynb)
consumes the retained factor result and completed fixed-forecast allocation result. Set `TRADER_FACTOR_RESULT_PATH`
and `TRADER_STATIC_ALLOCATION_RESULT` to those explicit JSON files. It verifies their shared source and forecast
variant before loading prices through Trader.

The first calculation estimates how today's score relates to the next consecutive session's score. A high AR
coefficient describes signal persistence. The second calculation asks whether the original score predicts residual
returns during the first, third and fifth future sessions. Those labels use exposures frozen at the original decision;
they measure separate one-session returns, and every label must mature before the development cutoff.

The notebook displays each predictive slope with a 90% five-session date-block bootstrap interval. Stocks on the same
date receive the same resampling weight. The declared gate needs sufficient dates, positive lower bounds at horizons
one and three, and a smaller third-session effect. It emits named rejection reasons when these conditions fail.
The inference conditions on the original fitted states and cohort; it does not repeat upstream model selection.

A no-go leaves dynamic allocation unstarted. A passing gate permits review of a three-decision controller and its
five-decision alternative. `tests/cross_package/documentation/test_signal_decay_notebook.py` checks both outcomes,
proves that signal persistence alone cannot pass, and verifies incremental labels and development-cutoff isolation.
The notebook exports the estimates, input identities and decision so the reason for stopping can be inspected.

## Retain and review an original component rule

Suppose you want to allocate equally to at most two positive scores, cap each at 40%, and leave excess cash.
This is an original operator rule: no paper, implementation, historical dataset or backtest is needed to describe
its meaning. First declare its input/output and origins. The small example uses an in-memory store to teach the
service contract; durable applications inject the installed Postgres adapter instead.

This example is checked by `tests/cross_package/documentation/test_package_documentation.py`.

<!-- verified: doctest -->
```pycon
>>> from trader_research.foundation import ArtifactReference
>>> from trader_research.foundation.artifacts import InMemoryResearchArtifactStore
>>> from trader_research.methodology import ComponentServices
>>> service = ComponentServices(InMemoryResearchArtifactStore(), requested_by="researcher", scope_id="example", actor="methods")
>>> material = ("operation", "parameters", "input_contract", "output_contract", "numeric_policy", "missing_policy", "children")
>>> proposal = service.define({
...     "name": "Capped positive allocation", "purpose": "Equal positive positions with residual cash",
...     "kind": "allocation", "operation": "capped_positive",
...     "parameters": {"sizing": "equal", "max_positions": 2, "cap": "0.4", "redistribute": False},
...     "input_contract": {"kind": "signed_score_snapshot", "universe": ["XLE", "XLP", "XLU"],
...                        "horizon_sessions": 21, "clock": "completed_session_close", "history_sessions": 0},
...     "output_contract": {"kind": "target_weights", "units": "fraction"},
...     "field_origins": {key: {"origin": "operator_specified", "reference": "Original public research brief"} for key in material},
... })
>>> proposal.ok
True
>>> definition_ref = ArtifactReference(**proposal.artifacts["definition"])
>>> validation = service.validate(definition_ref)
>>> validation.ok
True
>>> report_ref = ArtifactReference(**validation.artifacts["formal_report"])
>>> brief = service.get_brief(definition_ref, report_ref)
>>> brief.data["operation_meaning"]["tie_handling"]
'Break equal-score selection ties by ascending security identifier; this does not change the scores.'
>>> case = brief.data["reference_cases"]["cases"][0]
>>> case["expected"]["weights"]
{'XLE': '0.400000000000', 'XLP': '0.000000000000', 'XLU': '0.400000000000'}
>>> case["expected"]["cash"], brief.data["authoring_allowed"]
('0.200000000000', False)
```

The reference case supplied signed scores 0.2, -0.6 and 0.4. The independent oracle selected the two positive scores,
computed 50% equal weights, capped each at 40%, and retained 20% cash. It also generated tied, no-positive,
one-positive, missing and full-investment constraint cases. None of these synthetic cases establishes expected
profit. The next human decision is whether the exact declared meaning is what was intended. Code authoring and
adoption require their own exact receipts; this service deliberately cannot turn its mathematical check into one.
Read the brief's calculation and tie explanation alongside the exact definition and cases. They describe the selected
operation even when a transport shows only a few examples; an all-tied example alone does not describe partial ties.

## Start an investigation with an idea

The continuing conversation stores the researcher's public intent before an implementation exists. This example
uses the real deterministic service and an in-memory adapter. Its resolver deliberately allows only idea-only context;
a deployed resolver must read canonical artifacts and check their scope and payload digest. The example does not
simulate a model response or launch research. It is checked by
`tests/cross_package/documentation/test_package_documentation.py`.

<!-- verified: doctest -->
```pycon
>>> from trader_research.governance.agentic import ConversationService, PublicIntent, TurnCommand
>>> from trader_research.infrastructure.conversations import InMemoryConversationStore
>>> def idea_context_only(context):
...     if context.selected_ref is not None or context.evidence_refs:
...         raise ValueError("This example has no canonical artifact resolver")
>>> conversation_service = ConversationService(InMemoryConversationStore(), scope_id="example", requested_by="researcher", validate_context=idea_context_only)
>>> idea = TurnCommand(operation_key="first-idea", expected_revision=0, intent=PublicIntent.PROPOSE, text="Combine momentum and reversal, then cap each allocation.")
>>> investigation, first_receipt = conversation_service.start(idea)
>>> investigation.context.selected_ref is None, investigation.attempts
(True, ())
>>> first_receipt.disposition, investigation.revision
('ready', 1)
>>> recovered, retry_receipt = conversation_service.start(idea)
>>> retry_receipt == first_receipt, len(recovered.turns)
(True, 1)
>>> explanation = TurnCommand(operation_key="explain-idea", expected_revision=1, intent=PublicIntent.EXPLAIN, text="What have we established so far?")
>>> explanation_receipt = conversation_service.submit(investigation.conversation_id, explanation)
>>> explanation_receipt.disposition
'snapshot'
>>> page = conversation_service.history(investigation.conversation_id, limit=2)
>>> page[-1].snapshot.revision, page[-1].snapshot.active_attempt_id
(1, None)
```

The first acknowledgement means that the proposal is retained and ready for the Coordinator to interpret. It does not
mean a signal exists or a method has been accepted. The explanation carries the revision it observed. Later agent
integration must provide a real public response to that exact basis. A changed command using `first-idea` conflicts;
a new command using revision zero also conflicts because the conversation has advanced. A fresh Postgres service can
recover the same history and receipts after a restart, while this in-memory learning adapter cannot survive a process exit.

## Make an explicit human authoring decision

The following synthetic operator example accepts a capped allocator's meaning and grants at most two source-checking
attempts. It exercises the actual domain services, without a model or worker. A deployed application supplies the
human identity and scope from authentication, not text submitted by the user or an agent. This example is checked by
`tests/cross_package/documentation/test_package_documentation.py`.

<!-- verified: doctest -->
```pycon
>>> from trader.runtime.operator_control import is_human_operator_principal
>>> from trader_research.foundation import ArtifactReference, InMemoryResearchArtifactStore
>>> from trader_research.methodology import ComponentServices
>>> from trader_research.governance import AuthoringBudget, ComponentDecisionCommand, ComponentDecisionService
>>> from trader_research.infrastructure.component_decisions import InMemoryComponentDecisionStore
>>> from trader_research.infrastructure import CanonicalComponentEvidence
>>> artifacts = InMemoryResearchArtifactStore()
>>> owner, scope = "human:tutorial-operator", "synthetic-tutorial"
>>> methods = ComponentServices(artifacts, requested_by=owner, scope_id=scope, actor="quantitative_methods")
>>> material = ("operation", "parameters", "input_contract", "output_contract", "numeric_policy", "missing_policy", "children")
>>> proposed = methods.define({
...     "name": "Capped allocation", "purpose": "Equal positive positions with residual cash",
...     "kind": "allocation", "operation": "capped_positive",
...     "parameters": {"sizing": "equal", "max_positions": 2, "cap": "0.4", "redistribute": False},
...     "input_contract": {"kind": "signed_score_snapshot", "universe": ["XLE", "XLP", "XLU"],
...                        "horizon_sessions": 21, "clock": "completed_session_close", "history_sessions": 0},
...     "output_contract": {"kind": "target_weights", "units": "fraction"},
...     "field_origins": {key: {"origin": "operator_specified", "reference": "Synthetic tutorial brief"} for key in material},
... })
>>> definition_ref = ArtifactReference(**proposed.artifacts["definition"])
>>> formal_ref = ArtifactReference(**methods.validate(definition_ref).artifacts["formal_report"])
>>> evidence = CanonicalComponentEvidence(artifacts, requested_by=owner, scope_id=scope, actor=owner)
>>> decisions = ComponentDecisionService(InMemoryComponentDecisionStore(), artifacts, requested_by=owner,
...     scope_id=scope, actor=owner, evidence=evidence, is_human=is_human_operator_principal)
>>> state = decisions.create(definition_ref)
>>> acceptance = decisions.decide(state.working_id, ComponentDecisionCommand(
...     operation_key="accept-meaning", expected_revision=0, action="accept_meaning",
...     definition_ref=definition_ref, formal_report_ref=formal_ref,
...     rationale="Synthetic operator: the exact capped allocation rule expresses the intended meaning."))
>>> authorization = decisions.decide(state.working_id, ComponentDecisionCommand(
...     operation_key="authorize-source-checks", expected_revision=1, action="authorize_work",
...     definition_ref=definition_ref, budget=AuthoringBudget(max_attempts=2, max_wall_time_seconds=120),
...     rationale="Synthetic operator: run at most two bounded source checks against these exact cases."))
>>> acceptance.command.action, authorization.command.action
('accept_meaning', 'authorize_work')
>>> reopened = decisions.read(state.working_id)
>>> reopened.revision, reopened.attempts, reopened.adoption_receipt_id
(2, (), None)
>>> decisions.get_authoring_authority(state.working_id, authorization.receipt_id).pins == acceptance.pins
True
```

The two acknowledgements establish different facts: the exact rule is accepted, and finite authoring work is allowed.
There is still no implementation, technical result or adoption. The actual managed authoring path next reserves budget
and checks complete outputs against the retained independent cases. After it succeeds, the human can separately adopt
the exact implementation/report. Changing the definition before that decision clears applicability of the prior
acceptance; the old result remains inspectable with its original meaning.

## Check authored allocation code against the accepted rule

The self-contained example repeats the explicit synthetic human decisions above, then submits code. Its factory uses the maintained
allocator, but the checker uses Methodology's independently calculated cases. A generated implementation would enter
the same service with its own source bundle. The bundle pins all modules, the current environment and seeds; code
executes only in the Linux managed worker. This example requires Bubblewrap and is checked by
`tests/cross_package/documentation/test_package_documentation.py::test_doctest_examples_execute`.

<!-- verified: doctest -->
```pycon
>>> from trader.runtime.operator_control import is_human_operator_principal
>>> from trader_research.foundation import ArtifactReference, InMemoryResearchArtifactStore
>>> from trader_research.methodology import ComponentServices
>>> from trader_research.governance import AuthoringBudget, ComponentDecisionCommand, ComponentDecisionService
>>> from trader_research.infrastructure.component_decisions import InMemoryComponentDecisionStore
>>> from trader_research.infrastructure import CanonicalComponentEvidence
>>> artifacts = InMemoryResearchArtifactStore()
>>> owner, scope = "human:tutorial-operator", "synthetic-tutorial"
>>> methods = ComponentServices(artifacts, requested_by=owner, scope_id=scope, actor="quantitative_methods")
>>> material = ("operation", "parameters", "input_contract", "output_contract", "numeric_policy", "missing_policy", "children")
>>> proposed = methods.define({
...     "name": "Capped allocation", "purpose": "Equal positive positions with residual cash",
...     "kind": "allocation", "operation": "capped_positive",
...     "parameters": {"sizing": "equal", "max_positions": 2, "cap": "0.4", "redistribute": False},
...     "input_contract": {"kind": "signed_score_snapshot", "universe": ["XLE", "XLP", "XLU"],
...                        "horizon_sessions": 21, "clock": "completed_session_close", "history_sessions": 0},
...     "output_contract": {"kind": "target_weights", "units": "fraction"},
...     "field_origins": {key: {"origin": "operator_specified", "reference": "Synthetic tutorial brief"} for key in material},
... })
>>> definition_ref = ArtifactReference(**proposed.artifacts["definition"])
>>> formal_ref = ArtifactReference(**methods.validate(definition_ref).artifacts["formal_report"])
>>> evidence = CanonicalComponentEvidence(artifacts, requested_by=owner, scope_id=scope, actor=owner)
>>> decisions = ComponentDecisionService(InMemoryComponentDecisionStore(), artifacts, requested_by=owner,
...     scope_id=scope, actor=owner, evidence=evidence, is_human=is_human_operator_principal)
>>> state = decisions.create(definition_ref)
>>> acceptance = decisions.decide(state.working_id, ComponentDecisionCommand(
...     operation_key="accept-meaning", expected_revision=0, action="accept_meaning",
...     definition_ref=definition_ref, formal_report_ref=formal_ref,
...     rationale="Synthetic operator: the exact capped allocation rule expresses the intended meaning."))
>>> authorization = decisions.decide(state.working_id, ComponentDecisionCommand(
...     operation_key="authorize-source-checks", expected_revision=1, action="authorize_work",
...     definition_ref=definition_ref, budget=AuthoringBudget(max_attempts=2, max_wall_time_seconds=120),
...     rationale="Synthetic operator: run at most two bounded source checks against these exact cases."))
>>> acceptance.command.action, authorization.command.action
('accept_meaning', 'authorize_work')
>>> reopened = decisions.read(state.working_id)
>>> reopened.revision, reopened.attempts, reopened.adoption_receipt_id
(2, (), None)
>>> decisions.get_authoring_authority(state.working_id, authorization.receipt_id).pins == acceptance.pins
True
>>> from trader_research.experiments import PythonSourceBundle, capture_python_environment, submit_python_revision
>>> component_source = '''from decimal import Decimal
... from trader_standard.strategies import CappedAllocationPolicy
... def build_component(parameters):
...     return CappedAllocationPolicy(max_positions=parameters["max_positions"],
...         cap=Decimal(parameters["cap"]), sizing=parameters["sizing"],
...         redistribute=parameters["redistribute"])
... '''
>>> component_bundle = PythonSourceBundle({"allocator": component_source}, "allocator", capture_python_environment(), {})
>>> executor = ComponentDecisionService(decisions.store, artifacts, requested_by=owner, scope_id=scope,
...     actor="strategy_engineering", evidence=evidence, is_human=is_human_operator_principal)
>>> checked = submit_python_revision(name="Capped allocation", version="1", implementation_kind="allocation",
...     bundle=component_bundle, factory_name="build_component", artifact_store=artifacts,
...     component_authority=executor, definition_ref=definition_ref, formal_report_ref=formal_ref,
...     working_id=state.working_id, expected_revision=2, operation_key="check-source-1",
...     authorization_receipt_id=authorization.receipt_id, timeout_seconds=120,
...     resource_bounds={"wall_time_seconds": 60, "request_timeout_seconds": 30, "cpu_seconds": 60})
>>> checked.ok, checked.data["implementation_validation_report"]["status"]
(True, 'passed')
>>> technical = checked.data["implementation_validation_report"]["fixture"]
>>> all(case["status"] == "passed" for case in technical["case_results"])
True
>>> after_check = decisions.read(state.working_id)
>>> after_check.attempts[0].status, after_check.adoption_receipt_id
('completed', None)
```

The passed report means this exact code produced every expected complete allocation and rejected the required bad
inputs within the authorized budget. The working item still has no adoption receipt. Human adoption uses the exact
implementation and report references in `checked.artifacts`; a model cannot perform that decision on the user's behalf.
If a candidate instead redistributes capped cash into a 50/50 book, this check retains a blocked report. Repairing it
uses a new operation key and revision, with the failed implementation's exact reference as predecessor; the independent
case set stays fixed. An interrupted or replayed attempt never silently runs a second copy.

## Start from an idea without a placeholder strategy

A component-authoring session can precede any signal or allocation implementation. This example constructs and
round-trips that contract only; its illustrative program/catalogue identities do not admit a runtime or manufacture
human acceptance. A real caller supplies the actual pinned runtime identities and explicit bounded authority.

<!-- verified: doctest -->
```pycon
>>> from trader_research.governance import AgentBudget, ResearchSession
>>> idea = ResearchSession(
...     session_id="tutorial-component-idea", purpose="component_authoring",
...     objective="Define a momentum and reversal composite.",
...     success_definition="Return explicit meaning and unanswered material questions.",
...     operator_id="human:tutorial", approval_policy={"component_definition_work": "approved"},
...     scope_envelope={}, implementation_specification=None, implementation_ref=None,
...     python_quality_guide="src/trader_research/coding/component_authoring.md", model_profile_id="illustrative-profile",
...     agent_program_ids=("illustrative-coordinator", "illustrative-methods"),
...     tool_catalog_id="illustrative-catalogue", budget=AgentBudget(4, 8, 4000, 120, 2, 1, 1),
... )
>>> idea.to_dict()["schema_version"], idea.purpose
('2', 'component_authoring')
>>> ResearchSession.from_dict(idea.to_dict()) == idea
True
>>> idea.implementation_specification is None and idea.implementation_ref is None and idea.scope_envelope == {}
True
```

Methods can now receive a bounded idea-only session without inheriting a strategy or dataset. Engineering later receives
an exact accepted component definition and work grant through its separate invocation contract. A strategy-research
session still starts from one actual implementation input; the purpose discriminant prevents those entry requirements
being mixed or silently relaxed.
