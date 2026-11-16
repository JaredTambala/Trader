"""Standard strategy implementations."""

from .baselines import PassiveTargets, cash_targets
from .allocation import CappedAllocationPolicy
from .target_rebalance import TargetContext, TargetRebalanceStrategy
from .noop import NoOpStrategy
from .model_prediction import PredictionDrivenStrategy, build_prediction_driven_strategy
from .policy_driven import (
    CompositeStopPolicy,
    EntryPolicy,
    ExitPolicy,
    FixedStopLossPolicy,
    CrossSectionalMomentumStrategy,
    LongFlatSignalStrategy,
    NoOpStopPolicy,
    PairsMeanReversionStrategy,
    SignalThresholdEntryPolicy,
    SignalThresholdExitPolicy,
    StopPolicy,
    StrategySnapshot,
    TrailingStopPolicy,
    build_bollinger_band_strategy,
    build_cross_sectional_momentum_strategy,
    build_mean_reversion_strategy,
    build_pairs_mean_reversion_strategy,
    build_trend_following_strategy,
)
from .random import RandomStrategy
from .simple import SimpleStrategy
from .toggle import ToggleUnitStrategy

__all__ = [
    "CappedAllocationPolicy",
    "PassiveTargets", "cash_targets",
    "TargetContext",
    "TargetRebalanceStrategy",
    "NoOpStrategy",
    "PredictionDrivenStrategy",
    "SimpleStrategy",
    "RandomStrategy",
    "ToggleUnitStrategy",
    "StrategySnapshot",
    "EntryPolicy",
    "ExitPolicy",
    "StopPolicy",
    "NoOpStopPolicy",
    "FixedStopLossPolicy",
    "CrossSectionalMomentumStrategy",
    "PairsMeanReversionStrategy",
    "TrailingStopPolicy",
    "CompositeStopPolicy",
    "SignalThresholdEntryPolicy",
    "SignalThresholdExitPolicy",
    "LongFlatSignalStrategy",
    "build_trend_following_strategy",
    "build_mean_reversion_strategy",
    "build_pairs_mean_reversion_strategy",
    "build_bollinger_band_strategy",
    "build_cross_sectional_momentum_strategy",
    "build_prediction_driven_strategy",
]
