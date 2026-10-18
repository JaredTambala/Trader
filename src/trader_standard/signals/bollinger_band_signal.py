"""Bollinger Band re-entry signal."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from trader.indicators import IndicatorObservation
from trader.signals import Bar, Signal, SignalEvaluation

from trader_standard.indicators import BollingerBandsIndicator


@dataclass(frozen=True)
class BollingerBandSignal(Signal):
    """Emit long/flat actions from Bollinger lower-band re-entry.

    The signal returns `1.0` when price re-enters above the lower band and
    `-1.0` when price reaches the middle band, otherwise `0.0`.
    """

    indicator: BollingerBandsIndicator

    @property
    def name(self) -> str:
        """Return a parameterized Bollinger signal name for audit and strategy payloads."""
        mult = str(self.indicator.stddev_multiplier).replace(".", "_")
        return f"bollinger_band_{self.indicator.period}_{mult}"

    @property
    def window(self) -> int:
        """Return the indicator window plus one bar required for re-entry detection."""
        return self.indicator.window + 1

    def evaluate(self, bars: Sequence[Bar]) -> SignalEvaluation:
        """Return the action and audit observations from one finite-window calculation."""
        series = self.indicator.compute_series(bars)
        if len(series) < 2:
            raise ValueError("Insufficient bars for Bollinger Band computation")
        current = series[0]
        previous = series[1]
        current_close = float(bars[0].close)
        previous_close = float(bars[1].close)
        if previous_close < previous.lower and current_close >= current.lower:
            action = 1.0
        elif current_close >= current.middle:
            action = -1.0
        else:
            action = 0.0

        suffix = f"{self.indicator.period}_{str(self.indicator.stddev_multiplier).replace('.', '_')}"
        bar_ts = bars[0].ts
        observations = (
            IndicatorObservation(
                indicator_name=f"bollinger_middle_{suffix}", ts=bar_ts, value=current.middle,
                payload={"base_indicator": "bollinger", "component": "middle", "period": self.indicator.period,
                         "stddev_multiplier": self.indicator.stddev_multiplier,
                         "display": {"pane": "price", "scale_group": "price", "unit": "price", "series_kind": "line"}},
            ),
            IndicatorObservation(
                indicator_name=f"bollinger_upper_{suffix}", ts=bar_ts, value=current.upper,
                payload={"base_indicator": "bollinger", "component": "upper", "period": self.indicator.period,
                         "stddev_multiplier": self.indicator.stddev_multiplier,
                         "display": {"pane": "price", "scale_group": "price", "unit": "price", "series_kind": "line"}},
            ),
            IndicatorObservation(
                indicator_name=f"bollinger_lower_{suffix}", ts=bar_ts, value=current.lower,
                payload={"base_indicator": "bollinger", "component": "lower", "period": self.indicator.period,
                         "stddev_multiplier": self.indicator.stddev_multiplier,
                         "display": {"pane": "price", "scale_group": "price", "unit": "price", "series_kind": "line"}},
            ),
            IndicatorObservation(
                indicator_name=f"bollinger_bandwidth_{suffix}", ts=bar_ts, value=current.bandwidth,
                payload={"base_indicator": "bollinger", "component": "bandwidth", "period": self.indicator.period,
                         "stddev_multiplier": self.indicator.stddev_multiplier,
                         "display": {"pane": "secondary", "scale_group": "volatility", "unit": "ratio", "series_kind": "line"}},
            ),
        )
        return SignalEvaluation(action, observations)
