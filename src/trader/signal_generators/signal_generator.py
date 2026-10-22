"""Pure signal-generation contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Mapping, Sequence

from trader.signals import Bar, Signal, SignalEvaluation


class SignalGenerator(ABC):
    """Evaluate maintained signals over caller-supplied bounded bar windows.

    The generator owns signal definitions only. It does not load bars, receive
    an event store, or persist evidence; the strategy host owns those effects.
    Windows are latest-first and already bounded by the host.
    """

    @property
    @abstractmethod
    def signals(self) -> Sequence[Signal]:
        """Return signal definitions in deterministic evaluation order."""

    @abstractmethod
    def evaluate(
        self,
        bars_by_symbol: Mapping[str, Sequence[Bar]],
    ) -> Mapping[str, Mapping[str, SignalEvaluation]]:
        """Evaluate all configured signals for supplied latest-first windows."""

    def evaluate_for_symbol(
        self,
        symbol: str,
        bars: Sequence[Bar],
    ) -> Mapping[str, SignalEvaluation] | None:
        """Evaluate one symbol without loading or persisting anything."""
        return self.evaluate({symbol: bars}).get(symbol)
