"""Methods questions, original proposals and exact human-acceptance boundaries.

Subject: The operator-defined Quantitative Methods specialist model/tool loop.
Level: In-process workflow across actual MCP and deterministic Research services.
Collaborators: Actual SDK registration, component validation/reference cases,
scoped repositories and human decision services; scripted model responses.
Guarantees: Attributed questions, provenance, outcome isolation, exact checked
proposals, independent case pins and no model-generated acceptance.
Non-goals: Real model judgment, market-data readiness, execution or PG durability.
Cohesion rationale: The same actual scoped service fixture proves both the positive path
and authority failures; process interruption is isolated in the recovery module.
"""

import json

import anyio
import pytest

from trader_agents import AgentRole, first_slice_programs
from trader_agents.contracts.methods import (
    MethodsQuestion, MethodsQuestionAnswer, MethodsQuestionContent, MethodsRequest, MethodsRule, MethodsFinal,
)
from trader_agents.mcp.policy import PolicyViolation
from trader_agents.contracts.domain import ToolObservation
from trader_agents.specialists.quantitative_methods import _model_observations, _safe_observation
from tests.trader_agents.support.native_model import native_final
from tests.trader_agents.specialists.support.methods import (
    ask, authoring, call, observed, proposal, result, run, setup,
)


def test_meaning_and_acceptance_reads_remain_visible_without_duplicate_definition():
    """More than three distinct reads retain their evidence while the exact definition appears once."""
    observations = []
    for index, (name, summary) in enumerate([
        ("research_get_component", {"definition": {"definition_id": "exact", "units": "return"}}),
        ("research_get_component_work", {"working": {"meaning_receipt_id": "accepted"}}),
        ("research_get_component_receipt", {"receipt": {"receipt_id": "accepted"}}),
        ("research_validate_component", {"formal_report": {"status": "passed"}}),
        ("research_get_component_brief", {"definition": {"definition_id": "exact", "units": "return"}}),
    ]):
        observations.append(ToolObservation(call_id=f"read-{index}", tool_name=name, command=name,
            agent_owner="quant_methods_agent", side_effect="read_only", ok=True, summary=summary))
    safe = [_safe_observation(item).model_dump(mode="json") for item in observations]
    projected = _model_observations(safe, {item.call_id: item for item in observations})
    assert len(projected) == 5
    assert sum("definition" in item["summary"] for item in projected) == 1
    assert projected[-1]["summary"]["definition"] == {"definition_id": "exact", "units": "return"}
    assert projected[1]["summary"]["working"]["meaning_receipt_id"] == "accepted"
    assert projected[2]["summary"]["receipt"]["receipt_id"] == "accepted"
    assert _model_observations(safe, {}) == safe


def test_failed_meaning_refresh_keeps_prior_definition_and_the_current_failure():
    """A failed read does not silently erase the exact meaning already observed."""
    complete = ToolObservation(call_id="complete", tool_name="research_get_component", command="read",
        agent_owner="quant_methods_agent", side_effect="read_only", ok=True,
        summary={"definition": {"definition_id": "exact", "missing_data_behavior": "abstain"}})
    failed = complete.model_copy(update={"call_id": "failed", "ok": False, "summary": {}})
    safe = [_safe_observation(item).model_dump(mode="json") for item in (complete, failed)]
    projected = _model_observations(safe, {complete.call_id: complete})
    assert projected[0]["summary"]["definition"] == complete.summary["definition"]
    assert projected[1]["ok"] is False


def test_vague_idea_returns_one_attributed_question_without_writing():
    """Missing lookback stays a specific human question and never becomes a default."""
    ctx = setup()
    request = ctx[3]
    question = MethodsQuestionContent(question_id="question-lookback", field_path="parameters.lookback_sessions",
        question="Which completed-session lookback should momentum use?",
        reason="The lookback changes the signal meaning.",
        options=[{"label": "63 sessions", "proposal": "Use 63 completed sessions."}])
    outcome, script = anyio.run(run, ctx, [ask(question.model_dump(mode="json"))])
    assert outcome.status.value == "blocked"
    assert outcome.blockers[0].code == "methods_needs_human"
    actual = MethodsQuestion.model_validate(outcome.blockers[0].details["question"])
    assert actual == MethodsQuestion(**question.model_dump(mode="json"), request_id=request.request_id,
        delegation_id=request.delegation.delegation_id, asked_against_revision=request.working_revision)
    assert ctx[4].calls == [] and len(script.requests) == 1
    program = first_slice_programs().for_role(AgentRole.QUANTITATIVE_METHODS)
    assert script.requests[0].messages[0].content == (
        program.system_instruction_for("methods_turn") + "\n\n" + program.instruction_for("methods_turn"))
    assert "implementation_specification" not in json.dumps([request.public_context for request in script.requests])


@pytest.mark.parametrize("field,value", [("request_id", "foreign-request"),
    ("delegation_id", "foreign-delegation"), ("asked_against_revision", 99)])
def test_model_question_cannot_supply_runtime_attribution(field, value):
    """Provider and runtime schemas reject the removed duplicated attribution fields."""
    from jsonschema import Draft202012Validator
    from pydantic import ValidationError

    question = {"question_id": "question-lookback", "field_path": "parameters.lookback_sessions",
                "question": "Which lookback?", "reason": "The lookback changes meaning."}
    payload = {"question": question}
    schema = Draft202012Validator(MethodsFinal.model_json_schema())
    schema.validate(payload)
    MethodsFinal.model_validate(payload)
    question[field] = value
    assert not schema.is_valid(payload)
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        MethodsFinal.model_validate(payload)


def test_actual_proposal_formal_cases_return_for_human_acceptance():
    """Successful independent mathematics is a reviewable proposal, never implicit acceptance."""
    ctx = setup(working_selected=False)
    request = ctx[3]
    outcome, script = anyio.run(run, ctx, [*authoring(request), result()])
    assert outcome.status.value == "partial", outcome
    assert [item.code for item in outcome.blockers] == ["methods_awaiting_acceptance"]
    assert {ref.artifact_type for ref in outcome.evidence_refs} == {
        "component_definition", "component_formal_report", "component_reference_cases"}
    assert [call[0] for call in ctx[4].calls] == ["research_define_component", "research_validate_component", "research_get_component_brief"]
    assert outcome.budget_used.model_calls == 4 and outcome.budget_used.tool_calls == 3
    assert outcome.budget_used.mutations == 2 and outcome.budget_used.revisions == 1
    assert all(len(json.dumps(request.public_context).encode()) < 96_000 for request in script.requests)
    definition_menu = {
        "research_define_component", "research_browse_component_evidence",
        "research_search_component_evidence", "research_get_component_evidence",
    }
    validation_menu = definition_menu | {"research_validate_component", "research_get_component"}
    brief_menu = validation_menu | {"research_get_component_brief"}
    assert [set(turn.tool_names) - {"MethodsFinal"} for turn in script.requests] == [
        definition_menu, validation_menu, brief_menu, brief_menu,
    ]
    assert script.requests[0].public_context["definition_origin_policy"] == {
        "trader_proposed": {"origin": "trader_proposed", "reference": request.request_id},
        "operator_specified": {}, "free_text_interpretation_is_proposed": True,
        "host_attributed_fields": [],
    }


@pytest.mark.parametrize("admit_reference", [True, False], ids=["pinned-reference", "unknown-reference"])
@pytest.mark.parametrize("rejected", [None, {"horizon_sessions": 0}, {"history_sessions": 4097}])
def test_numerical_provider_binding_retains_mutation_reason_and_returns_worked_cases(admit_reference, rejected):
    """A compact provider call retains its reason and receives independent cases for the selected formula."""
    from trader_research.methodology.numerical_reference import case_validator_digests
    from trader_research.methodology.numerical_review import review_validator_digest

    canonical, catalogue, session, original, transport = setup(working_selected=False)
    request = MethodsRequest.model_validate({
        **original.model_dump(),
        "entry": {"public_event_id": "turn-numerical", "evidence_notes": ["Illustrative close observations."]},
        "interface_contract": {"input_kind": "named_observations", "output_kind": "scalar_score",
                               "numerical_profile": "rational_half_even_12", "validator_sha256": review_validator_digest(),
                               "case_validator_sha256s": case_validator_digests() if admit_reference else ("f" * 64,)},
    })
    compact = {
        "name": "Observed change", "purpose": "Review the change after the close.",
        "history_sessions": 2, "horizon_sessions": 1,
        "parameters": {"observations": {"today": "Current shares", "prior": "Prior shares"},
                       "selected": "change", "variants": [{"key": "change", "label": "Change",
                       "raw": "today / prior - 1", "score": "sign(raw)"}],
                       "examples": [{"label": "Increase", "values": {"today": "3", "prior": "2"}}]},
    }
    actions = authoring(request)
    actions[0] = call("research_define_component", compact)
    if rejected:
        actions.insert(0, call("research_define_component", {**compact, **rejected}))
    outcome, script = anyio.run(run, (canonical, catalogue, session, request, transport), [*actions, result()])
    if not admit_reference:
        assert outcome.status.value == "blocked"
        assert outcome.blockers[0].code == "methods_validator_changed"
        return
    assert outcome.status.value == "partial", outcome
    tool = next(t["function"] for t in script.requests[0].tools if t["function"]["name"] == "research_define_component")
    assert "_trader_mutation_reason" in tool["parameters"]["required"]
    assert "definition" not in tool["parameters"]["properties"]
    brief = transport.results[-1]["data"]["reference_cases"]
    assert brief["provenance"]["method"] == "independent_rational_formula_reference_v1"
    assert "after_cutoff" in brief["required_case_names"]
    assert "missing_prior" in brief["required_case_names"]


@pytest.mark.parametrize("window,example_count", [(2, 2), (31, 10)])
def test_bar_proposal_reaches_methods_validation_through_the_native_tool(window, example_count):
    """The normal Methods tool freezes completed-bar examples and the intended runtime interface."""
    from trader_research.methodology.bar_signal import validator_digest
    from tests.trader_research.experiments.support.component_authoring import bar_context

    canonical, catalogue, session, original, transport = setup(working_selected=False)
    request = MethodsRequest.model_validate({
        **original.model_dump(), "entry": {"public_event_id": "turn-bars"},
        "interface_contract": {"input_kind": "ohlcv_bars", "output_kind": "signal_evaluation",
                               "numerical_profile": "finite_scalar", "validator_sha256": validator_digest()},
    })
    definition = bar_context()["brief"].data["definition"]
    compact = {key: definition[key] for key in ("name", "purpose", "parameters")}
    compact.update(history_sessions=window, horizon_sessions=1, output_units="price")
    if window == 31:
        compact["parameters"] = {"calculation": "Latest close minus preceding close.", "score_comparison": "relative",
            "examples": [{"label": f"history-{i}", "expected": str(i),
                          "bars": [["10", "11", "9", "10", "100"]] * (window - 1)
                            + [[str(10+i)] * 4 + ["100"]]} for i in range(example_count)]}
    actions = authoring(request)
    actions[0] = call("research_define_component", compact)
    outcome, _ = anyio.run(run, (canonical, catalogue, session, request, transport), [*actions, result()])
    assert outcome.status.value == "partial", (outcome.blockers, [(r["ok"], r.get("errors")) for r in transport.results])
    brief = transport.results[-1]["data"]
    assert brief["signal_interface"]["contract"] == "trader.signals.Signal"
    assert brief["reference_cases"]["required_case_names"] == [c["label"] for c in compact["parameters"]["examples"]] + ["insufficient_history"]
    assert brief["definition"]["parameters"]["examples"] == compact["parameters"]["examples"]
    assert len(json.dumps(brief).encode()) <= 24_000


def test_successful_read_exposes_full_definition_before_formal_validation():
    """The envelope's summary field contains complete meaning, not a recovery projection."""
    ctx = setup()
    request = ctx[3]
    actions = authoring(request)
    actions.insert(1, lambda invocation: call("research_get_component", {
        "definition_ref": observed(invocation.public_context, "component_definition")}))
    outcome, script = anyio.run(run, ctx, [*actions, result()])
    assert outcome.status.value == "partial", outcome
    observation = script.requests[2].public_context["observations"][-1]
    assert observation["tool_name"] == "research_get_component"
    assert observation["summary"]["definition"] == ctx[4].results[0]["data"]["definition"]
    assert "definition_summary" not in observation["summary"]
    assert [item[0] for item in ctx[4].calls] == ["research_define_component", "research_get_component",
        "research_validate_component", "research_get_component_brief"]


def test_ready_requires_actual_current_meaning_receipt_for_exact_brief():
    """A real scoped acceptance receipt permits the checked brief, without granting authoring."""
    ctx = setup(accepted=True)
    canonical, _, _, request, _ = ctx
    actions = [call("research_get_component_work"),
        call("research_get_component_receipt", {"receipt_id": request.authority.meaning_receipt_id}),
        call("research_get_component_brief", {"definition_ref": canonical["definition"].to_dict(),
            "formal_report_ref": canonical["formal"].to_dict()}), result(status="ready")]
    outcome, script = anyio.run(run, ctx, actions)
    assert outcome.status.value == "ready", outcome
    assert not outcome.blockers and outcome.budget_used.mutations == 0
    assert {"research_get_component_work", "research_get_component_receipt"} <= set(script.requests[0].tool_names)
    assert [item[0] for item in ctx[4].calls[:2]] == [
        "research_get_component_work", "research_get_component_receipt",
    ]
    assert canonical["human"].read(canonical["working_id"]).authorization_receipt_id is None


@pytest.mark.parametrize(("tool", "arguments"), [
    ("research_get_component_work", {}),
    ("research_get_component_receipt", {"receipt_id": "unselected-receipt"}),
])
def test_model_cannot_forge_working_read_without_a_selected_record(tool, arguments):
    """A hidden working-record read fails before dispatch even when the model returns it."""
    ctx = setup(working_selected=False)
    # Repeat the denied choice on the single structural correction. Neither call may dispatch.
    denied = call(tool, arguments)
    outcome, script = anyio.run(run, ctx, [denied, denied])
    assert tool not in script.requests[0].tool_names
    assert outcome.blockers[0].code == "model_contract_invalid"
    assert outcome.budget_used.tool_calls == 0 and not ctx[4].calls


def test_offered_definition_read_still_requires_an_exact_admitted_reference():
    """An available tool cannot read a spoofed digest for a real selected definition."""
    ctx = setup(accepted=True)
    forged = ctx[0]["definition"].to_dict()
    forged["metadata"] = {"payload_sha256": "f" * 64}
    tool = "research_get_component"
    outcome, script = anyio.run(run, ctx, [call(tool, {"definition_ref": forged})])
    assert tool in script.requests[0].tool_names
    assert outcome.blockers[0].code == "methods_resource_not_admitted"
    assert outcome.budget_used.tool_calls == 0 and not ctx[4].calls


def test_model_cannot_promote_unaccepted_proposal_to_ready():
    """A ready assertion is blocked even after genuine independent formal success."""
    ctx = setup()
    request = ctx[3]
    outcome, _ = anyio.run(run, ctx, [*authoring(request), result(status="ready")])
    assert outcome.status.value == "blocked" and outcome.blockers[0].code == "methods_acceptance_required"
    assert len(outcome.evidence_refs) == 3


@pytest.mark.parametrize("origin,code", [("source_supported", "model_contract_invalid"),
    ("operator_specified", "methods_fabricated_operator_rule")])
def test_fabricated_provenance_is_rejected_before_semantic_write(origin, code):
    """Original-rule authoring cannot invent an operator instruction or source badge."""
    ctx = setup()
    request = ctx[3]
    definition = proposal(request)
    definition["field_origins"]["parameters"] = {"origin": origin, "reference": "invented"}
    outcome, _ = anyio.run(run, ctx, [call("research_define_component", {"definition": definition})])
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
    outcome, script = anyio.run(run, ctx, [call("research_define_component", {"definition": definition})])
    assert outcome.blockers[0].code == "methods_known_rule_changed" and not ctx[4].calls
    assert script.requests[0].public_context["definition_origin_policy"]["operator_specified"] == {
        "parameters.lookback_sessions": {
            "value": 63, "origin": "operator_specified", "reference": "answer-lookback"}}


@pytest.mark.parametrize("name", ["research_get_conversation_history", "research_get_component_attempt",
    "research_search_implementations", "coding_create_workspace"])
def test_outcome_conversation_and_code_tools_are_not_methods_capabilities(name):
    """Methods cannot use ambient conversation, implementation or execution history to tune meaning."""
    ctx = setup()
    # Repeat the denied choice on the single structural correction. Neither call may dispatch.
    denied = call(name)
    outcome, _ = anyio.run(run, ctx, [denied, denied])
    assert outcome.blockers[0].code == "model_contract_invalid" and not ctx[4].calls
    async def direct():
        response = await ctx[4].server.call_tool(name, {})
        assert not response.structuredContent["ok"]
        assert response.structuredContent["errors"][0]["code"] == "authoring_access_denied"
    if name in {"research_get_conversation_history", "research_get_component_attempt"}:
        anyio.run(direct)


def test_changed_request_revision_stops_before_any_tool_effect():
    """An attributed model action for another working revision is not repaired into authority."""
    ctx = setup()
    action = native_final("MethodsFinal", {"conclusion": {"status": "partial"}, "working_revision": 99})
    outcome, _ = anyio.run(run, ctx, [action])
    assert outcome.blockers[0].code == "model_contract_invalid" and not ctx[4].calls


def test_host_revocation_after_model_reply_prevents_dispatch():
    """Current host authority is rechecked after thinking and before retaining meaning."""
    ctx = setup()
    checks = []
    async def guard(_):
        checks.append(1)
        if len(checks) >= 3:
            raise PolicyViolation("methods_cancelled", "The actual current turn was cancelled.")
    async def exercise():
        return await run(ctx, [call("research_define_component", {"definition": proposal(ctx[3])})], guard=guard)
    outcome, _ = anyio.run(exercise)
    assert outcome.blockers[0].code == "methods_cancelled" and not ctx[4].calls


def test_changed_validator_blocks_with_actual_committed_refs_preserved():
    """A formal effect remains visible when its validator differs from the invocation pin."""
    base = setup()
    payload = base[3].model_dump(mode="json")
    assert "case_validator_sha256s" not in payload["interface_contract"]
    payload["interface_contract"]["validator_sha256"] = "f" * 64
    request = MethodsRequest.model_validate(payload)
    ctx = (*base[:3], request, base[4])
    outcome, _ = anyio.run(run, ctx, authoring(request)[:2])
    assert outcome.blockers[0].code == "methods_validator_changed"
    assert len(outcome.evidence_refs) == 3 and len(ctx[4].calls) == 2


def test_read_only_request_cannot_author_definition():
    """A read-only semantic discussion carries no implicit proposal persistence grant."""
    ctx = setup(definition_work=False)
    # Repeat the denied choice on the single structural correction. Neither call may dispatch.
    denied = call("research_define_component", {"definition": proposal(ctx[3])})
    outcome, script = anyio.run(run, ctx, [denied, denied])
    assert "research_define_component" not in script.requests[0].tool_names
    assert outcome.blockers[0].code == "model_contract_invalid" and not ctx[4].calls


def test_question_answer_cannot_postdate_its_request():
    """A request may use an attributed answer from its own or an earlier revision."""
    request = setup()[3]
    answer = MethodsQuestionAnswer(question_id="question-lookback", field_path="parameters.lookback_sessions",
        asked_against_revision=0, answer_event_id="answer-lookback", resulting_revision=1, answer="63 sessions")
    with pytest.raises(ValueError, match="precede or match this request"):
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
    outcome, script = anyio.run(run, ctx, [*authoring(request, **changes), result()])
    assert outcome.status.value == "partial", outcome
    assert outcome.blockers[0].code == "methods_awaiting_acceptance"
    brief = next(item for item in ctx[4].results if item["command"] == "research_get_component_brief")
    assert brief["data"]["definition"]["kind"] == kind
    assert brief["data"]["reference_cases"]["required_case_names"]
    assert canonical["human"].read(canonical["working_id"]).meaning_receipt_id is None
    assert all(
        "backtest" not in {ref["artifact_type"] for ref in request.public_context["evidence_refs"]}
        for request in script.requests
    )


def test_old_acceptance_does_not_hide_successor_awaiting_acceptance():
    """A valid old receipt cannot make a different proposed rule appear already accepted."""
    ctx = setup(accepted=True)
    request = ctx[3]
    actions = [call("research_get_component_work"),
        call("research_get_component_receipt", {"receipt_id": request.authority.meaning_receipt_id}),
        *authoring(request, name="A distinct unaccepted proposal"), result()]
    outcome, _ = anyio.run(run, ctx, actions)
    assert outcome.status.value == "partial", outcome
    assert outcome.blockers[0].code == "methods_awaiting_acceptance"


def test_sourced_entry_returns_named_capability_blocker_before_model():
    """The removed dossier entry is rejected instead of retaining a second authoring route."""
    ctx = setup()
    payload = ctx[3].model_dump(mode="json")
    # Explicit negative input: valid evidence envelopes cannot constitute a
    # passed source dossier when this host admits no dossier resolver at all.
    from tests.trader_agents.specialists.support.methods import evidence
    pin = evidence(ctx[0]["definition"].to_dict()).model_dump(mode="json")
    payload["entry"] = {"kind": "sourced", "dossier_ref": pin, "validator_ref": pin, "claim_refs": [pin]}
    with pytest.raises(ValueError):
        MethodsRequest.model_validate(payload)
    assert not ctx[4].calls
