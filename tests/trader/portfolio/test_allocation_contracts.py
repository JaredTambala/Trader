"""Pure allocation contract conservation, authority and failure-state boundaries.

Subject: Score-to-target input/result values and explanatory allocation rows.
Level: In-process contract.
Collaborators: Real immutable core values and canonical JSON serializers.
Guarantees: Complete target books, exact cash conservation, finite decimals,
    honest unavailable/infeasible outcomes and no implicit account/order inputs.
Non-goals: Allocation algorithms, live trading, persisted research or data quality.
"""

from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from trader.portfolio import AllocationDecision, AllocationInput, AllocationResult
from trader.predictions import ObservationProvenance, ScoreSnapshot


def _scores() -> ScoreSnapshot:
    clock = datetime(2023, 2, 3, 21, 1, tzinfo=timezone.utc)
    provenance = ObservationProvenance(("XLE", "XLP", "XLU"), clock, clock, ("fixture:scores",))
    return ScoreSnapshot(provenance, date(2023, 2, 3), 21, "available",
                         {"XLE": Decimal(".2"), "XLP": Decimal("-.6"), "XLU": Decimal(".4")})


def _result() -> AllocationResult:
    scores = _scores()
    decisions = (
        AllocationDecision("XLE", Decimal(".2"), True, True, Decimal(".5"), Decimal(".1"), "capped"),
        AllocationDecision("XLP", Decimal("-.6"), False, False, Decimal(0), Decimal(0), "not_positive"),
        AllocationDecision("XLU", Decimal(".4"), True, True, Decimal(".5"), Decimal(".1"), "capped"),
    )
    return AllocationResult(scores.provenance, scores.observed_through, 21, "available", scores.digest,
                            {"XLE": Decimal(".4"), "XLP": Decimal(0), "XLU": Decimal(".4")}, Decimal(".2"), decisions)


def test_complete_target_book_roundtrips_with_cash_and_selection_explanations() -> None:
    """All declared instruments and exact cash remain inspectable through the wire boundary."""
    value = _result()
    wire = value.to_dict()
    assert wire["cash"] == "0.200000000000"
    assert [row["security_id"] for row in wire["decisions"]] == ["XLE", "XLP", "XLU"]
    assert wire["decisions"][0]["cap_reduction"] == "0.100000000000"
    assert AllocationResult.from_dict(wire).to_dict() == wire


@pytest.mark.parametrize("status", ["unavailable", "infeasible"])
def test_nonavailable_allocation_never_becomes_a_consumable_empty_book(status: str) -> None:
    """Failure has no weights or cash target, preventing accidental flat-position netting."""
    value = replace(_result(), status=status, weights={}, cash=None, decisions=(), reasons=("missing_input",))
    assert AllocationResult.from_dict(value.to_dict()).to_dict() == value.to_dict()
    with pytest.raises(ValueError):
        replace(value, cash=Decimal(1))


@pytest.mark.parametrize("field", ["risk", "holdings", "costs", "capital", "fx", "pending_orders", "decision_ts"])
def test_unsupported_optional_inputs_are_rejected_instead_of_silently_consumed(field: str) -> None:
    """The pure contract cannot silently infer target changes from account or alternate clock data."""
    wire = AllocationInput(_scores()).to_dict()
    wire[field] = {}
    with pytest.raises(ValueError, match="closed contract"):
        AllocationInput.from_dict(wire)


@pytest.mark.parametrize("value", [1, 0, "false", None])
def test_full_investment_constraint_requires_a_real_boolean(value) -> None:
    """Truthy values cannot opt a caller into different portfolio feasibility semantics."""
    with pytest.raises(ValueError, match="boolean"):
        AllocationInput(_scores(), value)


@pytest.mark.parametrize("mutator", [
    lambda wire: wire.update(status=[]),
    lambda wire: wire.update(horizon_sessions=True),
    lambda wire: wire.update(score_digest="latest"),
    lambda wire: wire.update(cash="0.300000000000"),
    lambda wire: wire.update(cash="NaN"),
    lambda wire: wire.update(weights=[]),
    lambda wire: wire["weights"].pop("XLP"),
    lambda wire: wire["weights"].update(XLE="0.4000000000001"),
    lambda wire: wire["weights"].update(XLE=0.4),
    lambda wire: wire["decisions"].reverse(),
    lambda wire: wire["decisions"][0].update(selected=1),
    lambda wire: wire["decisions"][0].update(pre_cap_weight="0.7"),
    lambda wire: wire.update(order_qty="10"),
])
def test_result_boundary_rejects_drift_nonconservation_and_order_shapes(mutator) -> None:
    """A well-named result must still conserve weights and bind complete explanatory rows."""
    wire = _result().to_dict()
    mutator(wire)
    with pytest.raises(ValueError):
        AllocationResult.from_dict(wire)


def test_target_values_are_detached_from_mutable_caller_mappings() -> None:
    """Later caller edits cannot alter a retained desired allocation or its cash evidence."""
    weights = dict(_result().weights)
    result = replace(_result(), weights=weights)
    weights["XLE"] = Decimal(".9")
    assert result.weights["XLE"] == Decimal(".4")
    with pytest.raises(TypeError):
        result.weights["XLE"] = Decimal(".9")
