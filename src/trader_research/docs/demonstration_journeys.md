# Research demonstration journeys

This page maps the illustrative E1–E8 research examples and the E9 validation demonstration. The labels identify
examples of platform capability. Product status and scientific qualification are recorded separately. A reader
should be able to answer five questions before implementing an experiment:

1. What question is the demonstration asking?
2. Which inputs, execution rules, and evidence does Trader own?
3. Which strategy, estimator, allocator, or interpretation must the researcher write?
4. Which retained artefacts prove that the declared run occurred?
5. Which scientific claim is still unsupported?

The examples therefore teach the boundary between a reproducible engineering run and a research conclusion. Current
availability is authoritative in [Product State](https://app.notion.com/p/3d0e5fade831812ab92cf6bfa1675418); this page explains how to use the
available pieces together.

## The common journey

Every demonstration follows the same evidence path. The researcher starts with a data question and a falsifiable
hypothesis, then supplies strategy and risk code (or a deliberately simple baseline). Trader retains the source and
its environment, validates representative behaviour in an isolated worker, freezes the implementation and data
references in specifications, and executes one canonical backtest. Comparison, robustness, Evaluation, and the final
human decision consume that retained run; they do not rewrite it.

```text
question + falsifier
  -> qualified data scope and timing
  -> researcher strategy / risk / feature code
  -> source + environment + behaviour-case admission
  -> immutable strategy, risk, and backtest specifications
  -> canonical backtest (orders, fills, positions, equity, evidence)
  -> fixed comparisons and declared challenges
  -> Evaluation + Adversarial reports
  -> human reject / refine / continue decision
```

The platform boundary is visible in the public execution service. It reloads the passed lineage before constructing
runtime objects, which prevents a caller from replacing the code or data after validation:

<!-- verified: source-excerpt ../experiments/backtests/execution.py -->
```python
@observed("research.execution")
def run_backtest_specification(
    *,
    event_store: EventStore,
    config: Config,
    backtest_specification_validation_ref: str,
    artifact_store: ResearchArtifactStore | None,
    prediction_deployment_reader: PredictionDeploymentReader | None = None,
    prediction_mapper_catalog: PredictionMapperCatalog | None = None,
```

`run_backtest_specification` resolves the passed specification and re-reads its strategy, risk, prediction, and Data
references before it calls the core runner. The resulting run retains summary, trades, equity, positions, risk
outcomes, assumptions, and provenance. A successful run proves that the declared simulation completed; it does not
prove that the hypothesis is true.

### 1. Qualify the information set

A study begins by retaining a source-aware dataset manifest and quality result. For equities, this includes security
identity, feed and adjustment policy, exchange-session mapping, corporate-action evidence, interval timing, coverage,
and the exact replay identity. A changed row, source substitution, or partial reload blocks the backtest rather than
silently changing the experiment.

The researcher still chooses the universe, dates, horizon, labels, estimator, and falsifier. A present-day cohort is a
conditional cohort unless point-in-time membership evidence is retained. Data availability is an input to a conclusion,
not a conclusion itself.

### 2. Author and admit code

Researcher code can remain ordinary Python. The public authoring journey stores the source bundle, entry module,
requirements, environment capture, parameters, and representative behaviour cases. A failed case is retained as a
failed revision; editing creates a new immutable revision. A passed validation reference is then used by strategy and
risk specifications.

<!-- verified: source-excerpt ../../../examples/python_research_journey.py -->
```python
entry = require(submit_revision(store, "strategy", 101, (ORDER,), parent), "implementation_validation_report")
no_entry = require(submit_revision(store, "strategy", 99, ()), "implementation_validation_report")
cap = require(submit_revision(store, "risk_manager", 2, ({**ORDER, "qty": 2},)), "implementation_validation_report")
```

The example deliberately keeps the incorrect revision and then records a corrected strategy plus two risk revisions.
That is the normal author–check–fix loop. Trader supplies the bounded context, worker isolation, output limits, and
validation evidence. The researcher owns the trading idea, features, model fitting, and risk rationale.

### 3. Freeze the experiment

Create and validate a strategy specification, risk-stack specification, and backtest specification. Pin the dataset
manifest and quality evidence, implementation validation references, initial account, costs, timing, and any supplied
forecast sequence. Freeze the comparison budget and protected evaluation period before looking at final results.

For a fixed forecast comparison, the same retained `SuppliedForecastSequence` can be replayed through different
allocation policies. This isolates allocation behaviour. For a signal comparison, hold the allocator and risk policy
fixed. The platform records rejected or infeasible decisions; it does not invent a position to make a run complete.

### 4. Execute, inspect, and reopen

The backtest loads the bounded historical window once, schedules only information available at each decision time, and
runs the canonical Strategy → StrategyHost → risk → deterministic broker → portfolio path. It persists orders, fills,
positions, equity, metrics, cycle evidence, and completion metadata. Buffered evidence may drain after computed cycles,
but the completion receipt is not returned until the required evidence is durable.

The retained receipt can be reopened in a fresh process. Reopening revalidates the exact run identity and completion
record without executing the strategy again. The receipt is evidence of reproducibility, not a replacement for the
artifact store or a license to claim a scientific result.

### 5. Challenge and decide

A comparison must declare its scope, null, chronology, costs, timing, and primary statistic. Robustness work should
vary assumptions that could change the claim: execution delay, costs, parameters, concentration, estimation, or data
coverage. Evaluation asks whether the evidence supports the stated question; Adversarial review asks what could weaken
it. A missing review is a blocker or an explicit `not_assessed` state, never an implicit pass.

A human decision records the exact run and review references and may reject, refine, or continue. The decision is the
end of a demonstrated research journey; it does not authorize live trading by itself.

## E9 — Protocol-driven validation

E9 answers the platform question that sits around the substantive research examples: can one approved research
protocol turn a supplied strategy, data scope, and research question into a reproducible validation campaign? The
protocol compiler is responsible for expanding the declaration into a baseline, walk-forward folds, robustness
variants, protected holdout, and review artifacts. Each child run keeps its parent protocol digest and trial identity,
so a reviewer can inspect how the campaign was assembled and which evidence belongs to each stage.

The researcher supplies the hypothesis, falsifier, strategy and risk implementations, tunable dimensions, fold policy,
robustness attacks, costs, and acceptance rules. Trader supplies the immutable protocol, child specifications, bounded
execution, trial lineage, holdout protection, artifact persistence, and Evaluation/Adversarial review boundaries.

The current implementation covers immutable protocol and governance records, baseline execution, parameter
optimisation, sealed holdout execution, and optimisation-specific variant/audit records. General walk-forward plan
compilation, stitched out-of-sample results, and broad robustness attacks remain implementation work. The E9 profile
records those availability limits beside the reusable validation capability and its evidence contract.

## E1–E8 research examples and E9 validation

The table is deliberately explicit about ownership. “Trader supplies” means an implemented, bounded platform contract;
“researcher implements” means work that remains specific to the hypothesis. “Evidence” names what a reviewer can
inspect. “Limit” is the reason the row must not be read as a qualified scientific result.

| Example | Demonstration question | Expected engineering result | Trader supplies | Researcher implements | Evidence to inspect | Current limit |
| --- | --- | --- | --- | --- | --- | --- |
| **E1 — Equity session momentum** | Can a session-time signal be defined without confusing paper association with executable return? | A retained label and delayed-execution replay with explicit timing and cost evidence. | Equity snapshots, exchange sessions, corporate-action inputs, executable label construction, delayed-fill replay, shared accounting, retained code and run identity. | Choose the literature rule, cohort, information cutoff, estimator, chronology, calibration, and robustness tests. | `examples/session_momentum_labels.py`; retained label series; strategy/risk validation; backtest orders, fills, and completion receipt. | The synthetic label example proves target construction only. Real-data estimator qualification, out-of-sample scoring, and funded robustness remain research work. |
| **E2 — Single-asset continuation** | Does a fixed directional rule persist after lagged volatility scaling and exposure-matched comparison? | A reproducible baseline/null comparison over the declared completed-bar window. | Completed-bar timing, per-symbol strategy context, risk and account accounting, fixed comparison/run evidence. | Define the continuation rule, volatility estimator, lag, passive null, exposure match, and decision rule. | A frozen protocol, strategy/risk revisions, baseline and null runs, daily equity and cost evidence. | The platform has the execution mechanics; no programme-compliant E2 conclusion is currently qualified. |
| **E3 — Conditional shock response** | What happens around a declared event window when the response is measured descriptively? | A descriptive event-window artifact with exclusions and an explicit no-trade boundary. | Session/calendar alignment, bounded event-window data, exclusions, descriptive result and evidence persistence. | Define the event, treatment window, control, outcome, exclusions, and interpretation; add a trading policy only as a separate extension. | Data quality report, event-study inputs, descriptive observations, explicit no-trade or policy boundary. | A descriptive response is not a tradable strategy and does not require invented forecasts. |
| **E4 — Portfolio of pairs** | Can a pair comparison preserve shared-account, overlapping-leg, and cost semantics? | A shared-account pair replay with net positions and retained basket/cost evidence. | Universe snapshots, multi-symbol context, shared portfolio, netted orders, fills, fees, and retained comparison scope. | Form pairs without look-ahead, estimate the spread/residual model, define entry/exit, borrow and financing assumptions, and challenge pair selection. | Pair formation revision, aligned data/action evidence, basket orders, net positions, borrow/cost assumptions, comparison report. | Historical borrow and fee evidence and scientific pair formation are not complete; short results remain conditional. |
| **E5 — Factor-residual statistical arbitrage** | Do market/sector residual forecasts produce an interpretable, constrained portfolio outcome? | A forecast-replay portfolio run whose constraints, order decisions, and review references can be reopened. | Point-in-time dataset identity, universe-level strategy context, supplied forecast replay, shared-account risk, constrained order execution, and durable evidence. | Fit residual models, choose factor specification, define forecast target, rebalance, constraints, falsifier, and robustness budget. | Frozen strategy/risk/backtest specs; forecast sequence; per-symbol signals; rebalance decisions; orders/fills/equity; Evaluation and Adversarial reports. | This is the primary substantive case, but the estimator, cohort qualification, scientific robustness, and conclusion are still to be produced. |
| **E6 — Portfolio allocation and estimation** | Holding forecasts constant, which allocator and cost policy is preferable? | Matched policy runs that consume one immutable forecast identity and expose infeasible decisions. | Immutable forecast replay, shared-account allocation path, cost/timing assumptions, matched comparison and reproducible run evidence. | Implement simple baseline, covariance/constraints, cost-aware variants, selection/holdout split, and interpretation. | Identical forecast identity across runs, allocator specs, rejected/infeasible orders, matched-account comparison, uncertainty report. | Fixed-forecast comparison infrastructure exists; fitted forecasts, covariance qualification, and scientific acceptance remain open. |
| **E7 — Cross-sectional momentum** | Does ranking a declared cohort produce a robust cross-sectional portfolio result? | A point-in-time cohort replay with rank, rebalance, fill, and review evidence. | Universe snapshot scheduling, ranking-capable strategy output, shared risk/account, weekly/delayed execution, and comparison evidence. | Define ranking features, rebalance cadence, cohort membership, turnover/cost model, null, and robustness tests. | Point-in-time universe evidence, rank observations, target/rebalance orders, fills, equity, and review reports. | No market-wide or survivor-free claim follows from the present selected cohort; the scientific producer remains to be written. |
| **E8 — Dynamic allocation with signal decay** | Does a signal-decay estimate justify changing allocation through time? | A matched static/dynamic comparison that preserves the shared forecast and decay diagnostics. | Reusable E5/E6 forecast and account evidence, time-aligned universe evaluation, policy comparison, and reproducible lineage. | Estimate decay, define dynamic policy, compare against static E6 using frozen forecasts, and set a decision rule. | Shared forecast identity, decay diagnostics, static/dynamic matched runs, sensitivity and review evidence. | E8 is gated on completed static E6 and decay evidence; the dynamic model is later research work. |
| **E9 — Protocol-driven validation** | Can a declared research protocol produce an inspectable baseline, WFO, robustness, holdout, and review campaign around one strategy? | A parent protocol plus immutable child specifications, runs, trial lineage, protected holdout, and review artifacts. | Protocol validation, child-run compilation, deterministic execution, trial budgets, holdout lock, artifact lineage, and review boundaries. | Supply the hypothesis, falsifier, strategy/risk code, data scope, fold and attack policy, costs, and acceptance rules. | Protocol digest; child specs and run IDs; fold/variant results; trial ledger; holdout receipt; robustness, Evaluation, and Adversarial reports. | Baseline, parameter optimisation, sealed holdout, and optimisation-specific audit are implemented. General WFO and broad robustness execution remain open. |

The rows intentionally distinguish platform readiness from scientific completion. The current data feasibility scope also
warns that the cohort is present-selected and conditional, not historical market-wide membership. Read the [data
qualification table](data.md#equity-feasibility-scope) before interpreting any result.

## What a completed demonstration can claim

A completed engineering demonstration can claim that a named source revision, bounded input identity, execution policy,
risk policy, and evidence chain were accepted and replayed. It can show exactly which orders were proposed, rejected,
filled, or prevented by capacity, and it can reproduce the retained result in a fresh process.

It cannot claim that the strategy has alpha, that a model is calibrated, that a selected cohort represents the market,
that costs or borrow are realistic, or that a backtest authorizes paper/live deployment. Those claims require the
researcher-owned study design, independent review, and explicit evidence listed in the profile.

## Related implementation sources

- [Research tutorial](tutorial.md) — runnable author–validate–run–reopen journey and managed Python prerequisites.
- [Experiments](experiments.md) — immutable specifications, forecast replay, comparisons, and review projection.
- [Data](data.md) — source identity, session semantics, quality, executable labels, and equity feasibility.
- [Review](review.md) — Evaluation, Adversarial, blocked outcomes, and human decisions.
- [Core backtesting](../../trader/docs/backtesting.md) — timing, scheduling, fills, account sharing, and persistence.
- [Product State](https://app.notion.com/p/3d0e5fade831812ab92cf6bfa1675418) — current qualification boundary and unresolved work.
