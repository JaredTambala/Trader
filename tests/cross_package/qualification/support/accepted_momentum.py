"""Accepted human inputs for the historic momentum study and current bar-signal qualifications."""

import json

from trader_research.foundation import ArtifactReference
from trader_research.governance import AuthoringBudget, ComponentDecisionCommand, ConversationContext, PublicIntent, TurnCommand
from trader_research.methodology import ComponentServices
from tests.cross_package.qualification.support.paired_authoring_campaign import BRIEF, CLOSE_CHANGE_BRIEF
from tests.trader_research.experiments.support.component_authoring import FIXTURES, bar_payload
from tests.trader_research.methodology.component_fixtures import definition_payload


def accepted_momentum_turn(conversations, human, artifacts, *, owner, scope):
    """Seed the accepted 63-session semantics, independent oracle and one human work grant."""
    payload = definition_payload(name="momentum")
    payload["parameters"] = {"lookback_sessions": 63, "negate": False}
    payload["input_contract"]["history_sessions"] = 64
    definition, formal, brief = _review(artifacts, owner, scope, payload)
    oracle_path = FIXTURES / "component_reference_v1.json"
    oracle = json.loads(oracle_path.read_text())["components"]["momentum"]["reference_cases"]
    assert brief.data["reference_cases"]["cases"] == oracle["cases"]
    assert brief.data["reference_cases"]["rejections"] == oracle["rejections"]
    state, working_id = _grant_turn(conversations, human, definition, formal, brief, BRIEF)
    return state, working_id, oracle_path, brief


def accepted_bar_turn(conversations, human, artifacts, *, owner, scope):
    """Accept the current two-close rule and fund one independent implementation check."""
    definition, formal, brief = _review(artifacts, owner, scope, bar_payload())
    state, working_id = _grant_turn(conversations, human, definition, formal, brief, CLOSE_CHANGE_BRIEF)
    return state, working_id, brief


def _review(artifacts, owner, scope, payload):
    methods = ComponentServices(artifacts, requested_by=owner, scope_id=scope, actor="quantitative_methods")
    proposed = methods.define(payload)
    assert proposed.ok, proposed.errors
    definition = ArtifactReference(**proposed.artifacts["definition"])
    validated = methods.validate(definition)
    assert validated.ok, validated.errors
    formal = ArtifactReference(**validated.artifacts["formal_report"])
    brief = methods.get_brief(definition, formal)
    return definition, formal, brief


def _grant_turn(conversations, human, definition, formal, brief, text):
    case_set = ArtifactReference(**brief.artifacts["reference_cases"])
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
        operation_key="implement", expected_revision=0, intent=PublicIntent.PROPOSE, text=text,
        context=ConversationContext(selected_ref=definition, evidence_refs=(definition, formal, case_set)),
    ))
    return state, working.working_id
