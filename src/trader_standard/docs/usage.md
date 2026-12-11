# Maintained Implementation Usage Reference

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A returning author usually has one of three objects in hand: a window of bars, a desired account or a proposed order. Select a component by what that object must become. Once you have selected it, record its identity and the inputs that made this evaluation reproducible.

## Selection guidance

| Need | Start with |
| --- | --- |
| Infrastructure or dry-run behavior | `NoOpStrategy`, `NoOpRiskManager` |
| Deterministic smoke-test orders | `ToggleUnitStrategy` |
| Simple scalar signal-to-order mapping | `SimpleStrategy` |
| Long/flat technical strategy | a `build_*_strategy` helper or `LongFlatSignalStrategy` |
| Layered runtime risk | `RiskPipeline` from core with standard risk managers |
| Model-backed decisions | prediction helpers plus `PredictionDrivenStrategy`; loading remains in `trader_mlflow` |
| Cross-sectional scores and desired weights | `ranked_session_return`, `weighted_score_sum` and `CappedAllocationPolicy` |
| A book of absolute share targets | `TargetRebalanceStrategy` with a named producer |
| A charged cash or passive control | `cash_targets` or `PassiveTargets` through the same account path |

## Runtime expectations

The host expects the event store (or an injected replay reader) to contain normalized bars for the strategy's asset
class, symbols, timeframe, and decision window. Stored reads use core `StoredRecentBarReader`; custom callers of
`bar_signals.fetch_recent_bars` supply `asset_class`, not a table name. Injected replay readers still require an
explicit `as_of_ts` and never open a stored-data connection. `StrategyHost` turns those completed bars and the account
snapshot into a bounded `StrategyContext`, calls `Strategy.evaluate`, validates the returned `StrategyOutput`, and
records signal/indicator evidence before exposing candidate orders to risk. The core runtime owns risk evaluation,
submission/simulation, portfolio accounting, and lifecycle evidence.

Backtests also publish the composed risk profile and per-manager decision trace when order evidence is enabled. Use
the manager descriptors and composition fingerprint in Console review to reproduce which limits were active; a
rejection reason identifies the manager that blocked an order, while broker rejection and no-fill states remain
separate lifecycle outcomes.

## Metadata and reproducibility

Use `strategy_info` to inspect the stable identity, source, and parameters recorded with runs. Changing behaviorally
material defaults or parameter interpretation is a versioned strategy change; do not silently reuse an identity.

## Session scores and capped allocation

Import `ranked_session_return` and `weighted_score_sum` from `trader_standard.predictions`, and
`CappedAllocationPolicy` from `trader_standard.strategies`. They consume the
[closed core values](../../trader/docs/usage.md#pure-score-and-allocation-values); they perform no loading, fitting,
persistence or trading. The [worked tutorial](tutorial.md#compose-momentum-and-reversal-before-allocation) starts
with session inputs and ends with both equal and proportional capped results.

| Entry | Explicit parameters and behavior |
| --- | --- |
| `ranked_session_return` | `lookback_sessions` is an integer from 1 to 4,095; `negate` is a boolean. Calculate `last/first - 1`, optionally negate, normalize raw returns to 12 places, then rank across the full universe using average ties and map ranks to `[-1, 1]`. All ties yield zero. |
| `weighted_score_sum` | Two to 32 required snapshots and matching nonnegative Decimal weights that sum exactly to one. Universes including order, decision instants, observed sessions and horizons must agree. No fitting, re-ranking, missing-child substitution or weight renormalization occurs. |
| `CappedAllocationPolicy` | Defaults: `max_positions=2`, `cap=Decimal("0.4")`, `sizing="equal"`, `redistribute=False`. Position count is an integer from 1 to 256; cap is a positive Decimal at most one, exactly representable at 12 places; sizing can also be `"proportional"`. Redistribution is unsupported. |

Arithmetic uses an owned 34-digit half-even context, independent of caller settings. Raw values, ranks, scores and
pre-cap/cap-reduction explanations normalize half-even to 12 places. Positive desired weights floor to 12 places;
cash is exactly one minus their sum, including rounding residuals. Stable instrument ID breaks equal-score cutoff
ties. Results and explanation rows follow the declared subject order. No-positive-score input produces a valid
all-cash result unless full investment was required.

| Condition | Result |
| --- | --- |
| Grid ends on a different session, insufficient levels, required missing cell, unfinished close or availability after the decision | Score `unavailable`, with `stale_session`, `insufficient_history`, `missing_observation`, `incomplete_session` or `future_availability`. No partial universe is ranked. |
| A cell claims availability before its scheduled close | Score `invalid`, `invalid_availability`. |
| Incompatible composite metadata or invalid child | Score `invalid`, `incompatible_components` or `invalid_component`. |
| Missing required child, including a zero-weight child | Score `unavailable`, `unavailable_component`. Attempted child digests remain inspectable; stage/value maps are empty. |
| Calculation cannot fit the numeric profile | Score `invalid`, `invalid_calculation`. |
| Allocator receives unavailable or invalid scores | Allocation `unavailable`/`score_unavailable`, or `infeasible`/`invalid_scores`, respectively. |
| Positive selections and cap leave cash while full investment is required | Allocation `infeasible`, `full_investment_infeasible`. No target book is returned. |

Malformed shapes or unsupported parameters raise `ValueError` before calculation. Typed nonavailable outcomes carry
bounded reason codes and cannot instruct downstream flattening. Leaf stages use `return`; composites prefix every
child stage with its zero-based index, preserving recursive names and exact ordered child digests. Source references
are deduplicated in first-seen order, and composite availability is the latest child availability. These values prove
the declared calculation; economic validation and the authored-component admission workflow remain separate.

Import commonly composed implementations from `trader_standard`. Import narrower prediction components from their
subpackage when needed.

<!-- verified: doctest -->
```pycon
>>> from trader_standard import SmaIndicator, SmaCrossoverSignal, NoOpRiskManager
>>> indicator = SmaIndicator(period=5)
>>> indicator.window
5
>>> NoOpRiskManager().__class__.__name__
'NoOpRiskManager'
```

## Custom work

Application-owned custom implementations may depend on `trader` interfaces directly. Agent-authored candidates use the
isolated coding and admission boundary documented by `trader_research` and exposed by `trader_mcp`. Code retrieved from
the implementation catalogue remains untrusted until its exact version is admitted.

The maintained Bollinger path is exercised through actual Console browser authoring, a separate worker and persisted
runtime evidence by `tests/cross_package/workflows/test_console_backtest_qualification.py`. Synthetic eight-cycle runs
cover normal orders, no trades and risk blocks; additional declared core-pipeline fixtures verify transformation and
ordered early rejection. Those fixtures do not add selectable catalogue profiles. Internal broker rejection remains
a distinct outcome. The separate manual Research campaign admits a wrapper around the maintained Bollinger factory,
then creates the human question/candidate/proposal/approval through the UI before executing it.

## Prediction features during retained replay

Choose a maintained bar-feature provider when the forecast can be calculated from the strategy's declared completed-bar window. Supply the feature schema, lookback and named output contract, then check the feature batch's decision instant and input hash before inspecting the prediction or mapped target. If a provider needs wider or later data, change its declared inputs and qualify that choice. The [replay feature call path](architecture.md#prediction-features-during-retained-replay) identifies the exact host and provider methods, cutoff checks and retained-input qualification.

## Supply a target book through the normal strategy interface

<!-- verified: doctest -->
```pycon
>>> from trader_standard.strategies import TargetRebalanceStrategy
>>> from trader.portfolio.targets import TargetContribution
>>> strategy = TargetRebalanceStrategy(provider_id="fixed-pairs-v1", securities={"security-A": "A"},
...     producer=lambda context: (TargetContribution("pair-1", "security-A", 10), TargetContribution("pair-2", "security-A", -4)))
>>> strategy.evaluation_scope
'universe_snapshot'
>>> strategy.strategy_info.parameters["provider_id"]
'fixed-pairs-v1'
```

Inject this strategy into `BacktestRunner`; supply matching symbols, ordinary risk, synchronous signal/order logging
and the desired recorded-open execution policy. The producer receives `TargetContext.account` and
`TargetContext.windows` at `decision_at`. It must supply all current contributions for its declared book;
omissions flatten that security. This adapter does not fit a model or reserve an independently funded account for
individual ideas. The executable full replay and persistence examples are
`tests/trader/portfolio/test_target_netting.py` and `tests/trader/portfolio/test_target_netting_postgres.py`.

## Supplied mandate checks

Supply a mandate and an exposure provider together. By default a breached portfolio produces zero orders. To
apply a per-name cap, select it explicitly on the maintained strategy. With $9,400 cash, 60 shares worth $10
each and a 10% limit, the target of 200 becomes 100. The order covers the remaining 40 shares.

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timedelta, timezone
>>> from trader.portfolio import PortfolioState, Position
>>> from trader.portfolio.targets import ExposureInputs, ExposureRange, PortfolioMandate, TargetContribution, TargetRiskPolicy
>>> from trader.strategies import StrategyContext
>>> from trader_standard.strategies import TargetRebalanceStrategy
>>> now = datetime(2026, 1, 2, 15, tzinfo=timezone.utc)
>>> bounds = ExposureRange(-1, 1)
>>> limits = PortfolioMandate("example:v1", 1, bounds, .10, {"market": bounds}, bounds, timedelta(minutes=5))
>>> model = ExposureInputs(now, now, "marks:v1", {"SPY": 10}, {"SPY": "market"}, {"SPY": 1})
>>> strategy = TargetRebalanceStrategy(provider_id="allocation:v1", securities={"stock": "SPY"},
...     producer=lambda context: (TargetContribution("allocator", "stock", 200),),
...     mandate=limits, exposure_provider=lambda context: model, target_risk_policy=TargetRiskPolicy.CAP_PER_NAME)
>>> account = PortfolioState({"SPY": Position("SPY", 60, 10)}, 9400)
>>> context = StrategyContext(now, ("SPY",), "stocks", "1Min", account, {}, 0)
>>> [(order["side"], order["qty"]) for order in strategy.evaluate(context).orders]
[('buy', 40.0)]
>>> plan = strategy.consume_rebalance_plan()
>>> plan.targets[0].desired_qty, plan.target_risk.disposition, plan.permitted_targets[0].desired_qty
(200.0, 'adjusted', 100.0)
```

If an 8% gross limit also applies, the second whole-book assessment vetoes the revised 100 shares. A missing
allocation is signalled by returning `None`; an explicit empty contribution sequence requests an all-cash book
within scope. For the host's plan persistence and execution checks, see the
[core mandate reference](../../trader/docs/strategy_and_risk.md#validate-the-aggregate-mandate).

## Cash and passive target producers

Import `cash_targets` and `PassiveTargets` from `trader_standard.strategies`. Supply either as the producer of
`TargetRebalanceStrategy`. Cash returns an empty complete target book, requesting liquidation under the normal account
rules. `PassiveTargets(securities=..., weights=..., timeframe=...)` sizes one initial long allocation from completed
prices and funded NAV, then retains actual shares without rebalancing/reinvestment or retrying a rejected offer.
Weights use stable security IDs, must be nonnegative and sum to at most one. Fees, gaps and mandate rejection are real
account outcomes; the weight cap alone does not guarantee execution feasibility. Fresh instances are required per run.
The executable check is `uv run pytest tests/trader_standard/strategies/test_baseline_targets.py -q`; the full paired
account example is `tests/trader/backtest/test_matched_accounts.py`.


For integrated target-adapter examples, use
`tests/cross_package/qualification/test_equity_programme_extension_points.py`: E4 nets supplied overlapping pairs;
E5/E6 consume supplied core prediction batches; E7 uses scheduled ranks and completed statistical inputs; E8 keeps
producer state and selects only the first planned action. Its marked PostgreSQL case reopens and reexecutes all profiles.

## Emit typed indicator evidence

A custom bar signal subclasses `trader.signals.Signal` and implements `name`, `window` and
`evaluate(bars) -> SignalEvaluation`. The generator rejects unrelated objects before reading their windows.
Compute each indicator series once, then return
the scalar and typed observation tuple together; declare the display meaning at the producer.
The event writer supplies series identity and signal correlation. Untyped observation entries are rejected before any event write.

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timezone
>>> from trader.indicators import IndicatorObservation
>>> observation = IndicatorObservation("research_ratio", datetime(2026, 1, 1, tzinfo=timezone.utc), 0.02,
...     payload={"display": {"pane": "secondary", "scale_group": "stretch", "unit": "ratio", "series_kind": "line"}})
>>> from trader.signals import SignalEvaluation
>>> evaluation = SignalEvaluation(1.0, (observation,))
>>> evaluation.value, evaluation.observations[0].scalar_value
(1.0, 0.02)
>>> observation.to_payload()["metadata"]["display"]["unit"]
'ratio'
```

## Prediction meaning and producer evidence

Maintained mappers validate actual output semantics, horizon and units against the admitted contract even outside a
runtime binding. `identity_numeric:v1` accepts score/return semantics for directional and ranking use.
It rejects ordinal ranks (the ranking consumer assumes larger is better), target weights, probabilities and arbitrary
descriptive values. Retain ordinal ranks as observations or consume them through an explicit custom Python rank policy. Probability, target-weight and
regime consumers retain their dedicated mappers. No mapper silently calibrates a score or converts a forecast into a
portfolio target. Mapped metadata retains `source_observation`, decision clock, model identity, feature hash and mapper
configuration digest; source uncertainty and explicit provenance survive unchanged. Contract tests are in
`tests/trader_standard/predictions/test_prediction_mappers.py`.
Mapper implementation digests changed with these rules; previously retained mapper snapshots fail drift checks and
must be deliberately resolved/readmitted. Mapper selector names remain stable; old snapshots are not translated.


Normal strategy/signal/order narration now belongs to host decision diagnostics, avoiding duplicate per-bar INFO.
Existing insufficient-input and indicator failure warnings use the shared safe operational envelope. Numerical
kernels receive no logger dependency or new side effects. Use the host run/cycle IDs and retained risk decisions;
see [runtime operations](../../trader/docs/operations.md#operational-services-storage-and-optional-inference).


## Host-owned risk commitments

Maintained limits consume the host's gathered admission context. `MaxOrdersPerRunRiskManager` uses final run admissions;
`OpenBuyOrderLimitRiskManager` counts current reserved/submitted/uncertain buys and keeps no private lifetime symbol
set. A downstream rejection therefore leaves capacity available for later proposals. Gross and per-symbol checks
include earlier final commitments without changing actual position facts. Pure direct calls with no host admission
count remain isolated evaluations; use the actual cycle for run-level guarantees. Quantity reductions are supported;
expansion, duplicate identity and protected-field edits fail the complete decision before submission. See the core
[funded admission example](../../trader/docs/usage.md#select-account-admission-explicitly).
