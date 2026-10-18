"""Typed context supplied to risk managers during order validation."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Mapping, Sequence
from types import MappingProxyType
from math import isfinite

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
class RiskAccountSnapshot:
    """Detached actual account and independently reserved capacity for one manager."""

    account_id: str
    version: int
    capital_policy: str
    cash_balance: float
    cash_reserved: float
    available_cash: float
    gross_notional: float
    collateral: float
    credit_limit: float
    allow_unborrowed_shorts: bool
    blockers: tuple[str, ...] = ()
    authority: str = "reserved_account"

    def __post_init__(self) -> None:
        """Validate a closed numerical account view before dispatch or worker use."""
        if self.authority not in {"reserved_account", "scoped_history"}:
            raise ValueError("Unknown risk account authority")
        if not isinstance(self.account_id, str) or not self.account_id:
            raise ValueError("Risk account identity is required")
        if type(self.version) is not int or self.version < 0:
            raise ValueError("Risk account version must be nonnegative")
        if self.capital_policy not in {"funded", "credit", "unconstrained"}:
            raise ValueError("Unknown risk capital policy")
        if type(self.allow_unborrowed_shorts) is not bool:
            raise ValueError("Risk account short convention must be explicit")
        for name in ("cash_balance", "cash_reserved", "available_cash", "gross_notional", "collateral", "credit_limit"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
                raise ValueError("Risk account amounts must be finite")
        if any(not isinstance(reason, str) for reason in self.blockers):
            raise ValueError("Risk account blockers must be explicit strings")
        object.__setattr__(self, "blockers", tuple(self.blockers))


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
        account: Detached actual cash and explicit reserved capacity; absent for pure callers.
        admitted_count: Actual final host admissions in this run, never manager-call count.
    """

    positions: Mapping[str, Position]
    open_orders: Sequence[Mapping[str, object]]
    price_lookup: Mapping[str, float]
    run_id: str
    cycle_id: str
    decision_ts: datetime
    halted: bool = False
    history: RiskHistoryView | None = None
    account: RiskAccountSnapshot | None = None
    admitted_count: int = 0

    def __post_init__(self) -> None:
        if type(self.admitted_count) is not int or self.admitted_count < 0:
            raise ValueError("Risk admitted count must be a nonnegative integer")
        object.__setattr__(self, "positions", MappingProxyType(dict(self.positions)))
        object.__setattr__(self, "price_lookup", MappingProxyType(dict(self.price_lookup)))
        object.__setattr__(self, "open_orders", tuple(_freeze(order) for order in self.open_orders))
        if self.account is not None and not isinstance(self.account, RiskAccountSnapshot):
            raise ValueError("Risk account requires a detached RiskAccountSnapshot")
        if self.history is not None and self.account is not None and self.history.account_id != self.account.account_id:
            raise ValueError("Risk account/history identities differ")
        if self.history is not None and (self.history.run_id != self.run_id or self.history.decision_ts != self.decision_ts):
            raise ValueError("Risk context/history scope or clock mismatch")

    def for_history(self, requirements: tuple[HistoryRequirement, ...]) -> "RiskContext":
        """Detach a manager's declared terminal subset before dispatch or serialization."""
        if self.history is None:
            if any(requirement != HistoryRequirement() for requirement in requirements):
                raise ValueError("Required bounded risk history is unavailable")
            return self
        return replace(self, history=self.history.select(requirements))
