"""Pure payload and window helpers for market-data backfills."""

from __future__ import annotations

from datetime import datetime, timedelta
import calendar
import re
from typing import Mapping, Sequence

from alpaca.data.enums import DataFeed
from alpaca.data.timeframe import TimeFrame

from trader.timeframes import parse_timeframe
from .alpaca_payloads import build_alpaca_bar_event
from trader.market_data.domain import CryptoBarEvent, StockBarEvent

__all__ = [
    "_build_bar_event",
    "_normalize_bars",
    "_normalize_stock_feed",
    "_parse_datetime",
    "_parse_symbols_value",
    "_parse_timeframe",
    "_resolve_since",
    "_resolve_window_from_config",
    "_subtract_months",
]


def _normalize_bars(bars: object) -> Sequence[object]:
    """Normalize bar collections into a sequence."""
    if isinstance(bars, Sequence) and not isinstance(bars, (str, bytes)):
        return bars
    return [bars]


def _build_bar_event(
    asset_class: str,
    symbol: str,
    bar: object,
    ingested_at: datetime,
    source: str,
    timeframe: str | None = None,
) -> StockBarEvent | CryptoBarEvent | None:
    """Convert a bar payload into an event."""
    event = build_alpaca_bar_event(
        asset_class=asset_class.lower(), symbol=str(symbol), bar=bar,
        ingested_at=ingested_at, source=source, timeframe=timeframe or "",
    )
    if event is not None and not timeframe:
        kind = "crypto" if asset_class.lower() in {"crypto", "cryptocurrency"} else "stock"
        raise ValueError(f"timeframe is required for {kind} bars")
    return event


def _normalize_stock_feed(feed: str | None) -> DataFeed:
    """Normalize stock feed configuration for Alpaca requests."""
    if not feed:
        return DataFeed.IEX
    feed_value = feed.strip().lower()
    if feed_value == "sip":
        return DataFeed.SIP
    return DataFeed.IEX


def _parse_timeframe(value: str) -> TimeFrame:
    """Parse Alpaca timeframe strings like 5Min, 15T, 1Hour, 1Day, 1Week, 3Month."""
    return parse_timeframe(value)


def _parse_symbols_value(value: object | None) -> list[str] | None:
    """Parse optional backfill symbols from a comma string or sequence."""
    if value is None:
        return None
    if isinstance(value, str):
        symbols = [symbol.strip().upper() for symbol in value.split(",") if symbol.strip()]
        return symbols or None
    if isinstance(value, (list, tuple)):
        symbols = [str(symbol).strip().upper() for symbol in value if str(symbol).strip()]
        return symbols or None
    raise ValueError("backfill.symbols must be a string or list")


def _parse_datetime(value: str) -> datetime:
    """Parse ISO datetime config values, accepting a trailing `Z` UTC suffix."""
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


def _resolve_window_from_config(backfill: Mapping[str, object], now: datetime) -> tuple[datetime, datetime]:
    """Resolve the backfill window from YAML configuration."""
    start_value = backfill.get("start")
    end_value = backfill.get("end")
    if start_value or end_value:
        if not start_value:
            raise ValueError("backfill.start is required when backfill.end is provided")
        start = _parse_datetime(str(start_value))
        end = _parse_datetime(str(end_value)) if end_value else now
        return start, end
    since = str(backfill.get("since", "60m"))
    return _resolve_since(since, now)


def _resolve_since(value: str, now: datetime) -> tuple[datetime, datetime]:
    """Resolve a single since duration string into a time window."""
    raw = value.strip().lower()
    match = re.match(r"^(\d+)\s*([a-z]+)$", raw)
    if not match:
        raise ValueError(f"Invalid since value: {value}")
    amount = int(match.group(1))
    unit = match.group(2)
    if amount <= 0:
        raise ValueError("since must be positive")
    if unit in {"m", "min", "mins", "minute", "minutes"}:
        return now - timedelta(minutes=amount), now
    if unit in {"h", "hr", "hrs", "hour", "hours"}:
        return now - timedelta(hours=amount), now
    if unit in {"d", "day", "days"}:
        return now - timedelta(days=amount), now
    if unit in {"mo", "mon", "month", "months"}:
        return _subtract_months(now, amount), now
    raise ValueError(f"Invalid since unit: {unit}")


def _subtract_months(value: datetime, months: int) -> datetime:
    """Subtract calendar months from a datetime, clamping to month end."""
    if months <= 0:
        raise ValueError("months must be positive")
    total_months = value.year * 12 + (value.month - 1) - months
    year = total_months // 12
    month = total_months % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    day = min(value.day, last_day)
    return value.replace(year=year, month=month, day=day)
