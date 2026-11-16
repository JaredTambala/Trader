"""Methods questions, original proposals and exact human-acceptance boundaries.

Subject: The operator-defined Quantitative Methods specialist model/tool loop.
Level: In-process workflow across actual MCP and deterministic Research services.
Collaborators: Actual SDK registration, component validation/reference cases,
scoped repositories and human decision services; scripted model responses.
Guarantees: Attributed questions, provenance, outcome isolation, exact checked
proposals, independent case pins and no model-generated acceptance.
Non-goals: Real model judgment, market-data readiness, execution or PG durability.
Cohesion: The same actual scoped service fixture proves both the positive path
and authority failures; process interruption is isolated in the recovery module.
"""

import json

import anyio
import pytest

from trader_agents.contracts.methods import (
    MethodsQuestion, MethodsQuestionAnswer, MethodsQuestionContent, MethodsRequest, MethodsRule, MethodsTurn,
)
from trader_agents.mcp.policy import PolicyViolation
from tests.trader_agents.specialists.support.methods import (
    authoring, call, observed, proposal, result, run, setup, turn,
)


def test_vague_idea_returns_one_attributed_question_without_writing():
    """Missing lookback stays a specific human question and never becomes a default."""
    ctx = setup()
    request = ctx[3]
    question = MethodsQuestionContent(question_id="question-lookback", field_path="parameters.lookback_sessions",
        question="Which completed-session lookback should momentum use?",
        reason="The lookback changes the signal meaning.",
        options=[{"label": "63 sessions", "proposal": "Use 63 completed sessions."}])
    outcome, script = anyio.run(run, ctx, [turn(request, "ask_question", question=question.model_dump(mode="json"))])
    assert outcome.status.value == "blocked"
    assert outcome.blockers[0].code == "methods_needs_human"
    actual = MethodsQuestion.model_validate(outcome.blockers[0].details["question"])
    assert actual == MethodsQuestion(**question.model_dump(mode="json"), request_id=request.request_id,
        delegation_id=request.delegation.delegation_id, asked_against_revision=request.working_revision)
    assert ctx[4].calls == [] and len(script.requests) == 1
    assert "implementation_specification" not in json.dumps(script.contexts)


@pytest.mark.parametrize("field,value", [("request_id", "foreign-request"),
    ("delegation_id", "foreign-delegation"), ("asked_against_revision", 99)])
def test_model_question_cannot_supply_runtime_attribution(field, value):
    """Provider and runtime schemas reject the removed duplicated attribution fields."""
    from jsonschema import Draft202012Validator
    from pydantic import ValidationError

    request = setup()[3]
    question = {"question_id": "question-lookback", "field_path": "parameters.lookback_sessions",
                "question": "Which lookback?", "reason": "The lookback changes meaning."}
    payload = turn(request, "ask_question", question=question)
    schema = Draft202012Validator(MethodsTurn.model_json_schema())
    schema.validate(payload)
    MethodsTurn.model_validate(payload)
    question[field] = value
    assert not schema.is_valid(payload)
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        MethodsTurn.model_validate(payload)


def test_actual_proposal_formal_cases_return_for_human_acceptance():
    """Successful independent mathematics is a reviewable proposal, never implicit acceptance."""
    ctx = setup()
    request = ctx[3]
    outcome, script = anyio.run(run, ctx, [*authoring(request), result(request)])
    assert outcome.status.value == "partial", outcome
    assert [item.code for item in outcome.blockers] == ["methods_awaiting_acceptance"]
    assert {ref.artifact_type for ref in outcome.evidence_refs} == {
        "component_definition", "component_formal_report", "component_reference_cases"}
    assert [call[0] for call in ctx[4].calls] == ["research_define_component", "research_validate_component", "research_get_component_brief"]
    assert outcome.budget_used.model_calls == 4 and outcome.budget_used.tool_calls == 3
    assert outcome.budget_used.mutations == 2 and outcome.budget_used.revisions == 1
    assert all(len(json.dumps(context).encode()) < 96_000 for context in script.contexts)
    assert {tool["name"] for tool in script.contexts[0]["available_tools"]} == {
        "research_define_component", "research_validate_component", "research_get_component",
        "research_get_component_brief", "research_get_component_work", "research_get_component_receipt"}
    assert script.contexts[0]["definition_origin_policy"] == {
        "trader_proposed": {"origin": "trader_proposed", "reference": request.request_id},
        "operator_specified": {}, "free_text_interpretation_is_proposed": True,
        "source_supported_available": False,
    }


def test_successful_read_exposes_full_definition_before_formal_validation():
    """The envelope's summary field contains complete meaning, not a recovery projection."""
    ctx = setup()
    request = ctx[3]
    actions = authoring(request)
    actions.insert(1, lambda public: call(request, "research_get_component", {
        "definition_ref": observed(public, "component_definition")}))
    outcome, script = anyio.run(run, ctx, [*actions, result(request)])
    assert outcome.status.value == "partial", outcome
    observation = script.contexts[2]["observations"][-1]
    assert observation["tool_name"] == "research_get_component"
    assert observation["summary"]["definition"] == ctx[4].results[0]["data"]["definition"]
    assert "definition_summary" not in observation["summary"]
    assert "summary.definition is complete canonical content" in script.requests[2].messages[1].content
    assert [item[0] for item in ctx[4].calls] == ["research_define_component", "research_get_component",
        "research_validate_component", "research_get_component_brief"]


def test_ready_requires_actual_current_meaning_receipt_for_exact_brief():
    """A real scoped acceptance receipt permits the checked brief, without granting authoring."""
    ctx = setup(accepted=True)
    canonical, _, _, request, _ = ctx
    actions = [call(request, "research_get_component_work"),
        call(request, "research_get_component_receipt", {"receipt_id": request.authority.meaning_receipt_id}),
        call(request, "research_get_component_brief", {"definition_ref": canonical["definition"].to_dict(),
            "formal_report_ref": canonical["formal"].to_dict()}), result(request, status="ready")]
    outcome, _ = anyio.run(run, ctx, actions)
    assert outcome.status.value == "ready", outcome
    assert not outcome.blockers and outcome.budget_used.mutations == 0
    assert canonical["human"].read(canonical["working_id"]).authorization_receipt_id is None


def test_model_cannot_promote_unaccepted_proposal_to_ready():
    """A ready assertion is blocked even after genuine independent formal success."""
    ctx = setup()
    request = ctx[3]
    outcome, _ = anyio.run(run, ctx, [*authoring(request), result(request, status="ready")])
    assert outcome.status.value == "blocked" and outcome.blockers[0].code == "methods_acceptance_required"
    assert len(outcome.evidence_refs) == 3


@pytest.mark.parametrize("origin,code", [("source_supported", "methods_source_gap"),
    ("operator_specified", "methods_fabricated_operator_rule")])
def test_fabricated_provenance_is_rejected_before_semantic_write(origin, code):
    """Original-rule authoring cannot invent an operator instruction or source badge."""
    ctx = setup()
    request = ctx[3]
    definition = proposal(request)
    definition["field_origins"]["parameters"] = {"origin": origin, "reference": "invented"}
    outcome, _ = anyio.run(run, ctx, [turn(request, "propose_definition", definition=definition)])
    assert outcome.blockers[0].code == code and not ctx[4].calls


def test_attributed_known_rule_cannot_be_changed_by_proposal():
    """A model cannot replace an explicit 63-session rule with its preferred 21-session rule."""
    base = setup()
    request = base[3]
    payload = request.model_dump(mode="json")
    payload["entry"]["known_rules"] = [MethodsRule(field_path="parameters.lookback_sessions", value=63,
        origin="operator_specified", public_event_id="answer-lookback").model_dump(mode="json")]
    payload["entry"]["unresolved_fields"] = []
    request = MethodsRequest.model_validate(payload)
    ctx = (*base[:3], request, base[4])
    definition = proposal(request, parameters={"lookback_sessions": 21, "negate": False})
    outcome, script = anyio.run(run, ctx, [turn(request, "propose_definition", definition=definition)])
    assert outcome.blockers[0].code == "methods_known_rule_changed" and not ctx[4].calls
    assert script.contexts[0]["definition_origin_policy"]["operator_specified"] == {
        "parameters.lookback_sessions": {
            "value": 63, "origin": "operator_specified", "reference": "answer-lookback"}}


@pytest.mark.parametrize("name", ["research_get_conversation_history", "research_get_component_attempt",
    "research_search_implementations", "coding_create_workspace"])
def test_outcome_conversation_and_code_tools_are_not_methods_capabilities(name):
    """Methods cannot use ambient conversation, implementation or execution history to tune meaning."""
    ctx = setup()
    outcome, _ = anyio.run(run, ctx, [call(ctx[3], name)])
    assert outcome.blockers[0].code == "tool_not_allowed" and not ctx[4].calls
    async def direct():
        response = await ctx[4].server.call_tool(name, {})
        assert not response.structuredContent["ok"]
        assert response.structuredContent["errors"][0]["code"] == "authoring_access_denied"
    if name in {"research_get_conversation_history", "research_get_component_attempt"}:
        anyio.run(direct)


def test_changed_request_revision_stops_before_any_tool_effect():
    """An attributed model action for another working revision is not repaired into authority."""
    ctx = setup()
    action = turn(ctx[3], "propose_definition", definition=proposal(ctx[3]))
    action["working_revision"] += 1
    outcome, _ = anyio.run(run, ctx, [action])
    assert outcome.blockers[0].code == "methods_stale_turn" and not ctx[4].calls


def test_host_revocation_after_model_reply_prevents_dispatch():
    """Current host authority is rechecked after thinking and before retaining meaning."""
    ctx = setup()
    checks = []
    async def guard(_):
        checks.append(1)
        if len(checks) >= 3:
            raise PolicyViolation("methods_cancelled", "The actual current turn was cancelled.")
    async def exercise():
        return await run(ctx, [turn(ctx[3], "propose_definition", definition=proposal(ctx[3]))], guard=guard)
    outcome, _ = anyio.run(exercise)
    assert outcome.blockers[0].code == "methods_cancelled" and not ctx[4].calls


def test_changed_validator_blocks_with_actual_committed_refs_preserved():
    """A formal effect remains visible when its validator differs from the invocation pin."""
    base = setup()
    payload = base[3].model_dump(mode="json")
    payload["interface_contract"]["validator_sha256"] = "f" * 64
    request = MethodsRequest.model_validate(payload)
    ctx = (*base[:3], request, base[4])
    outcome, _ = anyio.run(run, ctx, authoring(request)[:2])
    assert outcome.blockers[0].code == "methods_validator_changed"
    assert len(outcome.evidence_refs) == 3 and len(ctx[4].calls) == 2


def test_read_only_request_cannot_author_definition():
    """A read-only semantic discussion carries no implicit proposal persistence grant."""
    ctx = setup(definition_work=False)
    outcome, _ = anyio.run(run, ctx, [turn(ctx[3], "propose_definition", definition=proposal(ctx[3]))])
    assert outcome.blockers[0].code == "methods_definition_authority_required" and not ctx[4].calls


def test_question_answer_requires_exact_successor_revision():
    """Human text becomes a scoped answer only when question and successor identities are explicit."""
    request = setup()[3]
    answer = MethodsQuestionAnswer(question_id="question-lookback", field_path="parameters.lookback_sessions",
        asked_against_revision=0, answer_event_id="answer-lookback", resulting_revision=1, answer="63 sessions")
    with pytest.raises(ValueError, match="exact successor"):
        MethodsRequest.model_validate({**request.model_dump(mode="json"), "question_answers": [answer.model_dump(mode="json")]})
    successor = MethodsRequest.model_validate({**request.model_dump(mode="json"), "working_revision": 1,
        "question_answers": [answer.model_dump(mode="json")]})
    assert successor.request_id != request.request_id


@pytest.mark.parametrize("kind", ["composite", "allocation"])
def test_original_composite_and_allocator_use_independent_actual_formal_cases(kind):
    """Draft momentum/reversal can be proposed together; allocation receives its own exact meaning."""
    from tests.trader_agents.specialists.support.methods import evidence
    from tests.trader_research.methodology.component_fixtures import definition_payload
    ctx = setup()
    canonical, _, _, original, _ = ctx
    payload = original.model_dump(mode="json")
    payload["component_kind"] = kind
    payload["interface_contract"].update(input_kind="signed_score_snapshot",
        output_kind="target_weights" if kind == "allocation" else "signed_score_snapshot")
    payload["entry"]["unresolved_fields"] = ["parameters.cap" if kind == "allocation" else "parameters.weights"]
    changes = {}
    if kind == "composite":
        reversal = definition_payload(name="Reversal", parameters={"lookback_sessions": 5, "negate": True})
        reversal["input_contract"]["history_sessions"] = 6
        retained = canonical["methods"].define(reversal)
        assert retained.ok
        children = [canonical["definition"].to_dict(), retained.artifacts["definition"]]
        payload["entry"]["ingredient_refs"] = [evidence(ref).model_dump(mode="json") for ref in children]
        changes = {"kind": "composite", "name": "Momentum and reversal", "operation": "weighted_score_sum",
            "parameters": {"weights": ["0.6", "0.4"]}, "children": children,
            "output_contract": {"kind": "signed_score_snapshot", "units": "dimensionless"}}
    request = MethodsRequest.model_validate(payload)
    ctx = (*ctx[:3], request, ctx[4])
    outcome, script = anyio.run(run, ctx, [*authoring(request, **changes), result(request)])
    assert outcome.status.value == "partial", outcome
    assert outcome.blockers[0].code == "methods_awaiting_acceptance"
    brief = next(item for item in ctx[4].results if item["command"] == "research_get_component_brief")
    assert brief["data"]["definition"]["kind"] == kind
    assert brief["data"]["reference_cases"]["required_case_names"]
    assert canonical["human"].read(canonical["working_id"]).meaning_receipt_id is None
    assert all("backtest" not in {ref["artifact_type"] for ref in public["evidence_refs"]} for public in script.contexts)


def test_old_acceptance_does_not_hide_successor_awaiting_acceptance():
    """A valid old receipt cannot make a different proposed rule appear already accepted."""
    ctx = setup(accepted=True)
    request = ctx[3]
    actions = [call(request, "research_get_component_work"),
        call(request, "research_get_component_receipt", {"receipt_id": request.authority.meaning_receipt_id}),
        *authoring(request, name="A distinct unaccepted proposal"), result(request)]
    outcome, _ = anyio.run(run, ctx, actions)
    assert outcome.status.value == "partial", outcome
    assert outcome.blockers[0].code == "methods_awaiting_acceptance"


def test_sourced_entry_returns_named_capability_blocker_before_model():
    """An unavailable passed-dossier resolver is never replaced by operator-rule defaults."""
    ctx = setup()
    payload = ctx[3].model_dump(mode="json")
    # Explicit negative input: valid evidence envelopes cannot constitute a
    # passed source dossier when this host admits no dossier resolver at all.
    from tests.trader_agents.specialists.support.methods import evidence
    pin = evidence(ctx[0]["definition"].to_dict()).model_dump(mode="json")
    payload["entry"] = {"kind": "sourced", "dossier_ref": pin, "validator_ref": pin, "claim_refs": [pin]}
    request = MethodsRequest.model_validate(payload)
    outcome, script = anyio.run(run, (*ctx[:3], request, ctx[4]), [])
    assert outcome.blockers[0].code == "methods_source_capability_unavailable"
    assert not ctx[4].calls and not script.requests
