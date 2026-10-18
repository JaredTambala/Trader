"""SMA stretch signal."""

from __future__ import annotations

from dataclasses import dataclass
from trader.indicators import IndicatorObservation
from typing import Sequence

from trader.signals import Bar, Signal, SignalEvaluation

from trader_standard.indicators import SmaIndicator


@dataclass(frozen=True)
class SmaStretchSignal(Signal):
    """Emit actions from price stretch around a simple moving average.

    Prices sufficiently below the SMA return `1.0`; prices sufficiently above
    return `-1.0`; values inside the band return `0.0`.
    """

    indicator: SmaIndicator
    min_pct_below: float = 0.02
    min_pct_above: float = 0.0

    @property
    def name(self) -> str:
        """Return a parameterized SMA stretch name for strategy and audit event payloads."""
        below = str(self.min_pct_below).replace(".", "_")
        above = str(self.min_pct_above).replace(".", "_")
        return f"sma_stretch_{self.indicator.period}_{below}_{above}"

    @property
    def window(self) -> int:
        """Return the underlying SMA warmup window required for stretch signal evaluation."""
        return self.indicator.window

    def evaluate(self, bars: Sequence[Bar]) -> SignalEvaluation:
        """Return the action and audit observations from one finite-window calculation."""
        series = self.indicator.compute_series(bars)
        if not series:
            raise ValueError("Insufficient bars for SMA stretch computation")
        current_sma = series[0]
        current_close = float(bars[0].close)
        if current_close <= current_sma * (1.0 - self.min_pct_below):
            action = 1.0
        elif current_close >= current_sma * (1.0 + self.min_pct_above):
            action = -1.0
        else:
            action = 0.0

        stretch_pct = 0.0 if current_sma == 0.0 else (current_close - current_sma) / current_sma
        bar_ts = bars[0].ts
        observations = (
            IndicatorObservation(f"sma_mean_{self.indicator.period}", bar_ts, float(current_sma),
                                 payload={"display": {'pane': 'price', 'scale_group': 'price', 'unit': 'price', 'series_kind': 'line'}}),
            IndicatorObservation(f"sma_stretch_pct_{self.indicator.period}", bar_ts, float(stretch_pct),
                                 payload={"display": {'pane': 'secondary', 'scale_group': 'stretch', 'unit': 'ratio', 'series_kind': 'line'}}),
        )
        return SignalEvaluation(action, observations)
