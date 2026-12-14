"""Check the actual Console Supervisor delegation request sent by the pinned SDK.

Subject: Native component-authoring contract across the Console and OpenRouter SDK.
Level: Application composition integration on the guarded development database.
Collaborators: Actual Console worker, PostgreSQL savers/services, MCP SDK, and
    provider adapters. HTTPX intercepts every provider response.
Guarantees: The Supervisor exposes the full public delegation choice,
    excludes live graph runtime, and validates an exact native handoff.
    A malformed choice may consume one fresh physical request before an
    attributed answer can produce independently validated formal evidence.
Cohesion: Both scenarios exercise the same Console and provider wire boundary.
Non-goals: Hosted model judgment, live inference, and managed source admission.
"""

import asyncio
import json
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator
import pytest

from trader_agents import development_model_profiles, first_slice_programs
from trader_agents.application.authoring_binding import BoundAuthoringExecution
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_agents.coordination import authoring as authoring_module
from trader_agents.model_runtime.profiles import HY4_FLASH_EVALUATION_MODEL_PROFILE_ID
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.events import AgentEventName, RecordingObservabilityEventSink
from trader_console_api.conversation_runtime import open_conversation_runtime
from trader_console_api.conversation_worker_entrypoint import provision
from trader_research.foundation import ArtifactReference
from trader_research.governance import AttemptStatus, ConversationContext, PublicIntent, TurnCommand
from trader_research.methodology import ComponentServices
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.component_model_campaign import BUDGET, IDEA
from tests.trader_agents.application_runtime.support.conversation import ask_operator, delegate, proposal_sequence, question
from tests.trader_agents.support.native_model import native_final, native_tool_call
from tests.trader_console_api.application.test_conversation_runtime_postgres import OWNER, SCOPE, authoring_host as authoring_host
from tests.trader_research.methodology.component_fixtures import definition_payload

pytestmark = pytest.mark.postgres

_SOURCE_READS = {
    "research_browse_component_evidence", "research_search_component_evidence", "research_get_component_evidence",
}


def _wire_context(wire):
    """Inspect the public JSON and its paired tool result as the model sees them."""
    messages = wire["messages"]
    context = json.loads(messages[1]["content"])
    for message in messages[2:]:
        if message["role"] == "tool":
            context["observations"].append(json.loads(message["content"]))
    return context


@pytest.mark.parametrize(("read_tool", "failure_code"), [
    (None, None),
    (None, "authoring_delegation_task_invalid"),
    ("research_get_conversation", None),
    ("research_get_component_work", None),
    (None, "authoring_delegation_semantic_fields_invalid"),
    (None, "authoring_delegation_grant_invalid"),
    (None, "authoring_delegation_choice_invalid"),
], ids=["delegation", "invalid-task", "conversation-read-then-delegation", "selected-work-read-then-delegation", "invalid-field-path", "invalid-host-grant", "wrong-child"])
def test_console_supervisor_delegation_wire_has_full_choice_and_no_runtime(
    authoring_host, monkeypatch, read_tool, failure_code,
):
    """The real adapter advertises the choice and only a complete tool call enters Methods."""
    host, artifacts = authoring_host
    profiles = development_model_profiles()
    profile = profiles.get(HY4_FLASH_EVALUATION_MODEL_PROFILE_ID)
    programs = first_slice_programs(model_profile_id=profile.profile_id)
    policy = AuthoringHostPolicy(
        model_profile_id=profile.profile_id, validator_sha256=component_validator_digest(),
        python_quality_guide=Path("src/trader_research/coding/component_authoring.md").read_text(), budget=BUDGET,
    )
    selected_work = read_tool == "research_get_component_work"
    context_pin = ConversationContext()
    if selected_work:
        methods = ComponentServices(artifacts, requested_by=OWNER, scope_id=SCOPE, actor="quant_methods_agent")
        definition = ArtifactReference(**methods.define(definition_payload()).artifacts["definition"])
        formal = ArtifactReference(**methods.validate(definition).artifacts["formal_report"])
        host.decisions.create(definition)
        context_pin = ConversationContext(selected_ref=definition, evidence_refs=(formal,))
    calls = []
    sink = RecordingObservabilityEventSink()
    private_detail = "private-diagnostic-value"
    if failure_code == "authoring_delegation_grant_invalid":
        def invalid_grant(**_kwargs):
            raise ValueError(private_detail)
        monkeypatch.setattr(authoring_module, "build_delegation", invalid_grant)
    malformed_task = failure_code == "authoring_delegation_task_invalid"
    scripts = (delegate, question, ask_operator)
    if read_tool:
        def read_context(_):
            return native_tool_call(read_tool, {}, call_id="read-context")

        scripts = (delegate, read_context, question, ask_operator) if selected_work else (read_context, *scripts)

    transport_failures = []

    def reply(request):
        try:
            return checked_reply(request)
        except Exception as exc:
            transport_failures.append(repr(exc))
            raise

    def checked_reply(request):
        assert request.url.host == "openrouter.ai"
        wire = json.loads(request.content)
        calls.append(wire)
        context = _wire_context(wire)
        selected = scripts[len(calls) - 1](context).tool_calls[0]
        assert wire["tool_choice"] == "auto"
        assert "response_format" not in wire
        if context.get("purpose") == "component_authoring" and "turn" in context:
            offered = {tool["function"]["name"] for tool in wire["tools"]}
            assert offered & authoring_module.AUTHORING_READ_TOOLS == {
                "research_get_conversation", "research_get_conversation_history",
            }
            assert offered.isdisjoint(_SOURCE_READS | {
                "research_get_component", "research_get_component_brief", "research_get_component_work",
            })
        fields = selected["args"]
        function = next(tool["function"] for tool in wire["tools"] if tool["function"]["name"] == selected["name"])
        schema = function["parameters"]
        assert Draft202012Validator(schema).is_valid(fields)
        if selected["name"] == "MethodsFinal":
            offered = {tool["function"]["name"] for tool in wire["tools"]}
            if selected_work:
                assert offered - {"MethodsFinal"} == _SOURCE_READS | {
                    "research_get_component", "research_get_component_work", "research_get_component_receipt",
                    "research_get_component_brief",
                }
            else:
                assert offered == {"MethodsFinal"} | _SOURCE_READS
            validator = Draft202012Validator(schema)
            assert "oneOf" not in schema
            assert validator.is_valid({})  # Cross-field validity is enforced by MethodsFinal.
            from trader_agents.contracts.methods import MethodsFinal
            with pytest.raises(ValueError):
                MethodsFinal.model_validate({})
            assert validator.is_valid({**fields, "conclusion": {"status": "partial"}})
            with pytest.raises(ValueError):
                MethodsFinal.model_validate({**fields, "conclusion": {"status": "partial"}})
            assert validator.is_valid({**fields, "conclusion": None})
            assert not validator.is_valid({"question": {**fields["question"], "delegation_id": "invented"}})
            field_path = schema["properties"]["question"]["anyOf"][0]["properties"]["field_path"]
            assert "parameters.lookback_sessions" in field_path["description"]
        if selected["name"] == "task":
            assert schema["required"] == ["task"] and schema["properties"]["task"]["type"] == "object"
            methods = next(branch for branch in schema["properties"]["task"]["oneOf"]
                          if branch["properties"]["role"]["const"] == "quant_methods_agent")
            assert {"task_id", "role", "question", "required_evidence", "expected_information_gain", "component_kind"} == set(methods["required"])
            assert methods["properties"]["question"]["maxLength"] == 800
            assert "complete human request" in methods["properties"]["question"]["description"]
            engineering = next(branch for branch in schema["properties"]["task"]["oneOf"]
                               if branch["properties"]["role"]["const"] == "strategy_engineering")
            assert "work_kind" in engineering["required"]
            assert "mutation_requested" not in engineering["properties"]
            assert "description" not in schema["properties"] and "subagent_type" not in schema["properties"]
            if malformed_task:
                del fields["task"]["question"]
            if failure_code == "authoring_delegation_semantic_fields_invalid":
                fields["task"]["unresolved_fields"] = [private_detail]
            if failure_code == "authoring_delegation_choice_invalid":
                fields["subagent_type"] = "strategy_engineering"
        if read_tool and selected["name"] == ("MethodsFinal" if selected_work else "task"):
            read, = [item for item in context["observations"] if item["tool_name"] == read_tool]
            assert read["ok"] is True
            if selected_work:
                assert read["summary"]["working"]["working_id"] == context["request"]["authority"]["working_id"]
        return _completion(profile.model, len(calls), selected["name"], fields)

    async def exercise():
        dsn = host.settings.database_url.get_secret_value()
        await provision(settings=host.settings, checkpoint_dsn=dsn)
        state, _ = host.conversations.start(TurnCommand(
            operation_key="idea-wire", expected_revision=0, intent=PublicIntent.PROPOSE,
            text="Flag days when the closing price falls below the rolling median.", context=context_pin,
        ))
        async with (
            open_chat_model(
                profile, environment={"TRADER_AGENTS_LLM_API_KEY": "fixture"}, transport=httpx.MockTransport(reply),
            ) as model,
            open_conversation_runtime(
                settings=host.settings, requested_by=OWNER, environment=host.environment, policy=policy,
                checkpoint_dsn=dsn, model_environment={}, model=model, programs=programs, model_profiles=profiles,
            ) as worker,
        ):
            worker.event_emitter = AgentEventEmitter(sink=sink)
            return await worker.run_pending(state.conversation_id)

    result = asyncio.run(exercise())
    assert not transport_failures, transport_failures
    if failure_code is None:
        assert len(calls) == (4 if read_tool else 3)
        assert result.attempts[0].status is AttemptStatus.SUCCEEDED
        assert result.turns[1].role == "quant_methods_agent"
        attributed = result.turns[1].question
        assert attributed is not None
        methods_context = _wire_context(calls[-2])
        assert attributed.owner_role == "quant_methods_agent"
        assert attributed.delegation_id == methods_context["delegation_id"]
        assert attributed.asked_against_revision == methods_context["request"]["working_revision"]
        assert attributed.unresolved_field == "parameters.lookback_sessions"
        if read_tool:
            read, = [event for event in sink.events
                     if event.name is AgentEventName.TOOL_EXECUTION_COMPLETED
                     and event.fields.get("tool_name") == read_tool]
            assert read.correlation.role == ("quant_methods_agent" if selected_work else "research_coordinator")
    else:
        assert len(calls) == 1
        assert result.attempts[0].status is AttemptStatus.FAILED
        assert all(turn.role != "quant_methods_agent" for turn in result.turns)
        names = [event.name for event in sink.events]
        assert names.index(AgentEventName.MODEL_RESPONSE_RECEIVED) < names.index(AgentEventName.MODEL_SCHEMA_REJECTED)
        rejections = [event for event in sink.events if event.name is AgentEventName.MODEL_SCHEMA_REJECTED]
        assert len(rejections) == len(calls)
        assert all(event.error is not None and event.error.code == failure_code for event in rejections)
        domain_rejection, = [event for event in sink.events if event.name is AgentEventName.ACTION_DOMAIN_REJECTED]
        assert domain_rejection.error is not None and domain_rejection.error.code == failure_code
        assert private_detail not in repr([event.to_dict() for event in sink.events])
        assert private_detail not in result.model_dump_json()



def _completion(model, number, tool_name, arguments):
    """Return one OpenRouter function call with explicit physical usage."""
    return httpx.Response(200, json={
        "id": f"authoring-wire-{number}", "object": "chat.completion", "created": 1,
        "model": model, "provider": "Tencent", "system_fingerprint": "fixture",
        "usage": {"prompt_tokens": 120, "completion_tokens": 9, "total_tokens": 129},
        "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
            "role": "assistant", "content": None, "tool_calls": [{
                "id": f"tool-{number}", "type": "function",
                "function": {"name": tool_name, "arguments": json.dumps(arguments)},
            }],
        }}],
    })


@pytest.mark.parametrize(
    "rejection_case",
    [None, "supervisor", "methods", "identity", "brief_review"],
    ids=["valid-first-choice", "charged-correction", "methods-mcp-correction", "untrusted-mcp-identity", "exact-brief-review"],
)
def test_console_answer_retries_only_malformed_choice_then_runs_real_methods(
    authoring_host, monkeypatch, rejection_case,
):
    """One charged correction precedes an exact, attributed answer-to-proposal handoff."""
    host, artifacts = authoring_host
    profiles = development_model_profiles()
    profile = profiles.get(HY4_FLASH_EVALUATION_MODEL_PROFILE_ID)
    programs = first_slice_programs(model_profile_id=profile.profile_id)
    policy = AuthoringHostPolicy(
        model_profile_id=profile.profile_id, validator_sha256=component_validator_digest(),
        python_quality_guide=Path("src/trader_research/coding/component_authoring.md").read_text(), budget=BUDGET,
    )
    sink = RecordingObservabilityEventSink()
    calls = []
    proposal = proposal_sequence()
    proposal_steps = list(proposal)
    if rejection_case == "supervisor":
        proposal_steps.insert(0, proposal[0])
    elif rejection_case == "methods":
        proposal_steps.insert(1, proposal[1])
    elif rejection_case == "identity":
        def report_rejection(public):
            reason = public["specialist_rejection"]
            return native_final("AuthoringDecision", {"action": "stop_fail_closed", "summary": reason["message"],
                "criteria_applied": ["Verified Methods rejection."], "blockers": [reason],
                "reviewed_delegation_ids": public["verified_delegation_ids"]})
        proposal_steps = [*proposal[:2], report_rejection]
    scripts = (delegate, question, ask_operator, *proposal_steps)
    private_detail = "private-rejected-task-value"
    specialist_dispatches = []
    run_specialist = BoundAuthoringExecution.run_specialist

    async def recorded_specialist(binding, **kwargs):
        specialist_dispatches.append(kwargs["delegation"].delegation_id)
        return await run_specialist(binding, **kwargs)

    monkeypatch.setattr(BoundAuthoringExecution, "run_specialist", recorded_specialist)

    def definition_dispatches():
        return [
            event for event in sink.events if event.name is AgentEventName.TOOL_EXECUTION_STARTED
            and event.fields.get("tool_name") == "research_define_component"
        ]

    def reply(request):
        assert request.url.host == "openrouter.ai"
        wire = json.loads(request.content)
        assert private_detail not in request.content.decode()
        context = _wire_context(wire)
        calls.append(wire)
        number = len(calls)
        call = scripts[number - 1](context).tool_calls[0]
        name, fields = call["name"], call["args"]
        function = next(tool["function"] for tool in wire["tools"] if tool["function"]["name"] == name)
        validator = Draft202012Validator(function["parameters"])
        assert validator.is_valid(fields)
        instruction = wire["messages"][0]["content"]
        if "definition_origin_policy" in context:
            offered = {tool["function"]["name"] for tool in wire["tools"]}
            observed_types = {ref["artifact_type"] for ref in context["evidence_refs"]}
            may_write = not (name == "MethodsFinal" and fields.get("question") is not None)
            expected = {"MethodsFinal"} | _SOURCE_READS
            if may_write:
                expected.add("research_define_component")
            if "component_definition" in observed_types:
                expected.add("research_get_component")
                if may_write:
                    expected.add("research_validate_component")
            if "component_formal_report" in observed_types:
                expected.add("research_get_component_brief")
            assert offered == expected
        if name == "research_define_component":
            arguments = function["parameters"]
            assert set(arguments["properties"]) == set(arguments["required"]) == {
                "definition", "_trader_mutation_reason",
            }
            assert arguments["properties"]["definition"]["type"] == "object"
            assert arguments["properties"]["_trader_mutation_reason"]["type"] == "string"
            assert arguments["additionalProperties"] is False
            system_text = " ".join(instruction.split())
            assert "exactly two top-level arguments: definition and _trader_mutation_reason" in system_text
            assert "Supply definition as a JSON object" in system_text
        if name == "MethodsFinal" and fields.get("conclusion"):
            conclusion_description = function["parameters"]["properties"]["conclusion"]["description"]
            assert "status=partial for a complete, validated proposal awaiting human meaning acceptance" in conclusion_description
            assert "Use status=ready only with an actual current human meaning acceptance receipt" in conclusion_description
            assert "partial for a complete, validated proposal awaiting human meaning acceptance" in " ".join(instruction.split())
            assert fields["conclusion"]["status"] == "partial"
        if name == "AuthoringDecision" and context.get("specialist_returns"):
            action_description = function["parameters"]["properties"]["action"]["description"]
            assert "present a formally validated proposal awaiting human meaning acceptance" in action_description
            assert "Use conclude only when all required specialist work is ready" in action_description
            if set(tool["function"]["name"] for tool in wire["tools"]) == {"AuthoringDecision"}:
                assert "No further work is funded in this review" in " ".join(instruction.split())
            else:
                assert "Choose conclude only when all required specialist work is ready" in " ".join(instruction.split())
            assert fields["action"] == ("stop_fail_closed" if context.get("specialist_rejection") else "ask_operator")
            if rejection_case == "brief_review" and number == len(scripts):
                assert [tool["function"]["name"] for tool in wire["tools"]] == ["AuthoringDecision"]
                specialist, = context["specialist_returns"]
                assert context["verified_delegation_ids"] == [specialist["delegation_id"]]
                assert {pin["artifact_type"] for pin in specialist["evidence_refs"]} == {
                    "component_definition", "component_formal_report", "component_reference_cases"}
                assert fields["operator_question"] == context["pending_proposal"]["operator_question"]
        correction = "Your previous structured choice failed schema validation."
        if rejection_case == "supervisor" and number == 4:
            fields.clear()
            assert not validator.is_valid(fields)
        elif rejection_case == "supervisor" and number == 5:
            assert len(specialist_dispatches) == 1
            assert correction in instruction
        elif rejection_case == "methods" and number == 5:
            fields["definition"] = private_detail
            del fields["_trader_mutation_reason"]
            assert not validator.is_valid(fields)
        elif rejection_case == "methods" and number == 6:
            assert not definition_dispatches()
            assert correction in instruction
            assert "definition must be a JSON object with its fields supplied directly (type)" in instruction
            assert "_trader_mutation_reason is required (missing)" in instruction
        elif rejection_case == "identity" and number == 5:
            fields["working_id"] = private_detail
            assert not validator.is_valid(fields)
        return _completion(profile.model, number, name, fields)

    wire_failures = []

    def checked_reply(request):
        try:
            return reply(request)
        except Exception as exc:
            wire_failures.append(exc)
            raise

    async def exercise():
        dsn = host.settings.database_url.get_secret_value()
        await provision(settings=host.settings, checkpoint_dsn=dsn)
        state, _ = host.conversations.start(TurnCommand(
            operation_key="two-turn-idea", expected_revision=0, intent=PublicIntent.PROPOSE, text=IDEA,
        ))
        async with (
            open_chat_model(
                profile, environment={"TRADER_AGENTS_LLM_API_KEY": "fixture"}, transport=httpx.MockTransport(checked_reply),
            ) as model,
            open_conversation_runtime(
                settings=host.settings, requested_by=OWNER, environment=host.environment, policy=policy,
                checkpoint_dsn=dsn, model_environment={}, model=model, programs=programs, model_profiles=profiles,
            ) as worker,
        ):
            worker.event_emitter = AgentEventEmitter(sink=sink)
            asked = await worker.run_pending(state.conversation_id)
            assert asked.attempts[0].status is AttemptStatus.SUCCEEDED
            attributed, = [turn for turn in asked.turns if turn.question is not None]
            answer = host.conversations.submit(state.conversation_id, TurnCommand(
                operation_key="two-turn-answer", expected_revision=asked.revision, intent=PublicIntent.ANSWER,
                text="Use 63 completed sessions. Retain a proposal for review.", context=asked.context,
                question=attributed.question,
            ))
            completed = await worker.run_pending(state.conversation_id)
            checkpoint = await worker._checkpoint(completed.attempts[-1].session_id)
            return completed, answer, attributed.question, checkpoint

    result, answer, question_ref, checkpoint = asyncio.run(exercise())
    if wire_failures:
        raise wire_failures[0]
    assert len(calls) == len(scripts)
    assert len(set(specialist_dispatches)) == 2
    assert result.attempts[0].status is AttemptStatus.SUCCEEDED
    methods_request = _wire_context(calls[4 + (rejection_case == "supervisor")])["request"]
    actual_answer, = methods_request["question_answers"]
    assert actual_answer["answer_event_id"] == answer.turn_id
    assert actual_answer["question_id"] == question_ref.question_id
    assert actual_answer["asked_against_revision"] == question_ref.asked_against_revision
    assert actual_answer["answer"].startswith("Use 63 completed sessions.")

    rejections = [event for event in sink.events if event.name is AgentEventName.MODEL_SCHEMA_REJECTED]
    expected_roles = {
        None: [], "supervisor": ["research_coordinator"], "methods": ["quant_methods_agent"],
        "identity": ["quant_methods_agent"], "brief_review": [],
    }
    assert [event.correlation.role for event in rejections] == expected_roles[rejection_case]
    if rejection_case == "supervisor":
        assert "task" in rejections[0].error.message

    if rejection_case == "identity":
        assert "response (additionalProperties)" in rejections[0].error.message
        assert "working_id" not in rejections[0].error.message
        assert not definition_dispatches()
        specialist, = checkpoint["specialist_returns"]
        assert specialist["status"] == "blocked"
        assert specialist["blockers"][0]["code"] == "model_contract_invalid"
        assert specialist["budget_used"]["model_calls"] == 1
        assert not specialist["evidence_refs"]
    else:
        assert result.attempts[1].status is AttemptStatus.SUCCEEDED
        assert len(definition_dispatches()) == 1
        public_reply = next(turn for turn in reversed(result.turns) if turn.role == "quant_methods_agent")
        definition = next(ref for ref in public_reply.context.evidence_refs if ref.artifact_type == "component_definition")
        assert artifacts.load_artifact(definition.artifact_type, definition.uri.rsplit("/", 1)[-1])["name"] == "Conversation momentum"
        assert {pin.artifact_type for pin in public_reply.context.evidence_refs} == {
            "component_definition", "component_formal_report", "component_reference_cases",
        }
    assert checkpoint["budget_usage"]["model_calls"] == len(proposal_steps)
    assert checkpoint["budget_usage"]["input_tokens"] == len(proposal_steps) * 120
    assert checkpoint["budget_usage"]["output_tokens"] == len(proposal_steps) * 9
    assert private_detail not in repr([event.to_dict() for event in sink.events])
    assert private_detail not in result.model_dump_json()



@pytest.mark.parametrize("content_blocks", [False, True], ids=["plain-text", "text-block"])
def test_public_answer_completes_one_conversation_turn_without_a_delegation(authoring_host, content_blocks):
    """Only public assistant content reaches the saved turn when the model chooses to answer."""
    host, _ = authoring_host
    profile = development_model_profiles().get(HY4_FLASH_EVALUATION_MODEL_PROFILE_ID)
    policy = AuthoringHostPolicy(model_profile_id=profile.profile_id, budget=BUDGET,
        validator_sha256=component_validator_digest(), python_quality_guide="src/trader_research/coding/component_authoring.md")
    answer = "A signal assigns a score. An allocation rule uses scores and constraints to choose weights."
    state, _ = host.conversations.start(TurnCommand(operation_key="dialogue", expected_revision=0,
        intent=PublicIntent.PROPOSE, text="How does an allocation rule use a signal?"))

    def provider_reply(request):
        payload = _completion(profile.model, 1, "unused", {}).json()
        payload["choices"] = [{"index": 0, "finish_reason": "stop", "message": {
            "role": "assistant", "content": [{"type": "text", "text": answer}] if content_blocks else answer,
            "reasoning": "private provider detail"}}]
        return httpx.Response(200, json=payload)

    async def exercise():
        dsn = host.settings.database_url.get_secret_value()
        await provision(settings=host.settings, checkpoint_dsn=dsn)
        async with (
            open_chat_model(profile, environment={"TRADER_AGENTS_LLM_API_KEY": "fixture"},
                            transport=httpx.MockTransport(provider_reply)) as model,
            open_conversation_runtime(settings=host.settings, requested_by=OWNER,
                environment=host.environment, policy=policy, checkpoint_dsn=dsn,
                model_environment={}, model=model) as worker,
        ):
            result = await worker.run_pending(state.conversation_id)
            checkpoint = await worker._checkpoint(result.attempts[-1].session_id)
        assert result.attempts[-1].status is AttemptStatus.SUCCEEDED
        assert [(turn.role, turn.text) for turn in result.turns[1:]] == [("research_coordinator", answer)]
        assert checkpoint["decision"]["action"] == "reply" and not checkpoint["delegations"]
        assert checkpoint["budget_usage"]["model_calls"] == 1
        assert "private provider detail" not in result.model_dump_json()

    asyncio.run(exercise())
