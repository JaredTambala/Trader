"""MACD crossover signal."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from trader.indicators import IndicatorObservation
from trader.signals import Bar, Signal, SignalEvaluation

from trader_standard.indicators import MacdIndicator


@dataclass(frozen=True)
class MacdCrossoverSignal(Signal):
    """Emit actions when MACD crosses its signal line.

    The latest two MACD observations determine whether to return `1.0`, `-1.0`,
    or no-action `0.0`.
    """

    indicator: MacdIndicator

    @property
    def name(self) -> str:
        """Return a parameterized MACD crossover name for audit and strategy payloads."""
        return (
            f"macd_crossover_{self.indicator.fast_period}_"
            f"{self.indicator.slow_period}_{self.indicator.signal_period}"
        )

    @property
    def window(self) -> int:
        """Return the MACD warmup window plus one bar required for crossover detection."""
        return self.indicator.window + 1

    def evaluate(self, bars: Sequence[Bar]) -> SignalEvaluation:
        """Return the action and audit observations from one finite-window calculation."""
        series = self.indicator.compute_series(bars)
        if len(series) < 2:
            raise ValueError("Insufficient bars for MACD crossover computation")
        prev = series[1]
        current = series[0]
        if prev.macd_line <= prev.signal_line and current.macd_line > current.signal_line:
            action = 1.0
        elif prev.macd_line >= prev.signal_line and current.macd_line < current.signal_line:
            action = -1.0
        else:
            action = 0.0

        suffix = f"{self.indicator.fast_period}_{self.indicator.slow_period}_{self.indicator.signal_period}"
        observations = (
            IndicatorObservation(
                indicator_name=f"macd_{suffix}",
                ts=bars[0].ts,
                value=current.histogram,
                payload={
                    "display": {"pane": "secondary", "scale_group": "macd", "unit": "value", "series_kind": "bar"},
                    "fast_period": self.indicator.fast_period,
                    "slow_period": self.indicator.slow_period,
                    "signal_period": self.indicator.signal_period,
                    "macd_line": current.macd_line,
                    "signal_line": current.signal_line,
                    "histogram": current.histogram,
                },
            ),
        )
        return SignalEvaluation(action, observations)
