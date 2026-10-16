"""Equity sample exclusions and point-in-time decision-data readiness.

Subject: Missing, duplicate/conflicting, invalid, zero-volume and stale inputs.
Level: Unit with real calendars and deterministic candidate bars.
Collaborators: Real assessment producer; no database, provider or order engine.
Guarantees: Named defects survive; future defects do not alter earlier decision readiness.
Non-goals: Execution permission, fills, corporate actions and full research eligibility rules.
"""

from dataclasses import replace

from trader.market_data.equity.quality import EquityQualityPolicy, assess_equity_observations
from tests.trader.market_data.test_sessions import session_inputs


def quality_inputs():
    """Return one complete normal-session minute capture for defect injection."""
    return session_inputs([{"date": "2023-03-13", "open": "09:30", "close": "16:00"}])


def test_defects_have_explicit_counts_and_exclusions():
    """Each independently injected defect is visible without silent repair or overwriting."""
    snapshot, calendar = quality_inputs()
    rows = list(snapshot.bars)
    rows[90] = replace(rows[90], close=0)
    rows[91] = replace(rows[91], high=1)
    rows[92] = replace(rows[92], volume=-1)
    rows[93] = replace(rows[93], volume=0)
    rows[94] = replace(rows[94], close=float("nan"))
    rows.extend((rows[95], replace(rows[96], close=rows[96].close+0.1)))
    rows.pop(100)
    report = assess_equity_observations(rows=rows, source=snapshot.source, calendar=calendar,
                                        policy=EquityQualityPolicy())
    session = report["sessions"][0]
    assert session["counts"]["invalid_price_ohlc"] == 3
    assert session["counts"]["invalid_volume"] == 1
    assert session["counts"]["zero_volume"] == 1
    assert session["counts"]["duplicate"] == 2
    assert session["counts"]["conflicting"] == 1
    assert session["counts"]["missing"] == 1
    assert not session["research_sample_eligible"]
    assert not session["decision"]["new_trade_data_eligible"]
    assert session["decision"]["age_seconds"] == 0
    assert any(f["observations"] and f["observations"][0]["close"] == {"invalid_numeric": "nan"}
               for f in session["findings"])


def test_future_defect_changes_sample_eligibility_without_changing_morning_readiness():
    """An afternoon defect cannot retroactively veto the 11:30 decision data."""
    snapshot, calendar = quality_inputs()
    rows = tuple(row for i, row in enumerate(snapshot.bars) if i != 300)
    report = assess_equity_observations(rows=rows, source=snapshot.source, calendar=calendar,
                                        policy=EquityQualityPolicy())
    session = report["sessions"][0]
    assert not session["research_sample_eligible"]
    assert session["research_exclusions"] == ["missing"]
    assert session["decision"]["new_trade_data_eligible"]
    assert session["decision"]["exclusions"] == []


def test_stale_completed_reference_blocks_new_trade_data():
    """Missing recent observations cannot become a fresh decision price through forward fill."""
    snapshot, calendar = quality_inputs()
    rows = tuple(row for i, row in enumerate(snapshot.bars) if not 105 <= i < 120)
    report = assess_equity_observations(rows=rows, source=snapshot.source, calendar=calendar,
                                        policy=EquityQualityPolicy())
    decision = report["sessions"][0]["decision"]
    assert decision["age_seconds"] == 900
    assert decision["exclusions"] == ["missing", "stale"]
    assert not decision["new_trade_data_eligible"]


def test_quality_policy_is_explicit_and_changes_identity():
    """A permissive zero-volume policy is recorded as a different assessment, never inferred."""
    snapshot, calendar = quality_inputs()
    rows = list(snapshot.bars)
    rows[110] = replace(rows[110], volume=0)
    strict = assess_equity_observations(rows=rows, source=snapshot.source, calendar=calendar,
                                       policy=EquityQualityPolicy())
    permissive = assess_equity_observations(rows=rows, source=snapshot.source, calendar=calendar,
                    policy=EquityQualityPolicy(require_positive_volume=False))
    assert strict["input_id"] != permissive["input_id"]
    assert not strict["sessions"][0]["decision"]["new_trade_data_eligible"]
    assert permissive["sessions"][0]["decision"]["new_trade_data_eligible"]
    assert permissive["sessions"][0]["counts"]["zero_volume"] == 1


def test_early_close_requires_explicit_profile_allowance():
    """An early close is visible and excluded only under the declared normal-session rule."""
    snapshot, calendar = session_inputs([{"date": "2023-07-03", "open": "09:30", "close": "13:00"}])
    strict = assess_equity_observations(rows=snapshot.bars, source=snapshot.source, calendar=calendar,
                                       policy=EquityQualityPolicy())
    allowed = assess_equity_observations(rows=snapshot.bars, source=snapshot.source, calendar=calendar,
                                        policy=EquityQualityPolicy(normal_sessions_only=False))
    assert strict["sessions"][0]["decision"]["exclusions"] == ["normal_session_required"]
    assert allowed["sessions"][0]["decision"]["new_trade_data_eligible"]
    assert not allowed["sessions"][0]["normal_session"]
