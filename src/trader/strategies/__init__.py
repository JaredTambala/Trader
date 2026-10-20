"""Portable strategy contract and bounded execution inputs."""

from .decision import Strategy, StrategyContext, TrainingLabel, materialize_strategy_context
from .inputs import StrategyInput, StrategyInputProvider, StrategyInputs
from .result import SignalObservation, StrategyDiagnostic, StrategyOutput
from .host import StrategyHost

__all__ = [
    "Strategy",
    "StrategyContext",
    "StrategyDiagnostic",
    "StrategyInput",
    "StrategyInputProvider",
    "StrategyInputs",
    "StrategyOutput",
    "StrategyHost",
    "SignalObservation",
    "TrainingLabel",
    "materialize_strategy_context",
]
