"""In-memory recent-bar reads for deterministic backtest replay."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping, Sequence

from ..market_data import RecentBarReader, RecentBarRequest
from ..market_data.availability import completed_bar, bar_available_at
from ..market_data.recent_bars import normalize_asset_class
from ..signals import Bar
from ..timeframes import normalize_timeframe


@dataclass(frozen=True)
class RecentBarReadStats:
    """Counters proving replay bar reads are served without database queries."""

    request_count: int
    bars_returned: int

    @property
    def query_count(self) -> int:
        """Expose the read count using qualification terminology."""
        return self.request_count


class InMemoryRecentBarReader(RecentBarReader):
    """Serve bounded latest-first windows from the runner's loaded bar objects."""

    def __init__(
        self,
        *,
        bars_by_symbol: Mapping[str, Sequence[Bar]],
        asset_class: str,
        timeframe: str,
    ) -> None:
        """Normalize interval timing and index bars in availability order."""
        self._bars_by_symbol = {
            str(symbol).strip().upper(): tuple(completed_bar(bar, timeframe) for bar in bars)
            for symbol, bars in bars_by_symbol.items()
        }
        self._asset_class = normalize_asset_class(asset_class)
        self._timeframe = normalize_timeframe(str(timeframe).strip())
        self._timestamps_by_symbol = {
            str(symbol).strip().upper(): tuple(bar_available_at(bar) for bar in bars)
            for symbol, bars in self._bars_by_symbol.items()
        }
        if any(tuple(sorted(times)) != times for times in self._timestamps_by_symbol.values()):
            raise ValueError("Replay bars must be ordered by availability")
        self._request_count = 0
        self._bars_returned = 0

    def at_cutoff(self, cutoff: datetime) -> RecentBarReader:
        """Bind the strategy-facing reader to one decision; future requests fail."""
        return _DecisionBarReader(self, _normalize_timestamp(cutoff))

    @property
    def stats(self) -> RecentBarReadStats:
        """Return immutable read counters for runtime qualification."""
        return RecentBarReadStats(
            request_count=self._request_count,
            bars_returned=self._bars_returned,
        )

    def read(self, request: RecentBarRequest) -> Sequence[Bar]:
        """Return a latest-first window with strict as-of and warmup semantics."""
        if request.asset_class != self._asset_class:
            raise ValueError(
                f"recent-bar reader asset class mismatch: expected {self._asset_class}, "
                f"received {request.asset_class}"
            )
        if request.timeframe != self._timeframe:
            raise ValueError(
                f"recent-bar reader timeframe mismatch: expected {self._timeframe}, "
                f"received {request.timeframe}"
            )
        symbol = request.symbol
        bars = self._bars_by_symbol.get(symbol, ())
        timestamps = self._timestamps_by_symbol.get(symbol, ())
        self._request_count += 1
        if not bars:
            return ()
        end_index = bisect_right(timestamps, request.as_of_ts)
        if end_index <= 0:
            return ()
        start_index = max(0, end_index - request.limit)
        window = tuple(reversed(bars[start_index:end_index]))
        self._bars_returned += len(window)
        return window


@dataclass(frozen=True)
class _DecisionBarReader:
    reader: InMemoryRecentBarReader
    cutoff: datetime

    def read(self, request: RecentBarRequest) -> Sequence[Bar]:
        """Reject a request beyond the decision's information boundary."""
        if request.as_of_ts > self.cutoff:
            raise ValueError("Recent-bar request exceeds the decision cutoff")
        return self.reader.read(request)


def _normalize_timestamp(value: datetime) -> datetime:
    """Normalize bar timestamps to UTC for bisect comparisons."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


__all__ = ["InMemoryRecentBarReader", "RecentBarReadStats"]
