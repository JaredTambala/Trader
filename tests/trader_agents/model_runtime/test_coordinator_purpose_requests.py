"""Actual Coordinator requests carry only their admitted operation instructions.

Subject: Purpose and operation narrowing before a structured provider call.
Level: In-process model-boundary and application integration.
Collaborators: Actual Coordinator/Methods graphs and initialized MCP for the
    component path; scripted clients capture real requests without inference.
Guarantees: One Supervisor identity, exact authority projection, pinned phase
    instructions, pre-call purpose rejection and no semantic output rewriting.
Non-goals: Model judgment, PostgreSQL durability and generated source admission.
"""

from dataclasses import replace
from functools import partial
import json

import anyio
import pytest

from trader_agents import (
    AgentRole, BudgetLedger, StaticJsonLlmClient, StructuredModelRunner,
    development_model_profiles, first_slice_programs, first_slice_tool_catalogue,
)
from trader_agents.contracts.responsibilities import responsibilities_for
from trader_agents.coordination.coordinator import _propose_coordinator_agenda
from tests.trader_agents.application_runtime.support.conversation import ask_operator, delegate, question, setup, start
from tests.trader_agents.support.runtime_contracts import _session, _task


def _invoke(session, client, *, catalogue=None):
    """Call the production isolated strategy boundary with a captured provider."""
    program = first_slice_programs().for_role(AgentRole.RESEARCH_COORDINATOR)
    return anyio.run(partial(_propose_coordinator_agenda,
        model_runner=StructuredModelRunner(client), program=program,
        profile=development_model_profiles().get(program.model_profile_id), session=session,
        catalogue=catalogue or first_slice_tool_catalogue(), ledger=BudgetLedger(session.budget), branch_id="root"))


def _public_context(request):
    """Read only the deliberately public input carried by the real model request."""
    return json.loads(request.messages[1].content.split("Public context:\n", 1)[1]
                      .split("\n\nReturn only JSON", 1)[0])


def test_strategy_request_contains_its_exact_authority_and_no_authoring_instruction():
    """Strategy interpretation advertises executable Data and Engineering work without component-authoring instructions."""
    payload = {"objective_summary": "Investigate existing data coverage.", "material_ambiguities": [],
               "tasks": [_task("data", "data_research").model_dump(mode="json")]}
    client = StaticJsonLlmClient((payload,))
    result = _invoke(_session(), client)
    assert result.output.model_dump(mode="json") == payload
    request = client.requests[0]
    context = _public_context(request)
    program = first_slice_programs().for_role(AgentRole.RESEARCH_COORDINATOR)
    assert context["allowed_responsibilities"] == [item.to_dict() for item in responsibilities_for("strategy_research")]
    assert context["session"]["purpose"] == "strategy_research"
    assert request.response_schema["title"] == "StrategyResearchAgenda"
    assert "quant_methods_agent" not in json.dumps(request.response_schema)
    assert request.messages[0].content == program.system_instruction
    assert request.messages[1].content.startswith(program.instruction_for("strategy_agenda"))
    assert program.instruction_for("component_turn") not in request.messages[1].content
    assert "Methods may clarify" not in request.messages[0].content


def test_strategy_boundary_rejects_component_purpose_before_model_call():
    """The isolated qualification seam cannot bypass the session's actual purpose."""
    session = replace(_session(), purpose="component_authoring", implementation_specification=None, scope_envelope={})
    client = StaticJsonLlmClient(())
    with pytest.raises(ValueError, match="requires strategy_research purpose"):
        _invoke(session, client)
    assert client.requests == []


def test_component_request_uses_same_supervisor_with_component_only_responsibilities():
    """A genuine attributed Methods question keeps its permitted component path."""
    _, service, worker, script, _, _ = setup([delegate, question, ask_operator])
    state = start(service)
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert result.turns[1].role == "quant_methods_agent"
    request = script.requests[0]
    context = _public_context(request)
    program = first_slice_programs().for_role(AgentRole.RESEARCH_COORDINATOR)
    assert context["allowed_responsibilities"] == [item.to_dict() for item in responsibilities_for("component_authoring")]
    assert request.messages[0].content == program.system_instruction
    assert request.messages[1].content.startswith(program.instruction_for("component_turn"))
    assert program.instruction_for("strategy_agenda") not in request.messages[1].content
    assert "data_research" not in json.dumps(request.response_schema["$defs"]["AuthoringDelegationChoice"])
    assert len([p for p in first_slice_programs().public_manifest()["programs"]
                if p["role"] == "research_coordinator"]) == 1


def test_valid_schema_does_not_turn_an_inconsistent_summary_into_an_ambiguity():
    """Semantic mistakes remain the model's observable failure, never a coded repair."""
    payload = {"objective_summary": "The human must clarify the intended rule before any work.",
               "material_ambiguities": [], "tasks": [_task("data", "data_research").model_dump(mode="json")]}
    client = StaticJsonLlmClient((payload,))
    result = _invoke(_session(), client)
    assert result.output.model_dump(mode="json") == payload
    assert len(client.requests) == 1


def test_operation_instruction_changes_invalidate_the_same_supervisor_program_pin():
    """Phase text participates in immutable identity and has no missing-key fallback."""
    program = first_slice_programs().for_role(AgentRole.RESEARCH_COORDINATOR)
    changed = replace(program, operation_instructions=tuple(
        (name, text + " Preserve uncertainty." if name == "strategy_agenda" else text)
        for name, text in program.operation_instructions))
    assert changed.program_id == program.program_id
    assert changed.program_digest != program.program_digest
    with pytest.raises(ValueError, match="does not admit operation"):
        program.instruction_for("unadmitted_purpose")


@pytest.mark.parametrize("retention_available", [True, False])
def test_actual_request_separates_catalogue_retention_from_loading(retention_available):
    """Retention facts follow the offered tool; they never enable acquisition or rewrite work."""
    from trader_agents import AgentPhase, ToolCatalogue

    session = replace(_session(), approval_policy={})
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
    client = StaticJsonLlmClient((payload,))
    result = _invoke(session, client, catalogue=catalogue)
    facts = _public_context(client.requests[0])["authority_facts"]
    assert facts["data_evidence_retention"] == {
        "tool_name": "data_create_research_snapshot", "authorized": retention_available,
        "side_effect": "local_mutating" if retention_available else None,
    }
    assert facts["data_loading_within_scope_authorized"] is False
    assert result.output.model_dump(mode="json") == payload
    assert len(client.requests) == 1
