"""Bounded host risk history and immutable per-manager fact contracts.

Subject: Lifecycle ordering, retention, capacity, coverage and detached risk views.
Level: Deterministic state-machine unit tests.
Collaborators: Real core history/context values; no store, broker or wall clock.
Guarantees: Active obligations survive eviction; invalid transitions fail explicitly.
Non-goals: Backtest wiring, SQL query counts, reservations or paper recovery.
"""

from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta

import pytest

from trader.risk import RiskContext
from trader.risk.history import HistoryLimits, HistoryRequirement, OrderHistoryUpdate, RiskHistory, RiskHistoryError


NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _event(sequence, *, order=None, seconds=None, **changes):
    return replace(OrderHistoryUpdate("account", "run", sequence, f"event-{sequence}",
                   NOW + timedelta(seconds=seconds if seconds is not None else sequence),
                   order or f"order-{sequence}", "strategy", "A", "buy", 10, 0, "submitted"), **changes)


def _history(*requirements, **limits):
    return RiskHistory(account_id="account", run_id="run", inception=NOW,
                       requirements=requirements, limits=HistoryLimits(**limits))


def test_count_eviction_never_drops_active_or_uncertain_orders():
    """Lifetime terminal events do not grow memory or evict unresolved obligations."""
    requirement = HistoryRequirement(count=3)
    history = _history(requirement, terminal_capacity=3, active_capacity=2)
    history.apply(_event(1, order="pending"))
    history.apply(_event(2, order="uncertain", status="error"))
    for sequence in range(3, 1003):
        history.apply(_event(sequence, status="filled", filled_qty=10))
        assert history.retained_count <= 5
    view = history.view(requirement, decision_ts=NOW + timedelta(seconds=1003))
    assert [row.client_order_id for row in view.active] == ["pending", "uncertain"]
    assert [row.sequence for row in view.terminal] == [1000, 1001, 1002]


def test_time_and_count_requirements_form_union_with_inclusive_boundary():
    """Elapsed horizons retain all covered orders even beyond the last-N requirement."""
    requirement = HistoryRequirement(count=1, horizon=timedelta(seconds=5))
    history = _history(requirement)
    for i in (1, 3, 6):
        history.apply(_event(i, status="filled", filled_qty=10))
    assert len(history.view(requirement, decision_ts=NOW + timedelta(seconds=6)).terminal) == 3
    assert [row.sequence for row in history.view(requirement, decision_ts=NOW + timedelta(seconds=9)).terminal] == [6]
    assert [row.sequence for row in history.view(requirement, decision_ts=NOW + timedelta(days=1)).terminal] == [6]


def test_strategy_filter_never_filters_active_account_obligations():
    """Manager terminal scope remains independent of shared-account active ownership."""
    a, b = HistoryRequirement(count=1, strategy_id="a"), HistoryRequirement(count=1, strategy_id="b")
    history = _history(a, b)
    history.apply(_event(1, strategy_id="b"))
    history.apply(_event(2, strategy_id="a", status="filled", filled_qty=10))
    history.apply(_event(3, strategy_id="b", status="filled", filled_qty=10))
    view = history.view(a, decision_ts=NOW + timedelta(seconds=3))
    assert [row.strategy_id for row in view.active] == ["b"]
    assert [row.strategy_id for row in view.terminal] == ["a"]


def test_history_view_is_detached_and_recursive_context_mutation_is_blocked():
    """Host transitions and nested caller mutation cannot rewrite a manager snapshot."""
    history = _history()
    history.apply(_event(1, order="a"))
    view = history.view(decision_ts=NOW + timedelta(seconds=1))
    history.apply(_event(2, order="a", status="partially_filled", filled_qty=4))
    assert view.active[0].filled_qty == 0
    with pytest.raises(FrozenInstanceError):
        view.active[0].filled_qty = 4
    order = {"metadata": {"values": [1]}}
    context = RiskContext({}, [order], {}, "run", "cycle", NOW)
    order["metadata"]["values"].append(2)
    assert context.open_orders[0]["metadata"]["values"] == (1,)
    with pytest.raises(TypeError):
        context.open_orders[0]["metadata"]["changed"] = True


def test_partial_fill_and_confirmation_update_cumulative_state():
    """Partial fills remain active, and confirmed cancellation moves one summary to history."""
    requirement = HistoryRequirement(count=1)
    history = _history(requirement)
    history.apply(_event(1, order="a"))
    history.apply(_event(2, order="a", status="partially_filled", filled_qty=4))
    history.apply(_event(3, order="a", status="canceled", filled_qty=4))
    view = history.view(requirement, decision_ts=NOW + timedelta(seconds=3))
    assert not view.active and view.terminal[0].filled_qty == 4


def test_latest_duplicate_is_idempotent_but_stale_or_conflicting_events_fail():
    """Bounded sequence checks refuse old replay without retaining lifetime event IDs."""
    history = _history()
    event = _event(1)
    assert history.apply(event) is True
    assert history.apply(event) is False
    with pytest.raises(RiskHistoryError, match="Stale or conflicting"):
        history.apply(replace(event, status="error"))
    history.apply(_event(2, order=event.client_order_id, status="filled", filled_qty=10))
    with pytest.raises(RiskHistoryError, match="Stale or conflicting"):
        history.apply(event)
    assert history.retained_count == 0


@pytest.mark.parametrize("changes", [{"run_id": "other"}, {"account_id": "other"}, {"occurred_at": NOW - timedelta(seconds=1)}])
def test_foreign_or_out_of_order_update_leaves_owner_unchanged(changes):
    """Account, session and monotonic clock checks protect state before mutation."""
    history = _history()
    with pytest.raises(RiskHistoryError):
        history.apply(_event(1, **changes))
    assert history.retained_count == history.version == 0


def test_backward_decision_and_undeclared_history_fail():
    """A future state cannot be presented as an earlier decision or wider coverage."""
    history = _history()
    history.apply(_event(1))
    with pytest.raises(RiskHistoryError, match="backward"):
        history.view(decision_ts=NOW)
    with pytest.raises(RiskHistoryError, match="undeclared"):
        history.view(HistoryRequirement(count=1), decision_ts=NOW + timedelta(seconds=1))


@pytest.mark.parametrize("requirement", [HistoryRequirement(count=2), HistoryRequirement(horizon=timedelta(days=2)),
                                        HistoryRequirement(required_since=NOW - timedelta(days=1))])
def test_insufficient_capacity_or_coverage_fails_before_execution(requirement):
    """Declared count, time and pre-inception requirements cannot be silently truncated."""
    with pytest.raises(RiskHistoryError):
        _history(requirement, terminal_capacity=1, max_horizon=timedelta(days=1))


def test_active_capacity_and_required_time_window_fail_without_eviction():
    """Memory pressure refuses new work while preserving already-known obligations."""
    requirement = HistoryRequirement(horizon=timedelta(days=1))
    history = _history(requirement, terminal_capacity=1, active_capacity=1)
    history.apply(_event(1))
    with pytest.raises(RiskHistoryError, match="Active risk capacity"):
        history.apply(_event(2))
    history.apply(_event(2, order="order-1", status="filled", filled_qty=10))
    with pytest.raises(RiskHistoryError, match="Terminal risk capacity"):
        history.apply(_event(3, status="filled", filled_qty=10))
    assert history.retained_count == 1 and history.version == 2


def test_count_shortfall_since_known_inception_is_not_missing_history():
    """A fresh trial explicitly supplies complete but shorter-than-N terminal history."""
    requirement = HistoryRequirement(count=10)
    view = _history(requirement).view(requirement, decision_ts=NOW)
    assert view.terminal == () and view.coverage_start == NOW
