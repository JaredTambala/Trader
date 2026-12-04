"""Installed interfaces for the two signal operations admitted by Research."""

from collections.abc import Mapping
from hashlib import sha256
from inspect import getsource
from typing import Protocol, runtime_checkable

from trader.predictions import SessionSignal

from .component_reference import REFERENCE_VALIDATOR
from .numerical_conformance import VALIDATOR as NUMERICAL_VALIDATOR

SESSION = "trader.predictions.SessionSignal"
NUMERICAL = "trader_research.methodology.signal_interfaces.NamedObservationSignal"


@runtime_checkable
class NamedObservationSignal(Protocol):
    """Research calculation over supplied values after availability checks."""

    def evaluate(self, observations: dict[str, str | None]) -> dict[str, str | None]:
        """Return raw, score and status using canonical decimal strings or None."""
        ...


_SESSION_EXAMPLE = '''from trader.predictions import ScoreSnapshot, SessionCloseInput
from trader_standard.predictions.cross_sectional import ranked_session_return

class RankedReturn:
    def __init__(self, parameters):
        self.parameters = parameters

    def evaluate(self, inputs: SessionCloseInput) -> ScoreSnapshot:
        return ranked_session_return(inputs, lookback_sessions=self.parameters["lookback_sessions"],
                                     negate=self.parameters["negate"])

def build_component(parameters):
    return RankedReturn(parameters)
'''

_NUMERICAL_EXAMPLE = '''from decimal import Decimal

class Direction:
    def evaluate(self, observations: dict[str, str | None]) -> dict[str, str | None]:
        change = observations["change"]
        if change is None:
            return {"raw": None, "score": None, "status": "unavailable"}
        value = Decimal(change)
        direction = str(int(value > 0) - int(value < 0))
        return {"raw": direction, "score": direction, "status": "available"}

def build_component(parameters):
    return Direction()
'''


def signal_contract(definition: Mapping) -> str | None:
    """Identify the supported caller from meaning, independently of stored labels."""
    if definition.get("kind") != "signal":
        return None
    key = (definition.get("operation"), (definition.get("input_contract") or {}).get("kind"),
           (definition.get("output_contract") or {}).get("kind"))
    return {
        ("ranked_session_return", "session_total_return_index", "signed_score_snapshot"): SESSION,
        ("numerical_signal_v1", "named_observations", "scalar_score"): NUMERICAL,
    }.get(key)


def checked_signal_contract(validator: str) -> str:
    """Identify the caller qualified by a retained independent case manifest."""
    if validator == NUMERICAL_VALIDATOR:
        return NUMERICAL
    if validator == REFERENCE_VALIDATOR:
        return SESSION
    raise ValueError("No signal caller is qualified by this validator")


def engineering_interface(definition: Mapping, validator: str) -> dict[str, str]:
    """Give Engineering the installed protocol, its digest and a tested factory example."""
    contract = checked_signal_contract(validator)
    if signal_contract(definition) != contract:
        raise ValueError("Signal meaning and independent checks require different callers")
    interface = SessionSignal if contract == SESSION else NamedObservationSignal
    source = getsource(interface)
    return {"contract": contract, "source": source, "source_sha256": sha256(source.encode()).hexdigest(),
            "example": _SESSION_EXAMPLE if contract == SESSION else _NUMERICAL_EXAMPLE,
            "inheritance": "Structural protocol. Implement this signature. Use the approved parameters and equations."}
