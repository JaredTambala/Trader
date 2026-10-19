"""Conservative independent-fill capacity without treating pending orders as holdings."""

from datetime import datetime
from math import fsum, isfinite
from typing import Mapping

from trader.portfolio.models import PortfolioState
from .models import Reservation, ReservationCapacity, ReservationPolicy


def assess_capacity(*, portfolio: PortfolioState, prices: Mapping[str, float], marked_at: datetime,
                    as_of: datetime, policy: ReservationPolicy,
                    active: tuple[Reservation, ...]) -> ReservationCapacity:
    """Assess explicit cash/credit, gross, quantity and conditional borrowing bounds.

    Pending sells never fund pending buys. Each symbol's exposure spans every
    possible independent partial-fill combination, including no fills. Short
    collateral reserves all incremental liability before receiving sale proceeds.
    Missing marks/borrow evidence block admission rather than assuming zero.
    """
    blockers: list[str] = []
    cash_reserved = _total(r.remaining_qty * r.order.price_bound + r.remaining_fee
                         if r.order.side == "buy" else r.remaining_fee for r in active)
    by_symbol: dict[str, list[Reservation]] = {}
    for reservation in active:
        by_symbol.setdefault(reservation.order.symbol, []).append(reservation)
    symbols = sorted(set(portfolio.positions) | set(by_symbol))
    collateral_parts, gross_parts, sells = [], [], []
    for symbol in symbols:
        position = portfolio.positions.get(symbol)
        qty = position.qty if position else 0
        rows = by_symbol.get(symbol, ())
        buy_qty = _total(r.remaining_qty for r in rows if r.order.side == "buy")
        sell_qty = _total(r.remaining_qty for r in rows if r.order.side == "sell")
        if sell_qty:
            sells.append((symbol, sell_qty))
        mark = prices.get(symbol)
        if mark is None:
            blockers.append("missing_mark:" + symbol)
            continue
        long_bound = max([mark, *(r.order.price_bound for r in rows if r.order.side == "buy")])
        short_bound = max([mark, *(r.order.price_bound for r in rows if r.order.side == "sell")])
        max_short = max(0, sell_qty - qty)
        gross_parts.append(max(abs(qty) * mark, max(0, qty + buy_qty) * long_bound, max_short * short_bound))
        if max_short:
            short_policy = policy.short_borrow
            if short_policy is None and policy.allow_unborrowed_shorts:
                continue
            if short_policy is None:
                blockers.append("shorts_not_permitted:" + symbol)
                continue
            if as_of - marked_at > short_policy.max_mark_age:
                blockers.append("stale_borrow_mark:" + symbol)
            try:
                availability = short_policy.rate_at(symbol, as_of)
            except ValueError:
                blockers.append("missing_borrow_evidence:" + symbol)
                continue
            if max_short > availability.available_qty:
                blockers.append("borrow_unavailable:" + symbol)
            actual_short = max(0, -qty)
            collateral_parts.append(short_policy.collateral_ratio * (
                actual_short * mark + (max_short - actual_short) * short_bound))
    collateral = _total(collateral_parts)
    gross = _total(gross_parts)
    available = portfolio.cash_balance + policy.credit_limit - cash_reserved - collateral
    if not all(isfinite(v) for v in (cash_reserved, collateral, gross, available)):
        blockers.append("nonfinite_capacity")
    if policy.capital != "unconstrained" and available < 0:
        blockers.append("insufficient_cash")
    if policy.max_gross_notional is not None and gross > policy.max_gross_notional:
        blockers.append("gross_limit")
    return ReservationCapacity(cash_reserved, collateral, available, gross, tuple(sells), tuple(blockers))


def _total(values) -> float:
    try:
        return fsum(values)
    except OverflowError:
        return float("inf")
