"""Maintained capped positive-score allocation with explicit retained cash."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN, localcontext
from typing import Literal

from trader.portfolio.allocation import AllocationDecision, AllocationInput, AllocationResult
from trader.predictions.scoring import canonical_score_decimal, score_decimal_context


@dataclass(frozen=True)
class CappedAllocationPolicy:
    """Select positive scores, size once, cap and leave all excess in cash.

    Attributes:
        max_positions: Maximum selected instruments, with stable-ID cutoff ties.
        cap: Maximum desired fraction of total portfolio equity per instrument.
        sizing: Equal positive sizing or proportional positive-score sizing.
        redistribute: Must be false; this policy does not reallocate cap excess.
    """

    max_positions: int = 2
    cap: Decimal = Decimal("0.4")
    sizing: Literal["equal", "proportional"] = "equal"
    redistribute: bool = False

    def __post_init__(self) -> None:
        """Reject unsupported policy changes instead of silently changing semantics."""
        if type(self.max_positions) is not int or not 1 <= self.max_positions <= 256:
            raise ValueError("max_positions must be a bounded positive integer")
        if not isinstance(self.cap, Decimal) or not self.cap.is_finite() or not 0 < self.cap <= 1:
            raise ValueError("cap must be a finite Decimal in (0, 1]")
        if canonical_score_decimal(self.cap, rounding=ROUND_DOWN) != self.cap:
            raise ValueError("cap must be exactly representable at the declared 12-place precision")
        if not isinstance(self.sizing, str) or self.sizing not in {"equal", "proportional"}:
            raise ValueError("sizing must be equal or proportional")
        if self.redistribute is not False:
            raise ValueError("cap-excess redistribution is not supported")

    def allocate(self, inputs: AllocationInput) -> AllocationResult:
        """Return complete desired weights or an explicit missing/infeasible result."""
        if not isinstance(inputs, AllocationInput):
            raise ValueError("capped allocation requires AllocationInput")
        scores = inputs.scores
        if scores.status == "invalid":
            return self._failure(inputs, "infeasible", "invalid_scores")
        if scores.status != "available":
            return self._failure(inputs, "unavailable", "score_unavailable")
        positive = sorted((key for key in scores.provenance.subject if scores.scores[key] > 0),
                          key=lambda key: (scores.scores[key].copy_negate(), key))
        selected = tuple(positive[:self.max_positions])
        with localcontext(score_decimal_context()):
            total_score = sum((scores.scores[key] for key in selected), Decimal(0))
            weights: dict[str, Decimal] = {}
            decisions = []
            for key in scores.provenance.subject:
                eligible, chosen = scores.scores[key] > 0, key in selected
                pre_cap = Decimal(0)
                if chosen:
                    pre_cap = Decimal(1) / len(selected) if self.sizing == "equal" else scores.scores[key] / total_score
                capped = min(pre_cap, self.cap)
                weights[key] = canonical_score_decimal(capped, rounding=ROUND_DOWN)
                reduction = pre_cap - capped
                reason = ("not_positive" if not eligible else "outside_selection" if not chosen
                          else "capped" if reduction else "selected")
                decisions.append(AllocationDecision(key, scores.scores[key], eligible, chosen,
                                                    pre_cap, reduction, reason))
            cash = Decimal(1) - sum(weights.values(), Decimal(0))
        if inputs.require_full_investment and cash:
            return self._failure(inputs, "infeasible", "full_investment_infeasible")
        return AllocationResult(scores.provenance, scores.observed_through, scores.horizon_sessions,
                                "available", scores.digest, weights, cash, tuple(decisions))

    @staticmethod
    def _failure(inputs: AllocationInput, status: str, reason: str) -> AllocationResult:
        scores = inputs.scores
        return AllocationResult(scores.provenance, scores.observed_through, scores.horizon_sessions,
                                status, scores.digest, reasons=(reason,))
