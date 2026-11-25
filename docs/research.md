# Research methods and examples

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Suppose two backtests traded the same securities over the same dates and earned different returns. Did one policy allocate capital better, or did it receive a better forecast? Trader can reopen the inputs, decisions and account history for each run. A researcher uses those records to decide which question the comparison can answer.

Start with the [offline research exercise](_packages/trader_research/tutorial.md#1-produce-a-transport-neutral-outcome). It uses Python to inspect a service result and its warnings. The exercise supplies an illustrative artifact reference. In an actual study, following a reference must recover the named record. Once you can make that distinction, you can [work through a fixed-forecast comparison](#compare-two-allocators-on-one-forecast) or [choose a study by its question](#e1e8-examples-and-e9-validation-boundary).

## The evidence path

First identify what produced the result. E3 exports event observations. E5 and E6 run Core accounts directly and export their decisions and results. The diagram follows a third route, a strategy submitted for governed execution. Each starts with a question and an observation that would count against it. The researcher chooses the universe, estimator, parameters, null hypothesis and budget for challenging the result. Trader records the information available to the strategy and the execution rules that turn decisions into account outcomes. For example, a dataset manifest identifies the securities and observations used. Its calendar, coverage, corporate-action treatment and cutoff establish which observations were available at a decision time. A cohort selected today cannot establish which securities qualified historically. [Data qualifications](_packages/trader_research/data.md)

When a study introduces a calculation, a method contract defines its inputs, outputs, parameter bounds, warm-up behaviour and invariants. Representative fixtures test those promises. Citations establish where the method came from. Before the experiment can use supplied strategy or risk code, each implementation must independently pass admission at its exact revision. The diagram follows a Python implementation through admission, execution and review. A failed revision retains its diagnostics. A correction gets a new identity. [Methodology](_packages/trader_research/methodology.md) · [Research architecture](_packages/trader_research/architecture.md)

--8<-- "diagrams/flow_research_evidence.mmd"

The experiment specification pins the admitted implementations, data, forecast, timing, costs and account policy. It identifies the comparison scope or protected holdout. During a replay the host gives the strategy its available observations, risk checks the proposed trades, and the simulated broker and portfolio record what executed. Core records completion after the required execution evidence is committed. Experiments checks that evidence before publishing its own run artifact. Two completed runs are now available for comparison. [Experiment contracts](_packages/trader_research/experiments.md)

## Method, trial, comparison, and robustness boundaries

A method validation answers whether a calculation passed its declared cases. A trial answers what happened when a specified implementation traded a particular information set under a particular account policy. To compare trials, state the difference you intend to test, the null against which you will judge it, the primary statistic, the timing of selection and evaluation, and how many alternatives you plan to try. These choices determine what a difference in results could mean.

### Compare two allocators on one forecast

In E6 the question is how a policy turns a forecast into exposure. Imagine giving one allocator a new forecast model as well as a different position cap. If the account outcome changes, either change could explain it. Instead, give both policies the same forecasts at the same decision times. Keep the universe, starting account, execution delay, risk limits and charged costs fixed. If you intend to vary a cost assumption, identify it as a separate comparison.

The supplied-forecast service has a small two-date example. A proportional rule multiplies each forecast by 100. A second rule applies the same calculation and caps each result at one unit in either direction. Both consumers read the same retained `SuppliedForecastSequence`. On the first date both assign A = 1 and B = −0.5. On the second date they read A at 0.02 and B at −0.01. The proportional targets are A = 2 and B = −1. The capped targets are A = 1 and B = −1. The cap explains the difference before either rule submits an order. These numbers are controlled fixture inputs and targets. They carry no observed return. [Supplied-forecast replay](_packages/trader_research/demonstration_journeys.md#3-freeze-the-experiment)

The portfolio study adds an account to that question. E5 produces a factor-study export containing dated forecasts. E6 selects a forecast variant from that export and checks the common scoring dates. Its allocators receive the same dated forecasts, symbols and market betas. Risk estimates use preceding returns. The allocation function receives no future return labels. The cost-aware policy sees the account's actual holdings marked at the current prices. An earlier fill therefore changes how much it would cost to reach today's target. At a common decision time, follow the requested target through accepted orders and fills to the shares each account actually held. [E5 forecast and exclusions](_packages/trader_research/tutorial.md#explore-factor-residual-reversal-in-jupyter) · [E6 allocation and account evidence](_packages/trader_research/tutorial.md#hold-forecasts-fixed-while-comparing-allocators)

If one proposed order was rejected, use its run and cycle IDs to read the order event. For example, with a 4% short target in BBB and zero shares available to borrow, the controlled account records a sell order with `status=rejected` and `rejection_reason=borrow_unavailable:BBB`. The target was a request for exposure. Crediting it as a short position would assign a return to shares the account never borrowed. Check holdings, capacity and fills to see what the account actually carried. The notebook calls `run_account`, which reads the committed order events before returning a result. [Account runner source](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/account_support.py#L307)

<!-- verified: source-excerpt ../notebooks/research/account_support.py -->
```python
        rejected = (
            store.connection()
            .execute("SELECT COUNT(*) FROM order_events WHERE status='rejected'")
            .fetchone()[0]
        )
        if result.failed_runs or rejected:
            raise ValueError(
                f"Invalid account: {result.failed_runs} failed cycles; {rejected} rejected orders."
            )
```

In that example every cycle completed, yet the single rejected order stopped the notebook comparison. Its event can explain the execution failure, but the failed account cannot supply a winning or losing policy result. If both runs complete, reopen their forecast identity and matched account assumptions first. Then compare the declared statistic alongside turnover, gross exposure, charged costs and equity. A policy that held more cash may have incurred lower costs or losses with less exposure. The measured difference describes these policies on this cohort over the scored period. To prefer one more broadly, challenge delay, costs, parameter choices, concentration, estimation and coverage, retain each result, and assess uncertainty on protected data. The E6 export ends with the account comparison and its limits. In the governed optimisation workflow, Evaluation can assess a selected specification on a sealed holdout, and a separate Adversarial report can assess declared variants. A standalone backtest cannot produce those reports by completing. If independent review is unavailable, the human decision retains the blocker and records scientific review as `not_assessed`. Paper or live operation requires separate authority. [Review contracts](_packages/trader_research/review.md)

## Reproducibility checklist

For E3, start with the local event-study export. For E5 and E6, start with the notebook export and its account evidence. For a governed run, a second reader should be able to reopen the exact run in a fresh process without rerunning the strategy. Use the questions below on the path you actually executed.

| Question on reopening | Records to retain |
| --- | --- |
| What was known at the decision? | Dataset manifest, quality report, calendar and session coverage, corporate-action evidence, information cutoff, and the forecast or prediction identity. |
| What could the strategy do? | Source revision, environment, representative behaviour cases, strategy and risk revisions, study specification, execution, reservation and financing policies. |
| What happened in the account? | Run ID, completion receipt, committed event prefix, order decisions and rejections, fills, positions, equity and metrics. |
| What conclusion was reached? | The notebook’s dated conclusion names its export and remaining uncertainty. For a governed decision, retain the matched comparison and any completed challenges, the independent reports actually produced, or the recorded blocker if review was unavailable. |

A complete chain supports reproduction of the declared execution. If the response was lost or a required record is absent, first determine whether the original operation already committed.

## Research operations

Use the existing operation or artifact identity to read status and reopen the original receipt. A read-only status request can be retried within its deadline. A mutation with an uncertain outcome can return `reconciliation_required`. An expired lease alone cannot tell an operator whether the first attempt committed. Keep that identity until the outcome is reconciled. Workers own scheduling, leases, retries and resource limits. Clients submit, read status, request cancellation or reconcile through the supported operations. Job status describes that work. Completion and digest-pinned, append-only run artifacts supply the evidence for a scientific review. [Operations runbook for logs, cancellation and restart](workflows/research_operations.md) · [Callable research workflows](workflows/research.md)

## E1–E8 examples and E9 validation boundary

Choose a study according to what it measures. The examples require different inputs and support different conclusions. The [demonstration matrix](_packages/trader_research/demonstration_journeys.md#e1e8-research-examples-and-e9-validation) records the division between Trader's contracts and researcher-owned work for each one.

**What did a price observation predict?**

- [E1 — equity session momentum](_packages/trader_research/tutorial.md#inspect-e1s-research-target-before-fitting-a-model) uses synthetic sessions to show how exchange sessions, actions and delayed execution determine the return a forecast could earn. This example establishes label construction. A historical estimator needs separate qualification.
- [E2 — single-asset continuation](_packages/trader_research/tutorial.md#explore-multi-session-continuation-in-jupyter) measures a directional rule on completed bars. Inspect lagged volatility and compare the account to an exposure-matched baseline. A programme-qualified conclusion remains open.
- [E3 — conditional shock response](_packages/trader_research/tutorial.md#explore-conditional-shock-responses-in-jupyter) aligns observations around a declared event. The response describes the subsequent window. A claim about trading that response needs a separately authored policy.
- [E7 — cross-sectional momentum](_packages/trader_research/tutorial.md#rank-an-equity-cohort-by-momentum) ranks a declared cohort on common dates. Inspect ranking, rebalancing and fills together. Retrospective cohort selection limits conclusions to the included securities.

**What happened when the account acted on the forecast?**

- [E4 — portfolio of pairs](_packages/trader_research/tutorial.md#investigate-relative-price-correction) separates the measured forward correction of a spread from the returns of a costed entry and exit policy. Pairs can share a leg, so trades net in one account. Pair selection, historical borrow availability and fee assumptions qualify the result. [Costed pairs policies](_packages/trader_research/tutorial.md#compare-costed-trading-policies)
- [E5 — factor-residual statistical arbitrage](_packages/trader_research/tutorial.md#explore-factor-residual-reversal-in-jupyter) needs a retained snapshot and explicit point-in-time eligibility checks. Inspect forecast chronology, exclusions, constrained allocations and the exported account results. Qualification of the estimator, cohort and scientific robustness requires further study.
- [E6 — portfolio allocation and estimation](#compare-two-allocators-on-one-forecast) starts with the retained E5 export. Compare the simple, mean–variance and cost-aware policies on matched inputs, then reopen actual account decisions. The exploratory covariance fit and comparison leave scientific acceptance open. [Open the fixed-forecast study](_packages/trader_research/tutorial.md#hold-forecasts-fixed-while-comparing-allocators)
- [E8 — dynamic allocation with signal decay](_packages/trader_research/tutorial.md#assess-predictive-decay-before-modelling-dynamic-allocation) requires the matching factor result and completed static E6 account. The decay study examines forecast persistence. A dynamic policy still needs modelling and a matched comparison with the static policy.

**How was the study validated?** [E9 — protocol-driven validation](_packages/trader_research/demonstration_journeys.md#e9-protocol-driven-validation) declares the strategy, data scope, fold policy, robustness budget and protected holdout. Baseline execution, parameter optimisation, sealed holdout and optimisation-specific audit have implementations. General walk-forward compilation and broad robustness execution remain open. Read the limitations alongside each result. A simulated borrow charge records what the account paid. Establishing that the shares were available on that date requires a historical borrow record. A reproducible demonstration alone cannot establish alpha, calibration, realistic costs or borrowing, or deployment readiness.
