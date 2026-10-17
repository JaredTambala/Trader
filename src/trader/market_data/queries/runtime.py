"""Stored bar windows and price reads for runtime and replay consumers.

Raw rows remain interval-start labelled. Only the recent-reader boundary attaches
completed-information timing; bulk replay and source-aware capture retain their
separate semantics.
"""
from __future__ import annotations

from trader.market_data.diagnostics import emit, observed
from datetime import datetime
from typing import Sequence

from trader.event_store import EventStore
from trader.signals import Bar
from trader.market_data.recent_bars import normalize_asset_class
from .domain import _required_datetime
from .sql import _bar_table_name


def bar_table_name(asset_class: str) -> str:
    """Select the fixed stock or crypto table from an asset-class alias."""
    return _bar_table_name(normalize_asset_class(asset_class))


def _row_to_bar(row: Sequence[object]) -> Bar:
    """Convert a SQL bar row into the internal latest-first Bar primitive."""
    return Bar(
        ts=_required_datetime(row[0]),  # type: ignore[arg-type]
        open=float(row[1]),
        high=float(row[2]),
        low=float(row[3]),
        close=float(row[4]),
        volume=float(row[5]),
        vwap=float(row[6]) if row[6] is not None else None,
        trade_count=float(row[7]) if row[7] is not None else None,
    )


def _param_placeholder(connection: object) -> str:
    """Return the SQL parameter placeholder for the active backend."""
    module = connection.__class__.__module__
    if module.startswith(("duckdb", "_duckdb")):
        return "?"
    return "%s"


def fetch_recent_bar_rows(event_store: EventStore, *, asset_class: str, symbol: str,
                          timeframe: str, cutoff: datetime, limit: int, inclusive: bool = True) -> list[Bar]:
    """Read latest-first raw bars at or before an explicit interval-start cutoff."""
    connection = getattr(event_store, "connection", lambda: None)()
    if connection is None:
        return []
    if not hasattr(connection, "cursor"):
        emit("data.query.unavailable", "Bar query requires a SQL connection", level="WARNING", reason="unsupported_connection")
        return []
    placeholder = _param_placeholder(connection)
    comparison = "<=" if inclusive else "<"
    with connection.cursor() as cursor:
        cursor.execute(
            f"""SELECT ts, open, high, low, close, volume, vwap, trade_count
                FROM {bar_table_name(asset_class)}
                WHERE symbol = {placeholder}
                  AND COALESCE(timeframe, '1Min') = {placeholder}
                  AND ts {comparison} {placeholder}
                ORDER BY ts DESC LIMIT {placeholder}""",
            [symbol, timeframe, cutoff, limit],
        )
        return [_row_to_bar(row) for row in cursor.fetchall()]


@observed("data.query.window")
def load_bar_window(
    event_store: EventStore,
    asset_class: str,
    symbols: Sequence[str],
    timeframe: str,
    start: datetime,
    end: datetime,
    *,
    lookback_bars: int = 0,
) -> dict[str, list[Bar]]:
    """Load historical bars for each symbol with optional pre-window lookback.

    Bars inside `[start, end]` drive replay timestamps. `lookback_bars` prepends
    earlier bars for indicators that need warmup history without allowing those
    pre-window bars to create decision cycles.
    """
    table = bar_table_name(asset_class)
    connection = getattr(event_store, "connection", lambda: None)()
    if connection is None:
        emit("data.query.unavailable", "Window query requires a store connection", level="WARNING", reason="connection_unavailable")
        return {}
    start_ts = _required_datetime(start)
    end_ts = _required_datetime(end)
    bars_by_symbol: dict[str, list[Bar]] = {symbol: [] for symbol in symbols}
    if not hasattr(connection, "cursor"):
        emit("data.query.unavailable", "Window query requires a SQL connection", level="WARNING", reason="unsupported_connection")
        return bars_by_symbol
    placeholder = _param_placeholder(connection)
    with connection.cursor() as cursor:
        for symbol in symbols:
            cursor.execute(
                f"""
                SELECT ts, open, high, low, close, volume, vwap, trade_count
                FROM {table}
                WHERE symbol = {placeholder}
                  AND COALESCE(timeframe, '1Min') = {placeholder}
                  AND ts >= {placeholder}
                  AND ts <= {placeholder}
                ORDER BY ts ASC
                """,
                [symbol.upper(), timeframe, start_ts, end_ts],
            )
            rows = cursor.fetchall()
            bars = [_row_to_bar(row) for row in rows]
            if lookback_bars > 0:
                pre_bars = list(reversed(fetch_recent_bar_rows(
                    event_store, asset_class=asset_class, symbol=symbol.upper(),
                    timeframe=timeframe, cutoff=start_ts, limit=lookback_bars, inclusive=False,
                )))
                bars = pre_bars + bars
            bars_by_symbol[symbol] = bars
            emit("data.query.symbol", "Historical bars loaded", level="DEBUG", symbol=symbol, rows_accepted=len(bars))
    emit("data.query.loaded", "Historical window loaded including requested warmup",
         rows_accepted=sum(len(bars) for bars in bars_by_symbol.values()),
         missing_symbols=sum(not bars for bars in bars_by_symbol.values()),
         symbol_count=len(symbols), timeframe=timeframe, window_start=start_ts.isoformat(), window_end=end_ts.isoformat())
    return bars_by_symbol


def fetch_latest_prices(
    event_store: EventStore,
    asset_class: str,
    symbols: Sequence[str],
    timeframe: str,
) -> dict[str, tuple[datetime, float]]:
    """Fetch latest known close prices for portfolio valuation."""
    table = bar_table_name(asset_class)
    connection = getattr(event_store, "connection", lambda: None)()
    if connection is None:
        return {}

    latest: dict[str, tuple[datetime, float]] = {}
    for symbol in symbols:
        if not hasattr(connection, "cursor"):
            continue
        with connection.cursor() as cursor:
            placeholder = _param_placeholder(connection)
            cursor.execute(
                f"""
                SELECT ts, close
                FROM {table}
                WHERE symbol = {placeholder}
                  AND COALESCE(timeframe, '1Min') = {placeholder}
                ORDER BY ts DESC
                LIMIT 1
                """,
                [symbol.upper(), timeframe],
            )
            row = cursor.fetchone()
            if row:
                latest[symbol] = (_required_datetime(row[0]), float(row[1]))  # type: ignore[arg-type]
    return latest


def fetch_first_prices(
    event_store: EventStore,
    asset_class: str,
    symbols: Sequence[str],
    timeframe: str,
    start: datetime,
) -> dict[str, float]:
    """Fetch the first persisted close at or after the backtest start."""
    table = bar_table_name(asset_class)
    connection = getattr(event_store, "connection", lambda: None)()
    if connection is None:
        return {}

    first: dict[str, float] = {}
    for symbol in symbols:
        if not hasattr(connection, "cursor"):
            continue
        with connection.cursor() as cursor:
            placeholder = _param_placeholder(connection)
            cursor.execute(
                f"""
                SELECT close
                FROM {table}
                WHERE symbol = {placeholder}
                  AND COALESCE(timeframe, '1Min') = {placeholder}
                  AND ts >= {placeholder}
                ORDER BY ts ASC
                LIMIT 1
                """,
                [symbol.upper(), timeframe, start],
            )
            row = cursor.fetchone()
            if row:
                first[symbol] = float(row[0])
    return first
