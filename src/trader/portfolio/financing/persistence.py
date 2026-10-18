"""Retained financing assumptions and atomic charge/account publication."""

import hashlib
import json
from datetime import datetime

from trader.event_store import EventStore
from trader.market_data.availability import utc_timestamp
from trader.portfolio import Portfolio, PortfolioSnapshot, PortfolioState, persist_portfolio_snapshot
from .models import CashFinancingPolicy, calculate_cash_accrual


def retain_cash_financing_policy(event_store: EventStore, policy: CashFinancingPolicy, *, run_id: str) -> None:
    """Bind one immutable source/rate policy to the account before charging interest."""
    required = ("cash_financing_policies", "cash_accrual_events", "position_snapshots", "portfolio_snapshots")
    if not event_store.supports_admitted_events(required):
        raise ValueError("Cash financing requires atomic admitted policy, charge and account retention")
    working = event_store.working_evidence
    if working is not None:
        working.require_run(run_id)
        retained = working.policies.get("cash_financing_policies")
        row = (retained,) if retained is not None else None
    else:
        if event_store.deferred:
            raise ValueError("Deferred financing requires fresh replay working state")
        row = event_store.connection().execute("SELECT policy_id FROM cash_financing_policies WHERE run_id = %s", [run_id]).fetchone()
    if row is not None:
        if row[0] != policy.policy_id:
            raise ValueError("Cash financing policy cannot change within an existing run")
        return
    event_store.record_event("cash_financing_policies", {"run_id": run_id, "policy_id": policy.policy_id,
        "policy": json.dumps(policy.to_dict(), sort_keys=True, allow_nan=False)})


def persist_cash_accrual(*, event_store: EventStore, policy: CashFinancingPolicy, portfolio: Portfolio,
                        run_id: str, start: datetime, end: datetime) -> bool:
    """Retain signed interest and the resulting complete account, then change memory.

    Committed interval retries cannot double-charge. Restore the account from
    complete snapshots before continuing after a process restart; this helper
    does not resume the strategy or reconstruct its execution clock.
    """
    if end == start:
        return False
    retain_cash_financing_policy(event_store, policy, run_id=run_id)
    policy.validate_account(PortfolioState(portfolio.positions, portfolio.cash_balance))
    accrual = calculate_cash_accrual(policy, start=start, end=end, cash_balance=portfolio.cash_balance)
    event_id = "cash-accrual:" + hashlib.sha256(f"{run_id}:{start.isoformat()}:{end.isoformat()}".encode()).hexdigest()
    working = event_store.working_evidence
    if working is not None:
        if working.interval_seen("cash_accrual_events", event_id, start, end):
            return False
    else:
        connection = event_store.connection()
        if connection.execute("SELECT 1 FROM cash_accrual_events WHERE event_id = %s", [event_id]).fetchone():
            return False
        latest = connection.execute("SELECT MAX(end_at) FROM cash_accrual_events WHERE run_id = %s", [run_id]).fetchone()[0]
        if latest is not None and utc_timestamp(latest) != start:
            raise ValueError("Cash accrual intervals must be contiguous and ordered")
    payload = {"event_id": event_id, "run_id": run_id, "policy_id": policy.policy_id,
        "start_at": start, "end_at": end, "cash_before": accrual.cash_before,
        "cash_after": accrual.cash_after, "amount": accrual.amount, "kind": accrual.kind}
    snapshot = PortfolioSnapshot(end, tuple(portfolio.positions.values()), accrual.cash_after,
                                 run_id=run_id, session_id=run_id)
    with event_store.admit_transition():
        event_store.record_event("cash_accrual_events", payload)
        persist_portfolio_snapshot(snapshot, event_store)
    portfolio.cash_balance = accrual.cash_after
    return True
