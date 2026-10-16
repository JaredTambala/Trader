"""OHLCV bar primitives."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class BarTiming:
    """Separate the observed interval from the earliest usable information time.

    Attributes:
        interval_start: Inclusive observation boundary.
        interval_end: Exclusive observation boundary.
        available_at: Earliest decision allowed to consume the completed OHLCV.
    """

    interval_start: datetime
    interval_end: datetime
    available_at: datetime

    def __post_init__(self) -> None:
        """Reject ambiguous clocks and availability before completion."""
        for name in ("interval_start", "interval_end", "available_at"):
            value = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("Bar timing requires timezone-aware timestamps")
            object.__setattr__(self, name, value.astimezone(timezone.utc))
        if not self.interval_start < self.interval_end <= self.available_at:
            raise ValueError("Bar timing requires interval_start < interval_end <= available_at")


@dataclass(frozen=True)
class Bar:
    """Normalized OHLCV input consumed by indicators and strategies.

    Bars are generally passed latest-first. Optional `vwap` and `trade_count`
    fields preserve provider details when available without forcing every data
    source to supply them. ``ts`` remains the source label; ``timing`` describes
    the interval and earliest permitted use once normalized at a runtime boundary.
    """

    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    vwap: float | None
    trade_count: float | None

    timing: BarTiming | None = None
