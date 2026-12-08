"""Installed caller interfaces for signal authoring and retained research records."""

from collections.abc import Mapping
from hashlib import sha256
from inspect import getsource

from trader.predictions import SessionSignal
from trader.signals import Bar, Signal, SignalEvaluation
from trader_standard.bar_signals import compute_signal_evaluations
from trader_research.foundation.signal_callers import BAR, checked_signal_contract, signal_contract as signal_contract
from trader_research.foundation.signal_interfaces import (
    NUMERICAL as NUMERICAL,
    SESSION,
    NamedObservationSignal as NamedObservationSignal,
)


_BAR_EXAMPLE = '''from trader.signals import Signal, SignalEvaluation

class CloseChange(Signal):
    name = "close_change"
    window = 2

    def evaluate(self, bars):
        if len(bars) < self.window:
            raise ValueError("Two completed bars are required")
        return SignalEvaluation(bars[0].close - bars[1].close)

def build_component(parameters):
    return CloseChange()
'''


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
    if contract == BAR:
        source = "\n\n".join(getsource(item) for item in (Bar, Signal, SignalEvaluation, compute_signal_evaluations))
        return {"contract": BAR, "source": source, "source_sha256": sha256(source.encode()).hexdigest(),
                "source_modules": "trader.signals.bar, trader.signals.signal, trader_standard.bar_signals",
                "inheritance": "The factory must return a concrete subclass of trader.signals.Signal.",
                "example": _BAR_EXAMPLE, "caller": "trader_standard.bar_signals.compute_signal_evaluations",
                "input": "Sequence[Bar], latest first; compute all inputs from the reviewed completed window.",
                "output": "Return SignalEvaluation(value, observations). The name is stable and window is the approved positive bar count."}
    interface = SessionSignal if contract == SESSION else NamedObservationSignal
    source = getsource(interface)
    return {"contract": contract, "source": source, "source_sha256": sha256(source.encode()).hexdigest(),
            "example": _SESSION_EXAMPLE if contract == SESSION else _NUMERICAL_EXAMPLE,
            "inheritance": "Structural protocol. Implement this signature. Use the approved parameters and equations."}
