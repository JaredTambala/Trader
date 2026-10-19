"""Explicit startup scope and bounded recovered paper-account values."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from math import isfinite
from typing import Mapping

from trader.portfolio.reservations import ReservationBook, ReservationPolicy
from trader.risk.history import HistoryLimits, RiskHistory
from trader.risk.history.models import utc


class PaperRecoveryError(ValueError):
    """Startup cannot establish authority; no strategy may execute.

    Attributes:
        reason: Stable operator-facing blocker code.
        unresolved_orders: Stable client identities requiring investigation.
    """

    def __init__(self, reason: str, *, unresolved_orders: tuple[str, ...] = ()) -> None:
        self.reason = reason
        self.unresolved_orders = unresolved_orders
        super().__init__(f"Paper recovery blocked: {reason}; unresolved orders={unresolved_orders}")


@dataclass(frozen=True)
class PaperRecoverySettings:
    """Explicit account ownership, evidence budgets and conservative commitment policy.

    Attributes:
        account_id: Expected remote account identity, not a display label.
        coverage_start: Operator-declared complete local history inception.
        limits: Retained active/terminal risk-history budgets.
        max_order_events: Maximum raw lifecycle and fill rows each read at startup.
        max_open_orders: Broker listing budget; saturation fails closed.
        query_timeout_ms: PostgreSQL execution deadline per recovery statement.
        price_buffer_fraction: Conservative addition to fresh marks for market orders.
        fee_bound: Remaining per-order fee budget, additional to already charged fees.
        policy: Funded/explicit credit/conditional borrow reservation policy.
    """

    account_id: str
    coverage_start: datetime
    limits: HistoryLimits = field(default_factory=HistoryLimits)
    max_order_events: int = 100_000
    max_open_orders: int = 499
    query_timeout_ms: int = 5_000
    price_buffer_fraction: float = 0.05
    fee_bound: float = 0.0
    policy: ReservationPolicy = field(default_factory=ReservationPolicy)

    def __post_init__(self) -> None:
        if not isinstance(self.account_id, str) or not self.account_id.strip():
            raise ValueError("Paper recovery requires the expected remote account_id")
        object.__setattr__(self, "coverage_start", utc(self.coverage_start))
        for name in ("max_order_events", "max_open_orders", "query_timeout_ms"):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise ValueError(f"{name} must be a positive integer")
        if self.max_open_orders > 499:
            raise ValueError("max_open_orders cannot exceed the provider's 499-order completeness budget")
        if not isinstance(self.limits, HistoryLimits) or not isinstance(self.policy, ReservationPolicy):
            raise ValueError("Typed history limits and reservation policy required")
        if self.policy.capital == "unconstrained":
            raise ValueError("External paper recovery requires funded cash or explicit finite credit")
        for name in ("price_buffer_fraction", "fee_bound"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and nonnegative")

    def scope_record(self) -> dict[str, object]:
        """Return persisted account scope, distinct from any credentials."""
        return {"account_id": self.account_id, "broker": "alpaca", "coverage_start": self.coverage_start.isoformat()}


@dataclass(frozen=True)
class RecoveredPaperAccount:
    """Completed startup baseline; later lifecycle integration owns further mutations.

    Attributes:
        reservations: Actual broker holdings plus outstanding cumulative commitments.
        history: Bounded history explicitly adopted into the current service session.
        source_orders: Original client/run provenance retained across session adoption.
        order_events_read: Number of raw local lifecycle rows inspected within budget.
        reconciled_orders: Number of changed/adopted local order facts persisted.
    """

    reservations: ReservationBook
    history: RiskHistory
    source_orders: tuple[tuple[str, str], ...]
    order_events_read: int
    reconciled_orders: int


def resolve_paper_recovery_settings(snapshot: Mapping[str, object] | None) -> PaperRecoverySettings:
    """Normalize the required trader_service.paper_recovery mapping once at startup.

    YAML supports funded/finite-credit cash. Conditional borrowing remains an
    explicit typed Python policy supplied to TraderService, as in research.
    """
    service = (snapshot or {}).get("trader_service", {})
    raw = service.get("paper_recovery") if isinstance(service, Mapping) else None
    if not isinstance(raw, Mapping):
        raise PaperRecoveryError("paper_recovery_configuration_required")
    allowed = {"account_id", "coverage_start", "terminal_capacity", "active_capacity", "max_horizon_days",
               "max_order_events", "max_open_orders", "query_timeout_ms", "price_buffer_fraction", "fee_bound",
               "capital", "credit_limit", "max_gross_notional"}
    if set(raw) - allowed:
        raise ValueError(f"Unknown paper recovery settings: {sorted(set(raw) - allowed)}")
    inception = raw.get("coverage_start")
    if isinstance(inception, str):
        inception = datetime.fromisoformat(inception.replace("Z", "+00:00"))
    return PaperRecoverySettings(
        account_id=raw.get("account_id", ""), coverage_start=inception,
        limits=HistoryLimits(terminal_capacity=raw.get("terminal_capacity", 10_000),
                             active_capacity=raw.get("active_capacity", 10_000),
                             max_horizon=timedelta(days=raw.get("max_horizon_days", 365))),
        policy=ReservationPolicy(capital=raw.get("capital", "funded"), credit_limit=raw.get("credit_limit", 0),
                                 max_gross_notional=raw.get("max_gross_notional")),
        **{name: raw[name] for name in ("max_order_events", "max_open_orders", "query_timeout_ms",
                                       "price_buffer_fraction", "fee_bound") if name in raw},
    )
