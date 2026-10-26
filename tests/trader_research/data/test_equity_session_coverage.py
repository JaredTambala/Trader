"""Calendar-aware coverage for exact retained equity observation selections.

Subject: Regular-session minute completeness independent of experiment policies.
Level: Deterministic unit contracts with actual core calendar/source/bar objects.
Collaborators: Real New York timezone rules, retained calendar boundaries and
source label conventions; no database, provider request or fabricated report.
Guarantees: Closures/DST/early closes and partial selected sessions are respected;
missing in-session rows, duplicates and zero activity remain explicit findings.
Non-goals: Provider history sufficiency, price validation, study eligibility,
corporate actions, order/fill authority and Data artifact persistence.
"""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from trader.market_data.equity.sessions import ExchangeCalendar, MINUTE
from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource
from trader.market_data.queries.domain import BarRecord
from trader_research.data.equity_coverage import summarize_equity_session_coverage
from trader_research.data import DataInventoryRequest, DataQualityRequest, create_data_research_snapshot
from trader_research.foundation import InMemoryResearchArtifactStore


def _inputs(*, convention="interval_start", early_close=False):
    days = [{"date": "2023-03-10", "open": "09:30", "close": "16:00"},
            {"date": "2023-03-13", "open": "09:30", "close": "16:00"}]
    if early_close:
        days = [{"date": "2023-07-03", "open": "09:30", "close": "13:00"},
                {"date": "2023-07-05", "open": "09:30", "close": "16:00"}]
    extracted_at = datetime(2026, 1, 1, tzinfo=UTC)
    calendar = ExchangeCalendar.from_local_records(days, source="declared-calendar-fixture",
        extracted_at=extracted_at, start_date=date.fromisoformat(days[0]["date"]),
        end_date=date.fromisoformat(days[-1]["date"]))
    source = EquitySnapshotSource(provider="fixture", endpoint="https://example.test/bars",
        feed="declared-fixture", adjustment="raw", timestamp_convention=convention,
        extracted_at=extracted_at, security_ids=(("AAPL", "fixture-aapl"),),
        identity_observed_at=extracted_at, symbol_mapping_asof="fixture-observation",
        corporate_action_policy="unqualified")
    offset = MINUTE if convention == "interval_end" else timedelta(0)
    rows = tuple(BarRecord("AAPL", "1Min", session.opens_at + i * MINUTE + offset,
        100, 101, 99, 100, 100, None, None, "fixture")
        for session in calendar.sessions
        for i in range(int((session.closes_at - session.opens_at) / MINUTE)))
    fields = dict(source=source, calendar=calendar, symbols=("AAPL",), timeframe="1Min",
        start=rows[0].ts, end=rows[-1].ts)
    return rows, fields


@pytest.mark.parametrize("convention", ["interval_start", "interval_end"])
def test_two_full_sessions_cover_weekend_and_dst_without_continuous_minute_assumption(convention):
    """All780 actual session minutes pass across weekend closure and the DST change."""
    rows, fields = _inputs(convention=convention)
    report = summarize_equity_session_coverage(rows, **fields)
    assert report["complete"]
    assert report["total_bars"] == 780
    assert report["missing_bar_count"] == 0
    assert report["expected_gap_count"] == 1
    assert report["warnings"] == []
    assert report["symbols_detail"][0]["expected_bar_count"] == 780
    assert rows[0].ts.hour == 14
    assert rows[390].ts.hour == 13
    assert len(report["sessions"]) == 2
    assert all("decision" not in session for session in report["sessions"])


@pytest.mark.parametrize("convention", ["interval_start", "interval_end"])
def test_holiday_and_early_close_follow_actual_retained_calendar_without_normal_session_policy(convention):
    """The210-minute early close and390-minute full session qualify around July4 closure."""
    rows, fields = _inputs(convention=convention, early_close=True)
    report = summarize_equity_session_coverage(rows, **fields)
    assert report["complete"]
    assert report["total_bars"] == 600
    assert [row["expected_minutes"] for row in report["sessions"]] == [210, 390]
    assert not report["sessions"][0]["normal_session"]
    assert report["warnings"] == []


@pytest.mark.parametrize("missing_indices", [(0,), (195,), (389,), (389, 390), tuple(range(390, 780))])
def test_missing_selected_session_observations_remain_explicit_at_boundaries_and_inside(missing_indices):
    """A missing first,last,interior or whole-session observation cannot become a closure."""
    rows, fields = _inputs()
    remaining = tuple(row for index, row in enumerate(rows) if index not in missing_indices)
    report = summarize_equity_session_coverage(remaining, **fields)
    assert not report["complete"]
    assert report["missing_bar_count"] == len(missing_indices)
    assert any("missing in-session" in warning for warning in report["warnings"])
    assert report["expected_gap_count"] == 1


@pytest.mark.parametrize("convention", ["interval_start", "interval_end"])
def test_partial_selected_session_window_expects_only_selected_source_labels(convention):
    """A five-minute selection does not silently impose the remainder of a full session."""
    rows, fields = _inputs(convention=convention)
    selected = rows[90:95]
    fields.update(start=selected[0].ts, end=selected[-1].ts)
    report = summarize_equity_session_coverage(selected, **fields)
    assert report["complete"]
    assert report["sessions"][0]["expected_minutes"] == 5
    assert report["symbols_detail"][0]["expected_bar_count"] == 5


def test_zero_activity_duplicates_and_outside_session_rows_are_preserved_with_warnings():
    """Known source defects remain counted and block clean coverage without deleting rows."""
    rows, fields = _inputs()
    earlier = replace(rows[0], ts=rows[0].ts - MINUTE)
    selected = (earlier, replace(rows[0], volume=0), *rows[1:], rows[10])
    fields.update(start=earlier.ts)
    report = summarize_equity_session_coverage(selected, **fields)
    summary = report["symbols_detail"][0]
    assert not report["complete"]
    assert report["total_bars"] == 782
    assert summary["outside_session_observations"] == 1
    assert summary["duplicate_observations"] == 1
    assert summary["zero_activity_bars"] == 1
    assert report["missing_bar_count"] == 0
    assert len(report["warnings"]) == 3
    assert any("remain replay inputs" in warning for warning in report["warnings"])


def test_zero_trade_count_is_preserved_as_provider_zero_activity():
    """The shared BarObservation rule preserves zero activity even with positive volume."""
    rows, fields = _inputs()
    report = summarize_equity_session_coverage((replace(rows[0], trade_count=0), *rows[1:]), **fields)
    assert report["symbols_detail"][0]["zero_activity_bars"] == 1
    assert not report["complete"]


def test_incremental_activity_counts_keep_exact_session_findings_for_unsorted_input():
    """Counting observations retains duplicate activity, missing samples and outside rows exactly."""
    rows, fields = _inputs()
    outside = replace(rows[0], ts=rows[0].ts - MINUTE)
    selected = (rows[4], outside, rows[0], replace(rows[2], volume=0), replace(rows[2], trade_count=0))
    fields.update(start=outside.ts, end=rows[4].ts)
    report = summarize_equity_session_coverage(selected, **fields)
    assert report == summarize_equity_session_coverage(tuple(reversed(selected)), **fields)
    assert report["sessions"] == [{
        "symbol": "AAPL", "session_date": "2023-03-10", "normal_session": True,
        "expected_minutes": 5, "observed_minutes": 3, "missing_bar_count": 2,
        "counts": {"missing": 2, "duplicate": 1, "zero_activity": 2},
        "exclusions": ["missing", "duplicate", "zero_activity"],
        "missing_timestamp_samples": [rows[1].ts.isoformat(), rows[3].ts.isoformat()],
    }]
    assert report["total_bars"] == 5
    assert report["missing_gap_count"] == 2
    assert report["max_gap_seconds"] == 60
    assert report["classification_counts"] == {
        "unclassified_gap": 2, "provider_zero_activity": 2, "outside_regular_session": 1}
    assert report["warnings"] == [
        "AAPL: 2 missing in-session minute bars.", "AAPL: 1 duplicate source observations.",
        "AAPL: 1 observations outside retained regular sessions; these remain replay inputs.",
        "AAPL: 2 provider zero-activity bars.",
    ]


def test_selection_containing_only_declared_closure_is_not_positive_coverage():
    """A calendar closure with no observations cannot create a reusable positive dataset."""
    _, fields = _inputs(early_close=True)
    fields.update(start=datetime(2023, 7, 4, 14, tzinfo=UTC), end=datetime(2023, 7, 4, 15, tzinfo=UTC))
    report = summarize_equity_session_coverage((), **fields)
    assert not report["complete"]
    assert report["total_bars"] == report["missing_bar_count"] == 0
    assert any("no expected regular-session" in warning for warning in report["warnings"])


def test_canonical_data_evidence_uses_session_coverage_and_keeps_raw_continuous_diagnostics():
    """Real Data producers retain780 observations with clean session coverage and honest raw gaps."""
    rows, fields = _inputs()
    rows = tuple(replace(row, source="alpaca") for row in rows)
    source = replace(fields["source"], provider="alpaca")
    snapshot = EquitySnapshot(source, "1Min", fields["start"], fields["end"], rows)
    saved = []
    class RetentionRecorder:
        def save(self, value):
            saved.append(value)
            return value.snapshot_id
    scope = dict(symbols=("AAPL",), asset_class="stocks", timeframe="1Min",
        start=fields["start"], end=fields["end"])
    result = create_data_research_snapshot(
        event_store=None, inventory_request=DataInventoryRequest(**scope),
        quality_request=DataQualityRequest(**scope), requested_by="calendar-fixture", actor="Data",
        artifact_store=InMemoryResearchArtifactStore(), records=rows,
        retained_snapshot=snapshot, snapshot_store=RetentionRecorder(), equity_calendar=fields["calendar"],
    )
    assert result.ok, result.errors
    report = result.data["data_quality_report"]
    assert report["complete"] and report["warnings"] == []
    assert report["total_bars"] == 780
    assert report["coverage_basis"] == "retained_regular_session_calendar"
    assert not report["continuous_quality_report"]["complete"]
    assert report["continuous_quality_report"]["missing_bar_count"] > 0
    assert report["continuous_quality_report"]["warnings"]
    assert result.data["dataset_manifest"]["equity_snapshot_id"] == snapshot.snapshot_id
    assert saved == [snapshot]
    assert result.warnings == ()


@pytest.mark.parametrize("bad_scope", ["calendar", "row_source", "row_window"])
def test_uncovered_calendar_or_ambiguous_source_scope_fails_closed(bad_scope):
    """Missing calendar evidence and malformed source rows cannot be inferred."""
    rows, fields = _inputs()
    if bad_scope == "calendar":
        fields["calendar"] = replace(fields["calendar"], end_date=date(2023, 3, 10),
            sessions=fields["calendar"].sessions[:1])
    elif bad_scope == "row_source":
        rows = (replace(rows[0], source="different"), *rows[1:])
    else:
        rows = (replace(rows[0], ts=fields["start"] - MINUTE), *rows[1:])
    with pytest.raises(ValueError):
        summarize_equity_session_coverage(rows, **fields)


def test_non_minute_capture_reports_exact_source_window_without_session_inference():
    """Hourly bars prove retained source coverage while leaving session eligibility explicit."""
    rows, fields = _inputs()
    hourly = tuple(replace(row, timeframe="1Hour") for row in rows)
    fields["timeframe"] = "1Hour"
    fields["calendar"] = None
    report = summarize_equity_session_coverage(hourly, **fields)
    assert report["coverage_basis"] == "retained_source_window"
    assert report["complete"] is True
    assert report["warnings"] == []
