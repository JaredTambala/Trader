"""SMA crossover signal."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from trader.indicators import IndicatorObservation
from trader.signals import Bar, Signal, SignalEvaluation

from trader_standard.indicators import SmaIndicator


@dataclass(frozen=True)
class SmaCrossoverSignal(Signal):
    """Emit actions when short and long SMA series cross.

    Crosses above return `1.0`, crosses below return `-1.0`, and unchanged
    ordering returns `0.0`.
    """

    short: SmaIndicator
    long: SmaIndicator

    @property
    def name(self) -> str:
        """Return the stable signal name used in strategy and audit payloads."""
        return "sma_crossover"

    @property
    def window(self) -> int:
        """Return the larger SMA window plus one bar needed to detect a crossover."""
        return max(self.short.window, self.long.window) + 1

    def evaluate(self, bars: Sequence[Bar]) -> SignalEvaluation:
        """Return the action and audit observations from one finite-window calculation."""
        short_series = self.short.compute_series(bars)
        long_series = self.long.compute_series(bars)
        if len(short_series) < 2 or len(long_series) < 2:
            raise ValueError("Insufficient bars for SMA crossover computation")

        prev_short = short_series[1]
        prev_long = long_series[1]
        current_short = short_series[0]
        current_long = long_series[0]

        if prev_short <= prev_long and current_short > current_long:
            action = 1.0
        elif prev_short >= prev_long and current_short < current_long:
            action = -1.0
        else:
            action = 0.0

        bar_ts = bars[0].ts
        observations = (
            IndicatorObservation(
                indicator_name=f"sma_short_{self.short.period}",
                ts=bar_ts,
                value=float(short_series[0]),
                payload={"display": {'pane': 'price', 'scale_group': 'price', 'unit': 'price', 'series_kind': 'line'}, "base_indicator": "sma", "period": self.short.period, "role": "short"},
            ),
            IndicatorObservation(
                indicator_name=f"sma_long_{self.long.period}",
                ts=bar_ts,
                value=float(long_series[0]),
                payload={"display": {'pane': 'price', 'scale_group': 'price', 'unit': 'price', 'series_kind': 'line'}, "base_indicator": "sma", "period": self.long.period, "role": "long"},
            ),
        )
        return SignalEvaluation(action, observations)
