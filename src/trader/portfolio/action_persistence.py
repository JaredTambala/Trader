"""Atomically retain applied corporate actions and their resulting account snapshots."""

import hashlib
from typing import Sequence

from trader.event_store import EventStore
from trader.market_data.equity.corporate_actions import EquityCorporateAction
from .core import Portfolio
from .corporate_actions import AccountSplit, EquityAccountActions, apply_equity_account_action
from .models import PortfolioState
from .snapshots import PortfolioSnapshot
from .persistence import persist_portfolio_snapshot


def persist_equity_account_action(*, event_store: EventStore, portfolio: Portfolio,
                                  policy: EquityAccountActions, action: EquityCorporateAction,
                                  run_id: str) -> bool:
    """Apply an action once per run, atomically retaining its ledger and state.

    A retry of an already committed event leaves the caller's current portfolio
    unchanged. Restore that portfolio from snapshots before continuing after a
    process restart. Mutation occurs only after the event-store transaction commits.
    """
    if not event_store.supports_atomic_events(("account_action_events", "position_snapshots", "portfolio_snapshots")):
        raise ValueError("Account actions require synchronous atomic ledger and snapshot writes")
    connection = event_store.connection()
    if connection is None:
        raise ValueError("Account actions require a persistent transactional event store")
    symbol = dict(policy.security_symbols).get(action.security_id)
    if symbol is None or action not in policy.evidence.actions:
        raise ValueError("Account action is not part of the declared policy evidence")
    event_id = "account-action:" + hashlib.sha256(f"{run_id}:{action.action_id}".encode()).hexdigest()
    with connection.cursor() as cursor:
        cursor.execute("SELECT policy_id FROM account_action_events WHERE event_id = %s", [event_id])
        existing = cursor.fetchone()
    if existing is not None:
        if existing[0] != policy.policy_id:
            raise ValueError("An applied corporate action cannot be replaced inside an existing run")
        return False
    before = PortfolioState(dict(portfolio.positions), portfolio.cash_balance)
    after = apply_equity_account_action(before, symbol=symbol, action=action)
    old, new = before.positions.get(symbol), after.positions.get(symbol)
    payload = {
        "event_id": event_id, "run_id": run_id, "policy_id": policy.policy_id,
        "snapshot_id": policy.snapshot_id, "evidence_id": policy.evidence.evidence_id,
        "action_id": action.action_id, "symbol": symbol, "security_id": action.security_id,
        "effective_at": action.effective_at, "kind": action.kind, "value": action.value,
        "cash_timing": policy.distribution_cash_timing,
        "qty_before": old.qty if old else 0.0, "qty_after": new.qty if new else 0.0,
        "avg_price_before": old.avg_price if old else None,
        "avg_price_after": new.avg_price if new else None,
        "cash_before": before.cash_balance, "cash_after": after.cash_balance,
        "cash_delta": after.cash_balance - before.cash_balance,
    }
    snapshot = PortfolioSnapshot(action.effective_at, tuple(after.positions.values()),
                                 after.cash_balance, run_id=run_id, session_id=run_id)
    with event_store.transaction():
        event_store.record_event("account_action_events", payload)
        persist_portfolio_snapshot(snapshot, event_store)
    portfolio.positions = dict(after.positions)
    portfolio.cash_balance = after.cash_balance
    return True


def load_account_splits(event_store: EventStore, run_id: str) -> Sequence[AccountSplit]:
    """Load applied split ratios in deterministic effective-time order for accounting."""
    connection = event_store.connection()
    if connection is None:
        return ()
    with connection.cursor() as cursor:
        cursor.execute("SELECT effective_at, symbol, value FROM account_action_events "
                       "WHERE run_id = %s AND kind = 'split' ORDER BY effective_at, action_id", [run_id])
        return tuple(AccountSplit(row[0], row[1], float(row[2])) for row in cursor.fetchall())
