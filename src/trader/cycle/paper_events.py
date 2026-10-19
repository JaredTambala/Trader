"""Normalize cumulative paper broker observations before account publication."""

from __future__ import annotations

from hashlib import sha256
from datetime import datetime, timezone
from math import isfinite
from typing import Mapping

from .admission import AccountAdmissionState
from .risk_history import RiskHistoryEventStore
from .recording import _record_broker_responses
from trader.event_store import EventStore
from trader.portfolio import Portfolio, persist_portfolio_snapshot
from trader.risk.history import RiskHistory


class PaperReconciliationRequired(ValueError):
    """Broker evidence cannot safely advance the local paper account."""


def normalize_paper_execution_response(
    owner: AccountAdmissionState, response: Mapping[str, object],
) -> tuple[dict[str, object] | None, str | None, tuple[object, ...] | None]:
    """Return the unseen fill delta and stable identity for one cumulative update.

    Submission responses and later trade updates use the same path. The broker's
    cumulative average price represents total execution notional, so charging the
    full response on each partial update would duplicate cash and holdings.
    """
    if owner.paper_reconciliation_required:
        raise PaperReconciliationRequired(owner.paper_reconciliation_required)
    key = str(response.get("client_order_id") or "")
    row = next((item for item in (*owner.book.active, *owner.book.terminal)
                if item.order.client_order_id == key), None)
    if row is None:
        return _uncertain(owner, f"Unknown paper order {key}; reconcile the account")
    for field, expected in (("symbol", row.order.symbol), ("side", row.order.side)):
        if response.get(field) is not None and str(response[field]) != str(expected):
            return _uncertain(owner, f"Paper execution {field} mismatch for {key}; reconcile the account")
    if response.get("qty") is not None:
        try:
            reported_qty = _nonnegative(response["qty"], "order quantity")
        except ValueError as exc:
            return _uncertain(owner, f"Invalid paper order quantity for {key}: {exc}; reconcile the account")
        if reported_qty != row.order.approved_qty:
            return _uncertain(owner, f"Paper execution quantity mismatch for {key}; reconcile the account")
    if response.get("account_id") is not None and str(response["account_id"]) != owner.book.account_id:
        return _uncertain(owner, f"Paper account mismatch for {key}; reconcile the account")
    status = str(response.get("status") or "").lower()
    raw_status = str(response.get("raw_status") or status).lower()
    known_raw = {"new", "pending_new", "accepted", "accepted_for_bidding", "partially_filled",
                 "filled", "done_for_day", "canceled", "pending_cancel", "expired", "rejected",
                 "replaced", "pending_replace", "held", "suspended", "stopped", "submitted", "error"}
    if raw_status not in known_raw or status not in {"submitted", "accepted", "partially_filled", "filled",
                                                     "rejected", "canceled", "expired", "error"}:
        return _uncertain(owner, f"Unknown paper status {raw_status}; reconcile the account")
    if response.get("broker_order_id") is None and status != "rejected":
        return _uncertain(owner, f"Missing broker order identity for {key}; reconcile the account")
    broker_id = str(response.get("broker_order_id") or "")
    if key in owner.paper_broker_order_ids and broker_id != owner.paper_broker_order_ids[key]:
        return _uncertain(owner, f"Broker order identity changed for {key}; reconcile the account")
    prior = row.update
    old_qty = prior.filled_qty if prior else 0.0
    old_notional = prior.filled_notional if prior else 0.0
    old_fees = prior.fees if prior else 0.0
    try:
        raw_qty = response.get("fill_qty")
        if raw_qty is None and status not in {"filled", "partially_filled"}:
            raw_qty = old_qty
        cumulative_qty = _nonnegative(raw_qty, "cumulative quantity")
        fee_raw = response.get("cumulative_fee_amount")
        cumulative_fee = _nonnegative(old_fees if fee_raw is None else fee_raw, "cumulative fee")
        price = response.get("fill_price")
        if price is None and cumulative_qty == old_qty and old_qty:
            price = old_notional / old_qty
        cumulative_notional = cumulative_qty * _nonnegative(price, "average fill price") if cumulative_qty else 0.0
    except ValueError as exc:
        return _uncertain(owner, f"Incomplete paper execution for {key}: {exc}; reconcile the account")
    identity = str(response.get("fill_event_id") or response.get("fill_id") or "")
    if not identity:
        values = (response.get("broker_order_id") or key, cumulative_qty, cumulative_notional, cumulative_fee)
        identity = "paper_exec_" + sha256(repr(values).encode()).hexdigest()
    fingerprint = (key, cumulative_qty, cumulative_notional, cumulative_fee)
    previous = owner.paper_execution_ids.get(identity)
    if previous is not None and previous != fingerprint:
        return _uncertain(owner, f"Conflicting broker execution ID {identity}; reconcile the account")
    if cumulative_qty < old_qty and status in {"submitted", "accepted", "partially_filled"}:
        return None, None, None  # A late cumulative observation cannot undo a newer fill.
    if prior and status in {"submitted", "accepted", "partially_filled"}:
        ranks = {"submitted": 1, "accepted": 2, "partially_filled": 3}
        regressed = prior.status in ranks and ranks[status] < ranks[prior.status]
        if cumulative_qty <= old_qty and (prior.status in {"filled", "rejected", "canceled", "expired"}
                                          or regressed):
            return None, None, None
    if cumulative_qty > row.order.approved_qty or cumulative_qty < old_qty or cumulative_fee < old_fees:
        return _uncertain(owner, f"Conflicting cumulative execution for {key}; reconcile the account")
    delta_qty = cumulative_qty - old_qty
    delta_notional = cumulative_notional - old_notional
    delta_fee = cumulative_fee - old_fees
    if (delta_qty == 0 and (delta_notional != 0 or delta_fee != 0)) or (delta_qty > 0 and delta_notional <= 0):
        return _uncertain(owner, f"Execution gap or revision for {key}; reconcile the account")
    if status == "filled" and cumulative_qty != row.order.approved_qty:
        return _uncertain(owner, f"Incomplete final fill for {key}; reconcile the account")
    if status in {"rejected", "canceled", "expired", "error"} and cumulative_qty == row.order.approved_qty:
        return _uncertain(owner, f"Conflicting terminal status for {key}; reconcile the account")
    if status == "partially_filled" and not cumulative_qty:
        return _uncertain(owner, f"Empty partial fill for {key}; reconcile the account")
    if row.status in {"filled", "rejected", "canceled", "expired"} and delta_qty:
        return _uncertain(owner, f"Late terminal execution for {key}; reconcile the account")
    if raw_status in {"replaced", "pending_replace"}:
        return _uncertain(owner, f"Replaced paper order {key}; reconcile the changed obligation")
    if previous is not None:
        if not delta_qty and prior is not None and prior.status != status:
            pass  # A status transition can reuse a cumulative execution identity.
        else:
            return None, None, None
    if previous is None and len(owner.paper_execution_ids) >= owner.book.active_capacity + owner.book.terminal_capacity:
        return _uncertain(owner, "Paper execution identity capacity exhausted; reconcile the account")
    if not delta_qty and prior is not None and prior.status == status and status != "submitted":
        return None, identity, fingerprint
    normalized = dict(response)
    normalized["fill_qty"] = delta_qty
    normalized["fill_price"] = delta_notional / delta_qty if delta_qty else None
    normalized["fee_amount"] = delta_fee
    normalized["fill_event_id"] = identity
    normalized["_paper_fill_delta"] = bool(delta_qty)
    if status == "error" and not normalized.get("rejection_reason"):
        normalized["rejection_reason"] = f"broker_status:{raw_status}"
    return normalized, identity, fingerprint


def _nonnegative(value: object, label: str) -> float:
    if value is None or isinstance(value, bool):
        raise ValueError(f"{label} is missing")
    result = float(value)
    if not isfinite(result) or result < 0:
        raise ValueError(f"{label} must be finite and nonnegative")
    return result


def _uncertain(owner: AccountAdmissionState, reason: str):
    owner.paper_reconciliation_required = reason
    raise PaperReconciliationRequired(reason)


def apply_confirmed_paper_execution(
    *, owner: AccountAdmissionState, portfolio: Portfolio, history: RiskHistory,
    event_store: EventStore, strategy_id: str, order: Mapping[str, object],
    response: Mapping[str, object],
) -> bool:
    """Admit one asynchronous paper update with its audit and complete account.

    The caller supplies the original approved order evidence. A duplicate returns
    false. An uncertain observation leaves all exposure reserved and requires the
    normal bounded recovery boundary before another admission.
    """
    if not owner.paper_execution or order.get("run_id") != owner.book.run_id:
        raise ValueError("Paper execution requires the recovered current-session account")
    key = str(order.get("client_order_id") or "")
    if str(response.get("client_order_id") or "") != key:
        return _uncertain(owner, f"Paper event/order identity mismatch for {key}; reconcile the account")
    if order.get("broker_order_id") is not None and response.get("broker_order_id") != order["broker_order_id"]:
        return _uncertain(owner, f"Broker order identity mismatch for {key}; reconcile the account")
    row = next((item for item in (*owner.book.active, *owner.book.terminal)
                if item.order.client_order_id == key), None)
    if row is None or (order.get("symbol"), order.get("side"), float(order.get("qty", 0))) != (
            row.order.symbol, row.order.side, row.order.approved_qty):
        return _uncertain(owner, f"Paper execution order identity mismatch for {key}; reconcile the account")
    normalized, identity, fingerprint = normalize_paper_execution_response(owner, response)
    if normalized is None:
        if identity is not None:
            owner.paper_execution_ids[identity] = fingerprint
            if response.get("broker_order_id") is not None:
                owner.paper_broker_order_ids[key] = str(response["broker_order_id"])
        return False
    clock = max(datetime.now(timezone.utc), history.decision_time, owner.book.as_of)
    observed = RiskHistoryEventStore(event_store, history, strategy_id=strategy_id,
                                     effective_at=clock, admission_state=owner)
    with observed.transaction():
        _record_broker_responses(observed, [order], [normalized])
        if normalized["_paper_fill_delta"]:
            actual = owner.book.portfolio
            snapshot_portfolio = Portfolio(positions=dict(actual.positions), cash_balance=actual.cash_balance)
            persist_portfolio_snapshot(snapshot_portfolio.snapshot(
                asof_ts=clock, run_id=owner.book.run_id, cycle_id=order.get("cycle_id"),
                session_id=owner.book.run_id,
            ), observed)
    if normalized["_paper_fill_delta"]:
        portfolio.positions = dict(owner.book.portfolio.positions)
        portfolio.cash_balance = owner.book.portfolio.cash_balance
    if identity is not None:
        owner.paper_execution_ids[identity] = fingerprint
    if normalized.get("broker_order_id") is not None:
        owner.paper_broker_order_ids[key] = str(normalized["broker_order_id"])
    if normalized["status"] == "error":
        owner.paper_reconciliation_required = f"Uncertain paper state for {key}; reconcile the account"
    return True
