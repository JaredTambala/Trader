"""Maintained session-return ranking and score-composition semantics.

Subject: Completed-session momentum/reversal and weighted signed-score results.
Level: In-process algorithm/contract.
Collaborators: Real core values, declared synthetic session calendars and Decimals.
Guarantees: Reviewed known answers, average ties, point-in-time rejection,
    complete-universe missingness and exact child/stage preservation.
Non-goals: Historical data acquisition, scientific merit, research artifacts or agents.
"""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext

import pytest

from trader.predictions import ObservationProvenance, ScoreSnapshot, SessionClose, SessionCloseInput
from trader_standard.predictions import ranked_session_return, weighted_score_sum


def _input() -> SessionCloseInput:
    last = datetime(2023, 2, 3, 21, tzinfo=timezone.utc)
    grid = tuple(SessionClose((last - timedelta(days=63 - index)).date(),
                              last - timedelta(days=63 - index)) for index in range(64))
    provenance = ObservationProvenance(("XLE", "XLP", "XLU"), last + timedelta(minutes=1),
                                       last + timedelta(minutes=1), ("fixture:synthetic-session-closes",))
    levels = {key: [Decimal(100)] * 64 for key in provenance.subject}
    levels["XLE"][-1] = Decimal(120)
    levels["XLP"][-6:] = [Decimal(90)] * 6
    levels["XLU"][-6] = Decimal(125)
    levels["XLU"][-1] = Decimal(110)
    return SessionCloseInput(provenance, date(2023, 2, 3), grid, 21, levels,
                             {key: tuple(item.close_at for item in grid) for key in provenance.subject})


def _children() -> tuple[ScoreSnapshot, ScoreSnapshot]:
    inputs = _input()
    return (ranked_session_return(inputs, lookback_sessions=63),
            ranked_session_return(inputs, lookback_sessions=5, negate=True))


def test_reviewed_momentum_reversal_fixture_retains_raw_ranked_and_combined_evidence() -> None:
    """The 63/5 and 60/40 fixture yields .2/-.6/.4 with exact consumed child identity."""
    momentum, reversal = _children()
    result = weighted_score_sum((momentum, reversal), weights=(Decimal(".6"), Decimal(".4")))
    assert dict(momentum.raw_values["return"]) == {"XLE": Decimal(".2"), "XLP": Decimal("-.1"), "XLU": Decimal(".1")}
    assert dict(reversal.raw_values["return"]) == {"XLE": Decimal("-.2"), "XLP": Decimal(0), "XLU": Decimal(".12")}
    assert dict(result.scores) == {"XLE": Decimal(".2"), "XLP": Decimal("-.6"), "XLU": Decimal(".4")}
    assert result.constituent_digests == (momentum.digest, reversal.digest)
    assert set(result.raw_values) == set(result.ranked_values) == {"0:return", "1:return"}
    assert result.provenance == momentum.provenance


@pytest.mark.parametrize("ends,expected", [
    (("110", "110", "120"), ("-.5", "-.5", "1")),
    (("100", "100", "100"), ("0", "0", "0")),
    (("110.00000000001", "110.00000000002", "120"), ("-.5", "-.5", "1")),
])
def test_ranks_use_average_ties_after_raw_return_precision_normalization(ends, expected) -> None:
    """Input order and tiny raw differences below 12 places cannot change tied scores."""
    value = _input()
    levels = {key: (*value.levels[key][:-1], Decimal(end)) for key, end in zip(value.provenance.subject, ends)}
    value = replace(value, levels=dict(reversed(list(levels.items()))))
    result = ranked_session_return(value, lookback_sessions=63)
    assert tuple(result.scores.values()) == tuple(Decimal(item) for item in expected)


def test_short_history_and_missing_interior_cells_never_shorten_the_declared_lookback() -> None:
    """A missing or insufficient required window produces no consumable subset."""
    value = _input()
    short = replace(value, session_grid=value.session_grid[1:],
                    levels={key: row[1:] for key, row in value.levels.items()},
                    availability={key: row[1:] for key, row in value.availability.items()})
    assert ranked_session_return(short, lookback_sessions=63).reasons == ("insufficient_history",)
    levels = {key: list(row) for key, row in value.levels.items()}
    levels["XLE"][20] = None
    missing = ranked_session_return(replace(value, levels=levels), lookback_sessions=63)
    assert missing.status == "unavailable" and not missing.scores
    assert missing.reasons == ("missing_observation",)


def test_stale_future_unfinished_and_preclose_observations_are_distinct_failures() -> None:
    """Calendar completion and knowledge availability both guard each required close."""
    value = _input()
    stale = replace(value, observed_through=value.observed_through + timedelta(days=1))
    assert ranked_session_return(stale, lookback_sessions=63).reasons == ("stale_session",)
    clocks = {key: list(row) for key, row in value.availability.items()}
    clocks["XLE"][-1] = value.provenance.decision_ts + timedelta(seconds=1)
    assert ranked_session_return(replace(value, availability=clocks), lookback_sessions=63).reasons == ("future_availability",)
    earlier = value.session_grid[-1].close_at - timedelta(minutes=1)
    unfinished = replace(value, provenance=replace(value.provenance, decision_ts=earlier, available_at=earlier))
    assert ranked_session_return(unfinished, lookback_sessions=63).reasons == ("incomplete_session",)
    clocks["XLE"][-1] = earlier
    invalid = ranked_session_return(replace(value, availability=clocks), lookback_sessions=63)
    assert invalid.status == "invalid" and invalid.reasons == ("invalid_availability",)


def test_composition_keeps_missing_child_pins_without_renormalizing_surviving_weights() -> None:
    """Even a zero-weight required child cannot disappear from the missingness contract."""
    momentum, reversal = _children()
    missing = replace(reversal, status="unavailable", scores={}, raw_values={}, ranked_values={}, reasons=("missing_observation",))
    result = weighted_score_sum((momentum, missing), weights=(Decimal(1), Decimal(0)))
    assert result.status == "unavailable" and not result.scores
    assert result.reasons == ("unavailable_component",)
    assert result.constituent_digests == (momentum.digest, missing.digest)


@pytest.mark.parametrize("change", ["horizon", "session", "cutoff", "universe", "invalid"])
def test_composition_rejects_clock_scope_horizon_or_child_validity_drift(change: str) -> None:
    """Numerically plausible vectors cannot be combined when their meaning differs."""
    momentum, reversal = _children()
    if change == "horizon":
        reversal = replace(reversal, horizon_sessions=5)
    elif change == "session":
        reversal = replace(reversal, observed_through=date(2023, 2, 2))
    elif change == "cutoff":
        reversal = replace(reversal, provenance=replace(reversal.provenance,
                            decision_ts=reversal.provenance.decision_ts + timedelta(seconds=1)))
    elif change == "universe":
        reversal = replace(reversal, provenance=replace(reversal.provenance, subject=("XLU", "XLP", "XLE")))
    else:
        reversal = replace(reversal, status="invalid", scores={}, raw_values={}, ranked_values={}, reasons=("invalid_calculation",))
    result = weighted_score_sum((momentum, reversal), weights=(Decimal(".6"), Decimal(".4")))
    assert result.status == "invalid" and not result.scores


@pytest.mark.parametrize("weights", [(Decimal(".6"), Decimal(".5")), (True, Decimal(0)),
                                     (Decimal("NaN"), Decimal(1)), (Decimal("1e-999999"), Decimal(1))])
def test_composition_parameters_reject_nonunit_nonfinite_or_unbounded_weights(weights) -> None:
    """Policy coefficients cannot exploit truthiness, NaNs or ambient rounding."""
    with pytest.raises(ValueError):
        weighted_score_sum(_children(), weights=weights)


def test_ambient_decimal_context_does_not_change_the_complete_worked_result() -> None:
    """Another library changing Decimal precision cannot retarget the accepted profile."""
    expected = weighted_score_sum(_children(), weights=(Decimal(".6"), Decimal(".4"))).to_dict()
    with localcontext() as context:
        context.prec = 2
        actual = weighted_score_sum(_children(), weights=(Decimal(".6"), Decimal(".4"))).to_dict()
    assert actual == expected
