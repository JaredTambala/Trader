"""Typed context supplied to risk managers during order validation."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Mapping, Sequence
from types import MappingProxyType

from ..portfolio import Position
from .history import HistoryRequirement, RiskHistoryView


def _freeze(value: object) -> object:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, set):
        return frozenset(_freeze(item) for item in value)
    return value


@dataclass(frozen=True)
class RiskContext:
    """Immutable market, portfolio, and runtime facts supplied to risk checks.

    Attributes:
        positions: Current positions keyed by symbol.
        open_orders: Latest local order lifecycle records still relevant to risk.
        price_lookup: Latest close/fill prices keyed by symbol.
        run_id: Run/session identifier for audit-aware risk decisions.
        cycle_id: Decision-cycle identifier for emitted rejection reasons.
        decision_ts: Timestamp of the decision being evaluated.
        halted: Whether the operator global halt flag is active.
        history: Optional host-owned bounded order history with explicit coverage.
    """

    positions: Mapping[str, Position]
    open_orders: Sequence[Mapping[str, object]]
    price_lookup: Mapping[str, float]
    run_id: str
    cycle_id: str
    decision_ts: datetime
    halted: bool = False
    history: RiskHistoryView | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "positions", MappingProxyType(dict(self.positions)))
        object.__setattr__(self, "price_lookup", MappingProxyType(dict(self.price_lookup)))
        object.__setattr__(self, "open_orders", tuple(_freeze(order) for order in self.open_orders))
        if self.history is not None and (self.history.run_id != self.run_id or self.history.decision_ts != self.decision_ts):
            raise ValueError("Risk context/history scope or clock mismatch")

    def for_history(self, requirements: tuple[HistoryRequirement, ...]) -> "RiskContext":
        """Detach a manager's declared terminal subset before dispatch or serialization."""
        if self.history is None:
            if any(requirement != HistoryRequirement() for requirement in requirements):
                raise ValueError("Required bounded risk history is unavailable")
            return self
        return replace(self, history=self.history.select(requirements))
