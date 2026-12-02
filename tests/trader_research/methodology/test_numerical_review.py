"""Numerical proposal and human decision behavior.

Subject: Numerical signal definitions and independent meaning review.
Level: Domain and application tests with the real resolver and in-memory storage.
Guarantees: Immutable choices, exact rational examples and separate coding authority.
Non-goals: Market data qualification, investment efficacy or candidate execution.
"""

import pytest

from trader_research.foundation import ArtifactReference, InMemoryResearchArtifactStore
from trader_research.governance.orchestration.component_decisions import AuthoringBudget, ComponentDecisionDenied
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
    rows = review.data["reference_cases"]["worked_examples"]
    assert [(row["raw"], row["score"]) for row in rows] == [
        ("0.5", "-0.02"), ("-0.5", "0.02"), ("0", "0"), (None, None), (None, None)]
    assert not service.get_brief(parent, report).ok
    human = decision_service(InMemoryComponentDecisionStore(), store)
    working = human.create(parent)
    ctx = {"human": human, "working_id": working.working_id}
    human.decide(working.working_id, command(ctx, "select_version", definition_ref=child))
    human.decide(working.working_id, command(ctx, "accept_meaning", formal_report_ref=report))
    with pytest.raises(ComponentDecisionDenied, match="Independent implementation checks"):
        human.decide(working.working_id, command(ctx, "authorize_work", budget=AuthoringBudget(max_attempts=1, max_wall_time_seconds=60)))
    assert human.read(working.working_id).authorization_receipt_id is None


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
