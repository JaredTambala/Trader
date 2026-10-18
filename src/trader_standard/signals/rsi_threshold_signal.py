"""RSI threshold signal."""

from __future__ import annotations

from dataclasses import dataclass
from trader.indicators import IndicatorObservation
from typing import Sequence

from trader.signals import Bar, Signal, SignalEvaluation

from trader_standard.indicators import RsiIndicator


@dataclass(frozen=True)
class RsiThresholdSignal(Signal):
    """Emit long/exit actions from RSI threshold crossings.

    Values at or below `oversold` return `1.0`; values at or above `overbought`
    return `-1.0`; middle-band values return `0.0`.
    """

    indicator: RsiIndicator
    oversold: float = 30.0
    overbought: float = 70.0
    name_override: str | None = None

    @property
    def name(self) -> str:
        """Return the override or parameterized RSI threshold name for strategy audit payloads."""
        if self.name_override:
            return self.name_override
        return (
            f"rsi_threshold_{self.indicator.period}_"
            f"{_format_threshold(self.oversold)}_{_format_threshold(self.overbought)}"
        )

    @property
    def window(self) -> int:
        """Return the underlying RSI warmup window required for threshold signal evaluation."""
        return self.indicator.window

    def evaluate(self, bars: Sequence[Bar]) -> SignalEvaluation:
        """Return the action and audit observations from one finite-window calculation."""
        series = self.indicator.compute_series(bars)
        value = series[0]
        if value <= self.oversold:
            action = 1.0
        elif value >= self.overbought:
            action = -1.0
        else:
            action = 0.0

        observations = (IndicatorObservation(f"rsi_{self.indicator.period}", bars[0].ts, float(series[0]),
                                     payload={"display": {'pane': 'secondary', 'scale_group': 'momentum', 'unit': 'index', 'series_kind': 'line'}}),)
        return SignalEvaluation(action, observations)


def _format_threshold(value: float) -> str:
    return str(value).replace(".", "_")
