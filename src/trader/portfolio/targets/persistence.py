"""Retain complete netting decisions and read outstanding account-order evidence."""

import json

from trader.event_store import EventStore
from .models import RebalancePlan


def pending_account_symbols(event_store: EventStore, *, run_id: str) -> frozenset[str]:
    """Return securities with a nonterminal order in the current replay account."""
    working = event_store.working_evidence
    if working is not None:
        working.require_run(run_id)
        return frozenset(order.symbol for order in working.history.view(decision_ts=working.history.decision_time).active)
    connection = event_store.connection()
    if connection is None or event_store.deferred:
        raise ValueError("Target netting requires persistent account order evidence")
    rows = connection.execute("""
        SELECT symbol, status FROM (
            SELECT symbol, status,
                   ROW_NUMBER() OVER (PARTITION BY client_order_id ORDER BY created_at DESC, order_event_id DESC) AS rank
            FROM order_events WHERE run_id = %s
        ) AS latest WHERE rank = 1
    """, [run_id]).fetchall()
    return frozenset(symbol for symbol, status in rows
                     if symbol is not None and status in {"created", "validated", "submitted", "accepted", "partially_filled", "error"})


def persist_rebalance_plan(event_store: EventStore, plan: RebalancePlan, *, run_id: str, cycle_id: str) -> None:
    """Publish immutable desired/netted exposure before any derived order is emitted.

    A replay decision may be recorded only once. Re-executing it is an explicit
    recovery concern, not permission to emit the same orders and fees again.
    """
    if not event_store.supports_admitted_events(("rebalance_plans", "order_events")):
        raise ValueError("Target strategy requires admitted netting and order evidence")
    working = event_store.working_evidence
    if working is not None:
        working.require_run(run_id)
        exists = working.plan_seen(cycle_id, plan.decision_at)
    else:
        if event_store.deferred:
            raise ValueError("Deferred targets require fresh replay working state")
        exists = event_store.connection().execute("SELECT 1 FROM rebalance_plans WHERE run_id = %s AND cycle_id = %s",
                          [run_id, cycle_id]).fetchone() is not None
    if exists:
        raise ValueError("Rebalance decision already recorded; recover explicitly instead of re-emitting orders")
    event_store.record_event("rebalance_plans", {"run_id": run_id, "cycle_id": cycle_id,
        "plan_id": plan.plan_id, "decision_at": plan.decision_at,
        "netting_policy": plan.netting_policy, "plan": json.dumps(plan.to_dict(), sort_keys=True, allow_nan=False)})
