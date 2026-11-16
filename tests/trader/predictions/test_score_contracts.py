"""Closed session-close and signed-score boundaries.

Subject: Portable pure score inputs/results and their exact JSON representations.
Level: In-process contract.
Collaborators: Real frozen value objects, Decimal arithmetic and JSON dictionaries.
Guarantees: Exact scope/clocks, finite bounded decimals, explicit missingness,
    immutable detachment and rejection of malformed or unknown wire shapes.
Non-goals: Historical calendar qualification, maintained formulas, persistence or agents.
"""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext

import pytest

from trader.predictions import ObservationProvenance, ScoreSnapshot, SessionClose, SessionCloseInput
from trader.predictions.scoring import canonical_score_decimal, parse_decimal_string


def _provenance() -> ObservationProvenance:
    clock = datetime(2023, 2, 3, 21, 1, tzinfo=timezone.utc)
    return ObservationProvenance(("XLE", "XLP", "XLU"), clock, clock, ("fixture:session-close",))


def _scores() -> ScoreSnapshot:
    return ScoreSnapshot(_provenance(), date(2023, 2, 3), 21, "available",
                         {"XLE": Decimal(".2"), "XLP": Decimal("-.6"), "XLU": Decimal(".4")})


def _input() -> SessionCloseInput:
    closes = tuple(SessionClose(date(2023, 2, 1) + timedelta(days=index),
                                datetime(2023, 2, 1, 21, tzinfo=timezone.utc) + timedelta(days=index))
                   for index in range(3))
    return SessionCloseInput(_provenance(), date(2023, 2, 3), closes, 21,
                             {key: (Decimal("100"), None, Decimal("120")) for key in _provenance().subject},
                             {key: tuple(item.close_at for item in closes) for key in _provenance().subject})


def test_score_roundtrip_preserves_zero_missingness_and_canonical_decimals() -> None:
    """A valid zero remains available while unavailable has no consumable vector."""
    scores = replace(_scores(), scores={"XLE": Decimal(0), "XLP": Decimal("-.6"), "XLU": Decimal(".4")})
    wire = scores.to_dict()
    assert wire["scores"]["XLE"] == "0.000000000000"
    assert ScoreSnapshot.from_dict(wire).to_dict() == wire
    missing = replace(scores, status="unavailable", scores={}, reasons=("missing_observation",))
    assert missing.to_dict()["scores"] == {}
    assert missing.digest != scores.digest


def test_score_values_detach_and_stage_values_cannot_be_mutated() -> None:
    """Changing caller dictionaries cannot change retained signed-score identity."""
    values = dict(_scores().scores)
    snapshot = replace(_scores(), scores=values, raw_values={"return": values}, ranked_values={"return": values})
    original = snapshot.digest
    values["XLE"] = Decimal(".9")
    assert snapshot.digest == original
    with pytest.raises(TypeError):
        snapshot.raw_values["return"]["XLE"] = Decimal(".9")


@pytest.mark.parametrize("mutator", [
    lambda wire: wire.update(units="expected_return"),
    lambda wire: wire.update(horizon_sessions=True),
    lambda wire: wire.update(status=[]),
    lambda wire: wire.update(provenance=[]),
    lambda wire: wire["provenance"].update(subject={"XLE": 1, "XLP": 2, "XLU": 3}),
    lambda wire: wire["provenance"].update(source_refs={"source": "silently dropped"}),
    lambda wire: wire["provenance"].update(subject=["XLE", "XLE", "XLU"]),
    lambda wire: wire["provenance"].update(decision_ts="2023-02-03T21:01:00"),
    lambda wire: wire["provenance"].update(available_at="2023-02-03T21:02:00+00:00"),
    lambda wire: wire["scores"].update(XLE=0.2),
    lambda wire: wire["scores"].update(XLE="NaN"),
    lambda wire: wire["scores"].update(XLE="Infinity"),
    lambda wire: wire["scores"].update(XLE="2.000000000000"),
    lambda wire: wire["scores"].update(XLE="0.2000000000001"),
    lambda wire: wire["scores"].pop("XLU"),
    lambda wire: wire.update(raw_values={"return": {"XLE": "0.2"}}),
])
def test_score_wire_rejects_shape_semantics_clock_and_numeric_drift(mutator) -> None:
    """Malformed wire values cannot be normalized into a misleading valid score."""
    wire = _scores().to_dict()
    mutator(wire)
    with pytest.raises(ValueError):
        ScoreSnapshot.from_dict(wire)


@pytest.mark.parametrize("value", [True, 1, 0.2, "1e2", "NaN", "Infinity", "1" * 97, "0." + "0" * 65 + "1"])
def test_decimal_boundary_rejects_noncanonical_or_unbounded_values(value) -> None:
    """The JSON boundary admits bounded finite decimal strings without float coercion."""
    with pytest.raises(ValueError):
        parse_decimal_string(value, "value")


def test_calculation_precision_does_not_depend_on_callers_decimal_context() -> None:
    """A hostile short ambient context cannot change normalized component output."""
    with localcontext() as context:
        context.prec = 2
        assert canonical_score_decimal(Decimal("0.1234567890125")) == Decimal("0.123456789012")


def test_session_input_roundtrip_preserves_expected_closes_and_missing_cells() -> None:
    """The expected calendar keeps an interior missing observation visible on reopen."""
    value = _input()
    wire = value.to_dict()
    assert wire["session_grid"][-1] == {"session": "2023-02-03", "close_at": "2023-02-03T21:00:00+00:00"}
    assert wire["levels"]["XLE"][1] is None
    assert SessionCloseInput.from_dict(wire).to_dict() == wire


@pytest.mark.parametrize("mutator", [
    lambda wire: wire.update(extra=[]),
    lambda wire: wire.update(horizon_sessions=False),
    lambda wire: wire.update(levels=[]),
    lambda wire: wire["levels"]["XLE"].pop(),
    lambda wire: wire["availability"]["XLE"].pop(),
    lambda wire: wire["levels"]["XLE"].__setitem__(0, "0"),
    lambda wire: wire["levels"]["XLE"].__setitem__(0, "-1"),
    lambda wire: wire["levels"]["XLE"].__setitem__(0, 100.0),
    lambda wire: wire["session_grid"][1].update(session="2023-02-01"),
    lambda wire: wire["session_grid"][1].update(close_at="2023-02-02T21:00:00"),
    lambda wire: wire["session_grid"][1].update(extra="ignored"),
])
def test_session_input_rejects_implicit_history_and_malformed_clocks(mutator) -> None:
    """Input adapters cannot drop grid cells, invent naive clocks or send invalid index levels."""
    wire = _input().to_dict()
    mutator(wire)
    with pytest.raises(ValueError):
        SessionCloseInput.from_dict(wire)
