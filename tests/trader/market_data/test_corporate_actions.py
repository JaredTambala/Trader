"""Independent split/dividend total-return arithmetic and knowledge gates.

Subject: Raw prices versus statistical returns under pinned action evidence.
Level: Pure numerical and validation contracts.
Collaborators: Real core snapshots, minute grids and action models.
Guarantees: Splits/dividends do not create false jumps or double counting.
Non-goals: Portfolio payable-date cash, financing, mergers or model fitting.
"""

from dataclasses import replace
from datetime import timedelta

import pytest

from trader.market_data.equity.corporate_actions import CorporateActionEvidence, EquityCorporateAction, build_total_return_series
from trader.market_data.equity.sessions import build_session_observation_grid
from tests.trader.market_data.test_sessions import session_inputs


def action_inputs():
    """One real-length session has a 2:1 split followed by a one-dollar distribution."""
    snapshot, calendar = session_inputs([{"date": "2023-03-13", "open": "09:30", "close": "16:00"}])
    bars = tuple(replace(row, open=100 if i == 0 else (50 if i == 1 else 49),
                         high=100 if i == 0 else (50 if i == 1 else 49),
                         low=100 if i == 0 else (50 if i == 1 else 49),
                         close=100 if i == 0 else (50 if i == 1 else 49)) for i, row in enumerate(snapshot.bars))
    snapshot = replace(snapshot, bars=bars)
    grid = build_session_observation_grid(snapshot, calendar, interval_minutes=1)
    split = EquityCorporateAction("split", "fixture-spy", "split", snapshot.start+timedelta(minutes=1),
                                 2, snapshot.start-timedelta(days=1))
    dividend = EquityCorporateAction("dividend", "fixture-spy", "cash_dividend", snapshot.start+timedelta(minutes=2),
                                    1, snapshot.start-timedelta(days=1))
    evidence = CorporateActionEvidence("fixture actions", "sha256:known-fixture", calendar.extracted_at,
                  snapshot.start, grid.observations[-1].available_at, ("fixture-spy",), True, (split, dividend))
    return snapshot, grid, evidence


def test_split_and_dividend_preserve_value_without_changing_raw_prices():
    """Two shares at 50 and a 49-plus-1 dividend preserve each prior investment value."""
    snapshot, grid, evidence = action_inputs()
    result = build_total_return_series(snapshot=snapshot, grid=grid, actions=evidence)
    rows = result["observations"]
    assert [row["raw_close"] for row in rows[:3]] == [100, 50, 49]
    assert [row["total_return_index"] for row in rows[:3]] == [100, 100, 100]
    assert [row["interval_total_return"] for row in rows[:3]] == [None, 0, 0]
    assert rows[1]["share_multiplier"] == 2
    assert rows[2]["cash_per_initial_share"] == 1
    assert rows[1]["applied_action_ids"] == ["split"]
    assert rows[2]["applied_action_ids"] == ["dividend"]
    assert snapshot.bars[1].close == 50


def test_unknown_historical_knowledge_requires_explicit_retrospective_mode():
    """Retrospective action retrieval cannot masquerade as historically available inputs."""
    snapshot, grid, evidence = action_inputs()
    unknown = replace(evidence, actions=tuple(replace(a, known_at=None) for a in evidence.actions))
    with pytest.raises(ValueError, match="knowledge"):
        build_total_return_series(snapshot=snapshot, grid=grid, actions=unknown)
    result = build_total_return_series(snapshot=snapshot, grid=grid, actions=unknown, knowledge_mode="retrospective")
    assert result["knowledge_mode"] == "retrospective"
    assert result["observations"][2]["total_return_index"] == 100
    assert result["action_evidence_id"] != evidence.evidence_id


@pytest.mark.parametrize("change,match", [
    ({"complete": False}, "coverage"),
    ({"end": None}, "aware"),
])
def test_incomplete_action_evidence_blocks_interpretation(change, match):
    """Unknown coverage or invalid bounds cannot silently mean no corporate actions."""
    snapshot, grid, evidence = action_inputs()
    with pytest.raises(ValueError, match=match):
        build_total_return_series(snapshot=snapshot, grid=grid, actions=replace(evidence, **change))


def test_adjusted_prices_and_unsupported_actions_fail_closed():
    """Adjusted inputs cannot receive dividends twice; mergers need their own economics."""
    snapshot, grid, evidence = action_inputs()
    with pytest.raises(ValueError, match="raw"):
        build_total_return_series(snapshot=replace(snapshot, source=replace(snapshot.source, adjustment="all")),
                                  grid=grid, actions=evidence)
    unsupported = replace(evidence, actions=(replace(evidence.actions[0], kind="stock_merger"),))
    with pytest.raises(ValueError, match="Unsupported"):
        build_total_return_series(snapshot=snapshot, grid=grid, actions=unsupported)


def test_action_correction_changes_evidence_and_statistical_return():
    """A corrected dividend is a new input identity and changes only the derived result."""
    snapshot, grid, evidence = action_inputs()
    corrected = replace(evidence, actions=(evidence.actions[0], replace(evidence.actions[1], value=2)))
    result = build_total_return_series(snapshot=snapshot, grid=grid, actions=corrected)
    assert corrected.evidence_id != evidence.evidence_id
    assert result["observations"][2]["interval_total_return"] == pytest.approx(0.02)
    assert result["observations"][2]["total_return_index"] == pytest.approx(102)


def test_simultaneous_split_and_dividend_use_declared_post_split_share_basis():
    """Two post-split shares at 49 plus two one-dollar distributions equal the old 100."""
    snapshot, grid, evidence = action_inputs()
    dividend = replace(evidence.actions[1], effective_at=evidence.actions[0].effective_at)
    actions = replace(evidence, actions=(dividend, evidence.actions[0]))
    bars = tuple(replace(row, open=49, high=49, low=49, close=49) if i else row
                 for i, row in enumerate(snapshot.bars))
    changed = replace(snapshot, bars=bars)
    changed_grid = build_session_observation_grid(changed, grid.calendar, interval_minutes=1)
    result = build_total_return_series(snapshot=changed, grid=changed_grid, actions=actions)
    assert result["observations"][1]["total_return_index"] == 100
    assert result["observations"][1]["cash_per_initial_share"] == 2


def test_late_known_action_and_currency_mismatch_are_explicit_blockers():
    """A future knowledge timestamp or unmatched cash currency cannot enter accepted returns."""
    snapshot, grid, evidence = action_inputs()
    late = replace(evidence.actions[0], known_at=grid.observations[1].available_at+timedelta(minutes=1))
    with pytest.raises(ValueError, match="knowledge"):
        build_total_return_series(snapshot=snapshot, grid=grid, actions=replace(evidence, actions=(late,)))
    with pytest.raises(ValueError, match="currency"):
        build_total_return_series(snapshot=snapshot, grid=grid, actions=evidence, currency="EUR")
