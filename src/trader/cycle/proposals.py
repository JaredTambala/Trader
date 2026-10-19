"""Complete strategy proposals and ordered admission before any broker submission."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
import json
from copy import deepcopy
from hashlib import sha256
from math import isfinite
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Mapping, TYPE_CHECKING

from trader.portfolio import PortfolioState
from trader.portfolio.reservations import ReservationBook, ReservationOrder, Reservation
from trader.risk.evidence import RiskDecisionTrace
from trader.risk import RiskContext
from .coordinator import closing_stream
from .orders import _attach_order_metadata
from .risk import _evaluate_cycle_order_risk

if TYPE_CHECKING:
    from .admission import AccountAdmissionState
    from .stream import CycleStreamRuntime


@dataclass(frozen=True)
class StrategyProposal:
    """One fully gathered strategy result bound to captured host authority."""

    orders: tuple[Mapping[str, object], ...]
    account: ReservationBook
    control_version: int
    decision_ts: datetime


async def gather_proposal(runtime: CycleStreamRuntime, prices: Mapping[str, float], timestamp: datetime,
                          factory: Callable[[PortfolioState], AsyncIterator[Mapping[str, object]]]) -> StrategyProposal:
    """Finish required strategy work against detached account inputs before risk."""
    if runtime.admission_state.paper_reconciliation_required:
        from .paper_events import PaperReconciliationRequired
        raise PaperReconciliationRequired(runtime.admission_state.paper_reconciliation_required)
    account_clock = timestamp if runtime.control.replay else getattr(runtime.event_store, "effective_at", timestamp)
    with runtime.admission_state.lock:
        account = runtime.admission_state.prepare(runtime.portfolio, prices, account_clock)
    authority = runtime.control.snapshot()
    async with closing_stream(factory(account.portfolio)) as orders_stream:
        raw = [deepcopy(dict(order)) async for order in orders_stream]
    for order in raw:
        quantity = order.get("qty")
        if isinstance(quantity, bool):
            raise ValueError("Strategy quantity must be finite and positive")
        try:
            quantity = float(quantity)
        except (ValueError, TypeError) as exc:
            raise ValueError("Strategy quantity must be finite and positive") from exc
        if not isfinite(quantity) or quantity <= 0:
            raise ValueError("Strategy quantity must be finite and positive")
        order["qty"] = quantity
        value = order.get("decision_evidence")
        if isinstance(value, str):
            value = json.loads(value)
            order["decision_evidence"] = value
        if value is not None and not isinstance(value, Mapping):
            raise ValueError("Strategy decision evidence must be an object")
    orders = tuple(_attach_order_metadata(raw, run_id=runtime.run_id, cycle_id=runtime.cycle_id,
        created_at=timestamp, price_lookup=prices, asset_class=runtime.asset_class,
        time_in_force=runtime.time_in_force))
    for order in orders:
        if order["price"] is None or not isfinite(float(order["price"])) or float(order["price"]) <= 0:
            raise ValueError("Strategy order requires a finite positive known price")
    seen = set()
    resolved = []
    for index, (source, order) in enumerate(zip(raw, orders)):
        if order["client_order_id"] in seen and source.get("client_order_id") is None:
            order = {**order, "client_order_id": str(order["client_order_id"]) + f"_proposal_{index}"}
        resolved.append(order)
        seen.add(order["client_order_id"])
    orders = tuple(resolved)
    ids = [order["client_order_id"] for order in orders]
    if len(ids) != len(set(ids)):
        raise ValueError("Strategy proposal contains duplicate order identity")
    return StrategyProposal(orders, account, authority.version, timestamp)


def admit_proposal(runtime: CycleStreamRuntime, proposal: StrategyProposal) -> tuple[
        tuple[Mapping[str, object], ...], tuple[Mapping[str, object], ...],
        tuple[RiskDecisionTrace, ...], ReservationBook]:
    """Evaluate in priority order, reserving only each final manager approval.

    All validation completes locally before the returned evidence is published.
    A malformed later output cannot leave earlier orders partially submitted.
    """
    owner = runtime.admission_state
    original = owner.book
    authority = runtime.control.snapshot()
    actual = PortfolioState(dict(runtime.portfolio.positions), runtime.portfolio.cash_balance)
    reason = authority.reason
    if authority.version != proposal.control_version:
        reason = reason or "stale_control_version"
    if original.version != proposal.account.version or actual != proposal.account.portfolio:
        reason = "stale_account_version"
    if reason:
        return _outcomes(runtime, proposal, (),
                         tuple({**order, "rejection_reason": reason} for order in proposal.orders), (), original)
    book = original
    approved, rejected, traces = [], [], []
    risk_at = proposal.decision_ts if runtime.control.replay else getattr(runtime.event_store, "effective_at", proposal.decision_ts)
    history = runtime.risk_history.view(decision_ts=risk_at) if runtime.risk_history else None
    for index, order in enumerate(proposal.orders):
        obligations = tuple({"client_order_id": row.order.client_order_id, "symbol": row.order.symbol,
            "side": row.order.side, "qty": row.remaining_qty, "price": row.order.price_bound,
            "status": row.status} for row in book.active)
        if history is not None:
            known = {row["client_order_id"] for row in obligations}
            obligations += tuple({"client_order_id": row.client_order_id, "symbol": row.symbol,
                "side": row.side, "qty": row.qty - row.filled_qty, "status": row.status}
                for row in history.active if row.client_order_id not in known)
        context = RiskContext(book.portfolio.positions, obligations, book.prices,
            runtime.run_id, runtime.cycle_id, risk_at, history=history,
            account=owner.account_view(book), admitted_count=owner.admitted_count + len(approved))
        evaluation = _evaluate_cycle_order_risk(order=order, context=context, risk_manager=runtime.risk_manager)
        traces.extend(evaluation.decision_traces)
        final = evaluation.approved_orders[0] if evaluation.approved_orders else None
        bound, fee = owner.bounds(final or order)
        candidate = ReservationOrder(original.order_watermark + index + 1, str(order["client_order_id"]),
            str(order["symbol"]), str(order["side"]), float(order["qty"]),
            float(final["qty"]) if final else None, bound, fee)
        admission = book.admit((candidate,), expected_version=book.version)
        book = admission.book
        blocker = admission.outcomes[0][1]
        if final is None:
            rejected.extend(evaluation.rejected_orders)
        elif blocker:
            rejected.append({**order, "rejection_reason": blocker})
        else:
            approved.append(final)
    if owner.complete_basket and (rejected or any(float(a["qty"]) != float(o["qty"])
                                                for a, o in zip(approved, proposal.orders))):
        rejected = [{**order, "rejection_reason": "basket_rejected"} for order in proposal.orders]
        approved = []
        book = replace(original, order_watermark=book.order_watermark, version=original.version + 1)
    latest = runtime.control.snapshot()
    actual = PortfolioState(dict(runtime.portfolio.positions), runtime.portfolio.cash_balance)
    if owner.book.version != original.version or actual != proposal.account.portfolio:
        return _outcomes(runtime, proposal, (), tuple({**order, "rejection_reason": "stale_account_version"}
                         for order in proposal.orders), (), owner.book)
    if latest.reason or latest.version != proposal.control_version:
        return _outcomes(runtime, proposal, (), tuple({**order, "rejection_reason": latest.reason or "stale_control_version"}
                         for order in proposal.orders), (), owner.book)
    return _outcomes(runtime, proposal, approved, rejected, traces, book)


def _outcomes(runtime, proposal, approved, rejected, traces, book):
    approved_ids = {str(order["client_order_id"]) for order in approved}
    rows = {row.order.client_order_id: row for row in book.active if row.order.client_order_id in approved_ids}
    owner = runtime.admission_state
    ordinals = {str(order["client_order_id"]): index for index, order in enumerate(proposal.orders)}
    proposal_id = sha256(json.dumps([runtime.run_id, runtime.cycle_id, proposal.account.version,
        list(ordinals)], separators=(",", ":")).encode()).hexdigest()
    approved = tuple(_evidence(order, proposal, book, owner, rows, ordinals, proposal_id) for order in approved)
    rejected = tuple(_evidence(order, proposal, book, owner, rows, ordinals, proposal_id) for order in rejected)
    return approved, rejected, tuple(traces), book


def _evidence(order: Mapping[str, object], proposal: StrategyProposal, book: ReservationBook,
              owner: AccountAdmissionState, rows: Mapping[str, Reservation], ordinals: Mapping[str, int],
              proposal_id: str) -> dict[str, object]:
    reservation = rows.get(str(order["client_order_id"]))
    prior = order.get("decision_evidence") or {}
    evidence = {**prior, "admission": {
        "account_version": proposal.account.version, "admitted_version": book.version,
        "control_version": proposal.control_version, "capital_policy": book.policy.capital,
        "allow_unborrowed_shorts": book.policy.allow_unborrowed_shorts,
        "proposal_id": proposal_id, "proposal_order_count": len(proposal.orders),
        "proposal_ordinal": ordinals[str(order["client_order_id"])],
        "ordinal": reservation.order.ordinal if reservation else None,
        "reserved_qty": reservation.remaining_qty if reservation else 0,
        "price_bound": reservation.order.price_bound if reservation else None,
        "fee_bound": reservation.order.fee_bound if reservation else None,
        "complete_basket": owner.complete_basket}}
    return {**order, "decision_evidence": evidence}
