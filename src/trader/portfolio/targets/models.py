"""Deterministic security-level netting with explicit signal contribution evidence."""

from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import json
import math
from typing import Mapping, Sequence

from trader.market_data.availability import utc_timestamp
from trader.portfolio.models import Position


@dataclass(frozen=True)
class TargetContribution:
    """One idea's absolute signed share target for a stable security identity.

    These are desired holdings, not incremental orders. All contributions at a
    decision replace the previous target book for the declared security scope.
    """

    contributor_id: str
    security_id: str
    desired_qty: float
    source_ref: str | None = None

    def __post_init__(self) -> None:
        """Reject unidentified contributors and nonfinite share targets."""
        if (not isinstance(self.contributor_id, str) or not self.contributor_id.strip()
                or not isinstance(self.security_id, str) or not self.security_id.strip()
                or isinstance(self.desired_qty, bool) or not isinstance(self.desired_qty, (int, float))
                or not math.isfinite(self.desired_qty)):
            raise ValueError("Contribution requires contributor/security identities and a finite share target")
        object.__setattr__(self, "desired_qty", float(self.desired_qty))


@dataclass(frozen=True)
class ContributionAllocation:
    """Requested target and exposure surviving opposing contributions.

    ``contributed_qty`` allocates the aggregate net target proportionally across
    contributors on its surviving side; opposite-side contributions become zero.
    ``netted_qty`` retains the signed internal offset. This is target attribution,
    not an allocation of executed fills, trade costs or realised signal P&L.
    """

    contributor_id: str
    security_id: str
    desired_qty: float
    contributed_qty: float
    netted_qty: float
    source_ref: str | None


@dataclass(frozen=True)
class SecurityTarget:
    """One absolute account target and its delta from actual current holdings."""

    security_id: str
    symbol: str
    current_qty: float
    desired_qty: float
    delta_qty: float
    blocked_reason: str | None = None


@dataclass(frozen=True)
class RebalancePlan:
    """One immutable netting decision, including zero and blocked targets."""

    plan_id: str
    decision_at: datetime
    netting_policy: str
    targets: tuple[SecurityTarget, ...]
    contributions: tuple[ContributionAllocation, ...]
    mandate_assessment: dict[str, object] | None = None

    def to_dict(self) -> dict[str, object]:
        """Return bounded inspectable target evidence without model scratch state."""
        return {**asdict(self), "decision_at": self.decision_at.isoformat()}

    def orders(self) -> tuple[dict[str, object], ...]:
        """Emit at most one market intent per security; risk approval remains downstream."""
        if self.mandate_assessment is not None and not self.mandate_assessment["accepted"]:
            return ()
        return tuple({"symbol": target.symbol, "side": "buy" if target.delta_qty > 0 else "sell",
                      "qty": abs(target.delta_qty), "order_type": "market",
                      "decision_evidence": json.dumps({"rebalance_plan_id": self.plan_id,
                          "security_id": target.security_id, "target_qty": target.desired_qty}, sort_keys=True)}
                     for target in self.targets if target.blocked_reason is None and target.delta_qty != 0)


def net_rebalance_targets(*, decision_at: datetime, securities: Mapping[str, str],
                          contributions: Sequence[TargetContribution], positions: Mapping[str, Position],
                          pending_symbols: frozenset[str] = frozenset()) -> RebalancePlan:
    """Net signed contributions before creating account orders or charging costs.

    Args:
        decision_at: Actual completed-information decision cutoff.
        securities: Explicit security-ID to canonical symbol mapping for the book.
        contributions: Complete absolute target book. Omission means flat for a
            declared security; holdings outside the declared scope are untouched.
        positions: Actual account holdings, including drift since earlier targets.
        pending_symbols: Securities with unexecuted orders. Their new delta is
            retained but blocked until execution or explicit cancellation.

    Returns:
        Canonically ordered plan with proportional surviving-side attribution.
    """
    mapping = dict(securities)
    if not mapping or any(not key.strip() or not symbol.strip() or symbol != symbol.strip().upper()
                          for key, symbol in mapping.items()) or len(set(mapping.values())) != len(mapping):
        raise ValueError("Target book requires a one-to-one security/canonical-symbol mapping")
    ordered = sorted(contributions, key=lambda item: (item.security_id, item.contributor_id))
    if len({(item.security_id, item.contributor_id) for item in ordered}) != len(ordered):
        raise ValueError("A contributor may supply only one target per security per decision")
    if any(item.security_id not in mapping for item in ordered):
        raise ValueError("Contribution security is outside the declared target book")
    targets, allocations = [], []
    for security, symbol in sorted(mapping.items()):
        items = [item for item in ordered if item.security_id == security]
        desired = math.fsum(item.desired_qty for item in items)
        if abs(desired) < 1e-12:
            desired = 0.0
        current = positions[symbol].qty if symbol in positions else 0.0
        if not math.isfinite(current) or not math.isfinite(desired):
            raise ValueError("Aggregate targets and current holdings must be finite")
        surviving_total = math.fsum(item.desired_qty for item in items if item.desired_qty * desired > 0)
        for item in items:
            contributed = item.desired_qty * (desired / surviving_total) if item.desired_qty * desired > 0 else 0.0
            allocations.append(ContributionAllocation(item.contributor_id, security, item.desired_qty,
                contributed, item.desired_qty - contributed, item.source_ref))
        delta = desired - current
        if abs(delta) < 1e-12:
            delta = 0.0
        if not math.isfinite(delta):
            raise ValueError("Rebalance delta must be finite")
        targets.append(SecurityTarget(security, symbol, current, desired, delta,
                                      "pending_account_order" if symbol in pending_symbols else None))
    decision_at = utc_timestamp(decision_at)
    payload = {"decision_at": decision_at.isoformat(), "netting_policy": "proportional_surviving_side_v1",
               "targets": [asdict(target) for target in targets],
               "contributions": [asdict(item) for item in allocations]}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    return RebalancePlan("rebalance:" + digest, decision_at, payload["netting_policy"], tuple(targets), tuple(allocations))
