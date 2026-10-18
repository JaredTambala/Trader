"""EMA crossover signal."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from trader.indicators import IndicatorObservation
from trader.signals import Bar, Signal, SignalEvaluation

from trader_standard.indicators import EmaIndicator


@dataclass(frozen=True)
class EmaCrossoverSignal(Signal):
    """Emit actions when fast and slow EMA series cross.

    Crosses above return `1.0`, crosses below return `-1.0`, and unchanged
    ordering returns `0.0`.
    """

    fast: EmaIndicator
    slow: EmaIndicator

    @property
    def name(self) -> str:
        """Return a parameterized signal name for audit, strategy, and metadata payloads."""
        return f"ema_crossover_{self.fast.period}_{self.slow.period}"

    @property
    def window(self) -> int:
        """Return the larger EMA window plus one bar needed to detect a crossover."""
        return max(self.fast.window, self.slow.window) + 1

    def evaluate(self, bars: Sequence[Bar]) -> SignalEvaluation:
        """Return the action and audit observations from one finite-window calculation."""
        fast_series = self.fast.compute_series(bars)
        slow_series = self.slow.compute_series(bars)
        if len(fast_series) < 2 or len(slow_series) < 2:
            raise ValueError("Insufficient bars for EMA crossover computation")
        prev_fast = fast_series[1]
        prev_slow = slow_series[1]
        current_fast = fast_series[0]
        current_slow = slow_series[0]
        if prev_fast <= prev_slow and current_fast > current_slow:
            action = 1.0
        elif prev_fast >= prev_slow and current_fast < current_slow:
            action = -1.0
        else:
            action = 0.0

        bar_ts = bars[0].ts
        observations = (
            IndicatorObservation(
                indicator_name=f"ema_fast_{self.fast.period}",
                ts=bar_ts,
                value=float(fast_series[0]),
                payload={"display": {'pane': 'price', 'scale_group': 'price', 'unit': 'price', 'series_kind': 'line'}, "base_indicator": "ema", "period": self.fast.period, "role": "fast"},
            ),
            IndicatorObservation(
                indicator_name=f"ema_slow_{self.slow.period}",
                ts=bar_ts,
                value=float(slow_series[0]),
                payload={"display": {'pane': 'price', 'scale_group': 'price', 'unit': 'price', 'series_kind': 'line'}, "base_indicator": "ema", "period": self.slow.period, "role": "slow"},
            ),
        )
        return SignalEvaluation(action, observations)
