"""Shared identities for independent reference cases and their admitted signal callers."""

from collections.abc import Mapping
from typing import Protocol, runtime_checkable

REFERENCE_VALIDATOR = "rational_component_reference_v1"
NUMERICAL_VALIDATOR = "named_observation_conformance_v1"
NUMERICAL_INPUT = "completed_close_named_observations_v1"
NUMERICAL_OUTPUT = "raw_and_scalar_score_v1"

SESSION = "trader.predictions.SessionSignal"
NUMERICAL = "trader_research.methodology.signal_interfaces.NamedObservationSignal"


@runtime_checkable
class NamedObservationSignal(Protocol):
    """Research calculation over supplied values after availability checks."""

    def evaluate(self, observations: dict[str, str | None]) -> dict[str, str | None]:
        """Return raw, score and status using canonical decimal strings or None."""
        ...


def signal_contract(definition: Mapping) -> str | None:
    """Identify the supported caller from meaning, independently of stored labels."""
    if definition.get("kind") != "signal":
        return None
    key = (definition.get("operation"), (definition.get("input_contract") or {}).get("kind"),
           (definition.get("output_contract") or {}).get("kind"))
    if key == ("ranked_session_return", "session_total_return_index", "signed_score_snapshot"):
        return SESSION
    if key == ("numerical_signal_v1", "named_observations", "scalar_score"):
        return NUMERICAL
    return None


def checked_signal_contract(validator: str) -> str:
    """Identify the caller qualified by a retained independent case manifest."""
    if validator == NUMERICAL_VALIDATOR:
        return NUMERICAL
    if validator == REFERENCE_VALIDATOR:
        return SESSION
    raise ValueError("No signal caller is qualified by this validator")


def reference_provenance() -> dict[str, str]:
    """Describe how the expected outputs were established and how a candidate is judged."""
    return {
        "method": "independent_rational_formula_reference_v1",
        "inputs": "Synthetic challenges chosen by the checker, plus one complete proposal input when available.",
        "comparison": "An independent rational calculation supplies the expected values. Raw value, score and availability must match exactly after rounding half-even to 12 decimal places.",
        "invariants": "Required missing operands propagate, zero division is unavailable, and non-finite or late observations are rejected.",
    }
