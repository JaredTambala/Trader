"""Pure query, row, and replay-schedule helpers for backtest market data."""

from __future__ import annotations

from datetime import datetime
from typing import Mapping, Sequence

from ..signals import Bar
from ..market_data.availability import bar_available_at
from .replay import _normalize_timestamp

def _build_symbol_schedule(
    bars_by_symbol: Mapping[str, Sequence[Bar]],
    start: datetime,
    end: datetime,
) -> dict[datetime, list[str]]:
    """Build replay timestamps from loaded bars inside the requested window."""
    start_ts = _normalize_timestamp(start)
    end_ts = _normalize_timestamp(end)
    schedule: dict[datetime, list[str]] = {}
    for symbol, bars in bars_by_symbol.items():
        for bar in bars:
            bar_ts = bar_available_at(bar)
            if bar_ts < start_ts or bar_ts > end_ts:
                continue
            schedule.setdefault(bar_ts, []).append(symbol)
    return schedule
