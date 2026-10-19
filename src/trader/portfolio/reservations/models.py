"""Validated host-owned reservation inputs; no broker or persistence authority."""

from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from typing import Literal

from trader.portfolio.financing import ShortBorrowPolicy
from trader.risk.history.models import TERMINAL_STATUSES, utc

ACTIVE = frozenset({"reserved", "submitted", "accepted", "partially_filled", "cancel_requested", "error"})
TERMINAL = TERMINAL_STATUSES


class ReservationError(ValueError):
    """Invalid, stale or conflicting authority; the supplied state is unchanged."""


def number(value: float, name: str, *, minimum: float = 0) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < minimum:
        raise ReservationError(f"{name} must be finite and >= {minimum}")


def identity(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ReservationError(f"{name} must be a nonempty string")


def sequence(value: int, name: str, *, minimum: int = 1) -> None:
    if type(value) is not int or value < minimum:
        raise ReservationError(f"{name} must be an integer >= {minimum}")


@dataclass(frozen=True)
class ReservationPolicy:
    """Explicit admission limits, distinct from interest accrual or broker margin.

    Attributes:
        capital: Funded cash, finite credit, or explicitly unconstrained research.
        credit_limit: Additional cash capacity, only with the credit policy.
        max_gross_notional: Optional absolute marked gross ceiling, in cash units.
        allow_unborrowed_shorts: Explicit research-only short convention; requires unconstrained cash.
        short_borrow: Existing conditional cash-collateral/borrow policy, or no shorts.
            Unfilled sales never contribute spendable proceeds, in any mode.
    """

    capital: Literal["funded", "credit", "unconstrained"] = "funded"
    credit_limit: float = 0
    max_gross_notional: float | None = None
    short_borrow: ShortBorrowPolicy | None = None
    allow_unborrowed_shorts: bool = False

    def __post_init__(self) -> None:
        if type(self.allow_unborrowed_shorts) is not bool or (self.allow_unborrowed_shorts
                and (self.capital != "unconstrained" or self.short_borrow is not None)):
            raise ReservationError("Unborrowed shorts require explicitly unconstrained research")
        number(self.credit_limit, "credit_limit")
        if self.capital not in {"funded", "credit", "unconstrained"}:
            raise ReservationError("Unknown reservation capital policy")
        if self.capital != "credit" and self.credit_limit:
            raise ReservationError("Only an explicit credit policy permits a credit limit")
        if self.max_gross_notional is not None:
            number(self.max_gross_notional, "max_gross_notional")
        if self.short_borrow is not None and not isinstance(self.short_borrow, ShortBorrowPolicy):
            raise ReservationError("short_borrow must be a ShortBorrowPolicy")
        if self.short_borrow is not None and self.capital != "funded":
            raise ReservationError("Conditional shorts require their existing funded cash-collateral convention")


@dataclass(frozen=True)
class ReservationOrder:
    """Final manager output with original quantity retained for basket validation.

    Attributes:
        ordinal: Stable increasing host order sequence, never reassigned on retry.
        client_order_id: Stable order identity within the account/session.
        symbol: Canonical symbol; no implicit sorting or spelling changes.
        side: Buy or sell.
        requested_qty: Quantity before the manager chain.
        approved_qty: Final positive reduction, or None for a rejected proposal.
        price_bound: Conservative positive execution/collateral bound, including slippage.
        fee_bound: Total nonnegative fee budget for the approved order, not per fill.
    """

    ordinal: int
    client_order_id: str
    symbol: str
    side: Literal["buy", "sell"]
    requested_qty: float
    approved_qty: float | None
    price_bound: float
    fee_bound: float = 0

    def __post_init__(self) -> None:
        sequence(self.ordinal, "order ordinal")
        identity(self.client_order_id, "client_order_id")
        identity(self.symbol, "symbol")
        if self.side not in {"buy", "sell"}:
            raise ReservationError("Order side must be buy or sell")
        for name in ("requested_qty", "price_bound", "fee_bound"):
            number(getattr(self, name), name)
        if self.requested_qty == 0 or self.price_bound == 0:
            raise ReservationError("Quantity and known price bound must be positive")
        if self.approved_qty is not None:
            number(self.approved_qty, "approved_qty")
            if not 0 < self.approved_qty <= self.requested_qty:
                raise ReservationError("Managers may only reduce positive quantity")


@dataclass(frozen=True)
class ReservationUpdate:
    """Cumulative observed lifecycle fact, not a fill delta or cancellation request ack.

    Attributes:
        account_id: Explicit account scope.
        run_id: Explicit execution-session scope.
        sequence: Increasing host observation sequence, stable across retries.
        event_id: Stable observation identity.
        client_order_id: Previously admitted order.
        occurred_at: Effective domain time, not database audit ordering time.
        status: Active state or confirmed terminal state; error retains commitments.
        filled_qty: Cumulative confirmed quantity.
        filled_notional: Cumulative positive execution notional, excluding fees.
        fees: Cumulative actually charged fees.
        reconciled: Authoritative reconciliation permits late terminal fills/status repair.
            It still applies only the previously unseen cumulative delta.
    """

    account_id: str
    run_id: str
    sequence: int
    event_id: str
    client_order_id: str
    occurred_at: datetime
    status: str
    filled_qty: float = 0
    filled_notional: float = 0
    fees: float = 0
    reconciled: bool = False

    def __post_init__(self) -> None:
        for name in ("account_id", "run_id", "event_id", "client_order_id"):
            identity(getattr(self, name), name)
        sequence(self.sequence, "event sequence")
        if self.status not in ACTIVE | TERMINAL or type(self.reconciled) is not bool:
            raise ReservationError("Invalid reservation lifecycle status/reconciliation flag")
        for name in ("filled_qty", "filled_notional", "fees"):
            number(getattr(self, name), name)
        if (self.filled_qty == 0) != (self.filled_notional == 0) or (self.fees and not self.filled_qty):
            raise ReservationError("Execution notional and fees require confirmed fills")
        object.__setattr__(self, "occurred_at", utc(self.occurred_at))


@dataclass(frozen=True)
class Reservation:
    """One commitment and its latest cumulative fact; no lifetime event list."""

    order: ReservationOrder
    update: ReservationUpdate | None = None

    @property
    def status(self) -> str:
        """Return the confirmed state, with a new commitment initially reserved."""
        return self.update.status if self.update else "reserved"

    @property
    def remaining_qty(self) -> float:
        """Return unfilled active quantity; terminal acknowledgements release the rest."""
        if self.status in TERMINAL:
            return 0
        return self.order.approved_qty - (self.update.filled_qty if self.update else 0)

    @property
    def remaining_fee(self) -> float:
        """Keep all uncharged fee budget until completion; never assume proportional fees."""
        if self.status in TERMINAL:
            return 0
        return max(0, self.order.fee_bound - (self.update.fees if self.update else 0))


@dataclass(frozen=True)
class ReservationCapacity:
    """Inspect actual collateral separately from pending cash and gross commitments.

    Attributes:
        cash_reserved: Remaining buy bounds and all remaining fee budgets.
        collateral: Actual short collateral plus conservative pending short collateral.
        available_cash: Actual cash plus declared credit less both reservations.
        gross_notional: Worst independent-fill marked exposure, with no pending netting.
        sell_quantities: Outstanding sales by symbol, in deterministic symbol order.
        blockers: Explicit feasibility failures; observed fills are retained even if infeasible.
    """

    cash_reserved: float
    collateral: float
    available_cash: float
    gross_notional: float
    sell_quantities: tuple[tuple[str, float], ...]
    blockers: tuple[str, ...]
