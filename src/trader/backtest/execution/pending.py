"""Chronological pending-order execution over immutable recorded opens."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Callable, Iterable, Mapping, Sequence
from uuid import uuid4

from trader.diagnostics import order_fact, public_code
from trader.broker import Broker, InternalPaperBroker
from trader.cycle.orders import build_broker_fill_event_payload, build_order_lifecycle_event_payload
from trader.event_store import EventStore
from trader.portfolio import Portfolio, PortfolioSnapshot, PortfolioState, persist_portfolio_snapshot
from trader.portfolio.transitions import apply_portfolio_order_mappings
from .policy import RecordedOpenIndex, RecordedOpenPolicy
from .baskets import execute_basket, pending_baskets


@dataclass(frozen=True)
class PendingOrder:
    """Risk-approved order retained unchanged until its policy's execution boundary."""

    order: Mapping[str, object]
    decision_at: datetime
    target_at: datetime


class PendingRecordedOpenBroker(Broker):
    """Queue approved orders; mutate the account only when replay reaches their open.

    Terminal order/fill/account records enter one atomic transition. A failed
    admission leaves both the queue and in-memory account unchanged. Buffered
    replay publishes working state after admission; synchronous stores commit first. This adapter is for
    a bounded replay, not durable mid-run strategy resumption or live execution.
    """

    def __init__(self, *, policy: RecordedOpenPolicy, prices: RecordedOpenIndex,
                 fill_broker: InternalPaperBroker, store: EventStore,
                 account_guard: Callable[[PortfolioState, datetime, Mapping[str, float]], str | None] | None = None, complete_baskets: bool = False) -> None:
        """Require atomic admitted fill and complete account persistence."""
        if not store.supports_admitted_events(("order_events", "fill_events", "position_snapshots", "portfolio_snapshots")):
            raise ValueError("Recorded-open execution requires atomic admitted order/fill/account writes")
        if store.deferred and store.working_evidence is None:
            raise ValueError("Deferred recorded-open execution requires fresh replay working state")
        self.policy, self.prices, self.fill_broker, self.store = policy, prices, fill_broker, store
        if complete_baskets and not store.supports_admitted_events(("rebalance_plans", "rebalance_executions")):
            raise ValueError("Complete baskets require admitted plan and execution evidence")
        self.complete_baskets = complete_baskets
        self.admission_state = None
        self._account_guard = account_guard
        self._pending: list[PendingOrder] = []
        self.warnings: list[str] = []
        self._decision_at: datetime | None = None
        self.marks: dict[str, tuple[datetime, float]] = {}

    def set_decision_time(self, timestamp: datetime) -> None:
        """Use the replay's information cutoff, never an order-supplied backdated clock."""
        self._decision_at = timestamp

    def submission_checkpoint(self) -> object:
        """Capture only pending intents; this simulation makes no external request."""
        return tuple(self._pending)

    def restore_submission(self, checkpoint: object) -> None:
        """Restore simulated intents when their response transition is rejected."""
        self._pending = list(checkpoint)

    def submit_orders(self, orders: Iterable[Mapping[str, object]]) -> Sequence[Mapping[str, object]]:
        """Acknowledge pending orders without inspecting future prices or updating cash."""
        if self._decision_at is None:
            raise ValueError("Pending broker requires the replay decision clock")
        responses = []
        for original in orders:
            order = dict(original)
            if order.get("order_type", "market") != "market":
                raise ValueError("Recorded-open replay supports market orders only")
            if order.get("created_at") != self._decision_at:
                raise ValueError("Order timestamp must match the actual replay decision")
            if any(item.order["client_order_id"] == order["client_order_id"] for item in self._pending):
                raise ValueError("Duplicate pending client order ID")
            self._pending.append(PendingOrder(order, self._decision_at, self.policy.target_at(self._decision_at)))
            order_fact("execution.pending", "Order queued for recorded open", order,
                       decision_ts=self._decision_at.isoformat(), target_ts=self.policy.target_at(self._decision_at).isoformat())
            responses.append({"client_order_id": order["client_order_id"], "status": "submitted",
                              "fill_ts": self._decision_at})
        return responses

    def advance(self, timestamp: datetime, portfolio: Portfolio) -> bool:
        """Execute due orders at exact raw opens or record explicit rejection evidence."""
        filled = False
        if self.complete_baskets:
            for group in pending_baskets(self):
                if group[0].target_at <= timestamp:
                    filled = execute_basket(self, group, portfolio) or filled
            return filled
        for pending in tuple(self._pending):
            if pending.target_at > timestamp:
                continue
            order_fact("execution.eligible", "Order reached execution boundary", pending.order,
                       decision_ts=pending.decision_at.isoformat(), target_ts=pending.target_at.isoformat())
            reference = self.prices.select(symbol=str(pending.order["symbol"]),
                                           decision_at=pending.decision_at, policy=self.policy)
            if reference.price is None:
                self._finish(pending, portfolio, reference.timestamp, reason=reference.reason)
            else:
                filled = self._finish(pending, portfolio, reference.timestamp, price=reference.price) or filled
            self._pending.remove(pending)
        return filled

    def cancel(self, timestamp: datetime, portfolio: Portfolio, *, reason: str,
               symbols: set[str] | None = None) -> None:
        """Cancel unexecuted intents at a replay boundary or corporate-action discontinuity."""
        if self.complete_baskets:
            for group in pending_baskets(self):
                if symbols is None or any(p.order["symbol"] in symbols for p in group):
                    execute_basket(self, group, portfolio, cancellation=reason, timestamp=timestamp)
            return
        for pending in tuple(self._pending):
            if symbols is None or pending.order["symbol"] in symbols:
                self._finish(pending, portfolio, timestamp, reason=reason, cancelled=True)
                self._pending.remove(pending)

    def _finish(self, pending: PendingOrder, portfolio: Portfolio, timestamp: datetime, *,
                price: float | None = None, reason: str | None = None, cancelled: bool = False,
                prepared_response: Mapping[str, object] | None = None, check_account: bool = True, publish_diagnostics: bool = True) -> bool:
        order = pending.order
        state = PortfolioState(dict(portfolio.positions), portfolio.cash_balance)
        prior_state = state
        response = None
        if price is not None:
            response = prepared_response or self.fill_broker.submit_orders([{**order, "price": price, "created_at": timestamp}])[0]
            response = {**response, "fill_ts": timestamp}
            application = apply_portfolio_order_mappings(state, ({
                "symbol": order["symbol"], "side": order["side"], "qty": response["fill_qty"],
                "price": response["fill_price"], "fee_amount": response["fee_amount"],
            },), price_lookup={str(order["symbol"]): float(response["fill_price"])})
            state = application.application.state
            if check_account and self.admission_state is not None:
                book = self.admission_state.book
                remaining = tuple(row for row in book.active if row.order.client_order_id != order["client_order_id"])
                assessed = replace(book, portfolio=state, prices={**book.prices, str(order["symbol"]): price},
                                   active=remaining, as_of=timestamp, marked_at=book.marked_at)
                if assessed.capacity.blockers:
                    reason, state, response, price = assessed.capacity.blockers[0], prior_state, None, None
            if response is not None and check_account and self._account_guard is not None:
                admission_reason = self._account_guard(state, timestamp, {str(order["symbol"]): price})
                if admission_reason is not None:
                    reason, state, response, price = admission_reason, prior_state, None, None
        # Order lifecycle offsets are audit ordering, not the recorded price timestamp.
        terminal_at = max(timestamp, pending.decision_at + timedelta(microseconds=4))
        payload = build_order_lifecycle_event_payload(
            {**order, "rejection_reason": reason}, status="filled" if response else ("canceled" if cancelled else "rejected"),
            broker_order_id=None, created_at=terminal_at, order_event_id="order_evt_" + uuid4().hex)
        with self.store.admit_transition():
            self.store.record_event("order_events", payload.to_record())
            if response is not None:
                fill = build_broker_fill_event_payload(order, response, fill_ts=timestamp)
                self.store.record_event("fill_events", fill.to_record())
                persist_portfolio_snapshot(PortfolioSnapshot(timestamp, tuple(state.positions.values()), state.cash_balance,
                    run_id=str(order["run_id"]), cycle_id=str(order["cycle_id"]), session_id=str(order["run_id"])), self.store)
        portfolio.positions, portfolio.cash_balance = dict(state.positions), state.cash_balance
        if reason is not None:
            self.warnings.append(f"Recorded-open order {order['client_order_id']} at {timestamp.isoformat()}: {reason}")
        if price is not None:
            self.marks[str(order["symbol"])] = (timestamp, price)
        if publish_diagnostics:
            self._log_outcome(pending, portfolio, timestamp, response=response, reason=reason, cancelled=cancelled)
        return response is not None

    def _log_outcome(self, pending, portfolio, timestamp, *, response=None, reason=None, cancelled=False):
        """Publish accepted execution/account facts after the outer transition succeeds."""
        status = "filled" if response is not None else ("cancelled" if cancelled else "rejected")
        order_fact("execution." + status, "Recorded-open execution outcome", pending.order,
                   **self.store.persistence_fields(),
                   decision_ts=pending.decision_at.isoformat(), fill_ts=timestamp.isoformat(), status=status,
                   reason_code=public_code(reason) if reason else "filled",
                   raw_price=(response or {}).get("raw_fill_price"), fill_price=(response or {}).get("fill_price"),
                   fee_amount=(response or {}).get("fee_amount"), slippage_amount=(response or {}).get("slippage_amount"),
                   cash_balance=portfolio.cash_balance, position_count=len(portfolio.positions))
