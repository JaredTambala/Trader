"""Bounded working evidence for fresh replay transitions.

Subject: Run-owned retention facts replacing reads of outstanding writes.
Level: Unit contracts.
Collaborators: Real retention adapter and history; injected recording failure.
Guarantees: Rejected groups restore facts; identities stay bounded; replay clocks cannot rewind.
Non-goals: PostgreSQL durability and economic correctness, covered by workflow tests.
"""

from datetime import datetime, timedelta, timezone

import pytest

from trader.backtest.evidence import ReplayEventStore
from trader.event_store import EventStore
from trader.event_store.evidence.retention import ReplayRetention
from trader.risk.history import RiskHistory

AT = datetime(2026, 1, 1, tzinfo=timezone.utc)


class RecordingStore(EventStore):
    """Accept rows without introducing a database collaborator into retention tests."""

    def record_event(self, event_type, payload):
        """Ignore rows; the subject is local publication and rollback."""


def retention(capacity=2):
    """Construct one fresh run's bounded facts over its existing history authority."""
    return ReplayRetention("run", RiskHistory(account_id="run", run_id="run", inception=AT), capacity)


def test_failed_transition_restores_policy_interval_and_plan():
    """An outer failure discards facts already observed by nested helpers."""
    facts = retention()
    store = ReplayEventStore(RecordingStore(), facts)
    before = facts.checkpoint()
    with pytest.raises(ValueError, match="reject"):
        with store.admit_transition():
            store.record_event("cash_financing_policies", {"run_id": "run", "policy_id": "cash"})
            store.record_event("cash_accrual_events", {"run_id": "run", "event_id": "charge", "start_at": AT, "end_at": AT + timedelta(days=1)})
            store.record_event("rebalance_plans", {"run_id": "run", "cycle_id": "a", "decision_at": AT, "plan": {"targets": []}})
            raise ValueError("reject")
    assert facts.checkpoint() == before


def test_plan_bound_eviction_and_same_clock_duplicate_protection():
    """Completed plan payloads can expire without permitting a repeated decision at that clock."""
    facts = retention(capacity=1)
    store = ReplayEventStore(RecordingStore(), facts)
    payload = {"run_id": "run", "cycle_id": "a", "decision_at": AT, "plan": {"targets": []}}
    store.record_event("rebalance_plans", payload)
    with pytest.raises(ValueError, match="capacity"):
        store.record_event("rebalance_plans", {**payload, "cycle_id": "b"})
    assert set(facts.plans) == {"a"}
    facts.retain_pending_plans(set())
    assert facts.plans == {} and facts.plan_seen("a", AT)
    store.record_event("rebalance_plans", {**payload, "cycle_id": "b", "decision_at": AT + timedelta(minutes=1)})
    assert set(facts.plans) == {"b"} and facts.plan_ids == {"b"}
    with pytest.raises(ValueError, match="backwards"):
        facts.plan_seen("a", AT)


def test_interval_cursor_rejects_rewind_gap_and_cross_run():
    """Only exact current retry and contiguous advance are valid; historical resume is separate."""
    facts = retention()
    end = AT + timedelta(days=1)
    facts.observe("cash_accrual_events", {"run_id": "run", "event_id": "one", "start_at": AT, "end_at": end})
    assert facts.interval_seen("cash_accrual_events", "one", AT, end)
    assert not facts.interval_seen("cash_accrual_events", "two", end, end + timedelta(days=1))
    with pytest.raises(ValueError, match="contiguous"):
        facts.interval_seen("cash_accrual_events", "gap", end + timedelta(days=1), end + timedelta(days=2))
    with pytest.raises(ValueError, match="another replay"):
        facts.observe("cash_financing_policies", {"run_id": "other", "policy_id": "cash"})
