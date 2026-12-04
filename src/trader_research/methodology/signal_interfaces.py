"""Installed interfaces for the two signal operations admitted by Research."""

from collections.abc import Mapping
from hashlib import sha256
from inspect import getsource

from trader.predictions import SessionSignal
from trader_research.foundation.signal_interfaces import (
    NUMERICAL as NUMERICAL,
    SESSION,
    NamedObservationSignal as NamedObservationSignal,
    checked_signal_contract,
    signal_contract as signal_contract,
)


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
