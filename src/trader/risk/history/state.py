"""Single-owner order state with bounded retention and explicit coverage failures."""

from datetime import datetime, timedelta
from typing import Sequence

from .models import HistoryLimits, HistoryRequirement, OrderHistoryUpdate, RiskHistoryView, TERMINAL_STATUSES, utc


class RiskHistoryError(ValueError):
    """History cannot safely satisfy the requested lifecycle transition or view."""


class RiskHistory:
    """Keep active obligations and declared terminal summaries for one replay session.

    This deterministic owner has no store, wall clock or broker. Inputs must already
    be in host sequence order. Repeating a retained order's latest event is idempotent;
    older/out-of-order events are refused, including after eviction. Memory consists
    of bounded records and scalar watermarks, not a lifetime deduplication set.
    """

    def __init__(self, *, account_id: str, run_id: str, inception: datetime,
                 requirements: Sequence[HistoryRequirement] = (), limits: HistoryLimits = HistoryLimits()) -> None:
        if not account_id or not run_id:
            raise RiskHistoryError("Risk history requires account and run identity")
        self.account_id, self.run_id = account_id, run_id
        self.inception = self._clock = utc(inception)
        self.requirements = tuple(requirements)
        self.limits = limits
        self._active: dict[str, OrderHistoryUpdate] = {}
        self._terminal: dict[str, OrderHistoryUpdate] = {}
        self._sequence = 0
        for requirement in self.requirements:
            if not isinstance(requirement, HistoryRequirement):
                raise RiskHistoryError("Managers must declare typed HistoryRequirement values")
            if requirement.count > limits.terminal_capacity or requirement.horizon > limits.max_horizon:
                raise RiskHistoryError("Configured risk history capacity is insufficient")
            if requirement.required_since is not None and requirement.required_since < self.inception:
                raise RiskHistoryError("Required risk history predates available coverage")

    @property
    def version(self) -> int:
        """Return the latest successfully accepted host sequence."""
        return self._sequence

    @property
    def decision_time(self) -> datetime:
        """Return the latest host domain clock, never an order-supplied timestamp."""
        return self._clock

    @property
    def retained_count(self) -> int:
        """Return total active and terminal records, excluding any durable database."""
        return len(self._active) + len(self._terminal)

    def latest(self, client_order_id: str) -> OrderHistoryUpdate | None:
        """Return a retained immutable latest record for a host lifecycle adapter."""
        return self._active.get(client_order_id) or self._terminal.get(client_order_id)

    def checkpoint(self) -> tuple:
        """Capture constant-cost host state for a surrounding synchronous transaction."""
        return (self._active, self._terminal, self._clock, self._sequence)

    def restore(self, checkpoint: tuple) -> None:
        """Restore a checkpoint after the owning synchronous transaction rolls back."""
        self._active, self._terminal, self._clock, self._sequence = checkpoint

    def apply(self, update: OrderHistoryUpdate) -> bool:
        """Apply one cumulative lifecycle state, or refuse it without mutating state.

        Returns:
            False for an exact repeat of a retained latest event; True on advance.
        """
        if update.account_id != self.account_id or update.run_id != self.run_id:
            raise RiskHistoryError("Risk history account/run mismatch")
        previous = self._active.get(update.client_order_id) or self._terminal.get(update.client_order_id)
        if previous == update:
            return False
        if update.sequence <= self._sequence:
            raise RiskHistoryError("Stale or conflicting risk lifecycle sequence")
        if update.occurred_at < self._clock:
            raise RiskHistoryError("Risk history cannot apply an out-of-order domain clock")
        if previous is not None:
            if previous.event_id == update.event_id:
                raise RiskHistoryError("Conflicting duplicate risk event identity")
            if (previous.symbol, previous.side, previous.strategy_id) != (update.symbol, update.side, update.strategy_id):
                raise RiskHistoryError("Risk lifecycle changed order identity")
            if update.filled_qty < previous.filled_qty:
                raise RiskHistoryError("Cumulative risk fills cannot decrease")
            if previous.status in TERMINAL_STATUSES and update.status != previous.status:
                raise RiskHistoryError("Terminal order cannot be reopened without reconciliation")
            ranks = {"created": 0, "validated": 1, "submitted": 2, "accepted": 3, "partially_filled": 4}
            if previous.status in ranks and update.status in ranks and ranks[update.status] < ranks[previous.status]:
                raise RiskHistoryError("Risk lifecycle status cannot regress")
        active = self._active.copy()
        terminal = self._terminal.copy()
        active.pop(update.client_order_id, None)
        terminal.pop(update.client_order_id, None)
        (terminal if update.status in TERMINAL_STATUSES else active)[update.client_order_id] = update
        terminal = self._retained(terminal, update.occurred_at)
        if len(active) > self.limits.active_capacity:
            raise RiskHistoryError("Active risk capacity exhausted; reconcile existing obligations")
        if len(terminal) > self.limits.terminal_capacity:
            raise RiskHistoryError("Terminal risk capacity exhausted within required history")
        self._active, self._terminal = active, terminal
        self._clock, self._sequence = update.occurred_at, update.sequence
        return True

    def _selected(self, rows: dict[str, OrderHistoryUpdate], requirement: HistoryRequirement,
                  timestamp: datetime) -> tuple[OrderHistoryUpdate, ...]:
        ordered = sorted((row for row in rows.values()
                          if requirement.strategy_id is None or row.strategy_id == requirement.strategy_id),
                         key=lambda row: (row.occurred_at, row.sequence))
        count_ids = {row.client_order_id for row in ordered[-requirement.count:]} if requirement.count else set()
        return tuple(row for row in ordered if row.client_order_id in count_ids or
                     (requirement.horizon > timedelta(0) and row.occurred_at >= timestamp - requirement.horizon))

    def _retained(self, rows: dict[str, OrderHistoryUpdate], timestamp: datetime) -> dict[str, OrderHistoryUpdate]:
        return {row.client_order_id: row for requirement in self.requirements
                for row in self._selected(rows, requirement, timestamp)}

    def view(self, requirement: HistoryRequirement | None = None, *, decision_ts: datetime) -> RiskHistoryView:
        """Return only declared terminal history and all active state at the current clock.

        Backward/as-of queries after the owner has advanced are refused rather than
        returning future state or fabricating a historical snapshot.
        """
        timestamp = utc(decision_ts)
        if requirement is not None and requirement not in self.requirements and requirement != HistoryRequirement():
            raise RiskHistoryError("Risk manager requested undeclared history")
        if timestamp < self._clock:
            raise RiskHistoryError("Risk history cannot serve a backward decision")
        self._terminal = self._retained(self._terminal, timestamp)
        self._clock = timestamp
        result = RiskHistoryView(self.account_id, self.run_id, timestamp, self.inception, self.version,
                               tuple(sorted(self._active.values(), key=lambda row: (row.occurred_at, row.sequence))),
                               tuple(sorted(self._terminal.values(), key=lambda row: (row.occurred_at, row.sequence))),
                               self.requirements)
        return result if requirement is None else result.select((requirement,))
