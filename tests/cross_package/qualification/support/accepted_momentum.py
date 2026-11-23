"""Accepted human inputs shared by the offline and model-authored momentum qualifications."""

import json

from trader_research.foundation import ArtifactReference
from trader_research.governance import AuthoringBudget, ComponentDecisionCommand, ConversationContext, PublicIntent, TurnCommand
from trader_research.methodology import ComponentServices
from tests.cross_package.qualification.support.paired_authoring_campaign import BRIEF
from tests.trader_research.experiments.support.component_authoring import FIXTURES
from tests.trader_research.methodology.component_fixtures import definition_payload


def accepted_momentum_turn(conversations, human, artifacts, *, owner, scope):
    """Seed the accepted 63-session semantics, independent oracle and one human work grant."""
    methods = ComponentServices(artifacts, requested_by=owner, scope_id=scope, actor="quantitative_methods")
    payload = definition_payload(name="momentum")
    payload["parameters"] = {"lookback_sessions": 63, "negate": False}
    payload["input_contract"]["history_sessions"] = 64
    proposed = methods.define(payload)
    assert proposed.ok, proposed.errors
    definition = ArtifactReference(**proposed.artifacts["definition"])
    validated = methods.validate(definition)
    assert validated.ok, validated.errors
    formal = ArtifactReference(**validated.artifacts["formal_report"])
    brief = methods.get_brief(definition, formal)
    case_set = ArtifactReference(**brief.artifacts["reference_cases"])
    oracle_path = FIXTURES / "component_reference_v1.json"
    oracle = json.loads(oracle_path.read_text())["components"]["momentum"]["reference_cases"]
    assert brief.data["reference_cases"]["cases"] == oracle["cases"]
    assert brief.data["reference_cases"]["rejections"] == oracle["rejections"]
    working = human.create(definition)
    for operation, action in (("meaning", "accept_meaning"), ("work", "authorize_work")):
        revision = human.read(working.working_id).revision
        human.decide(working.working_id, ComponentDecisionCommand(
            operation_key=operation, action=action, expected_revision=revision, definition_ref=definition,
            rationale="Explicit synthetic offline qualification operator approval, limited to checking one fixture.",
            formal_report_ref=formal if action == "accept_meaning" else None,
            budget=AuthoringBudget(max_attempts=1, max_wall_time_seconds=300) if action == "authorize_work" else None,
        ))
    state, _ = conversations.start(TurnCommand(
        operation_key="implement", expected_revision=0, intent=PublicIntent.PROPOSE, text=BRIEF,
        context=ConversationContext(selected_ref=definition, evidence_refs=(definition, formal, case_set)),
    ))
    return state, working.working_id, oracle_path, brief
