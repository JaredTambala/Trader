"""Explicit extended-hours acceptance at the Console Data boundary.

Subject: Admission of unchanged canonical calendar findings.
Level: Pure service-policy unit tests.
Collaborators: Real request models and minimal canonical report fixtures.
Guarantees: Only acknowledged outside-session findings are admitted; missing
regular minutes, other defects and study policy remain blocking.
Non-goals: Source hashing, database retention, or exchange-calendar calculation.
"""

from datetime import UTC, datetime

import pytest

from trader_console_api.data_qualification_contracts import DataQualificationRequest, EquityQualificationPolicy
from trader_console_api.services.qualification_findings import accepts_retained_extended_hours


def _request(**changes):
    return DataQualificationRequest(name="SPY 2024", asset_class="stock", symbols=("SPY",),
        timeframe="1Min", start=datetime(2024, 1, 1, tzinfo=UTC), end=datetime(2025, 1, 1, tzinfo=UTC),
        provider="alpaca", equity_snapshot_id="retained-fixture", idempotency_key="fixture",
        **changes)


def _quality():
    return {"complete": False, "warnings": [
        "SPY: 3 observations outside retained regular sessions; these remain replay inputs."
    ], "equity_session_coverage": {"coverage_basis": "retained_regular_session_calendar", "symbols_detail": [
        {"symbol": "SPY", "expected_bar_count": 390, "missing_bar_count": 0,
         "duplicate_observations": 0, "zero_activity_bars": 0, "outside_session_observations": 3},
    ]}}


def test_extended_hours_requires_acknowledgment_and_preserves_findings():
    """Only explicit acceptance admits a verified scope while retaining its warning."""
    quality = _quality()
    assert not accepts_retained_extended_hours(_request(), quality)
    assert accepts_retained_extended_hours(_request(accept_extended_hours=True), quality)
    assert quality == _quality()
    assert quality["complete"] is False


@pytest.mark.parametrize("field", ["missing_bar_count", "duplicate_observations", "zero_activity_bars"])
def test_acknowledgment_cannot_waive_regular_session_defects(field):
    """Acknowledging extended hours never admits unrelated coverage defects."""
    quality = _quality()
    quality["equity_session_coverage"]["symbols_detail"][0][field] = 1
    assert not accepts_retained_extended_hours(_request(accept_extended_hours=True), quality)


def test_unknown_warning_and_study_policy_still_block():
    """Extra findings and study-specific eligibility retain independent authority."""
    quality = _quality()
    quality["warnings"].append("Unrecognized source finding")
    assert not accepts_retained_extended_hours(_request(accept_extended_hours=True), quality)
    assert not accepts_retained_extended_hours(
        _request(accept_extended_hours=True, equity_policy=EquityQualificationPolicy()), _quality())
