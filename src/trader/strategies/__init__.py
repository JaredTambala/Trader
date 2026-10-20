"""Core strategy contracts."""

from .base import Strategy
from .decision import DecisionContext, DecisionStrategy, TrainingLabel, materialize_decision_context
from .inputs import DecisionInput, DecisionInputProvider, DecisionInputs

__all__ = ["DecisionDiagnostic", "DecisionResult", "Strategy", "DecisionContext", "DecisionStrategy", "TrainingLabel", "materialize_decision_context", "DecisionInput", "DecisionInputProvider", "DecisionInputs"]

from .result import DecisionDiagnostic, DecisionResult
