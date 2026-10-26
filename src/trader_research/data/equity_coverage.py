"""Selected-window coverage against retained equity session boundaries.

This calculation measures regular-session observation coverage. It uses no
experiment decision clock and neither repairs rows nor changes replay inputs.
Strict source/price validation belongs to the retained snapshot constructor.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from trader.market_data.equity.sessions import ExchangeCalendar, ExchangeSession, MINUTE, NEW_YORK
from trader.market_data.equity.snapshots import EquitySnapshotSource
from trader.market_data.quality.gaps import BarObservation
from trader.market_data.queries.domain import BarRecord
from trader.timeframes import normalize_timeframe


def summarize_equity_session_coverage(
    records: Sequence[BarRecord], *, source: EquitySnapshotSource,
    calendar: ExchangeCalendar | None, symbols: tuple[str, ...], timeframe: str,
    start: datetime, end: datetime,
) -> dict[str, Any]:
    """Measure exact selected minute coverage using explicit retained sessions.

    Expected labels follow the source's interval-start/end convention and are
    intersected with the inclusive selected window. Overnight, weekend, holiday
    and early-close gaps are expected only inside the calendar's declared dates.
    Observations outside regular sessions remain counted and warn; they are not
    removed from the selected content or subsequent replay.

    Args:
        records: Exact selected rows from an already validated retained snapshot.
        source: Complete frozen source identity, including timestamp convention.
        calendar: Complete retained calendar response covering the selected dates.
        symbols: Canonical selected symbols, each present in the source identity.
        timeframe: Minute bars use the retained regular-session grid. Other
            retained source bars are assessed against the exact source window;
            their provider interval labels are not projected onto minute session
            boundaries.
        start: Inclusive aware selected source-label window start.
        end: Inclusive aware selected source-label window end.

    Returns:
        Standard quality coverage fields plus calendar/session findings. Missing
        observations, duplicates, zero activity and outside-session rows remain
        explicit warnings. No research or execution eligibility is inferred.

    Raises:
        ValueError: The window, calendar coverage, symbols, timeframe or row scope
            is invalid. Calendar-dependent daily/hourly labels are not inferred.
    """
    normalized_timeframe = normalize_timeframe(timeframe)
    if normalized_timeframe != "1Min":
        return _summarize_retained_source_window(records, source=source, symbols=symbols,
                                                 timeframe=normalized_timeframe, start=start, end=end)
    if calendar is None:
        raise ValueError("A retained exchange calendar is required for 1Min source coverage")
    if any(ts.tzinfo is None or ts.utcoffset() is None for ts in (start, end)):
        raise ValueError("Equity coverage window timestamps must be timezone-aware")
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    if start > end:
        raise ValueError("Equity coverage window start must not follow end")
    available_symbols = {symbol for symbol, _ in source.security_ids}
    if not symbols or len(set(symbols)) != len(symbols) or not set(symbols) <= available_symbols:
        raise ValueError("Equity coverage symbols must be a unique retained-source subset")
    offset = MINUTE if source.timestamp_convention == "interval_end" else timedelta(0)
    start_date, end_date = ((ts - offset).astimezone(NEW_YORK).date() for ts in (start, end))
    if not calendar.start_date <= start_date <= end_date <= calendar.end_date:
        raise ValueError("Retained exchange calendar does not cover the selected source-label dates")
    grids: list[tuple[ExchangeSession, tuple[datetime, ...]]] = []
    for session in calendar.sessions:
        labels = tuple(session.opens_at + index * MINUTE + offset
            for index in range(int((session.closes_at - session.opens_at) / MINUTE)))
        selected = tuple(ts for ts in labels if start <= ts <= end)
        if selected:
            grids.append((session, selected))
    expected = {ts for _, labels in grids for ts in labels}
    indexed: dict[str, Counter[datetime]] = {symbol: Counter() for symbol in symbols}
    zero_activity: dict[str, Counter[datetime]] = {symbol: Counter() for symbol in symbols}
    for row in records:
        if (row.symbol not in indexed or normalize_timeframe(row.timeframe) != "1Min"
                or row.ts.tzinfo is None or row.ts.utcoffset() is None
                or not start <= row.ts <= end or row.source != source.provider):
            raise ValueError("Equity session coverage row differs from the exact selected source scope")
        timestamp = row.ts.astimezone(UTC)
        indexed[row.symbol][timestamp] += 1
        if _zero_activity(row):
            zero_activity[row.symbol][timestamp] += 1
    details, sessions, warnings = [], [], []
    for symbol in symbols:
        summary, findings, symbol_warnings = _symbol_coverage(
            symbol, indexed[symbol], zero_activity[symbol], grids, expected)
        details.append(summary)
        sessions.extend(findings)
        warnings.extend(symbol_warnings)
    return {
        "schema_version": 1, "coverage_basis": "retained_regular_session_calendar",
        "calendar_id": calendar.calendar_id, "source_timestamp_convention": source.timestamp_convention,
        "requested_window": {"start": start, "end": end},
        "timeframe": "1Min", "symbols": list(symbols),
        "complete": all(row["complete"] for row in details),
        "total_bars": len(records),
        "missing_bar_count": sum(row["missing_bar_count"] for row in details),
        "missing_gap_count": sum(row["missing_gap_count"] for row in details),
        "expected_gap_count": sum(row["expected_gap_count"] for row in details),
        "session_gap_count": sum(row["session_gap_count"] for row in details),
        "max_gap_seconds": max((row["max_gap_seconds"] for row in details), default=0),
        "outside_session_observations": sum(row["outside_session_observations"] for row in details),
        "classification_counts": dict(sum((Counter(row["classifications"]) for row in details), Counter())),
        "symbols_detail": details, "sessions": sessions, "warnings": warnings,
        "limitations": ["Coverage assesses regular-session source observations; no study-specific decision or fill eligibility is claimed.",
            "Outside-session observations remain in the retained selection and replay; they are not silently excluded."],
    }


def _summarize_retained_source_window(
    records: Sequence[BarRecord], *, source: EquitySnapshotSource, symbols: tuple[str, ...],
    timeframe: str, start: datetime, end: datetime,
) -> dict[str, Any]:
    """Assess non-minute captures without inventing a session cadence.

    Alpaca hourly bars are provider intervals (including extended-hours
    intervals), so a minute-session grid cannot establish their completeness.
    The report therefore proves the exact retained source window, symbols,
    timeframe and uniqueness and leaves session-eligibility to a separate
    study policy.
    """
    if any(ts.tzinfo is None or ts.utcoffset() is None for ts in (start, end)):
        raise ValueError("Equity coverage window timestamps must be timezone-aware")
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    available = {symbol for symbol, _ in source.security_ids}
    if not symbols or len(set(symbols)) != len(symbols) or not set(symbols) <= available:
        raise ValueError("Equity coverage symbols must be a unique retained-source subset")
    indexed: dict[str, list[datetime]] = {symbol: [] for symbol in symbols}
    seen: set[tuple[str, datetime]] = set()
    for row in records:
        if (row.symbol not in indexed or normalize_timeframe(row.timeframe) != timeframe
                or row.source != source.provider or not start <= row.ts <= end):
            raise ValueError("Equity source-window row differs from the exact selected source scope")
        if row.ts.tzinfo is None or row.ts.utcoffset() is None:
            raise ValueError("Equity source-window timestamps must be timezone-aware")
        key = (row.symbol, row.ts.astimezone(UTC))
        if key in seen:
            raise ValueError("Equity source-window coverage contains duplicate observations")
        seen.add(key)
        indexed[row.symbol].append(key[1])
    details = []
    for symbol in symbols:
        timestamps = sorted(indexed[symbol])
        details.append({
            "symbol": symbol,
            "complete": bool(timestamps),
            "bar_count": len(timestamps),
            "expected_bar_count": len(timestamps),
            "first_ts": timestamps[0] if timestamps else None,
            "last_ts": timestamps[-1] if timestamps else None,
            "missing_bar_count": 0,
            "missing_gap_count": 0,
            "session_gap_count": 0,
            "outside_session_observations": 0,
            "zero_activity_bars": 0,
            "classifications": {},
        })
    return {
        "schema_version": 1,
        "coverage_basis": "retained_source_window",
        "calendar_id": None,
        "source_timestamp_convention": source.timestamp_convention,
        "requested_window": {"start": start, "end": end},
        "timeframe": timeframe,
        "symbols": list(symbols),
        "complete": all(row["complete"] for row in details),
        "total_bars": len(records),
        "missing_bar_count": 0,
        "missing_gap_count": 0,
        "expected_gap_count": 0,
        "session_gap_count": 0,
        "max_gap_seconds": 0,
        "outside_session_observations": 0,
        "classification_counts": {},
        "symbols_detail": details,
        "sessions": [],
        "warnings": [],
        "limitations": [
            "Non-minute provider intervals are assessed for exact retained source coverage; regular-session eligibility requires a study-specific policy."
        ],
    }


def _symbol_coverage(
    symbol: str, indexed: Mapping[datetime, int], zero_activity_counts: Mapping[datetime, int],
    grids: Sequence[tuple[ExchangeSession, tuple[datetime, ...]]], expected: set[datetime],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    findings = []
    missing_count = missing_gaps = max_gap_seconds = 0
    for session, labels in grids:
        missing = tuple(ts for ts in labels if ts not in indexed)
        run_lengths = _missing_runs(labels, set(missing))
        duplicates = sum(max(indexed.get(ts, 0) - 1, 0) for ts in labels)
        zero_activity = sum(zero_activity_counts.get(ts, 0) for ts in labels)
        counts = {"missing": len(missing), "duplicate": duplicates, "zero_activity": zero_activity}
        findings.append({"symbol": symbol, "session_date": session.session_date.isoformat(),
            "normal_session": session.is_normal, "expected_minutes": len(labels),
            "observed_minutes": sum(ts in indexed for ts in labels),
            "missing_bar_count": len(missing), "counts": counts,
            "exclusions": [name for name, count in counts.items() if count],
            "missing_timestamp_samples": [ts.isoformat() for ts in missing[:20]]})
        missing_count += len(missing)
        missing_gaps += len(run_lengths)
        max_gap_seconds = max(max_gap_seconds, max(run_lengths, default=0) * 60)
    duplicates = sum(max(count - 1, 0) for count in indexed.values())
    outside = sum(count for ts, count in indexed.items() if ts not in expected)
    zero_activity = sum(zero_activity_counts.values())
    closure_gaps = sum(right[1][0] - left[1][-1] > MINUTE for left, right in zip(grids, grids[1:]))
    warnings = []
    if not expected:
        warnings.append(f"{symbol}: selected window contains no expected regular-session minute bars.")
    for count, description in ((missing_count, "missing in-session minute bars"),
            (duplicates, "duplicate source observations"), (outside, "observations outside retained regular sessions; these remain replay inputs"),
            (zero_activity, "provider zero-activity bars")):
        if count:
            warnings.append(f"{symbol}: {count} {description}.")
    complete = bool(expected) and not any((missing_count, duplicates, outside, zero_activity))
    classifications = {name: count for name, count in (
        ("exchange_closure", closure_gaps), ("unclassified_gap", missing_gaps),
        ("provider_zero_activity", zero_activity), ("outside_regular_session", outside),
    ) if count}
    return ({"symbol": symbol, "bar_count": sum(indexed.values()),
        "expected_bar_count": len(expected), "first_ts": min(indexed, default=None),
        "last_ts": max(indexed, default=None), "missing_gap_count": missing_gaps,
        "missing_bar_count": missing_count, "expected_gap_count": closure_gaps,
        "session_gap_count": closure_gaps, "max_gap_seconds": max_gap_seconds,
        "complete": complete, "classifications": classifications,
        "zero_activity_bars": zero_activity, "outside_session_observations": outside,
        "duplicate_observations": duplicates, "action": "use" if complete else "review"}, findings, warnings)


def _zero_activity(row: BarRecord) -> bool:
    return BarObservation(row.ts, row.volume, row.trade_count, row.source).zero_activity


def _missing_runs(labels: tuple[datetime, ...], missing: set[datetime]) -> list[int]:
    lengths = []
    length = 0
    for ts in labels:
        if ts in missing:
            length += 1
        elif length:
            lengths.append(length)
            length = 0
    if length:
        lengths.append(length)
    return lengths
