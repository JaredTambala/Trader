"""Host ownership of gathered account admission and replay lifecycle observations."""

from dataclasses import dataclass, field
from datetime import datetime
from threading import RLock
from typing import Mapping

from trader.portfolio import Portfolio, PortfolioState
from trader.risk.context import RiskAccountSnapshot
from trader.portfolio.reservations import ReservationBook, ReservationPolicy, ReservationUpdate


@dataclass
class SessionAdmissionCounter:
    """Session-owned final admission count, independent of broker refresh/recovery."""

    value: int = 0

    def __post_init__(self) -> None:
        """Reject invalid restored session counts before use."""
        if type(self.value) is not int or self.value < 0:
            raise ValueError("Session admission count must be nonnegative")


@dataclass
class AccountAdmissionState:
    """Single host owner of immutable commitments, separate from actual Portfolio.

    The book mirrors confirmed cash/holdings for feasibility; it never mutates the
    execution portfolio. Replay observations update this mirror once. Explicit
    account actions and accruals are adopted at the next decision boundary.
    Unconstrained research retains commitments but supplies no funded guarantee.
    """

    book: ReservationBook
    counter: SessionAdmissionCounter = field(default_factory=SessionAdmissionCounter)
    authority: str = "reserved_account"
    slippage_bps: float = 0
    fee_fixed: float = 0
    fee_bps: float = 0
    fee_minimum: float = 0
    complete_basket: bool = False
    mark_times: dict[str, datetime] = field(default_factory=dict)
    paper_execution: bool = False
    paper_execution_ids: dict[str, tuple[object, ...]] = field(default_factory=dict)
    paper_broker_order_ids: dict[str, str] = field(default_factory=dict)
    paper_reconciliation_required: str | None = None
    lock: RLock = field(default_factory=RLock, repr=False)

    @property
    def admitted_count(self) -> int:
        """Read final admissions from the session owner."""
        return self.counter.value

    @admitted_count.setter
    def admitted_count(self, value: int) -> None:
        self.counter.value = value

    @classmethod
    def start(
        cls,
        *,
        portfolio: Portfolio,
        run_id: str,
        timestamp: datetime,
        policy: ReservationPolicy | None = None,
        account_id: str | None = None,
        active_capacity: int = 1000,
        terminal_capacity: int = 1000,
        slippage_bps: float = 0,
        fee_fixed: float = 0,
        fee_bps: float = 0,
        fee_minimum: float = 0,
        complete_basket: bool = False,
        counter: SessionAdmissionCounter | None = None,
        authority: str = "reserved_account",
    ) -> "AccountAdmissionState":
        """Start an explicit fresh session; no database or broker recovery occurs.

        Args:
            portfolio: Actual initial cash and holdings, copied into a detached book.
            run_id: Session identity shared by its decisions and lifecycle evidence.
            timestamp: Initial host domain clock.
            policy: Explicit funded/credit/short policy, or labelled unconstrained research.
            account_id: Account identity; defaults to the explicit session identity.
            active_capacity: Bound on outstanding obligations, which cannot be evicted.
            terminal_capacity: Bound on retained latest terminal observations.
            slippage_bps: Known simulated price adjustment included in reservation bounds.
            fee_fixed: Fixed fee bound for each final approved order.
            fee_bps: Proportional fee bound applied to the reserved notional.
            fee_minimum: Minimum total fee bound per order.
            complete_basket: Refuse all local legs when any leg changes or is rejected.
            counter: Session-owned final admission count, preserved across paper refreshes.
            authority: Explicit reserved account or recovered-history-only capability.
        """
        book = ReservationBook(
            account_id=account_id or run_id,
            run_id=run_id,
            portfolio=PortfolioState(dict(portfolio.positions), portfolio.cash_balance),
            prices={},
            as_of=timestamp,
            marked_at=timestamp,
            policy=policy or ReservationPolicy(capital="unconstrained", allow_unborrowed_shorts=True),
            active_capacity=active_capacity,
            terminal_capacity=terminal_capacity,
        )
        return cls(
            book=book,
            counter=counter or SessionAdmissionCounter(),
            authority=authority,
            slippage_bps=slippage_bps,
            fee_fixed=fee_fixed,
            fee_bps=fee_bps,
            fee_minimum=fee_minimum,
            complete_basket=complete_basket,
        )

    def prepare(
        self,
        portfolio: Portfolio,
        prices: Mapping[str, float],
        timestamp: datetime,
        *,
        mark_times: Mapping[str, datetime] | None = None,
    ) -> ReservationBook:
        """Publish actual account and correctly dated marks before snapshot capture."""
        if timestamp < self.book.as_of:
            raise ValueError("Account admission clock cannot move backwards")
        if mark_times is not None and set(prices) - set(mark_times):
            raise ValueError("Every supplied account price requires its observation clock")
        incoming_times = mark_times if mark_times is not None else {symbol: timestamp for symbol in prices}
        if any(value > timestamp for value in incoming_times.values()):
            raise ValueError("Account admission cannot use future marks")
        next_times = dict(self.mark_times)
        next_prices = dict(self.book.prices)
        for symbol, price in prices.items():
            observed_at = incoming_times.get(symbol, timestamp)
            if observed_at >= next_times.get(symbol, observed_at):
                next_prices[symbol] = price
                next_times[symbol] = observed_at
        required = set(portfolio.positions) | {row.order.symbol for row in self.book.active} | set(prices)
        oldest_mark = min((next_times.get(symbol, self.book.marked_at) for symbol in required), default=timestamp)
        book = self.book.refresh_account(
            portfolio=PortfolioState(dict(portfolio.positions), portfolio.cash_balance),
            prices=next_prices,
            as_of=timestamp,
            marked_at=oldest_mark,
            expected_version=self.book.version,
        )
        self.book, self.mark_times = book, next_times
        return book

    def checkpoint(self) -> tuple[ReservationBook, dict[str, datetime]]:
        """Capture financial and mark authority for an evidence admission transaction."""
        return self.book, dict(self.mark_times)

    def restore(self, checkpoint: tuple[ReservationBook, dict[str, datetime]]) -> None:
        """Restore all tentative financial and mark facts after failed publication."""
        self.book, self.mark_times = checkpoint

    def bounds(self, order: Mapping[str, object]) -> tuple[float, float]:
        """Reserve known simulated slippage and fixed/bps/minimum fees."""
        price = float(order["price"])
        # Both directions require a conservative liability/exposure mark.
        bound = price * (1 + abs(self.slippage_bps) / 10000)
        fee = max(self.fee_minimum, self.fee_fixed + float(order["qty"]) * bound * self.fee_bps / 10000)
        return bound, fee

    def observe(self, event_type: str, payload: Mapping[str, object], timestamp: datetime) -> None:
        """Consume ordered replay lifecycle facts without applying execution twice.

        Filled order rows precede their fill rows in persistence. Their terminal
        transition waits for the following quantity/notional evidence. A missing
        fill therefore retains the commitment rather than releasing free money.
        """
        if event_type not in {"order_events", "fill_events"}:
            return
        key = str(payload.get("client_order_id", ""))
        row = next(
            (row for row in (*self.book.active, *self.book.terminal) if row.order.client_order_id == key),
            None,
        )
        if row is None:
            if event_type == "order_events" and payload.get("status") in {"validated", "rejected"}:
                return  # Unapproved proposal evidence is not a broker obligation.
            if self.paper_execution:
                raise ValueError(f"Unknown paper order {key}; reconcile the account")
            return  # Created/rejected proposals have no commitment.
        prior = row.update
        qty = prior.filled_qty if prior else 0
        notional = prior.filled_notional if prior else 0
        fees = prior.fees if prior else 0
        if event_type == "order_events":
            status = str(payload["status"])
            status = "canceled" if status == "cancelled" else status
            if status in {"created", "validated", "filled", "partially_filled"}:
                return
            if status not in {"submitted", "accepted", "rejected", "canceled", "cancelled", "expired", "error"}:
                if self.paper_execution:
                    raise ValueError(f"Unknown paper status {status}; reconcile the account")
                return
            event_id = str(payload["order_event_id"])
        elif event_type == "fill_events":
            event_id = str(payload["fill_event_id"])
            if prior is not None and prior.event_id == event_id:
                return
            delta = float(payload["fill_qty"])
            qty += delta
            notional += delta * float(payload["fill_price"])
            fees += float(payload.get("fee_amount") or 0)
            status = "filled" if qty == row.order.approved_qty else "partially_filled"
        else:
            return
        update = ReservationUpdate(
            account_id=self.book.account_id,
            run_id=self.book.run_id,
            sequence=self.book.event_watermark + 1,
            event_id=event_id,
            client_order_id=key,
            occurred_at=timestamp,
            status=status,
            filled_qty=qty,
            filled_notional=notional,
            fees=fees,
        )
        self.book = self.book.apply(update, expected_version=self.book.version)
        if event_type == "fill_events" and float(payload["fill_qty"]) > 0:
            self.mark_times[row.order.symbol] = timestamp

    def account_view(self, book: ReservationBook) -> RiskAccountSnapshot:
        """Expose detached numerical capacity and explicit policy to custom managers."""
        capacity = book.capacity
        return RiskAccountSnapshot(
            account_id=book.account_id,
            version=book.version,
            capital_policy=book.policy.capital,
            cash_balance=book.portfolio.cash_balance,
            cash_reserved=capacity.cash_reserved,
            available_cash=capacity.available_cash,
            gross_notional=capacity.gross_notional,
            collateral=capacity.collateral,
            credit_limit=book.policy.credit_limit,
            allow_unborrowed_shorts=book.policy.allow_unborrowed_shorts,
            blockers=capacity.blockers,
            authority=self.authority,
        )

    def provenance(self) -> dict[str, object]:
        """Describe the exact admission convention retained with run identity."""
        policy = self.book.policy
        return {"capital": policy.capital, "credit_limit": policy.credit_limit,
                "max_gross_notional": policy.max_gross_notional,
                "allow_unborrowed_shorts": policy.allow_unborrowed_shorts,
                "short_borrow": policy.short_borrow.to_dict() if policy.short_borrow else None,
                "complete_basket": self.complete_basket, "pending_sale_proceeds": "unavailable",
                "slippage_bps": self.slippage_bps, "fee_fixed": self.fee_fixed,
                "fee_bps": self.fee_bps, "fee_minimum": self.fee_minimum}
