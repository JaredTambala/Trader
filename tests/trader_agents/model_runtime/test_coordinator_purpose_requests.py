"""Actual Coordinator requests carry only their admitted operation instructions.

Subject: Purpose and operation narrowing before a structured provider call.
Level: In-process model-boundary and application integration.
Collaborators: Actual native Coordinator and Methods graphs and initialized
    MCP sessions, with scripted model messages in place of provider requests.
Guarantees: One Supervisor identity, exact authority projection, pinned phase
    instructions, pre-call purpose rejection and no semantic output rewriting.
Non-goals: Model judgment, PostgreSQL durability and generated source admission.
"""

from dataclasses import replace
import json

import anyio
import httpx
from jsonschema import Draft202012Validator
from mcp.shared.memory import create_connected_server_and_client_session
import pytest

from trader_agents import (
    AgentRole, BudgetLedger,
    development_model_profiles, first_slice_programs, first_slice_tool_catalogue,
)
from trader_agents.checkpointing.budget import add_usage
from trader_agents.contracts.domain import BudgetUsage, CoordinatorDecision
from trader_agents.contracts.responsibilities import responsibilities_for
from trader_agents.coordination.agenda import judge_coordinator_evidence, propose_coordinator_agenda
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.mcp.policy import PolicyViolation, execution_budget_limit
from trader_agents.model_runtime.profiles import DEVELOPMENT_MODEL_PROFILE_ID, HY4_FLASH_EVALUATION_MODEL_PROFILE_ID
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.observability.events import NoOpObservabilityEventSink
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.runtime.server import create_server
from tests.cross_package.qualification.support.native_agenda_campaign import frozen_agenda_cases, run_native_agenda_campaign
from tests.trader_agents.application_runtime.support.conversation import ask_operator, delegate, question, setup, start
from tests.trader_agents.support.runtime_contracts import _session, _task
from tests.trader_agents.support.native_model import ScriptedChatModel, native_final


def _invoke(session, model, *, catalogue=None, profile_id=DEVELOPMENT_MODEL_PROFILE_ID, initial_usage=None):
    """Exercise the isolated native Supervisor against actual MCP discovery."""
    profiles = development_model_profiles()
    profile = profiles.get(profile_id)
    programs = first_slice_programs(model_profile_id=profile_id)
    program = programs.for_role(AgentRole.RESEARCH_COORDINATOR)
    catalogue = catalogue or first_slice_tool_catalogue()
    session = replace(session, model_profile_id=profile_id, tool_catalog_id=catalogue.catalogue_id,
        agent_program_ids=tuple(programs.for_role(role).program_id for role in AgentRole))
    prior_usage = initial_usage or BudgetUsage()
    ledger = BudgetLedger(session.budget, prior_usage)

    async def run():
        server = create_server(load_local_environment("env.template"))
        async with create_connected_server_and_client_session(server) as mcp:
            async def forbid_tool(*args, **kwargs):
                pytest.fail("The standalone agenda prerequisite has no MCP tool execution authority")

            mcp.call_tool = forbid_tool
            try:
                return await propose_coordinator_agenda(
                    model=model, program=program, profile=profile, session=session, catalogue=catalogue,
                    mcp_binding=McpSessionBinding(mcp, role=AgentRole.RESEARCH_COORDINATOR, read_timeout_seconds=60),
                    ledger=ledger, branch_id="root",
                )
            except ValueError as failure:
                return failure

    result = anyio.run(run)
    if isinstance(result, ValueError):
        raise result
    assert add_usage(prior_usage, result.budget_used) == ledger.usage
    assert result.budget_used.model_calls == 1
    assert result.budget_used.tool_calls == 0
    return result


def _script(*payloads, profile_id=DEVELOPMENT_MODEL_PROFILE_ID):
    profile = development_model_profiles().get(profile_id)
    return ScriptedChatModel(model_name=profile.model, steps=[
        native_final("StrategyResearchAgenda", payload, provider_strategy=profile.response_strategy == "provider_strategy")
        for payload in payloads
    ])


@pytest.mark.parametrize("profile_id", [DEVELOPMENT_MODEL_PROFILE_ID, HY4_FLASH_EVALUATION_MODEL_PROFILE_ID])
def test_strategy_request_contains_its_exact_authority_and_no_authoring_instruction(profile_id):
    """Strategy interpretation advertises executable Data and Engineering work without component-authoring instructions."""
    payload = {"objective_summary": "Investigate existing data coverage.", "material_ambiguities": [],
               "tasks": [_task("data", "data_research").model_dump(mode="json")]}
    model = _script(payload, profile_id=profile_id)
    result = _invoke(_session(max_tokens=84_000), model, profile_id=profile_id)
    assert result.output.model_dump(mode="json") == payload
    request = model.requests[0]
    context = request.public_context
    program = first_slice_programs(model_profile_id=profile_id).for_role(AgentRole.RESEARCH_COORDINATOR)
    assert context["allowed_responsibilities"] == [item.to_dict() for item in responsibilities_for("strategy_research")]
    assert context["session"]["purpose"] == "strategy_research"
    assert context["specialist_capabilities"]
    assert request.tool_names == ("StrategyResearchAgenda",)
    assert "response_format" not in request.settings
    shape = request.tools[0]["function"]["parameters"]
    assert "quant_methods_agent" not in json.dumps(shape)
    instruction = request.messages[0].content
    assert instruction.startswith(program.system_instruction)
    assert program.instruction_for("strategy_agenda") in instruction
    assert program.instruction_for("component_turn") not in instruction
    assert "Methods may clarify" not in instruction


def test_strategy_boundary_rejects_component_purpose_before_model_call():
    """The isolated qualification seam cannot bypass the session's actual purpose."""
    session = replace(_session(max_tokens=72_000), purpose="component_authoring", implementation_specification=None, scope_envelope={})
    model = _script()
    with pytest.raises(ValueError, match="requires strategy_research purpose"):
        _invoke(session, model)
    assert model.requests == []


def test_strategy_agenda_model_honors_the_outer_absolute_duration_grant():
    """The nested native model cannot replace its caller's active execution deadline."""
    session = _session(max_tokens=72_000)
    profile = development_model_profiles().get(DEVELOPMENT_MODEL_PROFILE_ID)
    prior_usage = BudgetUsage(model_calls=2, input_tokens=200, duration_ms=10_000)
    grant = BudgetUsage(model_calls=1, input_tokens=72_000, duration_ms=5_000)
    observed_remaining = []

    def respond(_request):
        observed_remaining.append(BudgetLedger(session.budget, prior_usage).remaining_duration_ms)
        return native_final("StrategyResearchAgenda", {
            "objective_summary": "Review the missing rule.",
            "material_ambiguities": ["Which missing rule should the strategy use?"],
            "tasks": [],
        })

    model = ScriptedChatModel(model_name=profile.model, steps=[respond])
    with execution_budget_limit(add_usage(prior_usage, grant)):
        result = _invoke(session, model, initial_usage=prior_usage)
    assert observed_remaining == [grant.duration_ms]
    assert 0 <= result.budget_used.duration_ms <= grant.duration_ms


def test_component_request_uses_same_supervisor_with_component_only_responsibilities():
    """A genuine attributed Methods question keeps its permitted component path."""
    _, service, worker, script, _, _ = setup([delegate, question, ask_operator])
    state = start(service)
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert result.turns[1].role == "quant_methods_agent"
    request = script.requests[0]
    context = request.public_context
    program = first_slice_programs().for_role(AgentRole.RESEARCH_COORDINATOR)
    assert context["allowed_responsibilities"] == [item.to_dict() for item in responsibilities_for("component_authoring")]
    instruction = request.messages[0].content
    assert instruction.startswith(program.system_instruction_for("component_turn"))
    assert program.instruction_for("component_turn") in instruction
    assert program.instruction_for("strategy_agenda") not in instruction
    delegation_tool = next(item["function"] for item in request.tools if item["function"]["name"] == "task")
    assert "data_research" not in json.dumps(delegation_tool["parameters"])
    assert delegation_tool["parameters"]["required"] == ["task"]
    assert delegation_tool["parameters"]["properties"]["task"]["type"] == "object"
    for model_request, final_name, required_fields in (
        (request, "AuthoringDecision", {"action", "summary"}),
        (script.requests[1], "MethodsFinal", {"question", "conclusion"}),
    ):
        final = next(item["function"]["parameters"] for item in model_request.tools
                     if item["function"]["name"] == final_name)
        assert final["type"] == "object"
        assert required_fields <= set(final["properties"])
    assert len([p for p in first_slice_programs().public_manifest()["programs"]
                if p["role"] == "research_coordinator"]) == 1


def test_valid_schema_does_not_turn_an_inconsistent_summary_into_an_ambiguity():
    """Semantic mistakes remain the model's observable failure, never a coded repair."""
    payload = {"objective_summary": "The human must clarify the intended rule before any work.",
               "material_ambiguities": [], "tasks": [_task("data", "data_research").model_dump(mode="json")]}
    model = _script(payload)
    result = _invoke(_session(max_tokens=72_000), model)
    assert result.output.model_dump(mode="json") == payload
    assert len(model.requests) == 1


@pytest.mark.parametrize("role,operation", [
    (AgentRole.RESEARCH_COORDINATOR, "strategy_agenda"),
    (AgentRole.RESEARCH_COORDINATOR, "strategy_review"),
    (AgentRole.RESEARCH_COORDINATOR, "component_turn"),
    (AgentRole.RESEARCH_COORDINATOR, "snapshot_explanation"),
    (AgentRole.DATA_RESEARCH, "data_turn"),
    (AgentRole.STRATEGY_ENGINEERING, "strategy_turn"),
    (AgentRole.STRATEGY_ENGINEERING, "component_turn"),
    (AgentRole.QUANTITATIVE_METHODS, "methods_turn"),
])
def test_operation_instruction_changes_invalidate_each_program_pin(role, operation):
    """Every role's operation text changes immutable identity without a missing-key fallback."""
    program = first_slice_programs().for_role(role)
    assert program.instruction_for(operation)
    changed = replace(program, operation_instructions=tuple(
        (name, text + " Preserve uncertainty." if name == operation else text)
        for name, text in program.operation_instructions))
    assert changed.program_id == program.program_id
    assert changed.program_digest != program.program_digest
    with pytest.raises(ValueError, match="does not admit operation"):
        program.instruction_for("unadmitted_purpose")


@pytest.mark.parametrize("work_kind,accepted", [("complete", True), ("investigate", False)])
def test_single_data_task_rule_is_explained_before_unchanged_domain_admission(work_kind, accepted):
    """A readable planning rule reaches the provider while invalid model output still fails unrepaired."""
    payload = {"objective_summary": "Check the complete approved Data scope.",
               "material_ambiguities": [],
               "tasks": [_task("data", "data_research", work_kind=work_kind).model_dump(mode="json")]}
    model = _script(payload)
    if accepted:
        assert _invoke(_session(max_tokens=72_000), model).output.model_dump(mode="json") == payload
    else:
        with pytest.raises(PolicyViolation) as rejected:
            _invoke(_session(max_tokens=72_000), model)
        assert rejected.value.code == "coordinator_agenda_rejected"
    assert len(model.requests) == 1
    instruction = model.requests[0].messages[0].content
    assert "For one Data task, use work_kind=complete and join_mode=hard" in instruction
    assert "Do not use investigate for a single Data task" in instruction
    assert "non-overlapping scope_item_ids" in instruction
    assert "depending on every investigation" in instruction


@pytest.mark.parametrize("retention_available", [True, False])
def test_actual_request_separates_catalogue_retention_from_loading(retention_available):
    """Retention facts follow the offered tool; they never enable acquisition or rewrite work."""
    from trader_agents import AgentPhase, ToolCatalogue

    session = replace(_session(max_tokens=72_000), approval_policy={})
    catalogue = first_slice_tool_catalogue()
    if not retention_available:
        catalogue = ToolCatalogue(
            definition for role in AgentRole
            for definition in {item.name: item for phase in AgentPhase
                               for item in catalogue.available(role=role, phase=phase,
                                                               approval_policy={})}.values()
            if definition.name != "data_create_research_snapshot"
        )
    payload = {"objective_summary": "Inspect coverage without retaining new evidence.",
               "material_ambiguities": [],
               "tasks": [_task("inspect", "data_research", mutation_requested=False).model_dump(mode="json")]}
    model = _script(payload)
    result = _invoke(session, model, catalogue=catalogue)
    facts = model.requests[0].public_context["authority_facts"]
    assert facts["data_evidence_retention"] == {
        "tool_name": "data_create_research_snapshot", "authorized": retention_available,
        "side_effect": "local_mutating" if retention_available else None,
    }
    assert facts["data_loading_within_scope_authorized"] is False
    assert result.output.model_dump(mode="json") == payload
    assert len(model.requests) == 1


def _scripted_case(case):
    """Fund mock requests without changing the opt-in qualification case."""
    session = replace(case.session, budget=replace(case.session.budget, max_tokens=84_000))
    return replace(case, session=session)


@pytest.mark.parametrize("correct_first_choice", [True, False])
def test_frozen_agenda_campaign_charges_use_and_stops_at_first_semantic_failure(correct_first_choice):
    """The four frozen briefs reach native judgment only while prior choices pass."""
    profile = development_model_profiles().get(HY4_FLASH_EVALUATION_MODEL_PROFILE_ID)
    data_choice = {
        "objective_summary": "Inspect the complete Data scope.",
        "material_ambiguities": [],
        "tasks": [_task("data", "data_research").model_dump(mode="json")],
    }
    ambiguity_choice = {
        "objective_summary": "Wait for exact research meaning.",
        "material_ambiguities": ["Which lookback rule does the user want?"],
        "tasks": [],
    }
    model = _script(ambiguity_choice if correct_first_choice else data_choice,
                    data_choice, data_choice, data_choice, profile_id=profile.profile_id)

    cases = tuple(_scripted_case(case) for case in frozen_agenda_cases())

    async def run():
        return await run_native_agenda_campaign(model=model, profile=profile, sink=NoOpObservabilityEventSink(),
                                                cases=cases)

    report = anyio.run(run)
    required = frozen_agenda_cases()
    attempted = required if correct_first_choice else required[:1]
    assert report["required_case_count"] == 4
    assert report["passed"] is correct_first_choice
    assert [case["case"] for case in report["cases"]] == [case.case_id for case in attempted]
    assert [request.public_context["session"]["objective"] for request in model.requests] == [
        case.session.objective for case in attempted
    ]
    assert all(case["usage"]["model_calls"] == 1 and case["usage"]["tool_calls"] == 0 for case in report["cases"])
    assert report["cases"][0]["agenda"] == (ambiguity_choice if correct_first_choice else data_choice)
    if not correct_first_choice:
        assert report["cases"][0]["failure_code"] == "unexpected_agenda_choice"


@pytest.mark.parametrize("returns_native_tool", [True, False])
def test_hy4_agenda_sends_object_parameters_and_requires_a_native_final(returns_native_tool):
    """The pinned SDK exposes native agenda fields and cannot accept prose alone."""
    profile = development_model_profiles().get(HY4_FLASH_EVALUATION_MODEL_PROFILE_ID)
    case = _scripted_case(frozen_agenda_cases()[0])
    final = {
        "objective_summary": "Ask for the missing material rule.",
        "material_ambiguities": ["How should the strategy act when its rule is undefined?"],
        "tasks": [],
    }
    physical_requests = []

    def reply(request):
        wire = json.loads(request.content)
        physical_requests.append(wire)
        assert wire["tool_choice"] == "auto"
        assert "response_format" not in wire
        assert "Call StrategyResearchAgenda exactly once" in wire["messages"][0]["content"]
        function, = [item["function"] for item in wire["tools"]]
        assert function["name"] == "StrategyResearchAgenda"
        schema = function["parameters"]
        assert schema["type"] == "object"
        assert set(schema["properties"]) == set(final)
        task_schema = schema["properties"]["tasks"]["items"]
        assert task_schema["type"] == "object"
        assert task_schema["properties"]["role"]["enum"] == ["data_research", "strategy_engineering"]
        validator = Draft202012Validator(schema)
        task = _task("data", "data_research").model_dump(mode="json")
        assert validator.is_valid(final)
        assert validator.is_valid({**final, "material_ambiguities": [], "tasks": [task]})
        assert not validator.is_valid({**final, "tasks": [task]})
        message = {"role": "assistant", "content": json.dumps(final)}
        if returns_native_tool:
            message = {"role": "assistant", "content": None, "tool_calls": [{
                "id": "agenda-fixture", "type": "function",
                "function": {"name": "StrategyResearchAgenda", "arguments": json.dumps(final)},
            }]}
        return httpx.Response(200, json={
            "id": "agenda-wire-fixture", "object": "chat.completion", "created": 1,
            "model": profile.model, "provider": "Tencent", "system_fingerprint": "fixture",
            "usage": {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16},
            "choices": [{
                "index": 0, "message": message, "finish_reason": "tool_calls" if returns_native_tool else "stop",
            }],
        })

    async def run():
        async with open_chat_model(
            profile, environment={"TRADER_AGENTS_LLM_API_KEY": "fixture"}, transport=httpx.MockTransport(reply),
        ) as model:
            return await run_native_agenda_campaign(
                model=model, profile=profile, sink=NoOpObservabilityEventSink(), cases=(case,),
            )

    report = anyio.run(run)
    assert len(physical_requests) == 1, report
    actual, = report["cases"]
    assert actual["usage"]["output_tokens"] == 4
    if returns_native_tool:
        assert report["passed"] and actual["agenda"] == final
    else:
        assert not report["passed"] and actual["failure_code"] == "model_contract_invalid"
        assert "agenda" not in actual


@pytest.mark.parametrize("admissible", [True, False])
def test_native_review_charges_real_response_before_domain_outcome(admissible):
    """A native review retains usage and exact review context even when domain policy rejects it."""
    profile = development_model_profiles().get(DEVELOPMENT_MODEL_PROFILE_ID)
    program = first_slice_programs().for_role(AgentRole.RESEARCH_COORDINATOR)
    session = _session(max_tokens=72_000)
    catalogue = first_slice_tool_catalogue()
    payload = {
        "action": "ask_operator", "summary": "Review the proposed research boundary.",
        "reviewed_delegation_ids": [], "cited_evidence_refs": [],
        "criteria_applied": ["Unresolved human choice"],
        "operator_question": "Which interpretation should we test?",
    }
    model = ScriptedChatModel(model_name=profile.model, steps=[native_final("CoordinatorDecision", payload)])
    ledger = BudgetLedger(session.budget)
    context = {"verified_artifacts": [], "decision_constraints": {"reviewed_delegation_ids_must_equal": []}}
    validated = []

    def validate(final, state):
        validated.append(final)
        assert state == {}
        if not admissible:
            raise PolicyViolation("review_evidence_mismatch", "The review omitted required canonical evidence.")

    async def run():
        server = create_server(load_local_environment("env.template"))
        async with create_connected_server_and_client_session(server) as mcp:
            async def forbid_tool(*args, **kwargs):
                pytest.fail("Review judgment must not execute a research tool")
            mcp.call_tool = forbid_tool
            try:
                return await judge_coordinator_evidence(
                    model=model, mcp_binding=McpSessionBinding(mcp, AgentRole.RESEARCH_COORDINATOR, 60),
                    program=program, profile=profile, session=session, catalogue=catalogue, ledger=ledger,
                    branch_id="review", operation="strategy_review", public_context=context,
                    final_schema=CoordinatorDecision, validate_final=validate,
                )
            except PolicyViolation as failure:
                return failure

    if admissible:
        result = anyio.run(run)
        assert result.output.model_dump(mode="json")["operator_question"] == payload["operator_question"]
        assert result.budget_used == ledger.usage
    else:
        failure = anyio.run(run)
        assert isinstance(failure, PolicyViolation)
        assert failure.code == "review_evidence_mismatch"
    assert validated
    assert ledger.usage.model_calls == 1
    assert ledger.usage.total_tokens == 15
    assert ledger.usage.tool_calls == 0
    assert len(model.requests) == 1
    request = model.requests[0]
    assert request.tool_names == ("CoordinatorDecision",)
    assert request.public_context["decision_constraints"] == context["decision_constraints"]
    assert request.public_context["specialist_capabilities"]
    assert program.instruction_for("strategy_review") in request.messages[0].content
    assert program.instruction_for("component_turn") not in request.messages[0].content

@pytest.mark.parametrize(("kind", "can_build"), [("catalogue", False), ("construct", True), ("complete", True)])
def test_engineering_work_binds_one_consistent_request_for_effects(kind, can_build):
    """The agenda derives its requested effects from the explicit Engineering work."""
    from trader_agents.contracts.authoring import AuthoringDelegationChoice

    task = {"role": "strategy_engineering", "work_kind": kind, "task_id": "component",
            "required_evidence": ["Report"], "expected_information_gain": "Check the selected component."}
    choice = AuthoringDelegationChoice.model_validate({"task": task})
    assert choice.task.mutation_requested is can_build
    assert choice.agenda_task().mutation_requested is can_build
    with pytest.raises(ValueError):
        AuthoringDelegationChoice.model_validate({"task": {**task, "mutation_requested": not can_build}})
