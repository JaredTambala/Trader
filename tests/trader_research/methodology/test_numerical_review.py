"""Numerical proposal and human decision behavior.

Subject: Numerical signal definitions and independent meaning review.
Level: Domain and application tests.
Collaborators: The real resolver and in-memory storage.
Guarantees: Immutable choices, exact rational examples and separate coding authority.
Non-goals: Market data qualification, investment efficacy or candidate execution.
"""

import pytest

from trader_research.foundation import ArtifactReference, InMemoryResearchArtifactStore
from trader_research.governance.orchestration.component_decisions import AuthoringBudget
from trader_research.infrastructure.component_decisions import InMemoryComponentDecisionStore
from trader_research.methodology import ComponentServices
from trader_research.methodology.numerical_review import NumericalReview
from tests.trader_research.governance.support.component_decisions import OWNER, SCOPE, command, decision_service
from tests.trader_research.methodology.component_fixtures import definition_payload


def proposal():
    """Build an illustrative scalar signal with normal and unavailable observations."""
    return {"observations": {"now": "Daily shares", "prior": "Prior daily shares", "ret": "Completed return"},
            "selected": None, "variants": [{"key": "change", "label": "Relative change", "raw": "now/prior-1",
                                             "score": "-sign(raw)*ret"}],
            "examples": [{"label": label, "values": {"now": now, "prior": prior, "ret": "0.02"}}
                         for label, now, prior in [("Rise", "3", "2"), ("Fall", "1", "2"), ("Tie", "2", "2"),
                                                   ("Zero denominator", "1", "0"), ("Unknown", None, "1")]]}


def test_numerical_successor_can_accept_meaning_without_authorizing_code():
    """An exact selected revision earns its own meaning receipt while its unselected parent and coding stay closed."""
    store = InMemoryResearchArtifactStore()
    service = ComponentServices(store, requested_by=OWNER, scope_id=SCOPE, actor="methods")
    payload = definition_payload(operation="numerical_signal_v1", parameters=proposal(),
        numeric_policy="rational_half_even_12", missing_policy="required_input_unavailable",
        input_contract={"kind": "named_observations", "clock": "completed_session_close", "history_sessions": 2,
                        "horizon_sessions": 1}, output_contract={"kind": "scalar_score", "units": "dimensionless"})
    parent = ArtifactReference(**service.define(payload).artifacts["definition"])
    assert not service.validate(parent).ok
    payload["parameters"]["selected"] = "change"
    child = ArtifactReference(**service.define({**payload, "predecessor": parent.to_dict()}).artifacts["definition"])
    report = ArtifactReference(**service.validate(child).artifacts["formal_report"])
    review = service.get_brief(child, report)
    assert review.ok
    manifest = review.data["reference_cases"]
    assert manifest["provenance"]["method"] == "independent_rational_formula_reference_v1"
    rows = NumericalReview.model_validate(payload["parameters"]).outcomes()["change"]
    assert [(row["raw"], row["score"]) for row in rows] == [
        ("0.5", "-0.02"), ("-0.5", "0.02"), ("0", "0"), (None, None), (None, None)]
    assert not service.get_brief(parent, report).ok
    human = decision_service(InMemoryComponentDecisionStore(), store)
    working = human.create(parent)
    ctx = {"human": human, "working_id": working.working_id}
    human.decide(working.working_id, command(ctx, "select_version", definition_ref=child))
    human.decide(working.working_id, command(ctx, "accept_meaning", formal_report_ref=report))
    assert human.read(working.working_id).authorization_receipt_id is None
    grant = human.decide(working.working_id, command(ctx, "authorize_work", budget=AuthoringBudget(max_attempts=1, max_wall_time_seconds=60)))
    assert human.read(working.working_id).authorization_receipt_id == grant.receipt_id


@pytest.mark.parametrize("expression", ["unknown", "now**2", "now // prior", "sign", "raw+1", "now()"])
def test_invalid_or_unbound_formula_rejected_before_preview(expression):
    """The arithmetic language admits only declared, bounded observation calculations."""
    fields = proposal()
    fields["variants"][0]["raw"] = expression
    with pytest.raises(ValueError):
        NumericalReview.model_validate(fields)


def test_different_variants_use_the_same_inputs_and_only_their_required_fields():
    """Changing shares outstanding can flip the score and a missing denominator only affects its dependent formula."""
    fields = proposal()
    fields["observations"]["share_ratio"] = "Current shares outstanding divided by prior shares outstanding"
    for case in fields["examples"]:
        case["values"]["share_ratio"] = "2"
    fields["examples"][1]["values"]["share_ratio"] = None
    fields["variants"].append({"key": "turnover", "label": "Turnover", "raw": "(now/prior)/share_ratio-1", "score": "-sign(raw)*ret"})
    outcomes = NumericalReview.model_validate(fields).outcomes()
    assert [outcomes[key][0]["score"] for key in ("change", "turnover")] == ["-0.02", "0.02"]
    assert outcomes["change"][1]["score"] == "0.02" and outcomes["turnover"][1]["score"] is None


def test_reference_uses_unrounded_raw_and_pins_its_comparison_policy():
    """A score uses the exact intermediate value, with separate half-even rounding at the output boundary."""
    from trader_research.methodology.numerical_reference import build_cases
    from trader_research.methodology.components import ComponentDefinition

    fields = proposal()
    fields.update(selected="ratio", variants=[{"key": "ratio", "label": "Ratio", "raw": "now/prior", "score": "raw*prior"}])
    fields["examples"] = [{"label": "Third", "values": {"now": "1", "prior": "3", "ret": "0"}}]
    payload = definition_payload(operation="numerical_signal_v1", parameters=fields,
        numeric_policy="rational_half_even_12", missing_policy="required_input_unavailable",
        input_contract={"kind": "named_observations", "clock": "completed_session_close", "history_sessions": 2,
                        "horizon_sessions": 1}, output_contract={"kind": "scalar_score", "units": "dimensionless"})
    definition = ComponentDefinition.from_request(payload, requested_by=OWNER, scope_id=SCOPE)
    manifest = build_cases(definition, NumericalReview.model_validate(fields))
    answers = {case["name"]: case["expected"] for case in manifest["cases"]}
    assert answers["review_input"] == {"raw": "0.333333333333", "score": "1", "status": "available"}
    assert answers["missing_ret"] == answers["distinct"]
    assert answers["missing_prior"] == {"raw": None, "score": None, "status": "unavailable"}
    assert "half-even" in manifest["provenance"]["comparison"]


def test_formal_check_blocks_when_only_the_proposals_own_input_can_produce_a_score():
    """An illustrative success alone cannot stand in for a usable independent challenge."""
    service = ComponentServices(InMemoryResearchArtifactStore(), requested_by=OWNER, scope_id=SCOPE, actor="methods")
    payload = definition_payload(operation="numerical_signal_v1",
        parameters={"observations": {"x": "Completed observation"}, "selected": "rare",
                    "variants": [{"key": "rare", "label": "Only at seven",
                                  "raw": "1/(1-sign((x-7)*(x-7)))", "score": "raw"}],
                    "examples": [{"label": "Seven", "values": {"x": "7"}}]},
        numeric_policy="rational_half_even_12", missing_policy="required_input_unavailable",
        input_contract={"kind": "named_observations", "clock": "completed_session_close", "history_sessions": 1,
                        "horizon_sessions": 1}, output_contract={"kind": "scalar_score", "units": "dimensionless"})
    ref = ArtifactReference(**service.define(payload).artifacts["definition"])
    result = service.validate(ref)
    assert not result.ok
    report = result.data["formal_report"]
    assert any("Independent challenge inputs produced no available score" in blocker for blocker in report["blockers"])
    assert report["reference_cases"] is None


@pytest.mark.parametrize(("closes", "rho", "score"), [
    (["100", "110", "121", "108.9", "98.01", "96.0498"], "0.25", "-0.005"),
    (["100", "110", "99", "108.9", "98.01", "96.0498"], "-0.75", "0.015"),
    (["100", "110", "121", "108.9", "98.01", "98.01"], "0.25", "0"),
    (["100", "110", "121", "108.9", "98.01", "0"], "0.25", None),
    (["10", "20", "40", "80", "160", "20"], None, None),
    (["100", "110", "-1", "108.9", "98.01", "98.01"], None, None),
    (["100", "120", "144", "144", "144", "145.44"], "0.25", "0.0025"),
    (["1", "1", "1", "1", "1.00000000000000000000000000001", "1.1"],
     "-0.083333333333", "-0.008333333333"),
    (["100", "120", "144", "144", "144", "149.7600000002880000000000000000001"],
     "0.25", "0.010000000001"),
])
def test_price_acf_uses_only_prior_returns_and_full_window_centering(closes, rho, score):
    """The preview and independent reference match hand calculations through both signs and gaps."""
    from trader_research.methodology.components import ComponentDefinition
    from trader_research.methodology.numerical_reference import build_cases

    values = {f"p{i}": price for i, price in enumerate(closes)}
    fields = {"observations": {key: f"Close {key}" for key in values}, "selected": "direction",
              "variants": [{"key": "direction", "label": "One session", "raw": "acf1(p0,p1,p2,p3,p4)",
                            "score": "raw * simple_return(p4,p5)"}],
              "examples": [{"label": "Window", "values": values}]}
    review = NumericalReview.model_validate(fields)
    definition = ComponentDefinition.from_request(definition_payload(operation="numerical_signal_v1",
        parameters=fields, numeric_policy="rational_half_even_12", missing_policy="required_input_unavailable",
        input_contract={"kind": "named_observations", "clock": "completed_session_close", "history_sessions": 6,
                        "horizon_sessions": 1}, output_contract={"kind": "scalar_score", "units": "dimensionless"}),
        requested_by=OWNER, scope_id=SCOPE)
    expected = {"raw": rho, "score": score, "status": "available" if score is not None else "unavailable"}
    row = review.outcomes()["direction"][0]
    assert {key: row[key] for key in expected} == expected
    cases = {c["name"]: c["expected"] for c in build_cases(definition, review)["cases"]}
    assert cases["review_input"] == expected
    assert cases["missing_p2"]["raw"] is None
    assert cases["missing_p5"]["raw"] == cases["distinct"]["raw"]
    assert cases["missing_p5"]["score"] is None


@pytest.mark.parametrize("expr", ["acf1(now,prior,ret)", "acf1(now,prior,ret,now)",
                                  "simple_return(now,1)", "simple_return(now,ret+prior)",
                                  "simple_return(now,raw)", "eval(now,prior)"])
def test_price_functions_require_explicit_distinct_named_closes(expr):
    """An undersized window, invented observation or arbitrary function cannot enter a proposal."""
    fields = proposal()
    fields["variants"][0]["score"] = expr
    with pytest.raises(ValueError):
        NumericalReview.model_validate(fields)
