"""Deterministic session-return ranks and explicitly weighted signed-score composition.

Functions consume detached core values, retain raw/ranked evidence, and never
load historical data, mutate research records, infer expected returns or trade.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal, DecimalException, localcontext
from fractions import Fraction

from trader.predictions.observations import ObservationProvenance
from trader.predictions.scoring import (
    MAX_SESSION_CLOSES,
    ScoreSnapshot,
    SessionCloseInput,
    canonical_score_decimal,
    score_decimal_context,
)


def ranked_session_return(
    inputs: SessionCloseInput, *, lookback_sessions: int, negate: bool = False
) -> ScoreSnapshot:
    """Rank exact lookback returns across the complete declared universe.

    Args:
        inputs: Qualified or explicitly synthetic completed-session index levels.
        lookback_sessions: Return intervals, requiring this many plus one levels.
        negate: Negate the raw return before ranking for reversal research.

    Returns:
        A complete signed vector with raw and ranked ``return`` stages, or a
        nonconsumable missing/stale/invalid outcome with a precise reason.

    Raises:
        ValueError: The policy parameters or input object violate the typed contract.
    """
    if not isinstance(inputs, SessionCloseInput):
        raise ValueError("ranked session return requires SessionCloseInput")
    if type(lookback_sessions) is not int or not 1 <= lookback_sessions < MAX_SESSION_CLOSES:
        raise ValueError("lookback_sessions must be a bounded positive integer")
    if type(negate) is not bool:
        raise ValueError("negate must be boolean")
    issue = _history_issue(inputs, lookback_sessions)
    if issue is not None:
        status, reason = issue
        return ScoreSnapshot(inputs.provenance, inputs.observed_through, inputs.horizon_sessions,
                             status, reasons=(reason,))
    try:
        with localcontext(score_decimal_context()):
            direction = Decimal(-1) if negate else Decimal(1)
            raw = {
                key: canonical_score_decimal(
                    direction * (row[-1] / row[-lookback_sessions - 1] - 1)
                )
                for key, row in inputs.levels.items()
            }
            ranked = _signed_ranks(raw)
    except (DecimalException, ValueError):
        return ScoreSnapshot(inputs.provenance, inputs.observed_through, inputs.horizon_sessions,
                             "invalid", reasons=("invalid_calculation",))
    availability = max(
        inputs.provenance.available_at,
        *(clock for row in inputs.availability.values() for clock in row[-lookback_sessions - 1:]),
    )
    provenance = ObservationProvenance(inputs.provenance.subject, inputs.provenance.decision_ts,
                                       availability, inputs.provenance.source_refs, inputs.provenance.fit_ref)
    return ScoreSnapshot(provenance, inputs.observed_through, inputs.horizon_sessions, "available",
                         ranked, {"return": raw}, {"return": ranked})


def weighted_score_sum(snapshots: Sequence[ScoreSnapshot], *, weights: Sequence[Decimal]) -> ScoreSnapshot:
    """Compose exact compatible snapshots while preserving every child's evidence.

    Args:
        snapshots: Two to 32 required children in pinned component order.
        weights: Nonnegative finite Decimal coefficients summing exactly to one.

    Returns:
        Complete composite scores with index-prefixed raw/ranked stages and
        ordered child content digests. Missing required children never trigger
        renormalization; incompatible or invalid children never become a subset.
    """
    children = _children(snapshots)
    coefficients = _weights(weights, len(children))
    first = children[0]
    digests = tuple(child.digest for child in children)
    if any(not _compatible(first, child) for child in children[1:]):
        return _composite_failure(first, digests, "invalid", "incompatible_components")
    if any(child.status == "invalid" for child in children):
        return _composite_failure(first, digests, "invalid", "invalid_component")
    if any(child.status != "available" for child in children):
        return _composite_failure(first, digests, "unavailable", "unavailable_component")
    try:
        with localcontext(score_decimal_context()):
            scores = {
                key: canonical_score_decimal(sum(
                    (weight * child.scores[key] for weight, child in zip(coefficients, children)), Decimal(0)
                ))
                for key in first.provenance.subject
            }
        raw = {f"{index}:{stage}": values for index, child in enumerate(children)
               for stage, values in child.raw_values.items()}
        ranked = {f"{index}:{stage}": values for index, child in enumerate(children)
                  for stage, values in child.ranked_values.items()}
        source_refs = tuple(dict.fromkeys(ref for child in children for ref in child.provenance.source_refs))
        provenance = ObservationProvenance(first.provenance.subject, first.provenance.decision_ts,
                                           max(child.provenance.available_at for child in children), source_refs)
        return ScoreSnapshot(provenance, first.observed_through, first.horizon_sessions, "available",
                             scores, raw, ranked, digests)
    except (DecimalException, ValueError):
        return _composite_failure(first, digests, "invalid", "invalid_calculation")


def _history_issue(inputs: SessionCloseInput, lookback: int) -> tuple[str, str] | None:
    if inputs.session_grid[-1].session != inputs.observed_through:
        return "unavailable", "stale_session"
    if len(inputs.session_grid) <= lookback:
        return "unavailable", "insufficient_history"
    required = inputs.session_grid[-lookback - 1:]
    if any(item.close_at > inputs.provenance.decision_ts for item in required):
        return "unavailable", "incomplete_session"
    for instrument in inputs.provenance.subject:
        levels = inputs.levels[instrument][-lookback - 1:]
        clocks = inputs.availability[instrument][-lookback - 1:]
        if any(level is None or clock is None for level, clock in zip(levels, clocks)):
            return "unavailable", "missing_observation"
        if any(clock > inputs.provenance.decision_ts for clock in clocks):
            return "unavailable", "future_availability"
        if any(clock < session.close_at for clock, session in zip(clocks, required)):
            return "invalid", "invalid_availability"
    return None


def _signed_ranks(values: dict[str, Decimal]) -> dict[str, Decimal]:
    count = len(values)
    ranks = {}
    for key, value in values.items():
        lower = sum(other < value for other in values.values())
        tied = sum(other == value for other in values.values())
        zero_based_rank = Decimal(lower) + Decimal(tied - 1) / 2
        ranks[key] = canonical_score_decimal(2 * zero_based_rank / (count - 1) - 1)
    return ranks


def _children(value: object) -> tuple[ScoreSnapshot, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or not 2 <= len(value) <= 32:
        raise ValueError("composition requires two to 32 pinned score snapshots")
    if any(not isinstance(child, ScoreSnapshot) for child in value):
        raise ValueError("composition children must be typed score snapshots")
    return tuple(value)


def _weights(value: object, count: int) -> tuple[Decimal, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or len(value) != count:
        raise ValueError("composition requires one weight per pinned child")
    if any(not isinstance(item, Decimal) or not item.is_finite() or item < 0 or item > 1
           or abs(item.adjusted()) > 64 or len(item.as_tuple().digits) > 96 for item in value):
        raise ValueError("composition weights must be nonnegative finite Decimals")
    if sum((Fraction(item) for item in value), Fraction(0)) != 1:
        raise ValueError("composition weights must sum exactly to one")
    return tuple(value)


def _compatible(first: ScoreSnapshot, other: ScoreSnapshot) -> bool:
    return (first.provenance.subject == other.provenance.subject
            and first.provenance.decision_ts == other.provenance.decision_ts
            and first.observed_through == other.observed_through
            and first.horizon_sessions == other.horizon_sessions)


def _composite_failure(first: ScoreSnapshot, digests: tuple[str, ...], status: str, reason: str) -> ScoreSnapshot:
    return ScoreSnapshot(first.provenance, first.observed_through, first.horizon_sessions,
                         status, constituent_digests=digests, reasons=(reason,))
