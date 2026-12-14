"""Independent whole-output checks against maintained pure research components.

Subject: Synthetic formal meaning and maintained function conformance.
Level: Cross-implementation contract tests within Methodology ownership.
Collaborators: Exact-rational oracle, real core parsers and maintained functions.
Guarantees: Full outputs, not only numbers, agree for failure and success cases.
Non-goals: Generated implementation admission, market-data fitness or profitability.
"""

from decimal import Decimal

import pytest

from trader.predictions.scoring import ScoreSnapshot, SessionCloseInput
from trader.portfolio.allocation import AllocationInput
from trader_standard.predictions.cross_sectional import ranked_session_return, weighted_score_sum
from trader_standard.strategies.allocation import CappedAllocationPolicy
from trader_research.foundation import ArtifactReference
from trader_research.foundation.artifacts import InMemoryResearchArtifactStore
from trader_research.methodology import ComponentDefinition, ComponentServices
from trader_research.methodology.component_reference import build_component_reference_cases
from tests.trader_research.methodology.component_fixtures import definition_payload


def _definition(kind):
    dependencies = {}
    payload = definition_payload("allocation" if kind in {"equal", "proportional", "composite"} else "signal")
    if kind == "reversal":
        payload["parameters"] = {"lookback_sessions": 5, "negate": True}
        payload["input_contract"]["history_sessions"] = 6
    if kind in {"equal", "proportional"}:
        payload["parameters"]["sizing"] = kind
    if kind == "composite":
        service = ComponentServices(InMemoryResearchArtifactStore(), requested_by="test", scope_id="test", actor="test")
        pins = []
        for name in ("Momentum", "Reversal"):
            child = definition_payload(name=name)
            if name == "Reversal":
                child["parameters"] = {"lookback_sessions": 5, "negate": True}
                child["input_contract"]["history_sessions"] = 6
            result = service.define(child)
            definition = ComponentDefinition.from_dict(result.data["definition"])
            dependencies[definition.definition_id] = definition
            pins.append(ArtifactReference(**result.artifacts["definition"]).to_dict())
        payload.update(kind="composite", operation="weighted_score_sum", parameters={"weights": ["0.6", "0.4"]},
                       children=pins, output_contract={"kind": "signed_score_snapshot", "units": "dimensionless"})
    return ComponentDefinition.from_request(payload, requested_by="test", scope_id="test"), dependencies


@pytest.mark.parametrize("kind", ["momentum", "reversal", "composite", "equal", "proportional"])
def test_independent_complete_outputs(kind):
    """Maintained implementations satisfy independently computed status, values and explanations."""
    definition, dependencies = _definition(kind)
    cases = build_component_reference_cases(definition, dependencies=dependencies)
    for case in cases["cases"]:
        if kind in {"momentum", "reversal"}:
            actual = ranked_session_return(SessionCloseInput.from_dict(case["input"]), **definition.parameters)
        elif kind == "composite":
            actual = weighted_score_sum([ScoreSnapshot.from_dict(row) for row in case["input"]],
                                         weights=[Decimal(value) for value in definition.parameters["weights"]])
        else:
            policy = CappedAllocationPolicy(sizing=kind, max_positions=2, cap=Decimal("0.4"), redistribute=False)
            actual = policy.allocate(AllocationInput.from_dict(case["input"]))
        assert actual.to_dict() == case["expected"], (kind, case["name"])
    for case in cases["rejections"]:
        with pytest.raises(ValueError):
            if kind in {"momentum", "reversal"}:
                SessionCloseInput.from_dict(case["input"])
            elif kind == "composite":
                [ScoreSnapshot.from_dict(row) for row in case["input"]]
            else:
                AllocationInput.from_dict(case["input"])


def test_reviewed_allocator_anchor_is_independently_exact():
    """The agreed 60/40 scores yield distinct equal/proportional caps and exact residual cash."""
    for kind, xle, cash in (("equal", "0.400000000000", "0.200000000000"),
                            ("proportional", "0.333333333333", "0.266666666667")):
        definition, _ = _definition(kind)
        case = build_component_reference_cases(definition)["cases"][0]
        assert case["input"]["scores"]["scores"] == {
            "XLE": "0.200000000000", "XLP": "-0.600000000000", "XLU": "0.400000000000"}
        assert case["expected"]["weights"] == {
            "XLE": xle, "XLP": "0.000000000000", "XLU": "0.400000000000"}
        assert case["expected"]["cash"] == cash


def test_formal_report_names_each_short_bar_case_and_a_successor_can_correct_it():
    """Save the failed count diagnostics and separately validate the corrected successor."""
    from copy import deepcopy
    from trader_research.foundation import ArtifactReference, InMemoryResearchArtifactStore
    from trader_research.methodology import ComponentServices
    from tests.trader_research.experiments.support.component_authoring import bar_payload

    service = ComponentServices(InMemoryResearchArtifactStore(), requested_by="human:fixture", scope_id="review", actor="methods")
    bad = bar_payload()
    bad["input_contract"]["history_sessions"] = 31
    bad["parameters"]["calculation"] = (
        "Seed 10- and 30-close EMAs with their first simple means. Compare fast and slow "
        "across the last two closes. Score upward crossings +1, downward crossings -1 and other cases 0."
    )
    samples = []
    for name, count, ending in (("up", 28, ["9", "12"]), ("down", 27, ["11", "8"]), ("level", 27, ["11", "12"])):
        bars = [[close, close, close, close, "42"] for close in ["10"] * count + ending]
        samples.append({"label": name, "bars": bars, "expected": {"up": "1", "down": "-1", "level": "0"}[name]})
    bad["parameters"]["examples"] = samples
    pin = ArtifactReference(**service.define(bad).artifacts["definition"])
    failed = service.validate(pin)
    assert not failed.ok and failed.errors[0]["code"] == "formal_validation_failed"
    report = failed.data["formal_report"]
    assert report["valid"] is False and report["reference_cases"] is None
    for label, count in (("up", 30), ("down", 29), ("level", 29)):
        assert f"OHLCV example {label!r} has {count} bars. The declared window requires 31." in report["blockers"]
    corrected = deepcopy(bad)
    corrected["predecessor"] = pin.to_dict()
    for case in corrected["parameters"]["examples"]:
        case["bars"] = [case["bars"][0]] * 29 + case["bars"][-2:]
    newer = ArtifactReference(**service.define(corrected).artifacts["definition"])
    assert service.validate(newer).ok and service.validate(pin).data == failed.data
