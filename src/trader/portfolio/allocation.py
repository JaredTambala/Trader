"""Pure signed-score allocation contracts, separate from holdings and orders.

An available result is a complete desired weight book including cash. Missing or
infeasible inputs carry no book, so callers cannot mistake failure for liquidation.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, localcontext
import re
from types import MappingProxyType
from typing import Any, Literal, Protocol, runtime_checkable

from trader.predictions.observations import ObservationProvenance
from trader.predictions.scoring import (
    MAX_SESSION_CLOSES,
    SCORE_QUANTUM,
    ScoreSnapshot,
    canonical_score_decimal,
    parse_score_decimal,
    parse_score_provenance,
    score_decimal_context,
    score_decimal_string,
)


@dataclass(frozen=True)
class AllocationInput:
    """Complete typed scores and one explicit portfolio constraint.

    Attributes:
        scores: Available, unavailable or invalid signed preference evidence.
        require_full_investment: Require zero residual cash when true. Policies
            must report infeasibility instead of silently relaxing this constraint.

    Risk, holdings, costs, capital, FX and pending orders are not inputs to this
    initial pure contract. Their wire fields are rejected instead of silently
    accepted or interpreted as sizing adjustments. Clocks come from the scores.
    """

    scores: ScoreSnapshot
    require_full_investment: bool = False

    def __post_init__(self) -> None:
        """Reject untyped scores and truthy substitutes for an explicit constraint."""
        if not isinstance(self.scores, ScoreSnapshot):
            raise ValueError("allocation requires a typed signed-score snapshot")
        if type(self.require_full_investment) is not bool:
            raise ValueError("require_full_investment must be a boolean")

    def to_dict(self) -> dict[str, object]:
        """Return the canonical input without any implicit account dependencies."""
        return {"scores": self.scores.to_dict(), "require_full_investment": self.require_full_investment}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> AllocationInput:
        """Reject unknown account/context fields and normalize the exact score input."""
        _fields(value, {"scores", "require_full_investment"}, "allocation input")
        return cls(ScoreSnapshot.from_dict(value["scores"]), value["require_full_investment"])


@dataclass(frozen=True)
class AllocationDecision:
    """Explain one instrument's eligibility, selection and sizing before rounding.

    Attributes:
        security_id: Stable instrument identity from the exact declared universe.
        score: Complete signed preference consumed by this decision.
        eligible: Whether this policy admits the instrument for selection.
        selected: Whether the instrument was selected before sizing and caps.
        pre_cap_weight: Desired fraction before the cap, serialized to 12 places.
        cap_reduction: Fraction removed by the cap, distinct from cash reallocation.
        reason: Bounded policy explanation code; not an execution/order status.
    """

    security_id: str
    score: Decimal
    eligible: bool
    selected: bool
    pre_cap_weight: Decimal
    cap_reduction: Decimal
    reason: str

    def __post_init__(self) -> None:
        """Freeze meaningful finite explanations and reject contradictory selection."""
        if not isinstance(self.security_id, str) or not self.security_id.strip() or len(self.security_id) > 2048:
            raise ValueError("allocation decision requires a bounded security identity")
        if type(self.eligible) is not bool or type(self.selected) is not bool:
            raise ValueError("eligibility and selection must be booleans")
        score = canonical_score_decimal(self.score)
        pre_cap = canonical_score_decimal(self.pre_cap_weight)
        reduction = canonical_score_decimal(self.cap_reduction)
        if not -1 <= score <= 1 or not 0 <= reduction <= pre_cap <= 1:
            raise ValueError("allocation explanation values are outside their declared ranges")
        if self.selected and not self.eligible:
            raise ValueError("a selected instrument must be eligible")
        if not self.selected and (pre_cap or reduction):
            raise ValueError("an unselected instrument cannot carry sizing or cap reduction")
        if not isinstance(self.reason, str) or not self.reason.strip() or len(self.reason) > 128:
            raise ValueError("allocation decision requires a bounded reason code")
        object.__setattr__(self, "score", score)
        object.__setattr__(self, "pre_cap_weight", pre_cap)
        object.__setattr__(self, "cap_reduction", reduction)

    def to_dict(self) -> dict[str, object]:
        """Serialize the complete explanatory row using exact decimal strings."""
        return {"security_id": self.security_id, "score": score_decimal_string(self.score),
                "eligible": self.eligible, "selected": self.selected,
                "pre_cap_weight": score_decimal_string(self.pre_cap_weight),
                "cap_reduction": score_decimal_string(self.cap_reduction), "reason": self.reason}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> AllocationDecision:
        """Revalidate every field; unknown explanation payloads are not retained."""
        _fields(value, {"security_id", "score", "eligible", "selected", "pre_cap_weight",
                        "cap_reduction", "reason"}, "allocation decision")
        return cls(value["security_id"], parse_score_decimal(value["score"], "score"),
                   value["eligible"], value["selected"],
                   parse_score_decimal(value["pre_cap_weight"], "pre_cap_weight"),
                   parse_score_decimal(value["cap_reduction"], "cap_reduction"), value["reason"])


@dataclass(frozen=True)
class AllocationResult:
    """Complete desired equity weights/cash, or a result with no target book.

    Attributes:
        provenance: Portable scope, clocks and source identities from consumed scores.
        observed_through: The exact requested session label.
        horizon_sessions: Horizon of the compatible score snapshot.
        status: Available, unavailable scores, or an infeasible input/constraint.
        score_digest: Canonical content hash of the exact consumed score snapshot.
        weights: All in-scope desired weights when available, otherwise empty.
        cash: Exact residual fraction when available, otherwise None.
        decisions: One explanatory row per in-scope instrument when available.
        reasons: Explicit nonavailable outcome codes, never a synthetic empty book.
    """

    provenance: ObservationProvenance
    observed_through: date
    horizon_sessions: int
    status: Literal["available", "unavailable", "infeasible"]
    score_digest: str
    weights: Mapping[str, Decimal] = field(default_factory=dict)
    cash: Decimal | None = None
    decisions: tuple[AllocationDecision, ...] = ()
    reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Validate conservation, completeness and the absence of targets on failure."""
        if not isinstance(self.provenance, ObservationProvenance) or type(self.observed_through) is not date:
            raise ValueError("allocation result requires typed provenance and a session date")
        if type(self.horizon_sessions) is not int or not 1 <= self.horizon_sessions <= MAX_SESSION_CLOSES:
            raise ValueError("allocation horizon must be a bounded positive integer")
        if not isinstance(self.status, str) or self.status not in {"available", "unavailable", "infeasible"}:
            raise ValueError("unknown allocation status")
        if not isinstance(self.score_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", self.score_digest):
            raise ValueError("allocation requires the exact consumed score digest")
        if not isinstance(self.weights, Mapping):
            raise ValueError("allocation weights require a mapping")
        reasons = _reasons(self.reasons)
        decisions = _sequence(self.decisions, "decisions", 256)
        if self.status != "available":
            if not reasons or self.weights or self.cash is not None or decisions:
                raise ValueError("nonavailable allocation requires reasons and no target book")
            weights, cash = MappingProxyType({}), None
        else:
            if reasons or set(self.weights) != set(self.provenance.subject):
                raise ValueError("available allocation requires the complete universe and no failure reasons")
            weights = {key: canonical_score_decimal(self.weights[key]) for key in self.provenance.subject}
            cash = canonical_score_decimal(self.cash)
            if any(value < 0 or value > 1 for value in weights.values()) or not 0 <= cash <= 1:
                raise ValueError("desired weights and cash must lie in [0, 1]")
            if any(not isinstance(item, AllocationDecision) for item in decisions):
                raise ValueError("allocation decisions must be typed explanatory rows")
            if tuple(item.security_id for item in decisions) != self.provenance.subject:
                raise ValueError("allocation decisions must cover the exact declared subject order")
            with localcontext(score_decimal_context()):
                if sum(weights.values(), Decimal(0)) + cash != 1:
                    raise ValueError("desired weights and residual cash must sum exactly to one")
                for decision in decisions:
                    weight = weights[decision.security_id]
                    if not decision.selected and weight:
                        raise ValueError("an unselected instrument cannot have a nonzero desired weight")
                    explained = decision.pre_cap_weight - decision.cap_reduction
                    if abs(weight - explained) > SCORE_QUANTUM:
                        raise ValueError("desired weight disagrees with its cap explanation")
            weights = MappingProxyType(weights)
        object.__setattr__(self, "weights", weights)
        object.__setattr__(self, "cash", cash)
        object.__setattr__(self, "decisions", decisions)
        object.__setattr__(self, "reasons", reasons)

    def to_dict(self) -> dict[str, object]:
        """Return the complete result; unavailable never serializes as all cash."""
        return {
            "provenance": self.provenance.to_dict(),
            "observed_through": self.observed_through.isoformat(),
            "horizon_sessions": self.horizon_sessions,
            "status": self.status, "score_digest": self.score_digest,
            "weights": {key: score_decimal_string(item) for key, item in self.weights.items()},
            "cash": None if self.cash is None else score_decimal_string(self.cash),
            "decisions": [item.to_dict() for item in self.decisions],
            "reasons": list(self.reasons),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> AllocationResult:
        """Reject shape drift and revalidate conservation and result-state meaning."""
        _fields(value, {"provenance", "observed_through", "horizon_sessions", "status", "score_digest",
                        "weights", "cash", "decisions", "reasons"}, "allocation result")
        if not isinstance(value["weights"], Mapping) or len(value["weights"]) > 256:
            raise ValueError("wire allocation weights require a bounded mapping")
        if not isinstance(value["provenance"], Mapping) or not isinstance(value["observed_through"], str):
            raise ValueError("wire allocation requires provenance and an ISO session date")
        return cls(
            parse_score_provenance(value["provenance"]), date.fromisoformat(value["observed_through"]),
            value["horizon_sessions"], value["status"], value["score_digest"],
            {key: parse_score_decimal(item, "weight") for key, item in value["weights"].items()},
            None if value["cash"] is None else parse_score_decimal(value["cash"], "cash"),
            tuple(AllocationDecision.from_dict(item) for item in _sequence(value["decisions"], "decisions", 256)),
            value["reasons"],
        )


@runtime_checkable
class AllocationPolicy(Protocol):
    """Calculate desired weights from closed inputs without broker or store access."""

    def allocate(self, inputs: AllocationInput) -> AllocationResult:
        """Return one complete book or an explicit unavailable/infeasible outcome."""
        ...


def _fields(value: object, names: set[str], label: str) -> None:
    if not isinstance(value, Mapping) or set(value) != names:
        raise ValueError(f"{label} fields differ from the closed contract")


def _sequence(value: object, name: str, bound: int) -> tuple:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or len(value) > bound:
        raise ValueError(f"{name} requires a bounded sequence")
    return tuple(value)


def _reasons(value: object) -> tuple[str, ...]:
    reasons = _sequence(value, "reasons", 32)
    if any(not isinstance(item, str) or not item.strip() or len(item) > 128 for item in reasons):
        raise ValueError("allocation reasons must be bounded nonempty codes")
    if len(set(reasons)) != len(reasons):
        raise ValueError("allocation reason codes must be unique")
    return reasons
