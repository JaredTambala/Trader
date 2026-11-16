"""Capped positive-score allocation and complete target explanations.

Subject: Equal/proportional selection, cap/cash behavior and infeasible outcomes.
Level: In-process algorithm/contract.
Collaborators: Real core score/allocation values and maintained pure policy.
Guarantees: Stable cutoff ties, no redistribution, exact Decimal cash residual,
    complete desired weights and no liquidation target for missing inputs.
Non-goals: Forecast admission, holdings/order conversion, backtesting or research claims.
"""

from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal, localcontext

import pytest

from trader.portfolio import AllocationInput, AllocationPolicy
from trader.predictions import ObservationProvenance, ScoreSnapshot
from trader_standard.strategies import CappedAllocationPolicy


def _scores(values=(".2", "-.6", ".4")) -> ScoreSnapshot:
    clock = datetime(2023, 2, 3, 21, 1, tzinfo=timezone.utc)
    provenance = ObservationProvenance(("XLE", "XLP", "XLU"), clock, clock, ("fixture:score-snapshot",))
    return ScoreSnapshot(provenance, date(2023, 2, 3), 21, "available",
                         dict(zip(provenance.subject, (Decimal(value) for value in values))))


@pytest.mark.parametrize("sizing,first,cash", [
    ("equal", "0.400000000000", "0.200000000000"),
    ("proportional", "0.333333333333", "0.266666666667"),
])
def test_capped_fixture_produces_exact_desired_weights_cash_and_explanations(sizing, first, cash) -> None:
    """The canonical scores create targets with retained cap excess, never order quantities."""
    policy = CappedAllocationPolicy(sizing=sizing)
    assert isinstance(policy, AllocationPolicy)
    scores = _scores()
    result = policy.allocate(AllocationInput(scores))
    wire = result.to_dict()
    assert wire["weights"] == {"XLE": first, "XLP": "0.000000000000", "XLU": "0.400000000000"}
    assert wire["cash"] == cash and result.score_digest == scores.digest
    assert [item.reason for item in result.decisions] == ["capped" if sizing == "equal" else "selected", "not_positive", "capped"]
    assert sum(result.weights.values()) + result.cash == 1


@pytest.mark.parametrize("values,expected_cash", [(("1", "0", "-1"), "0.6"), (("0", "-1", "0"), "1")])
def test_one_or_no_eligible_instrument_retains_cash_as_an_available_result(values, expected_cash) -> None:
    """Valid all-cash and partial-cash outcomes remain different from missing scores."""
    result = CappedAllocationPolicy().allocate(AllocationInput(_scores(values)))
    assert result.status == "available" and result.cash == Decimal(expected_cash)
    assert tuple(result.weights) == ("XLE", "XLP", "XLU")


def test_cutoff_ties_use_stable_ids_without_reselection_after_caps() -> None:
    """UI/map ordering cannot replace the stable-ID winner of a positive cutoff tie."""
    scores = _scores((".2", ".2", ".4"))
    scores = replace(scores, scores=dict(reversed(list(scores.scores.items()))))
    result = CappedAllocationPolicy().allocate(AllocationInput(scores))
    assert tuple(item.security_id for item in result.decisions if item.selected) == ("XLE", "XLU")
    assert result.decisions[1].eligible and result.decisions[1].reason == "outside_selection"
    assert result.weights["XLP"] == 0 and result.cash == Decimal(".2")


@pytest.mark.parametrize("status,expected,reason", [("unavailable", "unavailable", "score_unavailable"),
                                                   ("invalid", "infeasible", "invalid_scores")])
def test_nonconsumable_scores_produce_no_target_book(status, expected, reason) -> None:
    """Neither missing nor invalid upstream information can instruct downstream flattening."""
    scores = replace(_scores(), status=status, scores={}, reasons=("upstream_problem",))
    result = CappedAllocationPolicy().allocate(AllocationInput(scores))
    assert result.status == expected and result.reasons == (reason,)
    assert not result.weights and not result.decisions and result.cash is None


def test_full_investment_contradiction_is_reported_without_relaxing_the_cap() -> None:
    """Two 40 percent targets cannot satisfy full investment and never become 50/50."""
    result = CappedAllocationPolicy().allocate(AllocationInput(_scores(), require_full_investment=True))
    assert result.status == "infeasible" and result.reasons == ("full_investment_infeasible",)
    assert not result.weights and result.cash is None


def test_feasible_full_investment_uses_the_explicit_policy_configuration() -> None:
    """Full investment succeeds only when the chosen cap and positives actually permit it."""
    result = CappedAllocationPolicy(cap=Decimal(".5")).allocate(AllocationInput(_scores(), True))
    assert result.status == "available" and result.cash == 0


@pytest.mark.parametrize("arguments", [{"max_positions": True}, {"cap": 0.4}, {"cap": Decimal("NaN")},
                                       {"redistribute": True}, {"redistribute": 0}, {"sizing": []}])
def test_policy_parameters_cannot_silently_enable_unsupported_sizing(arguments) -> None:
    """Invalid booleans, floating caps and redistribution fail at policy construction."""
    with pytest.raises(ValueError):
        CappedAllocationPolicy(**arguments)


def test_proportional_rounding_is_stable_under_a_changed_ambient_decimal_context() -> None:
    """The policy owns its arithmetic precision through selection, sizing and residual cash."""
    inputs = AllocationInput(_scores((".201", ".202", ".4")))
    expected = CappedAllocationPolicy(sizing="proportional").allocate(inputs).to_dict()
    with localcontext() as context:
        context.prec = 2
        actual = CappedAllocationPolicy(sizing="proportional").allocate(inputs).to_dict()
    assert actual == expected
