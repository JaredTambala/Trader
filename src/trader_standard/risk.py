"""Standard risk-manager implementations."""

from __future__ import annotations

from typing import Iterable, Mapping, Sequence

from trader.portfolio import Position
from trader.risk import RiskContext, RiskManager


class NoOpRiskManager(RiskManager):
    """Risk manager for tests and demos that approves every candidate order."""

    def risk_descriptor(self) -> Mapping[str, object]:
        """Describe the maintained no-op risk profile."""
        return _descriptor("noop", self, {})

    def validate(
        self,
        orders: Iterable[Mapping[str, object]],
        context: RiskContext,
    ) -> Sequence[Mapping[str, object]]:
        """Return every candidate order unchanged for test and demo risk pipelines."""
        return list(orders)


class HaltRiskManager(RiskManager):
    """Reject all orders while the operator/global halt flag is active.

    Approved orders pass through unchanged once the halt flag clears.
    """

    def risk_descriptor(self) -> Mapping[str, object]:
        """Describe the global-halt risk profile."""
        return _descriptor("halt", self, {})

    def validate(
        self,
        orders: Iterable[Mapping[str, object]],
        context: RiskContext,
    ) -> Sequence[Mapping[str, object]]:
        """Return all orders when not halted, otherwise approve no candidate orders."""
        approved, _ = self.evaluate(orders, context)
        return approved

    def evaluate(
        self,
        orders: Iterable[Mapping[str, object]],
        context: RiskContext,
    ) -> tuple[Sequence[Mapping[str, object]], Sequence[Mapping[str, object]]]:
        """Split orders based on the global halt flag and emit `halted` rejection reasons."""
        order_list = list(orders)
        if not context.halted:
            return order_list, []
        return [], [{**order, "rejection_reason": "halted"} for order in order_list]


class MaxOrdersPerRunRiskManager(RiskManager):
    """Limit the number of orders that can pass through in one evaluation."""

    def __init__(self, *, limit: int) -> None:
        self._limit = max(0, int(limit))

    def risk_descriptor(self) -> Mapping[str, object]:
        """Describe the per-run order limit and normalized bound."""
        return _descriptor("max_orders_per_run", self, {"limit": self._limit})

    def validate(
        self,
        orders: Iterable[Mapping[str, object]],
        context: RiskContext,
    ) -> Sequence[Mapping[str, object]]:
        """Return only the prefix of candidate orders allowed by the per-run limit."""
        approved, _ = self.evaluate(orders, context)
        return approved

    def evaluate(
        self,
        orders: Iterable[Mapping[str, object]],
        context: RiskContext,
    ) -> tuple[Sequence[Mapping[str, object]], Sequence[Mapping[str, object]]]:
        """Approve at most the configured number of candidate orders and reject the rest."""
        order_list = list(orders)
        if self._limit == 0:
            return [], [{**order, "rejection_reason": "max_orders_per_run"} for order in order_list]
        remaining = max(0, self._limit - context.admitted_count)
        approved = order_list[:remaining]
        rejected = [{**order, "rejection_reason": "max_orders_per_run"} for order in order_list[remaining:]]
        return approved, rejected


class MaxGrossExposureRiskManager(RiskManager):
    """Reject orders that would push gross exposure over a USD limit."""

    def __init__(self, *, limit_usd: float) -> None:
        self._limit_usd = float(limit_usd)

    def risk_descriptor(self) -> Mapping[str, object]:
        """Describe the gross exposure limit in USD."""
        return _descriptor("max_gross_exposure", self, {"limit_usd": self._limit_usd})

    def validate(
        self,
        orders: Iterable[Mapping[str, object]],
        context: RiskContext,
    ) -> Sequence[Mapping[str, object]]:
        """Return orders that keep projected portfolio gross exposure within the USD limit."""
        approved, _ = self.evaluate(orders, context)
        return approved

    def evaluate(
        self,
        orders: Iterable[Mapping[str, object]],
        context: RiskContext,
    ) -> tuple[Sequence[Mapping[str, object]], Sequence[Mapping[str, object]]]:
        """Evaluate orders sequentially against projected gross exposure.

        The manager maintains a working position map as orders are approved, rejects
        orders with missing prices, and emits `max_gross_usd` when a candidate would
        breach the configured gross exposure limit.
        """
        working_qty: dict[str, float] = {
            symbol: float(pos.qty) for symbol, pos in context.positions.items()
        }
        pending_buys, pending_sells = _pending_quantities(context)
        current_gross = _committed_gross(working_qty, pending_buys, pending_sells, context.price_lookup)
        approved: list[Mapping[str, object]] = []
        rejected: list[Mapping[str, object]] = []

        for order in orders:
            symbol = str(order.get("symbol", "")).strip().upper()
            price = _resolve_order_price(order, context)
            if price is None:
                rejected.append({**order, "rejection_reason": "missing_price"})
                continue
            qty = float(order.get("qty") or 0.0)
            side = str(order.get("side", "")).strip().lower()
            buys = {**pending_buys, symbol: pending_buys.get(symbol, 0) + (qty if side == "buy" else 0)}
            sells = {**pending_sells, symbol: pending_sells.get(symbol, 0) + (qty if side == "sell" else 0)}
            proposed = _committed_gross(working_qty, buys, sells, {**context.price_lookup, symbol: price})
            if proposed > self._limit_usd and proposed > current_gross:
                rejected.append({**order, "rejection_reason": "max_gross_usd"})
                continue
            approved.append(order)
            pending_buys, pending_sells = buys, sells
            current_gross = proposed

        return approved, rejected


class MaxPositionUsdPerSymbolRiskManager(RiskManager):
    """Reject orders that would push symbol exposure over a USD limit."""

    def __init__(self, *, limit_usd: float) -> None:
        self._limit_usd = float(limit_usd)

    def risk_descriptor(self) -> Mapping[str, object]:
        """Describe the per-symbol position limit in USD."""
        return _descriptor("max_position_usd_per_symbol", self, {"limit_usd": self._limit_usd})

    def validate(
        self,
        orders: Iterable[Mapping[str, object]],
        context: RiskContext,
    ) -> Sequence[Mapping[str, object]]:
        """Return orders that keep each symbol's projected USD exposure within limit."""
        approved, _ = self.evaluate(orders, context)
        return approved

    def evaluate(
        self,
        orders: Iterable[Mapping[str, object]],
        context: RiskContext,
    ) -> tuple[Sequence[Mapping[str, object]], Sequence[Mapping[str, object]]]:
        """Evaluate each order against its symbol-level projected USD exposure.

        Orders with missing prices are rejected, blank-symbol orders pass through,
        and candidates that would exceed the configured absolute symbol exposure
        receive `max_pos_usd_per_symbol`.
        """
        approved: list[Mapping[str, object]] = []
        rejected: list[Mapping[str, object]] = []

        for order in orders:
            symbol = str(order.get("symbol", "")).strip().upper()
            if not symbol:
                approved.append(order)
                continue

            price = _resolve_order_price(order, context)
            if price is None:
                rejected.append({**order, "rejection_reason": "missing_price"})
                continue

            qty = float(order.get("qty") or 0.0)
            side = str(order.get("side", "")).strip().lower()
            delta = qty if side == "buy" else -qty
            current_qty = context.positions.get(symbol, Position(symbol, 0.0, None)).qty
            buys, sells = _pending_quantities(context)
            proposed_qty = max(abs(current_qty), abs(current_qty + buys.get(symbol, 0) + max(delta, 0)),
                               abs(current_qty - sells.get(symbol, 0) + min(delta, 0)))
            if proposed_qty * price > self._limit_usd:
                rejected.append({**order, "rejection_reason": "max_pos_usd_per_symbol"})
                continue
            approved.append(order)

        return approved, rejected


class OpenBuyOrderLimitRiskManager(RiskManager):
    """Reject buy orders when an open buy order already exists for the symbol."""

    _OPEN_STATUSES = {"reserved", "submitted", "accepted", "partially_filled", "error", "cancel_requested"}

    def __init__(self, *, max_open_buy_orders_per_symbol: int = 1) -> None:
        self._limit = max(1, int(max_open_buy_orders_per_symbol))

    def risk_descriptor(self) -> Mapping[str, object]:
        """Describe the open-buy order limit without mutable reservations."""
        return _descriptor(
            "open_buy_order_limit",
            self,
            {"max_open_buy_orders_per_symbol": self._limit},
        )

    def validate(
        self,
        orders: Iterable[Mapping[str, object]],
        context: RiskContext,
    ) -> Sequence[Mapping[str, object]]:
        """Return orders that do not violate the open-buy limit for tracked symbols."""
        approved, _ = self.evaluate(orders, context)
        return approved

    def evaluate(
        self,
        orders: Iterable[Mapping[str, object]],
        context: RiskContext,
    ) -> tuple[Sequence[Mapping[str, object]], Sequence[Mapping[str, object]]]:
        """Reject duplicate pending buy orders while reserving approved symbols.

        Non-buy or blank-symbol orders pass through. Buy orders are rejected when a
        prior order in this call already uses a slot or the host context shows
        too many fully admitted open buy orders. No private reservation survives a call.
        """
        order_list = list(orders)
        approved: list[Mapping[str, object]] = []
        rejected: list[Mapping[str, object]] = []
        pending_counts: dict[str, int] = {}
        for order in order_list:
            symbol = str(order.get("symbol", "")).strip().upper()
            side = str(order.get("side", "")).strip().lower()
            if side != "buy" or not symbol:
                approved.append(order)
                continue

            open_count = _count_open_buy_orders(context.open_orders, symbol) + pending_counts.get(symbol, 0)
            if open_count >= self._limit:
                rejected.append({**order, "rejection_reason": "open_buy_order_exists"})
                continue

            pending_counts[symbol] = pending_counts.get(symbol, 0) + 1
            approved.append(order)

        return approved, rejected


def _resolve_order_price(order: Mapping[str, object], context: RiskContext) -> float | None:
    symbol = str(order.get("symbol", "")).strip().upper()
    price = order.get("price")
    if price is not None:
        return float(price)
    if symbol:
        fallback = context.price_lookup.get(symbol)
        if fallback is not None:
            return float(fallback)
    return None


def _descriptor(
    manager_id: str,
    manager: RiskManager,
    parameters: Mapping[str, object],
) -> Mapping[str, object]:
    """Build the shared descriptor shape for maintained managers."""
    return {
        "manager_id": manager_id,
        "manager_type": f"{manager.__class__.__module__}.{manager.__class__.__qualname__}",
        "catalogue_version": "standard-1",
        "parameters": dict(parameters),
    }


def _count_open_buy_orders(open_orders: Sequence[Mapping[str, object]], symbol: str) -> int:
    count = 0
    for order in open_orders:
        if str(order.get("symbol", "")).strip().upper() != symbol:
            continue
        if str(order.get("side", "")).strip().lower() != "buy":
            continue
        status = str(order.get("status", "")).strip().lower()
        if status in OpenBuyOrderLimitRiskManager._OPEN_STATUSES:
            count += 1
    return count


def _pending_quantities(context: RiskContext) -> tuple[dict[str, float], dict[str, float]]:
    buys, sells = {}, {}
    for order in context.open_orders:
        if str(order.get("status")) not in OpenBuyOrderLimitRiskManager._OPEN_STATUSES:
            continue
        target = buys if order.get("side") == "buy" else sells
        symbol = str(order["symbol"])
        target[symbol] = target.get(symbol, 0) + float(order["qty"])
    return buys, sells


def _committed_gross(positions, buys, sells, prices):
    return sum(max(abs(positions.get(s, 0)), abs(positions.get(s, 0) + buys.get(s, 0)),
                   abs(positions.get(s, 0) - sells.get(s, 0))) * prices.get(s, 0)
               for s in set(positions) | set(buys) | set(sells))
