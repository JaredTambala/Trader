"""Signal interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Sequence

from trader.indicators import IndicatorObservation

from .bar import Bar


@dataclass(frozen=True)
class SignalEvaluation:
    """One scalar decision and the typed observations from the same calculation.

    Supply observations as a tuple. They describe this finite input window only;
    no mutable indicator cache or history shared between runs is implied.
    """

    value: float
    observations: tuple[IndicatorObservation, ...] = ()


class Signal(ABC):
    """Computes a scalar value from a window of OHLCV bars.

    Signals may compose indicators (e.g., SMA crossover) without caching.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the stable human-readable signal name used in strategy and audit payloads."""

    @property
    @abstractmethod
    def window(self) -> int:
        """Return the minimum latest-first bar count required before signal computation runs."""

    @abstractmethod
    def evaluate(self, bars: Sequence[Bar]) -> SignalEvaluation:
        """Compute a scalar and its evidence together from one bar window.

        Args:
            bars: Bars in descending timestamp order (latest first).

        Returns:
            Scalar signal value and typed observations with producer-declared
            metadata, reusing calculated indicator series. Implementations may
            return no observations. Raise when the signal cannot be evaluated.
        """
