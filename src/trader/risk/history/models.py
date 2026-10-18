"""Validated values for bounded, host-owned risk order history."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite


ACTIVE_STATUSES = frozenset({"created", "validated", "submitted", "accepted", "partially_filled", "error"})
TERMINAL_STATUSES = frozenset({"filled", "rejected", "canceled", "expired"})


def utc(value: datetime) -> datetime:
    """Normalize an explicitly timezone-aware domain timestamp to UTC."""
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Risk history requires timezone-aware timestamps")
    return value.astimezone(UTC)


@dataclass(frozen=True)
class HistoryRequirement:
    """Terminal summaries needed by one manager, in addition to all active orders.

    Attributes:
        count: Most recent completed orders to retain.
        horizon: Complete elapsed-time window; combined with count by union.
        strategy_id: Optional terminal-only strategy filter.
        required_since: Optional absolute coverage requirement, including before run inception.
    """

    count: int = 0
    horizon: timedelta = timedelta(0)
    strategy_id: str | None = None
    required_since: datetime | None = None

    def __post_init__(self) -> None:
        if type(self.count) is not int or self.count < 0:
            raise ValueError("History count must be a nonnegative integer")
        if not isinstance(self.horizon, timedelta) or self.horizon < timedelta(0):
            raise ValueError("History horizon must be a nonnegative timedelta")
        if self.strategy_id is not None and (not isinstance(self.strategy_id, str) or not self.strategy_id):
            raise ValueError("History strategy filter must be a nonempty string")
        if self.required_since is not None:
            object.__setattr__(self, "required_since", utc(self.required_since))


@dataclass(frozen=True)
class HistoryLimits:
    """Explicit memory bounds; active obligations never compete with terminal history."""

    terminal_capacity: int = 10_000
    max_horizon: timedelta = timedelta(days=365)
    active_capacity: int = 10_000

    def __post_init__(self) -> None:
        for value in (self.terminal_capacity, self.active_capacity):
            if type(value) is not int or value < 0:
                raise ValueError("History capacities must be nonnegative integers")
        if not isinstance(self.max_horizon, timedelta) or self.max_horizon < timedelta(0):
            raise ValueError("Maximum history horizon must be nonnegative")


@dataclass(frozen=True)
class OrderHistoryUpdate:
    """One normalized latest-order state at a host-assigned sequence.

    Attributes:
        account_id: Explicit account owner, never inferred from symbol.
        run_id: Execution session; a replay owner accepts only its own run.
        sequence: Strictly increasing host sequence, independent of audit timestamp offsets.
        event_id: Stable lifecycle identity for duplicate detection.
        occurred_at: Effective domain clock, not the persistence row's ordering offset.
        client_order_id: Stable order identity inside the owner.
        strategy_id: Originating strategy, retained for terminal-history selection.
        symbol: Canonical instrument symbol.
        side: Buy or sell.
        qty: Current requested quantity.
        filled_qty: Cumulative confirmed filled quantity, never a delta.
        status: Canonical lifecycle state; error remains active/uncertain.
        last_fill_id: Most recent fill identity for bounded host duplicate detection.
        last_fill_qty: Quantity of that fill, distinct from cumulative filled_qty.
    """

    account_id: str
    run_id: str
    sequence: int
    event_id: str
    occurred_at: datetime
    client_order_id: str
    strategy_id: str
    symbol: str
    side: str
    qty: float
    filled_qty: float
    status: str
    last_fill_id: str | None = None
    last_fill_qty: float = 0.0

    def __post_init__(self) -> None:
        for value in (self.account_id, self.run_id, self.event_id, self.client_order_id, self.strategy_id, self.symbol):
            if not isinstance(value, str) or not value:
                raise ValueError("Risk order identities must be nonempty strings")
        if type(self.sequence) is not int or self.sequence < 1:
            raise ValueError("Risk event sequence must be a positive integer")
        if self.side not in {"buy", "sell"} or self.status not in ACTIVE_STATUSES | TERMINAL_STATUSES:
            raise ValueError("Unknown risk order side/status")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) for v in (self.qty, self.filled_qty, self.last_fill_qty)):
            raise ValueError("Risk quantities must be finite numbers")
        if self.qty <= 0 or not 0 <= self.filled_qty <= self.qty:
            raise ValueError("Risk quantities require 0 <= filled_qty <= positive qty")
        if self.last_fill_id is not None and (not isinstance(self.last_fill_id, str) or not self.last_fill_id):
            raise ValueError("Last fill identity must be a nonempty string")
        if not 0 <= self.last_fill_qty <= self.filled_qty:
            raise ValueError("Last fill quantity must fit the cumulative fill")
        object.__setattr__(self, "occurred_at", utc(self.occurred_at))


@dataclass(frozen=True)
class RiskHistoryView:
    """Detached ordered manager input with explicit inception and decision clock."""

    account_id: str
    run_id: str
    decision_ts: datetime
    coverage_start: datetime
    version: int
    active: tuple[OrderHistoryUpdate, ...]
    terminal: tuple[OrderHistoryUpdate, ...]
    requirements: tuple[HistoryRequirement, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "decision_ts", utc(self.decision_ts))
        object.__setattr__(self, "coverage_start", utc(self.coverage_start))
        object.__setattr__(self, "active", tuple(self.active))
        object.__setattr__(self, "terminal", tuple(self.terminal))
        object.__setattr__(self, "requirements", tuple(self.requirements))
        if not self.account_id or not self.run_id or self.coverage_start > self.decision_ts:
            raise ValueError("Invalid risk history coverage/scope")
        if type(self.version) is not int or self.version < 0:
            raise ValueError("Invalid risk history version")
        for rows, statuses in ((self.active, ACTIVE_STATUSES), (self.terminal, TERMINAL_STATUSES)):
            if any(not isinstance(row, OrderHistoryUpdate) or row.account_id != self.account_id
                   or row.run_id != self.run_id or row.status not in statuses
                   or not self.coverage_start <= row.occurred_at <= self.decision_ts
                   or row.sequence > self.version for row in rows):
                raise ValueError("Risk history contains future, foreign or invalid order state")
            if tuple(sorted(rows, key=lambda row: (row.occurred_at, row.sequence))) != rows:
                raise ValueError("Risk history must be chronologically ordered")
        ids = [row.client_order_id for row in (*self.active, *self.terminal)]
        if len(ids) != len(set(ids)):
            raise ValueError("Risk history contains duplicate order identities")

    def select(self, requirements: tuple[HistoryRequirement, ...]) -> "RiskHistoryView":
        """Restrict terminal facts to declared manager needs, preserving all active state."""
        from dataclasses import replace

        selected: dict[str, OrderHistoryUpdate] = {}
        for requirement in requirements:
            if requirement not in self.requirements and requirement != HistoryRequirement():
                raise ValueError("Risk manager requested undeclared history")
            rows = tuple(row for row in self.terminal
                         if requirement.strategy_id is None or row.strategy_id == requirement.strategy_id)
            count_ids = {row.client_order_id for row in rows[-requirement.count:]} if requirement.count else set()
            for row in rows:
                if row.client_order_id in count_ids or (requirement.horizon > timedelta(0)
                        and row.occurred_at >= self.decision_ts - requirement.horizon):
                    selected[row.client_order_id] = row
        return replace(self, terminal=tuple(sorted(selected.values(), key=lambda row: (row.occurred_at, row.sequence))),
                       requirements=requirements)
