# Maintained Implementation Usage Reference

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

## Selection guidance

| Need | Start with |
| --- | --- |
| Infrastructure or dry-run behavior | `NoOpStrategy`, `NoOpRiskManager` |
| Deterministic smoke-test orders | `ToggleUnitStrategy` |
| Simple scalar signal-to-order mapping | `SimpleStrategy` |
| Long/flat technical strategy | a `build_*_strategy` helper or `LongFlatSignalStrategy` |
| Layered runtime risk | `RiskPipeline` from core with standard risk managers |
| Model-backed decisions | prediction helpers plus `PredictionDrivenStrategy`; loading remains in `trader_mlflow` |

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

`FeatureProvider.build(context=...)` receives a closed `StrategyContext`. The host binding materializes the declared
lookback from the retained replay reader or stored completed-bar adapter. Custom feature code receives no event store
or full-history reader. `context.read(RecentBarRequest(...))` rejects future, out-of-scope and oversized requests.
The returned feature clock must equal the requested decision instant. Programme-specific session eligibility remains
the study's responsibility; custom providers must migrate to the context signature.

The executable workflow check is `tests/cross_package/workflows/test_model_backtest_integration.py`: its retained
PostgreSQL variant deletes mutable input bars before running the qualified specification and still verifies prediction,
signal, order and trade evidence. The fixture is synthetic and does not establish a profitable or qualified E1–E8 model.

Maintained bar-derived features and signals now consume completed intervals. During replay the supplied reader is
bound to the decision cutoff; SQL-backed reads subtract the fixed interval duration from that cutoff. Source bar
labels remain intact. The [core timing example](../../trader/docs/usage.md#completed-information-reads) demonstrates
why a 10:00-start minute cannot contribute its close until 10:01. Calendar-dependent bars require explicit timing;
training labels and arbitrary custom data access remain outside this runtime guarantee.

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

Pass `mandate=PortfolioMandate(...)` and `exposure_provider=lambda context: ExposureInputs(...)` together to
`TargetRebalanceStrategy`. Supply current marks, sector/beta model, evidence timestamps/source and estimated cost
reserve. Core [executable usage](../../trader/docs/usage.md#assess-a-supplied-portfolio-mandate) defines the arithmetic.
`tests/trader/portfolio/test_portfolio_mandate.py` executes accepted and rejected books through the real adapter and
runner; `test_target_netting_postgres.py` in that directory reopens retained rejection/model evidence. Rejection
emits no legs and does not resize targets. Subsequent risk changes and incomplete fills remain separate concerns.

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

A custom signal implements `evaluate(bars) -> SignalEvaluation`. Compute each indicator series once, then return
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

### Prediction meaning and producer evidence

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


### Host-owned risk commitments

Maintained limits consume the host's gathered admission context. `MaxOrdersPerRunRiskManager` uses final run admissions;
`OpenBuyOrderLimitRiskManager` counts current reserved/submitted/uncertain buys and keeps no private lifetime symbol
set. A downstream rejection therefore leaves capacity available for later proposals. Gross and per-symbol checks
include earlier final commitments without changing actual position facts. Pure direct calls with no host admission
count remain isolated evaluations; use the actual cycle for run-level guarantees. Quantity reductions are supported;
expansion, duplicate identity and protected-field edits fail the complete decision before submission. See the core
[funded admission example](../../trader/docs/usage.md#select-account-admission-explicitly).
