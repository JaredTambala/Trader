"""Shared helpers for standard bar-backed signal computation."""

from __future__ import annotations

from trader.operational import operational_event

from datetime import datetime, timezone
from typing import Sequence

from trader.event_store import EventStore
from trader.market_data import RecentBarReader, RecentBarRequest, StoredRecentBarReader
from trader.signals import Bar, Signal, SignalEvaluation


def _require_bar_signals(signals: Sequence[Signal]) -> None:
    if any(not isinstance(signal, Signal) for signal in signals):
        raise TypeError("Bar evaluation requires a trader.signals.Signal subclass")


def max_window_for_signals(signals: Sequence[Signal]) -> int:
    """Return the largest bar lookback required by a non-empty signal set."""
    if not signals:
        raise ValueError("At least one Signal must be provided")
    _require_bar_signals(signals)
    return max(signal.window for signal in signals)


def fetch_recent_bars(
    event_store: EventStore,
    *,
    asset_class: str,
    symbol: str,
    timeframe: str,
    limit: int,
    as_of_ts: datetime | None = None,
    recent_bar_reader: RecentBarReader | None = None,
) -> list[Bar]:
    """Fetch recent OHLCV bars for a symbol/timeframe in latest-first order.

    Stored/provider bars are interval-start labelled. Only intervals completed by
    `as_of_ts` (or the current UTC clock when omitted) are returned. A supplied
    reader owns explicit interval timing, including retained end-labelled data.
    """
    if recent_bar_reader is not None and as_of_ts is None:
        raise ValueError("recent-bar reader calls require an as_of_ts")
    reader = recent_bar_reader or StoredRecentBarReader(event_store)
    request = RecentBarRequest(
        symbol=symbol, asset_class=asset_class,
        timeframe=timeframe, as_of_ts=as_of_ts or datetime.now(timezone.utc), limit=limit,
    )
    return list(reader.read(request))


def compute_signal_evaluations(
    *,
    signals: Sequence[Signal],
    bars: Sequence[Bar],
    symbol: str | None = None,
) -> dict[str, SignalEvaluation]:
    """Evaluate signals without persistence or runtime authority.

    The returned evaluations contain the scalar and typed indicator observations
    from the same bounded latest-first bar window. Hosts decide whether and where
    to persist those values.
    """
    _require_bar_signals(signals)
    output: dict[str, SignalEvaluation] = {}
    for signal in signals:
        try:
            evaluation = signal.evaluate(bars[: signal.window])
            if not isinstance(evaluation, SignalEvaluation):
                raise TypeError("Signal.evaluate must return SignalEvaluation")
            output[signal.name] = evaluation
        except Exception:
            operational_event(
                'trader_standard.bar_signals.signal_compute_failed',
                'Signal compute failed',
                level='WARNING',
                fields={'signal': signal.name, 'symbol': symbol or '<unknown>'},
            )
    return output
