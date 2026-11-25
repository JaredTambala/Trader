# Standard implementations API

The [package manual](index.md) explains how the interfaces fit together. Signatures and descriptions below come from the Python source.

!!! note "Work In Progress"
    The catalogue, maintained indicator and signal families, composition builders and risk managers appear below. Reference entries for the baseline strategies (`NoOpStrategy`, `SimpleStrategy`, `RandomStrategy` and `ToggleUnitStrategy`), `NoOpStopPolicy` and the asset-class, symbol and timeframe normalisers are still missing.

## Catalogue and construction

Use a profile's version and parameter definitions to reconstruct the maintained implementation used in a comparison.

::: trader_standard.catalogue.maintained_catalogue

::: trader_standard.catalogue.Catalogue

::: trader_standard.catalogue.ProfileDefinition

::: trader_standard.catalogue.ParameterDefinition

::: trader_standard.catalogue.CatalogueValidationError

::: trader_standard.catalogue.fingerprint_definition

## Indicators, signals and bar readers

Indicators return measurements over bar windows. The signal and signal-generator interfaces expose those measurements to strategy logic.

::: trader_standard.indicators.SmaIndicator

::: trader_standard.indicators.EmaIndicator

::: trader_standard.indicators.HistoricalVolatilityIndicator

::: trader_standard.indicators.RsiIndicator

::: trader_standard.indicators.MacdIndicator

::: trader_standard.indicators.MacdValue

::: trader_standard.indicators.BollingerBandsIndicator

::: trader_standard.indicators.BollingerBandValue

::: trader_standard.indicators.RollingVolatilityIndicator

::: trader_standard.indicators.ZScoreIndicator

::: trader_standard.signals.SmaCrossoverSignal

::: trader_standard.signals.EmaCrossoverSignal

::: trader_standard.signals.RsiThresholdSignal

::: trader_standard.signals.MacdCrossoverSignal

::: trader_standard.signals.SmaStretchSignal

::: trader_standard.signals.BollingerBandSignal

::: trader_standard.signals.BollingerBwmaActionSignal

::: trader_standard.signal_generators.SimpleBarsSignalGenerator

::: trader_standard.signal_generators.InMemoryBarsSignalGenerator

## Strategies and policies

Use the named factories to construct a maintained rule. Inspect the policy classes when the entry, exit, allocation or stop condition is the subject of the comparison.

::: trader_standard.strategies.build_trend_following_strategy

::: trader_standard.strategies.build_mean_reversion_strategy

::: trader_standard.strategies.build_bollinger_band_strategy

::: trader_standard.strategies.build_pairs_mean_reversion_strategy

::: trader_standard.strategies.build_cross_sectional_momentum_strategy

::: trader_standard.strategies.build_prediction_driven_strategy

::: trader_standard.strategies.LongFlatSignalStrategy

::: trader_standard.strategies.StrategySnapshot

::: trader_standard.strategies.EntryPolicy

::: trader_standard.strategies.ExitPolicy

::: trader_standard.strategies.StopPolicy

::: trader_standard.strategies.SignalThresholdEntryPolicy

::: trader_standard.strategies.SignalThresholdExitPolicy

::: trader_standard.strategies.FixedStopLossPolicy

::: trader_standard.strategies.TrailingStopPolicy

::: trader_standard.strategies.CompositeStopPolicy

::: trader_standard.strategies.CrossSectionalMomentumStrategy

::: trader_standard.strategies.PairsMeanReversionStrategy

::: trader_standard.strategies.TargetRebalanceStrategy

::: trader_standard.strategies.TargetContext

::: trader_standard.strategies.PassiveTargets

::: trader_standard.strategies.cash_targets

::: trader_standard.strategies.CappedAllocationPolicy

::: trader_standard.strategies.PredictionDrivenStrategy

## Prediction inputs and scores

These functions and classes supply features, scores and supported prediction mappings for maintained strategies.

::: trader_standard.predictions.BarFeatureProvider

::: trader_standard.predictions.MaintainedPredictionMapperCatalog

::: trader_standard.predictions.ranked_session_return

::: trader_standard.predictions.weighted_score_sum

## Risk managers

Choose the constraint you want to test and inspect the approval or rejection it produces for candidate orders.

::: trader_standard.risk.NoOpRiskManager

::: trader_standard.risk.HaltRiskManager

::: trader_standard.risk.MaxOrdersPerRunRiskManager

::: trader_standard.risk.MaxGrossExposureRiskManager

::: trader_standard.risk.MaxPositionUsdPerSymbolRiskManager

::: trader_standard.risk.OpenBuyOrderLimitRiskManager
