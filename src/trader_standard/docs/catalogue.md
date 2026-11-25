# Maintained Implementation Catalogue

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Choose by the value your next caller needs. A price average is an indicator. A crossover interpreted from that average is a signal. A desired portfolio is an input to a target strategy. Only the strategy returns candidate orders, and a risk manager can change what is admitted. The [tutorial](tutorial.md#carry-a-crossover-into-the-decision) follows one calculation through its policy consumer.

## Indicators

- `SmaIndicator`, `EmaIndicator`: moving averages.
- `RsiIndicator`: relative-strength oscillator.
- `MacdIndicator`: MACD, signal, and histogram values.
- `BollingerBandsIndicator`: lower, middle, and upper bands.
- `HistoricalVolatilityIndicator`, `RollingVolatilityIndicator`: return-volatility estimates.
- `ZScoreIndicator`: rolling standardized value.

## Signals and generators

Maintained signals cover moving-average crossovers, RSI thresholds, MACD crossover, SMA stretch, Bollinger position,
and Bollinger-bandwidth/moving-average actions. `SimpleBarsSignalGenerator` and `InMemoryBarsSignalGenerator` are
pure evaluators over latest-first windows supplied by `StrategyHost`; they have no event-store or persistence access.

### Typed signal evidence

`Signal.evaluate(bars)` returns one `SignalEvaluation(value, observations)`; its observation tuple contains only
`IndicatorObservation` objects computed from the same series as the scalar. Maintained signals declare display pane,
scale group, unit and series kind in each observation's payload; names are identifiers, not chart-type heuristics.
SMA stretch is a dimensionless ratio on a secondary pane, while its accompanying SMA remains a price series.
The event writer rejects tuple observations before any write. Custom observations without display metadata are
retained with explicit unknown display semantics. Existing persisted payloads remain readable; no historical
indicator rows are rewritten. Numeric signal calculations and event/series identities are unchanged.

## Scores and desired allocations

Start here if you have a cross-section of session closes and need target weights before converting anything to shares.

- `predictions.ranked_session_return`: complete-universe signed return ranks with explicit lookback and optional
  reversal. The reviewed momentum/reversal profile uses 63 and five completed-session intervals.
- `predictions.weighted_score_sum`: ordered compatible score composition with explicit weights and child evidence;
  the reviewed example uses 60/40 momentum/reversal.
- `strategies.CappedAllocationPolicy`: positive top-N equal or proportional desired weights, per-asset caps and
  explicit residual cash; no excess redistribution, orders or implicit holdings policy.

See the [worked composition](tutorial.md#compose-momentum-and-reversal-before-allocation) and
[parameter/failure reference](usage.md#session-scores-and-capped-allocation). Availability as a pure Python component
does not imply a selectable Console catalogue entry or research acceptance.

## Strategies and policies

- `NoOpStrategy`: deliberately emits no orders.
- `TargetRebalanceStrategy`: nets supplied absolute targets and retains contributor evidence before ordinary risk/execution; Python composition only.
- `RandomStrategy`: seeded probabilistic test behavior; not a research baseline.
- `ToggleUnitStrategy`: deterministic alternating exposure for runtime and accounting tests.
- `SimpleStrategy`: maps a primary scalar signal to fixed-quantity orders.
- `LongFlatSignalStrategy`: composes signals with entry, exit, and stop policies.
- `PairsMeanReversionStrategy`: universe-aware paired behavior.
- `PredictionDrivenStrategy`: maps typed model predictions through a strategy-owned mapper.
- `build_trend_following_strategy`, `build_mean_reversion_strategy`,
  `build_pairs_mean_reversion_strategy`, and `build_bollinger_band_strategy`: supported compositions.

Policies include threshold entry/exit, fixed stop loss, trailing stop, and composite stops.

## Target producers

`TargetRebalanceStrategy` can bind a supplied `PortfolioMandate` and `ExposureInputs` provider. It retains whole-book
acceptance or rejection and suppresses all candidate legs for a rejected assessment. It is not a portfolio optimizer.

Cash and passive controls: `cash_targets` requests a flat security book; `PassiveTargets` sizes a single declared long
allocation from completed prices and then preserves actual holdings. Both compose with `TargetRebalanceStrategy` and
the core funded matched-account workflow. They contain no estimator or frictionless performance calculation.

## Risk managers

The maintained risk set includes no-op, halt, per-run order count, gross exposure, per-symbol position value, and open
buy-order limits. Compose them with core `RiskPipeline`; list order is preserved and should be intentional.

Every maintained manager exposes a stable risk descriptor for backtest evidence: allowlisted manager ID and type,
catalogue version, and normalized constructor parameters. The core runtime records this ordered composition and each
manager's approval, transformation, or rejection decision without requiring private attribute introspection.

## Catalogue selection and admission

This catalogue describes availability, not suitability. Research selection still requires an explicit brief, data
scope, assumptions, prospective experiment, and independent review.

The Console's maintained backtest catalogue is the explicit resolver boundary for the first executable profiles. It
publishes typed parameter bounds, supported data shapes, lookback/evidence requirements, and risk manager reason
codes, then normalizes a draft into a deterministic definition fingerprint during preflight. Callers cannot resolve
arbitrary Python import paths through this catalogue.
