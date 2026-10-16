"""Independent session-grid timing and aggregation oracles.

Subject: New York session alignment, completed prices and partial/missing intervals.
Level: Unit with explicit calendar fixtures and deterministic minute observations.
Collaborators: Real snapshots, zoneinfo conversion and aggregation.
Guarantees: DST/closures do not become observations; incompatible sources fail closed.
Non-goals: Exchange-calendar acquisition, strategy fitting, fills or action economics.
"""

from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone

import pytest

from trader.market_data.queries.domain import BarRecord
from trader.market_data.equity.sessions import ExchangeCalendar, build_session_observation_grid, completed_price_at
from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource


def session_inputs(records):
    """Create known increasing prices across an explicitly declared calendar."""
    calendar = ExchangeCalendar.from_local_records(
        records, source="explicit test calendar", extracted_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        start_date=date.fromisoformat(records[0]["date"]), end_date=date.fromisoformat(records[-1]["date"]),
    )
    rows = []
    for session in calendar.sessions:
        for i in range(int((session.closes_at-session.opens_at).total_seconds()/60)):
            rows.append(BarRecord("SPY", "1Min", session.opens_at+timedelta(minutes=i),
                                  100+i, 101+i, 99+i, 100.5+i, 2, None, None, "fixture"))
    source = EquitySnapshotSource(
        "fixture", "https://example.test/bars", "consolidated-fixture", "raw", "interval_start",
        calendar.extracted_at, (("SPY", "fixture-spy"),), calendar.extracted_at,
        calendar.start_date.isoformat(), "no actions in fixture",
    )
    return EquitySnapshot(source, "1Min", rows[0].ts, rows[-1].ts, tuple(rows)), calendar


def test_dst_weekend_and_exact_1130_price():
    """UTC opens shift across DST; 11:30 uses completed 11:29 information."""
    snapshot, calendar = session_inputs([
        {"date": "2023-03-10", "open": "09:30", "close": "16:00"},
        {"date": "2023-03-13", "open": "09:30", "close": "16:00"},
    ])
    grid = build_session_observation_grid(snapshot, calendar)
    assert len(grid.observations) == 14
    first, monday = grid.observations[0], grid.observations[7]
    assert first.interval_start.hour == 14 and monday.interval_start.hour == 13
    assert (first.open, first.high, first.low, first.close, first.volume) == (100, 160, 99, 159.5, 120)
    assert first.available_at == first.interval_end == first.interval_start+timedelta(hours=1)
    assert grid.observations[6].partial_interval and grid.observations[6].complete
    assert grid.observations[6].interval_end-grid.observations[6].interval_start == timedelta(minutes=30)
    assert {row.session_date for row in grid.observations} == {date(2023, 3, 10), date(2023, 3, 13)}
    assert completed_price_at(grid, symbol="SPY", session_date=date(2023, 3, 13), local_clock=time(11, 30)) == 219.5


def test_early_close_and_holiday_are_explicit():
    """Early close produces a partial bin and no post-close price or holiday observation."""
    snapshot, calendar = session_inputs([
        {"date": "2023-07-03", "open": "09:30", "close": "13:00"},
        {"date": "2023-07-05", "open": "09:30", "close": "16:00"},
    ])
    grid = build_session_observation_grid(snapshot, calendar)
    assert len(grid.observations) == 11
    assert not grid.observations[3].normal_session
    assert grid.observations[3].partial_interval
    assert grid.observations[3].interval_end.hour == 17
    for day, clock in [(date(2023, 7, 3), time(15, 30)), (date(2023, 7, 4), time(11, 30))]:
        with pytest.raises(ValueError, match="No complete"):
            completed_price_at(grid, symbol="SPY", session_date=day, local_clock=clock)


def test_missing_minute_blocks_entire_bin_and_clock_observation():
    """A missing constituent cannot be hidden inside a plausible aggregate."""
    snapshot, calendar = session_inputs([{"date": "2023-03-13", "open": "09:30", "close": "16:00"}])
    incomplete = replace(snapshot, bars=tuple(row for i, row in enumerate(snapshot.bars) if i != 119))
    grid = build_session_observation_grid(incomplete, calendar)
    row = grid.observations[1]
    assert not row.complete and len(row.missing_minutes) == 1
    assert row.close is None and row.volume is None
    with pytest.raises(ValueError, match="No complete"):
        completed_price_at(grid, symbol="SPY", session_date=date(2023, 3, 13), local_clock=time(11, 30))


def test_provider_clock_hours_cannot_be_reconstructed():
    """Clock-hour OHLC is not treated as sufficient evidence for session-hour OHLC."""
    snapshot, calendar = session_inputs([{"date": "2023-03-13", "open": "09:30", "close": "16:00"}])
    hourly = replace(snapshot, timeframe="1Hour", bars=tuple(replace(row, timeframe="1Hour") for row in snapshot.bars))
    with pytest.raises(ValueError, match="clock-hour"):
        build_session_observation_grid(hourly, calendar)


def test_interval_end_sources_and_calendar_identity():
    """Declared end labels normalize equivalently, while provenance still distinguishes grids."""
    snapshot, calendar = session_inputs([{"date": "2023-03-13", "open": "09:30", "close": "16:00"}])
    end_labelled = replace(snapshot, source=replace(snapshot.source, timestamp_convention="interval_end"),
                           start=snapshot.start+timedelta(minutes=1), end=snapshot.end+timedelta(minutes=1),
                           bars=tuple(replace(row, ts=row.ts+timedelta(minutes=1)) for row in snapshot.bars))
    first = build_session_observation_grid(snapshot, calendar)
    second = build_session_observation_grid(end_labelled, calendar)
    assert first.observations == second.observations
    assert first.grid_id != second.grid_id
    changed_calendar = replace(calendar, source="different calendar version")
    assert build_session_observation_grid(snapshot, changed_calendar).grid_id != first.grid_id


def test_minute_grid_excludes_extended_hours_and_uses_completed_boundary():
    """A normal session has 390 minute intervals; close-labelled extra bars stay outside."""
    snapshot, calendar = session_inputs([{"date": "2023-03-13", "open": "09:30", "close": "16:00"}])
    before = replace(snapshot.bars[0], ts=snapshot.start-timedelta(minutes=1))
    after = replace(snapshot.bars[-1], ts=snapshot.end+timedelta(minutes=1))
    expanded = replace(snapshot, start=before.ts, end=after.ts, bars=(before, *snapshot.bars, after))
    grid = build_session_observation_grid(expanded, calendar, interval_minutes=1)
    assert len(grid.observations) == 390
    assert all(row.complete and not row.partial_interval for row in grid.observations)
    assert completed_price_at(grid, symbol="SPY", session_date=date(2023, 3, 13), local_clock=time(10)) == 129.5


def test_unknown_calendar_coverage_is_not_assumed_closed():
    """Incomplete calendar coverage blocks output instead of inventing a holiday."""
    snapshot, calendar = session_inputs([{"date": "2023-03-13", "open": "09:30", "close": "16:00"}])
    outside = replace(snapshot, start=snapshot.start-timedelta(days=1))
    with pytest.raises(ValueError, match="cover"):
        build_session_observation_grid(outside, calendar)
