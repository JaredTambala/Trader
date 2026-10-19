"""Pure bounded account reservation transitions, independent of the runtime coordinator."""

from dataclasses import dataclass, replace
from datetime import datetime
from types import MappingProxyType
from typing import Mapping

from trader.portfolio.models import PortfolioOrder, PortfolioState
from trader.portfolio.transitions import apply_portfolio_order
from trader.risk.history.models import utc
from .capacity import assess_capacity
from .models import (
    TERMINAL, Reservation, ReservationCapacity, ReservationError, ReservationOrder,
    ReservationPolicy, ReservationUpdate, identity, number, sequence,
)


@dataclass(frozen=True)
class ReservationBook:
    """Detached account plus bounded commitments; operations return a new book.

    No SQL, broker calls, clocks, callbacks, logging or locks occur here. The
    single host owner supplies ordered inputs and publishes the returned value.
    Immutable prior values also provide rollback when evidence admission fails.

    Attributes:
        account_id: Explicit account identity, shared across strategies.
        run_id: Session scope; no implicit recovery or cross-run adoption.
        portfolio: Actual holdings/cash, changed only by observed cumulative fills.
        prices: Complete known marks for held/admitted symbols, copied and frozen.
        as_of: Latest domain time; backward events are refused.
        marked_at: Time of the complete supplied marks; short age checks use it.
        policy: Explicit funded/credit/research and conditional short constraints.
        active_capacity: Maximum outstanding commitments; none are evicted.
        terminal_capacity: Number of latest terminal states retained for duplicates.
        version: Increases for every accepted state transition, including reservations.
        order_watermark: Last consumed stable order ordinal, including rejections.
        event_watermark: Last applied host lifecycle sequence.
        active: Commitments in original admission priority order.
        terminal: Bounded latest terminal observations in update order.
    """

    account_id: str
    run_id: str
    portfolio: PortfolioState
    prices: Mapping[str, float]
    as_of: datetime
    marked_at: datetime
    policy: ReservationPolicy = ReservationPolicy()
    active_capacity: int = 1000
    terminal_capacity: int = 1000
    version: int = 0
    order_watermark: int = 0
    event_watermark: int = 0
    active: tuple[Reservation, ...] = ()
    terminal: tuple[Reservation, ...] = ()

    def __post_init__(self) -> None:
        identity(self.account_id, "account_id")
        identity(self.run_id, "run_id")
        for name in ("active_capacity", "terminal_capacity", "version", "order_watermark", "event_watermark"):
            sequence(getattr(self, name), name, minimum=0)
        if not isinstance(self.policy, ReservationPolicy):
            raise ReservationError("Explicit ReservationPolicy required")
        number(self.portfolio.cash_balance, "cash", minimum=float("-inf"))
        positions = dict(self.portfolio.positions)
        for symbol, position in positions.items():
            identity(symbol, "position symbol")
            if position.symbol != symbol:
                raise ReservationError("Position symbol does not match its account key")
            number(position.qty, "position qty", minimum=float("-inf"))
            if position.avg_price is not None:
                number(position.avg_price, "average price")
        prices = dict(self.prices)
        for symbol, price in prices.items():
            identity(symbol, "mark symbol")
            number(price, "mark price")
            if not price:
                raise ReservationError("Marks must be positive")
        object.__setattr__(self, "portfolio", PortfolioState(MappingProxyType(positions), self.portfolio.cash_balance))
        object.__setattr__(self, "prices", MappingProxyType(prices))
        object.__setattr__(self, "as_of", utc(self.as_of))
        object.__setattr__(self, "marked_at", utc(self.marked_at))
        if self.marked_at > self.as_of:
            raise ReservationError("Future account marks are not permitted")
        object.__setattr__(self, "active", tuple(self.active))
        object.__setattr__(self, "terminal", tuple(self.terminal))
        if len(self.active) > self.active_capacity or len(self.terminal) > self.terminal_capacity:
            raise ReservationError("Reservation capacity exceeded")
        if tuple(sorted(self.active, key=lambda r: r.order.ordinal)) != self.active:
            raise ReservationError("Active commitments must retain admission priority")
        rows = (*self.active, *self.terminal)
        if len({r.order.client_order_id for r in rows}) != len(rows):
            raise ReservationError("Duplicate retained order identity")
        if len({r.order.ordinal for r in rows}) != len(rows):
            raise ReservationError("Duplicate retained order ordinal")
        if any(r.order.approved_qty is None or r.order.ordinal > self.order_watermark for r in rows):
            raise ReservationError("Invalid retained commitment")
        if any(r.status in TERMINAL for r in self.active) or any(r.status not in TERMINAL for r in self.terminal):
            raise ReservationError("Invalid active/terminal reservation placement")
        for row in rows:
            update = row.update
            if update and (update.account_id != self.account_id or update.run_id != self.run_id
                           or update.client_order_id != row.order.client_order_id
                           or update.sequence > self.event_watermark or update.occurred_at > self.as_of
                           or update.filled_qty > row.order.approved_qty):
                raise ReservationError("Foreign, future or overfilled reservation state")
            if update:
                _validate_update(Reservation(row.order), update)

    @property
    def capacity(self) -> ReservationCapacity:
        """Return feasibility, including deficits after an unexpectedly costly actual fill."""
        return assess_capacity(portfolio=self.portfolio, prices=self.prices, marked_at=self.marked_at,
                               as_of=self.as_of, policy=self.policy, active=self.active)

    def admit(self, orders: tuple[ReservationOrder, ...], *, expected_version: int,
              basket_order_ids: tuple[str, ...] | None = None) -> "ReservationAdmission":
        """Reserve final proposals in caller priority, or reject a complete basket.

        Basket IDs are the full original ordered membership. Missing, rejected or
        resized legs reject all. There is no offsetting of unfunded pending sales
        and no guarantee of venue atomicity. Stable ordinals are consumed even on
        rejection; new decisions need new ordinals. An invalid/stale call raises
        without advancing any state. Rejected proposals return explicit reasons.
        """
        self._check_version(expected_version)
        orders = tuple(orders)
        ids = tuple(o.client_order_id for o in orders)
        ordinals = tuple(o.ordinal for o in orders)
        known = {r.order.client_order_id for r in (*self.active, *self.terminal)}
        if len(set(ids)) != len(ids) or known.intersection(ids):
            raise ReservationError("Duplicate reservation order identity")
        if any(b <= a for a, b in zip((self.order_watermark, *ordinals), ordinals)):
            raise ReservationError("Stale or unordered order ordinal")
        if basket_order_ids is not None:
            basket_order_ids = tuple(basket_order_ids)
            if not basket_order_ids or len(set(basket_order_ids)) != len(basket_order_ids):
                raise ReservationError("A complete basket requires unique ordered membership")
            for order_id in basket_order_ids:
                identity(order_id, "basket order ID")
        working = self
        outcomes: list[tuple[str, str | None]] = []
        for order in orders:
            reason = "manager_rejected" if order.approved_qty is None else None
            if reason is None and len(working.active) >= self.active_capacity:
                reason = "active_capacity"
            if reason is None:
                candidate = replace(working, active=(*working.active, Reservation(order)), order_watermark=order.ordinal)
                reason = next(iter(candidate.capacity.blockers), None)
                if reason is None:
                    working = candidate
            outcomes.append((order.client_order_id, reason))
        invalid_basket = basket_order_ids is not None and (
            ids != basket_order_ids or any(reason for _, reason in outcomes)
            or any(o.approved_qty != o.requested_qty for o in orders))
        if invalid_basket:
            working = self
            outcomes = [(key, "basket_rejected") for key in dict.fromkeys((*basket_order_ids, *ids))]
        if orders:
            working = replace(working, version=self.version + 1, order_watermark=ordinals[-1])
        return ReservationAdmission(working, tuple(outcomes))

    def apply(self, update: ReservationUpdate, *, expected_version: int) -> "ReservationBook":
        """Apply a cumulative observation exactly once; retain unexpected financial facts.

        Exact retained duplicates are no-ops even after other transitions. Older,
        conflicting, foreign and unknown observations raise without mutation.
        Reconciliation may repair a retained terminal record using cumulative
        deltas; evicted records require external recovery, never guessed deltas.
        A real fill exceeding a bound is recorded and any deficit blocks admission.
        """
        rows = {r.order.client_order_id: r for r in (*self.active, *self.terminal)}
        row = rows.get(update.client_order_id)
        if row is not None and row.update == update:
            return self
        self._check_version(expected_version)
        if update.account_id != self.account_id or update.run_id != self.run_id:
            raise ReservationError("Reservation account/run mismatch")
        if row is None:
            raise ReservationError("Unknown or evicted order; reconcile from authoritative cumulative coverage")
        if update.sequence <= self.event_watermark or update.occurred_at < self.as_of:
            raise ReservationError("Stale reservation event sequence or domain time")
        if any(r.update and r.update.event_id == update.event_id for r in rows.values()):
            raise ReservationError("Conflicting duplicate event identity")
        _validate_update(row, update)
        prior = row.update
        qty = update.filled_qty - (prior.filled_qty if prior else 0)
        notional = update.filled_notional - (prior.filled_notional if prior else 0)
        fees = update.fees - (prior.fees if prior else 0)
        portfolio = self.portfolio
        prices = dict(self.prices)
        if qty:
            portfolio = apply_portfolio_order(portfolio, PortfolioOrder(
                row.order.symbol, row.order.side, qty, notional / qty, fees)).state
            prices[row.order.symbol] = notional / qty
        elif fees:
            portfolio = PortfolioState(portfolio.positions, portfolio.cash_balance - fees)
        active = tuple(r for r in self.active if r.order.client_order_id != update.client_order_id)
        terminal = tuple(r for r in self.terminal if r.order.client_order_id != update.client_order_id)
        new_row = Reservation(row.order, update)
        if update.status in TERMINAL:
            terminal = (*terminal, new_row)[-self.terminal_capacity:] if self.terminal_capacity else ()
        else:
            active = tuple(sorted((*active, new_row), key=lambda r: r.order.ordinal))
        return replace(self, portfolio=portfolio, prices=prices, active=active, terminal=terminal,
                       version=self.version + 1, event_watermark=update.sequence, as_of=update.occurred_at)

    def refresh_account(
        self, portfolio: PortfolioState, prices: Mapping[str, float], *,
        as_of: datetime, marked_at: datetime, expected_version: int,
    ) -> "ReservationBook":
        """Adopt confirmed holdings and marks without revisiting immutable commitments.

        Args:
            portfolio: Actual cash/holdings to copy, normalize and validate.
            prices: Complete known marks to copy and validate.
            as_of: Domain clock, which cannot precede the current book.
            marked_at: Common mark clock, which cannot be later than as_of.
            expected_version: Exact authority version captured by the host.

        Returns:
            A detached book with one version advance and the same validated
            commitment tuples, policy, identity and lifecycle watermarks.

        Raises:
            ReservationError: Stale authority, backward time or invalid account inputs.

        Public construction and arbitrary dataclasses.replace calls still validate
        the entire book. Only this transition reuses already validated history.
        """
        self._check_version(expected_version)
        if utc(as_of) < self.as_of:
            raise ReservationError("Cannot refresh a past account")
        refreshed = replace(
            self, portfolio=portfolio, prices=prices, as_of=as_of, marked_at=marked_at,
            version=self.version + 1, active=(), terminal=(),
        )
        # Identity, policy, capacities and watermarks are unchanged; time only advances.
        # Frozen commitments therefore retain every constructor invariant. Install them
        # only after the changed account inputs have passed the normal constructor.
        object.__setattr__(refreshed, "active", self.active)
        object.__setattr__(refreshed, "terminal", self.terminal)
        return refreshed

    def revalue(self, prices: Mapping[str, float], *, as_of: datetime, expected_version: int) -> "ReservationBook":
        """Replace complete marks at a supplied clock, invalidating prior strategy snapshots.

        Missing required marks remain explicit capacity blockers. This does not
        refresh balances, adopt broker orders, accrue interest or settle fills.
        """
        self._check_version(expected_version)
        if utc(as_of) < self.as_of:
            raise ReservationError("Cannot revalue a past account")
        return replace(self, prices=prices, marked_at=as_of, as_of=as_of, version=self.version + 1)

    def _check_version(self, expected: int) -> None:
        sequence(expected, "expected_version", minimum=0)
        if expected != self.version:
            raise ReservationError("Stale account version; discard proposal without rerunning strategy")


@dataclass(frozen=True)
class ReservationAdmission:
    """New book and ordered per-proposal reasons; None means accepted."""

    book: ReservationBook
    outcomes: tuple[tuple[str, str | None], ...]


def _validate_update(row: Reservation, update: ReservationUpdate) -> None:
    prior = row.update
    if update.filled_qty > row.order.approved_qty:
        raise ReservationError("Cumulative fill exceeds admitted quantity; explicit recovery required")
    if update.status == "filled" and update.filled_qty != row.order.approved_qty:
        raise ReservationError("Filled status requires the complete admitted quantity")
    if update.status not in TERMINAL and update.filled_qty == row.order.approved_qty:
        raise ReservationError("Full fill requires a terminal status")
    if update.status == "partially_filled" and not update.filled_qty:
        raise ReservationError("Partial fill status requires positive quantity")
    if prior:
        if any(getattr(update, key) < getattr(prior, key) for key in ("filled_qty", "filled_notional", "fees")):
            raise ReservationError("Cumulative fill quantity, notional and fees cannot decrease")
        if (update.filled_qty == prior.filled_qty) != (update.filled_notional == prior.filled_notional):
            raise ReservationError("Changed execution notional requires a corresponding quantity delta")
        if row.status in TERMINAL and (not update.reconciled or update.status not in TERMINAL):
            raise ReservationError("Terminal repair requires reconciliation and cannot reopen commitments")
        ranks = {"reserved": 0, "submitted": 1, "accepted": 2, "partially_filled": 3}
        if row.status in ranks and update.status in ranks and ranks[update.status] < ranks[row.status]:
            raise ReservationError("Lifecycle status cannot regress")
