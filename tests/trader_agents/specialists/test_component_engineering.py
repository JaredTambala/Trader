"""Component authoring and recovery in the existing Engineering specialist graph.

Subject: Canonical brief/authority reads, catalogue choice, inert source submission,
    exact independent-check returns, bounded repair and pending-command recovery.
Level: In-process LangGraph and deterministic role policy.
Collaborators: Real canonical meaning and synthetic human decision services;
    static model outputs, explicit MCP/check doubles and in-memory checkpoints.
Guarantees: No semantic edits, approval impersonation, extra source dispatch on
    recovery or ready conclusions without the actual matching checked pins.
Non-goals: Real model competence, container/worker execution and Postgres durability;
    those gates are exercised separately by the managed service/tool suites.
"""

import json
import asyncio

import anyio
from langgraph.checkpoint.memory import InMemorySaver
import pytest

from trader_agents import (
    AgentRole,
    StaticJsonLlmClient,
    StrategyEngineeringAgent,
    StructuredModelRunner,
    development_model_profiles,
    first_slice_programs,
)
from trader_agents.specialists.component_engineering import ComponentSubmissionUncertain
from trader_agents.checkpointing import specialist_thread_config
from tests.trader_agents.specialists.support.component_engineering import (
    ComponentClient,
    conclusion,
    construction,
    context,
    investigation,
    turn,
)


def agent_run(agent, session, delegation, request, *, checkpointer=None):
    """Run the actual specialist graph with its admitted program/profile identities."""
    program = first_slice_programs().for_role(AgentRole.STRATEGY_ENGINEERING)
    return agent.run(
        session=session,
        delegation=delegation,
        build_contract=request,
        program=program,
        profile=development_model_profiles().get(program.model_profile_id),
        checkpointer=checkpointer,
    )


def test_component_authoring_returns_exact_checked_source_and_closes_workspace():
    """The model uses the existing construction loop and returns independent evidence without adoption."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    responses = [
        *investigation(request),
        {
            "action": "choose_build",
            "public_rationale": "No compatible candidate exists.",
            "build_decision": "author",
        },
        *construction(request, delegation, 1),
        conclusion(client),
    ]
    agent = StrategyEngineeringAgent(
        StructuredModelRunner(StaticJsonLlmClient(responses)), client, catalogue
    )
    result = anyio.run(lambda: agent_run(agent, session, delegation, request))
    assert result.status.value == "ready", result
    assert client.submissions == 1
    submitted = next(
        args for name, args in client.calls if name == "research_submit_python_revision"
    )
    assert submitted["name"] == canonical["brief"].data["definition"]["name"]
    assert (
        submitted["expected_revision"] == 2
        and submitted["operation_key"] != "model-key-is-not-authority"
    )
    assert client.calls[-1][0] == "coding_destroy_workspace"
    assert all(
        "adopt" not in name and "define_component" not in name
        for name, _ in client.calls
    )


@pytest.mark.parametrize("field", ["attempt_id", "build_contract_id"])
@pytest.mark.parametrize("matching", [False, True], ids=["foreign", "copied"])
def test_component_workspace_rejects_model_supplied_custody(field, matching):
    """Even copied runtime custody fields cannot enter the model's workspace command."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    identities = {"attempt_id": delegation.attempt_id, "build_contract_id": request.contract_id}
    responses = [*investigation(request), {"action": "choose_build",
        "public_rationale": "No compatible candidate exists.", "build_decision": "author"},
        turn("coding_create_workspace", {field: identities[field] if matching else "foreign-custody"})]
    agent = StrategyEngineeringAgent(StructuredModelRunner(StaticJsonLlmClient(responses)), client, catalogue)
    result = anyio.run(lambda: agent_run(agent, session, delegation, request))
    assert result.status.value == "failed"
    assert any(issue.code == "runtime_owned_workspace_custody" for issue in result.blockers)
    assert not any(name == "coding_create_workspace" for name, _ in client.calls)
    assert client.submissions == 0


def test_component_failed_check_repairs_source_with_same_pins_and_real_remaining_budget():
    """A failed attempt consumes budget; repair creates a new package under unchanged meaning and oracle."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request, fail_first=True)
    responses = [
        *investigation(request),
        {
            "action": "choose_build",
            "public_rationale": "No exact candidate exists.",
            "build_decision": "author",
        },
        *construction(request, delegation, 1),
        {
            "action": "change_phase",
            "public_rationale": "Fix code while preserving the expected answer.",
            "next_phase": "construct",
        },
        turn("research_get_component_work"),
        *construction(request, delegation, 2),
        conclusion(client),
    ]
    agent = StrategyEngineeringAgent(
        StructuredModelRunner(StaticJsonLlmClient(responses)), client, catalogue
    )
    result = anyio.run(lambda: agent_run(agent, session, delegation, request))
    assert result.status.value == "ready", result
    submissions = [
        args for name, args in client.calls if name == "research_submit_python_revision"
    ]
    assert len(submissions) == 2
    assert submissions[0]["definition_ref"] == submissions[1]["definition_ref"]
    assert submissions[0]["formal_report_ref"] == submissions[1]["formal_report_ref"]
    assert submissions[1]["previous_implementation_ref"]["uri"].endswith(
        "component-test-1"
    )
    assert submissions[0]["operation_key"] != submissions[1]["operation_key"]
    workspace_attempts = [
        args["attempt_id"]
        for name, args in client.calls
        if name == "coding_create_workspace"
    ]
    assert workspace_attempts == [delegation.attempt_id, delegation.attempt_id]


@pytest.mark.parametrize("disposition", ["human_review", "direct_reuse"])
def test_checked_existing_candidate_does_not_trigger_unnecessary_source_execution(
    disposition,
):
    """Existing exact checks can return for human review; adopted exact versions can be reused."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request, disposition=disposition)
    responses = [
        *investigation(request),
        turn(
            "research_compare_implementation",
            {"implementation_ref": client.implementation_pin["uri"]},
        ),
    ]
    if disposition == "direct_reuse":
        responses.append(
            {
                "action": "choose_build",
                "public_rationale": "Exact current adoption and check match.",
                "build_decision": "reuse",
            }
        )
    responses.append(conclusion(client))
    agent = StrategyEngineeringAgent(
        StructuredModelRunner(StaticJsonLlmClient(responses)), client, catalogue
    )
    result = anyio.run(lambda: agent_run(agent, session, delegation, request))
    assert result.status.value == "ready", result
    assert client.submissions == 0 and client.workspace_count == 0
    compared = next(
        args for name, args in client.calls if name == "research_compare_implementation"
    )
    assert compared["component_pins"] == request.pins.model_dump(mode="json")
    assert "build_contract" not in compared


@pytest.mark.parametrize("loss", ["connection", "cancellation"])
def test_pending_source_submission_recovers_lost_reply_before_any_new_model_choice(loss):
    """Restart after cancellation or reply loss resolves the original source without repeating execution."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request, lose_reply=loss == "connection")
    if loss == "cancellation":
        original_call = client.call_tool

        async def cancel_after_effect(name, arguments):
            result = await original_call(name, arguments)
            if name == "research_submit_python_revision":
                raise asyncio.CancelledError("synthetic cancellation after retained source effect")
            return result

        client.call_tool = cancel_after_effect
    initial = [
        *investigation(request),
        {
            "action": "choose_build",
            "public_rationale": "Construct the accepted meaning.",
            "build_decision": "author",
        },
        *construction(request, delegation, 1),
    ]
    checkpointer = InMemorySaver()
    first = StrategyEngineeringAgent(
        StructuredModelRunner(StaticJsonLlmClient(initial)), client, catalogue
    )
    second = StrategyEngineeringAgent(
        StructuredModelRunner(StaticJsonLlmClient([conclusion(client)])),
        client,
        catalogue,
    )

    async def run():
        with pytest.raises(ComponentSubmissionUncertain if loss == "connection" else asyncio.CancelledError):
            await agent_run(
                first, session, delegation, request, checkpointer=checkpointer
            )
        config = specialist_thread_config(
            session_id=session.session_id, delegation_id=delegation.delegation_id
        )
        retained = await checkpointer.aget_tuple(config)
        lifecycle = retained.checkpoint["channel_values"]["lifecycle"]
        assert lifecycle["pending_submission"]["candidate_package_id"] == "package-1"
        assert "candidate_source_1" not in json.dumps(retained.checkpoint, default=str)
        result = await agent_run(
            second, session, delegation, request, checkpointer=checkpointer
        )
        assert result.status.value == "ready", result
        return result

    anyio.run(run)
    assert client.submissions == 1 and client.workspace_count == 1


def test_changed_manual_revision_stops_before_catalogue_or_construction():
    """A manual successor makes the delegated revision stale before a new coding effect."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    client.revision += 1
    agent = StrategyEngineeringAgent(
        StructuredModelRunner(StaticJsonLlmClient(investigation(request))),
        client,
        catalogue,
    )
    result = anyio.run(lambda: agent_run(agent, session, delegation, request))
    assert result.status.value == "failed"
    assert [name for name, _ in client.calls] == ["research_get_component_work"]


def test_component_request_rejects_semantic_duplicates_and_boolean_revision():
    """Invocation context cannot smuggle editable equations or coerce a boolean working revision."""
    _, _, _, _, request = context()
    for extra in ({"parameters": {"cap": "0.9"}}, {"expected_revision": True}):
        with pytest.raises(ValueError):
            type(request).model_validate({**request.model_dump(mode="json"), **extra})
    assert "parameters" not in json.dumps(request.model_dump(mode="json"))


def test_repair_limit_is_reduced_by_consumed_human_authority():
    """A caller requesting two repairs cannot manufacture attempts beyond the actual human grant."""
    from trader_agents.specialists.component_engineering import (
        initial_component_lifecycle,
        update_component_lifecycle,
    )
    from trader_agents.contracts.domain import ToolCallProposal, ToolObservation

    _, _, _, delegation, request = context()
    state = {"repair_count": 0, **initial_component_lifecycle(request, delegation)}
    work = {
        "working_id": request.working_id,
        "definition_ref": request.pins.definition_ref.to_dict(),
        "authorization_receipt_id": request.authorization_receipt_id,
        "revision": request.expected_revision,
        "authorization_budget": {
            "authorization_receipt_id": request.authorization_receipt_id,
            "remaining_attempts": 1,
            "max_wall_time_seconds": 30,
        },
        "latest_attempt": None,
    }
    proposal = ToolCallProposal.model_validate(
        turn("research_get_component_work")["tool_call"]
    )
    observation = ToolObservation(
        call_id=proposal.call_id,
        tool_name=proposal.tool_name,
        command=proposal.tool_name,
        agent_owner="Research Coordinator",
        side_effect="read_only",
        ok=True,
        summary={"working": work},
    )
    update_component_lifecycle(
        state, request=request, proposal=proposal, observation=observation
    )
    assert state["effective_max_repairs"] == 0


def test_ready_candidate_is_rejected_when_manual_revision_changes_during_work():
    """Final current-work verification prevents a stale checked candidate being returned as ready."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request, disposition="human_review")
    client.change_on_final_read = True
    responses = [
        *investigation(request),
        turn(
            "research_compare_implementation",
            {"implementation_ref": client.implementation_pin["uri"]},
        ),
        conclusion(client),
    ]
    agent = StrategyEngineeringAgent(
        StructuredModelRunner(StaticJsonLlmClient(responses)), client, catalogue
    )
    result = anyio.run(lambda: agent_run(agent, session, delegation, request))
    assert result.status.value == "failed"
    assert result.blockers[0].code == "component_work_stale"
    assert client.submissions == 0


def test_exhausted_authority_denies_workspace_creation_before_effect():
    """A model's authoring choice cannot replenish the actual human source budget."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    client.remaining_override = 0
    responses = [
        *investigation(request),
        {
            "action": "choose_build",
            "public_rationale": "Try authoring.",
            "build_decision": "author",
        },
        construction(request, delegation, 1)[0],
    ]
    agent = StrategyEngineeringAgent(
        StructuredModelRunner(StaticJsonLlmClient(responses)), client, catalogue
    )
    result = anyio.run(lambda: agent_run(agent, session, delegation, request))
    assert result.status.value == "failed"
    assert client.workspace_count == client.submissions == 0


def test_unresolved_retained_source_is_not_dispatched_again():
    """An ambiguous retained effect stops recovery instead of being mistaken for absence."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request, lose_reply=True)
    client.recovery_status = "ambiguous"
    initial = [
        *investigation(request),
        {
            "action": "choose_build",
            "public_rationale": "Construct the accepted meaning.",
            "build_decision": "author",
        },
        *construction(request, delegation, 1),
    ]
    checkpointer = InMemorySaver()
    first = StrategyEngineeringAgent(
        StructuredModelRunner(StaticJsonLlmClient(initial)), client, catalogue
    )
    model = StaticJsonLlmClient([])
    second = StrategyEngineeringAgent(StructuredModelRunner(model), client, catalogue)

    async def run():
        with pytest.raises(ComponentSubmissionUncertain):
            await agent_run(
                first, session, delegation, request, checkpointer=checkpointer
            )
        return await agent_run(
            second, session, delegation, request, checkpointer=checkpointer
        )

    result = anyio.run(run)
    assert result.status.value == "failed"
    assert result.blockers[0].code == "component_attempt_reconciliation_required"
    assert client.submissions == 1 and not model.requests


def test_component_model_context_hides_strategy_and_human_mutations():
    """The model sees the same capability boundary that deterministic call policy enforces."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    model = StaticJsonLlmClient([conclusion(client, status="blocked")])
    agent = StrategyEngineeringAgent(StructuredModelRunner(model), client, catalogue)
    anyio.run(lambda: agent_run(agent, session, delegation, request))
    user_context = json.loads(
        model.requests[0]
        .messages[-1]
        .content.split("Public context:\n", 1)[1]
        .split("\n\nReturn only JSON", 1)[0]
    )
    names = {item["name"] for item in user_context["available_tools"]}
    assert "research_get_component_brief" in names
    assert not names & {
        "research_register_strategy_implementation",
        "research_validate_strategy_implementation",
        "research_define_component",
        "research_validate_component",
        "research_adopt_component",
    }


def test_component_engineering_rejects_strategy_session_before_model_or_tool_use():
    """An exact component request cannot borrow a strategy session's separate capability authority."""
    from dataclasses import replace

    canonical, catalogue, session, delegation, request = context()
    strategy_session = replace(session, purpose="strategy_research", implementation_ref="strategy-version")
    client = ComponentClient(canonical, catalogue, request)
    model = StaticJsonLlmClient([])
    agent = StrategyEngineeringAgent(StructuredModelRunner(model), client, catalogue)
    with pytest.raises(ValueError, match="component_authoring session"):
        anyio.run(lambda: agent_run(agent, strategy_session, delegation, request))
    assert not model.requests and not client.calls
