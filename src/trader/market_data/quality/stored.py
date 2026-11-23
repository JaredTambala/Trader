"""Typed market-data quality summaries over core market-data queries."""

from __future__ import annotations

from trader.market_data.queries.runtime import bar_table_name

from datetime import datetime
import json
from pathlib import Path
from typing import Any, Iterable, Mapping
from zoneinfo import ZoneInfo

from trader.config import build_config
from trader.event_store import EventStore, build_event_store
from trader.timeframes import normalize_timeframe
from trader.market_data.queries.stored import BarQuery, fetch_all_bars, normalize_bar_query
from trader.market_data.quality.config import (
    as_int as _as_int,
    get_section as _get_section,
    parse_datetime as _parse_datetime,
    parse_completeness_context as _parse_completeness_context,
    parse_gap_multipliers as _parse_gap_multipliers,
    parse_sessions as _parse_sessions,
    parse_symbols as _parse_symbols,
)
from trader.market_data.quality.gaps import (
    DEFAULT_MAX_GAP_SAMPLES,
    BarObservation,
    CompletenessContext,
    DataQualitySummary,
    GapRecord,
    SessionWindow,
    analyze_gaps as _analyze_gaps,
)
from trader.market_data.quality.reports import build_quality_report as _build_report
from trader.market_data.quality.summary import (
    SymbolQualitySummary,
    _expected_bar_count as _expected_bar_count,
    _fixed_interval_seconds as _fixed_interval_seconds,
    _is_complete as _is_complete,
    _report_id as _report_id,
    _summarize_symbol as _summarize_symbol,
    _symbol_warnings as _symbol_warnings,
    summarize_bar_quality_from_timestamps,
)


from trader.market_data.diagnostics import emit, observed

__all__ = [
    "BarObservation",
    "CompletenessContext",
    "DataQualitySummary",
    "GapRecord",
    "SessionWindow",
    "SymbolQualitySummary",
    "run_data_quality",
    "summarize_bar_quality",
    "write_data_quality_report",
]


@observed("data.quality")
def summarize_bar_quality(event_store: EventStore, query: BarQuery) -> tuple[dict[str, Any], tuple[str, ...]]:
    """Summarize fixed-interval market-data quality for a bounded query.

    Args:
        event_store: Event store exposing a queryable market-data connection.
        query: Bounded market-data bar query.

    Returns:
        Tuple of quality report payload and non-fatal warnings.

    Raises:
        EventStoreConnectionUnavailable: If no queryable connection is available.
        MarketDataQueryValidationError: If the query is invalid.
    """
    normalized = normalize_bar_query(query)
    bars = fetch_all_bars(event_store, normalized)
    timestamps_by_symbol: dict[str, set[datetime]] = {symbol: set() for symbol in normalized.symbols}
    observations_by_symbol: dict[str, list[BarObservation]] = {
        symbol: [] for symbol in normalized.symbols
    }
    for bar in bars:
        timestamps_by_symbol.setdefault(bar.symbol, set()).add(bar.ts)
        observations_by_symbol.setdefault(bar.symbol, []).append(
            BarObservation(
                ts=bar.ts,
                volume=bar.volume,
                trade_count=bar.trade_count,
                source=bar.source,
            )
        )

    report, warnings = summarize_bar_quality_from_timestamps(
        normalized,
        timestamps_by_symbol,
        observations_by_symbol=observations_by_symbol,
    )
    emit("data.quality.coverage", "Stored data coverage assessed",
         level="INFO" if report["complete"] else "WARNING", report_id=report["report_id"],
         rows_accepted=report["total_bars"], complete=report["complete"],
         missing_gaps=report["missing_gap_count"], expected_gaps=report["expected_gap_count"],
         max_gap_seconds=report["max_gap_seconds"], warning_count=len(warnings),
         symbol_count=len(normalized.symbols), timeframe=normalized.timeframe,
         source=normalized.source, window_start=normalized.start.isoformat(), window_end=normalized.end.isoformat())
    return report, warnings


@observed("data.quality.command")
def run_data_quality(config_data: Mapping[str, object]) -> dict[str, object]:
    """Run configured bar-coverage checks and return a JSON-ready report.

    The function builds runtime config, reads the `data_quality` section, loads
    stored bar timestamps per symbol, classifies timestamp gaps using timeframe
    and optional session-window rules, logs summaries, and closes the event
    store before returning the structured report.
    """
    config = build_config(config_data)
    quality = _get_section(config_data, "data_quality")
    symbols = _parse_symbols(quality.get("symbols") or config.market_data_symbols)
    if not symbols:
        raise ValueError("data_quality.symbols is required")
    asset_class = str(quality.get("asset_class", config.market_data_asset_class)).lower()
    timeframe = normalize_timeframe(str(quality.get("timeframe", config.strategy_timeframe)))
    start = _parse_datetime(quality.get("start"))
    end = _parse_datetime(quality.get("end"))
    max_gap_logs = _as_int(quality.get("max_gap_logs"), 50)
    raw_sample_limit = quality.get("max_gap_samples")
    if isinstance(raw_sample_limit, bool) or (
        raw_sample_limit is not None and not isinstance(raw_sample_limit, (int, str))
    ):
        raise ValueError("data_quality.max_gap_samples must be a non-negative integer")
    max_gap_samples = _as_int(raw_sample_limit, DEFAULT_MAX_GAP_SAMPLES)
    if max_gap_samples < 0:
        raise ValueError("data_quality.max_gap_samples must be a non-negative integer")
    multipliers = _parse_gap_multipliers(quality.get("gap_multipliers"))
    sessions = _parse_sessions(quality.get("sessions"))
    completeness = _parse_completeness_context(quality.get("completeness"))

    event_store = build_event_store(config)
    summaries: list[DataQualitySummary] = []
    gaps_by_symbol: dict[str, list[GapRecord]] = {}
    try:
        for symbol in symbols:
            observations = _fetch_observations(
                event_store,
                asset_class,
                symbol,
                timeframe,
                start=start,
                end=end,
            )
            timestamps = [observation.ts for observation in observations]
            summary, gaps = _analyze_gaps(
                symbol=symbol,
                timestamps=timestamps,
                asset_class=asset_class,
                timeframe=timeframe,
                multipliers=multipliers,
                sessions=sessions,
                max_gap_samples=max_gap_samples,
                context=completeness,
                observations=observations,
            )
            _log_summary(summary)
            _log_gaps(gaps, max_gap_logs=max_gap_logs, total_count=summary.missing_gaps + summary.expected_gaps)
            summaries.append(summary)
            gaps_by_symbol[symbol] = gaps
    finally:
        event_store.close()
    return _build_report(
        symbols=symbols,
        asset_class=asset_class,
        timeframe=timeframe,
        start=start,
        end=end,
        summaries=summaries,
        gaps_by_symbol=gaps_by_symbol,
        max_gap_samples=max_gap_samples,
        generated_at=datetime.now(tz=ZoneInfo("UTC")),
    )


def write_data_quality_report(report: Mapping[str, object], path: str | Path) -> Path:
    """Write a data-quality report to JSON, creating parent directories.

    Returns:
        The normalized output path after the report has been written.
    """
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return output_path


def _fetch_observations(
    event_store: EventStore,
    asset_class: str,
    symbol: str,
    timeframe: str,
    *,
    start: datetime | None,
    end: datetime | None,
) -> list[BarObservation]:
    """Fetch stored bar facts for one symbol/timeframe in ascending order."""
    table = bar_table_name(asset_class)
    connection = getattr(event_store, "connection", lambda: None)()
    if connection is None or not hasattr(connection, "cursor"):
        emit("data.quality.unavailable", "Quality query requires a store connection", level="WARNING", reason="connection_unavailable")
        return []

    placeholder = _param_placeholder(connection)
    filters = [f"symbol = {placeholder}", f"COALESCE(timeframe, '1Min') = {placeholder}"]
    params: list[object] = [symbol.upper(), timeframe]
    if start is not None:
        filters.append(f"ts >= {placeholder}")
        params.append(start)
    if end is not None:
        filters.append(f"ts <= {placeholder}")
        params.append(end)
    where_clause = " AND ".join(filters)
    query = f"""
        SELECT ts, volume, trade_count, source
        FROM {table}
        WHERE {where_clause}
        ORDER BY ts ASC
    """
    with connection.cursor() as cursor:
        cursor.execute(query, params)
        return [
            BarObservation(
                ts=_normalize_timestamp(row[0]),
                volume=float(row[1]) if row[1] is not None else None,
                trade_count=float(row[2]) if row[2] is not None else None,
                source=str(row[3]) if row[3] is not None else None,
            )
            for row in cursor.fetchall()
        ]


def _log_summary(summary: DataQualitySummary) -> None:
    """Emit one concise operator log line for a symbol quality summary."""
    emit("data.quality.symbol", "Symbol coverage assessed", symbol=summary.symbol,
         rows_accepted=summary.total_bars, missing_gaps=summary.missing_gaps,
         expected_gaps=summary.expected_gaps, max_gap_seconds=summary.max_gap.total_seconds() if summary.max_gap else None)


def _log_gaps(gaps: Iterable[GapRecord], *, max_gap_logs: int, total_count: int) -> None:
    """Preserve bounded gap details; expected closures are DEBUG, defects WARNING."""
    logged_count = 0
    for gap in gaps:
        if logged_count >= max_gap_logs:
            break
        logged_count += 1
        emit("data.quality.gap", "Classified observation gap",
             level="DEBUG" if gap.classification == "exchange_closure" else "WARNING",
             symbol=gap.symbol, reason=gap.classification, previous_ts=gap.prev_ts.isoformat(),
             next_ts=gap.next_ts.isoformat(), delta_seconds=gap.delta.total_seconds(),
             threshold_seconds=gap.threshold.total_seconds())
    if total_count > logged_count:
        emit("data.quality.gaps_suppressed", "Additional gap details suppressed", level="WARNING",
             suppressed_count=total_count-logged_count)


def _param_placeholder(connection: object) -> str:
    """Return the SQL parameter placeholder for the active backend."""
    module = connection.__class__.__module__
    if module.startswith("duckdb"):
        return "?"
    return "%s"


def _normalize_timestamp(value: datetime) -> datetime:
    """Normalize timestamp values to UTC-aware datetimes."""
    if value.tzinfo is None:
        return value.replace(tzinfo=ZoneInfo("UTC"))
    return value.astimezone(ZoneInfo("UTC"))


if __name__ == "__main__":
    raise SystemExit(
        "trader.market_data.quality.stored is a library module. "
        "Use run_data_quality.py (external entrypoint) to run checks."
    )
