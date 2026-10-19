"""Account admission observer dispatch before history access.

Subject: Unrelated evidence must not inspect reservation state. Level: Unit contract.
Collaborators: Production observer; adversarial book/payload reject any inspection.
Guarantees: Every non-lifecycle kind is a no-op before payload or history access.
Non-goals: Lifecycle arithmetic (owned by reservation/gathered admission tests), SQL,
full replay throughput or evidence-store filtering.
"""

from datetime import UTC, datetime

import pytest

from trader.cycle.admission import AccountAdmissionState


class Unreadable:
    """Fail if unrelated evidence inspects a payload or commitment collection."""

    def __getattr__(self, name):
        pytest.fail(f"Unrelated observation accessed {name}")


@pytest.mark.parametrize("event_type", [
    "portfolio_snapshots", "position_snapshots", "run_events", "runs", "signal_events",
    "indicator_events", "risk_decisions", "risk_compositions", "unknown_future_kind", "",
])
def test_unrelated_event_never_reads_book_or_payload(event_type):
    """Filtering precedes even payload extraction and retained-order traversal."""
    unreadable = Unreadable()
    owner = AccountAdmissionState(unreadable)
    owner.observe(event_type, unreadable, datetime(2026, 1, 5, tzinfo=UTC))
    assert owner.book is unreadable
