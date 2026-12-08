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
Cohesion rationale: The same scoped request, MCP effects and checkpoint fixtures expose
    the transitions from catalogue choice to source custody, repair and terminal return.
"""

import json
import asyncio

import anyio
from langgraph.checkpoint.memory import InMemorySaver
import pytest

from trader_agents import (
    AgentRole,
    StrategyEngineeringAgent,
    development_model_profiles,
    first_slice_programs,
)
from trader_agents.model_runtime.middleware import NativeEffectUncertain
from trader_agents.checkpointing import specialist_thread_config
from tests.trader_agents.specialists.support.component_engineering import (
    ComponentClient,
    binding,
    script,
    conclusion,
    construction,
    context,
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
        turn("choose_build", {"build_decision": "author"}),
        *construction(1),
    ]
    model_client = script(responses)
    agent = StrategyEngineeringAgent(model_client, binding(client), catalogue)
    result = anyio.run(lambda: agent_run(agent, session, delegation, request))
    assert result.status.value == "ready", result
    program = first_slice_programs().for_role(AgentRole.STRATEGY_ENGINEERING)
    assert all(message.messages[0].content == program.system_instruction_for("component_turn") + "\n\n" + program.instruction_for("component_turn")
               for message in model_client.requests)
    assert client.submissions == 1
    host_steps = ("coding_run_check", "coding_package_candidate", "research_submit_python_revision")
    assert all(not set(host_steps).intersection(message.tool_names) for message in model_client.requests)
    before_write, after_write = model_client.requests[1:3]
    assert "choose_build" not in before_write.tool_names
    assert "coding_write_candidate_file" in before_write.tool_names
    assert "coding_write_candidate_file" in before_write.public_context["assignment"]["continuation"]
    assert "choose a build approach" not in before_write.public_context["assignment"]["continuation"].lower()
    assert "ready_to_check" in after_write.public_context["assignment"]["continuation"]
    assert "ready_to_check" not in model_client.requests[1].tool_names
    assert "ready_to_check" in model_client.requests[2].tool_names
    names = [name for name, _ in client.calls]
    start = names.index("coding_run_check")
    assert tuple(names[start:start + 3]) == host_steps
    assert client.calls[start][1]["check_name"] == "compile"
    assert result.budget_used.model_calls == len(responses)
    submitted = next(
        args for name, args in client.calls if name == "research_submit_python_revision"
    )
    assert submitted["name"] == canonical["brief"].data["definition"]["name"]
    assert (
        submitted["expected_revision"] == 2
        and submitted["operation_key"].startswith("component_submission_")
    )
    assert submitted["candidate_package_id"] == "package-1"
    assert client.calls[-1][0] == "coding_destroy_workspace"
    assert all(
        "adopt" not in name and "define_component" not in name
        for name, _ in client.calls
    )


@pytest.mark.parametrize("changed", ["implementation", "extra_file"])
def test_package_must_match_ready_candidate_before_source_is_submitted(changed):
    """A changed implementation or an unacknowledged file stops independent admission."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    original_call = client.call_tool

    async def changed_package(name, arguments, **kwargs):
        result = await original_call(name, arguments, **kwargs)
        if name == "coding_package_candidate":
            package = result.structuredContent["data"]["candidate_package"]
            if changed == "implementation":
                package["source_hash"] = "b" * 64
            else:
                package["files"].append({"relative_path": "other.py", "content_sha256": "c" * 64})
        return result

    client.call_tool = changed_package
    model = script([turn("choose_build", {"build_decision": "author"}),
                    *construction(1)])
    result = anyio.run(lambda: agent_run(StrategyEngineeringAgent(model, binding(client), catalogue),
                                       session, delegation, request))
    assert result.blockers[0].code == "component_source_mismatch"
    assert client.submissions == 0
    assert client.calls[-1][0] == "coding_destroy_workspace"


def test_empty_refined_search_preserves_initial_comparison_requirement():
    """An empty filtered search cannot erase a candidate from the full component-kind search."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request, disposition="human_review")
    client.catalogue_rows.append({"implementation_uri": "research://postgres/implementation_version/other"})
    model = script([turn("research_search_implementations", {"implementation_kinds": ["allocation"], "query": "absent"}),
                    turn("choose_build", {"build_decision": "author"})])
    result = anyio.run(lambda: agent_run(StrategyEngineeringAgent(model, binding(client), catalogue),
                                        session, delegation, request))
    searches = [args for name, args in client.calls if name == "research_search_implementations"]
    assert len(searches) == 2 and not searches[0].get("query") and searches[1]["query"] == "absent"
    assert "choose_build" not in model.requests[-1].tool_names
    assert result.status.value == "failed"
    assert client.workspace_count == 0


@pytest.mark.parametrize("cleanup_fails", [False, True])
def test_exhausted_repeat_allowance_stops_before_dispatch_and_preserves_cleanup_on_reopen(monkeypatch, cleanup_fails):
    """Repeated reads cannot overspend revisions or obscure the stop during terminal cleanup."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    client.repository_files = {f"src/interface_{index}.py": "interface_contract" for index in range(3)}
    reads = [turn("coding_read_repository_file", {"relative_path": path, "max_bytes": 512})
             for path in client.repository_files]
    responses = [turn("choose_build", {"build_decision": "author"}),
                 reads[0], reads[0], reads[1], reads[1], reads[2], reads[2]]
    model = script(responses)
    agent = StrategyEngineeringAgent(model, binding(client), catalogue)
    checkpointer = InMemorySaver()
    if cleanup_fails:
        from trader_agents.specialists.strategy_engineering import _EngineeringInvocation

        async def unavailable_cleanup(*_args):
            raise RuntimeError("Injected independent cleanup failure")

        monkeypatch.setattr(_EngineeringInvocation, "cleanup", unavailable_cleanup)

    async def run():
        result = await agent_run(agent, session, delegation, request, checkpointer=checkpointer)
        assert result.status.value == "failed"
        assert result.blockers[0].code == "revision_budget_exhausted"
        assert result.budget_used.revisions == 2
        names = [name for name, _ in client.calls]
        assert names.count("coding_read_repository_file") == 5
        assert names.count("coding_destroy_workspace") == int(not cleanup_fails)
        if cleanup_fails:
            assert result.blockers[1].code == "engineering_close_failed"
        before = (len(client.calls), len(model.requests))
        reopened = await agent_run(agent, session, delegation, request, checkpointer=checkpointer)
        assert reopened == result
        assert (len(client.calls), len(model.requests)) == before

    anyio.run(run)


def test_live_repository_reads_survive_following_reads_without_checkpoint_source():
    """A native authoring invocation keeps two repository files and sends each excerpt once."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    first_path, second_path = "src/contract.md", "src/implementation.py"
    first_text, second_text = "interface_contract_excerpt", "implementation_example_excerpt"
    client.repository_files = {first_path: first_text, second_path: second_text}
    build = construction(1)
    reads = [turn("coding_read_repository_file", {"relative_path": path, "max_bytes": 512})
             for path in (first_path, second_path, first_path)]
    model = script([turn("choose_build", {"build_decision": "author"}),
                    *reads, *build])
    agent = StrategyEngineeringAgent(model, binding(client), catalogue)
    saver = InMemorySaver()
    result = anyio.run(lambda: agent_run(agent, session, delegation, request, checkpointer=saver))
    assert result.status.value == "ready", result
    turn_contexts = [next(item.content for item in call.messages if item.type == "human") for call in model.requests]
    assert first_text in turn_contexts[2]
    assert turn_contexts[4].count(first_text) == turn_contexts[4].count(second_text) == 1
    config = specialist_thread_config(session_id=session.session_id, delegation_id=delegation.delegation_id)
    saved = list(saver.list(config))
    assert saved
    assert all(first_text not in str(item.checkpoint) and second_text not in str(item.checkpoint)
               and first_text not in str(item.pending_writes) and second_text not in str(item.pending_writes)
               for item in saved)
    assert sum(name == "coding_read_repository_file" for name, _ in client.calls) == 3
    completed_calls = list(client.calls)
    new_model = script([])
    reopened = StrategyEngineeringAgent(new_model, binding(client), catalogue)
    reopened_result = anyio.run(lambda: agent_run(reopened, session, delegation, request, checkpointer=saver))
    assert reopened_result == result and not new_model.requests
    assert client.calls == completed_calls


@pytest.mark.parametrize("field", ["attempt_id", "build_contract_id", "candidate_revision"])
@pytest.mark.parametrize("matching", [False, True], ids=["foreign", "copied"])
def test_component_workspace_rejects_model_supplied_custody(field, matching):
    """Even copied runtime custody fields cannot enter the model's workspace command."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    identities = {"attempt_id": delegation.attempt_id, "build_contract_id": request.contract_id, "candidate_revision": 0}
    responses = [turn("choose_build", {"build_decision": "author"}),
        turn("coding_create_workspace", {field: identities[field] if matching else "foreign-custody"})]
    agent = StrategyEngineeringAgent(script(responses), binding(client), catalogue)
    result = anyio.run(lambda: agent_run(agent, session, delegation, request))
    assert result.status.value == "failed"
    assert any(issue.code == "model_contract_invalid" for issue in result.blockers)
    assert [args["attempt_id"] for name, args in client.calls if name == "coding_create_workspace"] == [delegation.attempt_id]
    assert client.submissions == 0


def test_component_failed_check_repairs_source_with_same_pins_and_real_remaining_budget():
    """A failed attempt consumes budget; repair creates a new package under unchanged meaning and oracle."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request, fail_first=True)
    responses = [
        turn("choose_build", {"build_decision": "author"}),
        *construction(1),
        turn("change_phase", {"next_phase": "construct"}),
        *construction(2),
    ]
    agent = StrategyEngineeringAgent(
        script(responses), binding(client), catalogue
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
    responses = []
    if disposition == "direct_reuse":
        responses.append(
            turn("choose_build", {"build_decision": "reuse"})
        )
    responses.append(conclusion(client))
    agent = StrategyEngineeringAgent(
        script(responses), binding(client), catalogue
    )
    result = anyio.run(lambda: agent_run(agent, session, delegation, request))
    assert result.status.value == "ready", result
    assert client.submissions == 0 and client.workspace_count == 0
    assert [name for name, _ in client.calls[:4]] == [
        "research_get_component_work", "research_get_component_brief",
        "research_search_implementations", "research_compare_implementation",
    ]
    assert result.budget_used.model_calls == len(responses)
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

        async def cancel_after_effect(name, arguments, **kwargs):
            result = await original_call(name, arguments, **kwargs)
            if name == "research_submit_python_revision":
                raise asyncio.CancelledError("synthetic cancellation after retained source effect")
            return result

        client.call_tool = cancel_after_effect
    initial = [
        turn("choose_build", {"build_decision": "author"}),
        *construction(1),
    ]
    checkpointer = InMemorySaver()
    first = StrategyEngineeringAgent(
        script(initial), binding(client), catalogue
    )
    second = StrategyEngineeringAgent(
        script([]),
        binding(client),
        catalogue,
    )

    async def run():
        with pytest.raises(NativeEffectUncertain if loss == "connection" else asyncio.CancelledError):
            await agent_run(
                first, session, delegation, request, checkpointer=checkpointer
            )
        config = specialist_thread_config(
            session_id=session.session_id, delegation_id=delegation.delegation_id
        )
        retained = await checkpointer.aget_tuple(config)
        pending = retained.checkpoint["channel_values"]["pending_command"]["arguments"]
        assert pending["candidate_package_id"] == "package-1"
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
        script([]),
        binding(client),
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
    from trader_agents.contracts.domain import ToolObservation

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
    observation = ToolObservation(
        call_id="work-read",
        tool_name="research_get_component_work",
        command="research_get_component_work",
        agent_owner="Research Coordinator",
        side_effect="read_only",
        ok=True,
        summary={"working": work},
    )
    update_component_lifecycle(
        state, request=request, name="research_get_component_work", observation=observation
    )
    assert state["effective_max_repairs"] == 0


def test_ready_candidate_is_rejected_when_manual_revision_changes_during_work():
    """Final current-work verification prevents a stale checked candidate being returned as ready."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request, disposition="human_review")
    client.change_on_final_read = True
    responses = [conclusion(client)]
    agent = StrategyEngineeringAgent(
        script(responses), binding(client), catalogue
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
        turn("choose_build", {"build_decision": "author"}),
    ]
    agent = StrategyEngineeringAgent(
        script(responses), binding(client), catalogue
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
        turn("choose_build", {"build_decision": "author"}),
        *construction(1),
    ]
    checkpointer = InMemorySaver()
    first = StrategyEngineeringAgent(
        script(initial), binding(client), catalogue
    )
    model = script([])
    second = StrategyEngineeringAgent(model, binding(client), catalogue)

    async def run():
        with pytest.raises(NativeEffectUncertain):
            await agent_run(
                first, session, delegation, request, checkpointer=checkpointer
            )
        with pytest.raises(NativeEffectUncertain):
            await agent_run(second, session, delegation, request, checkpointer=checkpointer)

    anyio.run(run)
    assert client.submissions == 1 and not model.requests


def test_component_model_context_hides_strategy_and_human_mutations():
    """The model sees the same capability boundary that deterministic call policy enforces."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    model = script([conclusion(client, status="blocked")])
    agent = StrategyEngineeringAgent(model, binding(client), catalogue)
    anyio.run(lambda: agent_run(agent, session, delegation, request))
    names = set(model.requests[0].tool_names)
    assert "research_get_component_brief" in names
    assert not names & {
        "research_register_strategy_implementation",
        "research_validate_strategy_implementation",
        "research_define_component",
        "research_validate_component",
        "research_adopt_component",
    }


def test_unobserved_candidate_check_stays_charged_and_is_never_repeated():
    """A fresh native graph stops after a lost isolated check and releases the exact workspace."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    original = client.call_tool

    async def lose_check(name, arguments, **kwargs):
        result = await original(name, arguments, **kwargs)
        if name == "coding_run_check":
            raise ConnectionError("test-only acknowledgement loss after the isolated check")
        return result

    client.call_tool = lose_check
    steps = [turn("choose_build", {"build_decision": "author"}),
             *construction(1)]
    first = StrategyEngineeringAgent(script(steps), binding(client), catalogue)
    replacement = script([])
    fresh = StrategyEngineeringAgent(replacement, binding(client), catalogue)
    checkpoint = InMemorySaver()

    async def run():
        with pytest.raises(NativeEffectUncertain):
            await agent_run(first, session, delegation, request, checkpointer=checkpoint)
        config = specialist_thread_config(session_id=session.session_id, delegation_id=delegation.delegation_id)
        pending = (await checkpoint.aget_tuple(config)).checkpoint["channel_values"]
        assert pending["pending_command"]["tool_name"] == "coding_run_check"
        result = await agent_run(fresh, session, delegation, request, checkpointer=checkpoint)
        assert result.budget_used.tool_calls == pending["budget_usage"]["tool_calls"] + 1
        return result

    result = anyio.run(run)
    assert result.status.value == "blocked" and result.blockers[0].code == "engineering_check_unobserved"
    assert [name for name, _ in client.calls].count("coding_run_check") == 1
    assert client.calls[-1][0] == "coding_destroy_workspace"
    assert not replacement.requests and client.submissions == 0


def test_component_engineering_rejects_strategy_session_before_model_or_tool_use():
    """An exact component request cannot borrow a strategy session's separate capability authority."""
    from dataclasses import replace

    canonical, catalogue, session, delegation, request = context()
    strategy_session = replace(session, purpose="strategy_research", implementation_ref="strategy-version")
    client = ComponentClient(canonical, catalogue, request)
    model = script([])
    agent = StrategyEngineeringAgent(model, binding(client), catalogue)
    with pytest.raises(ValueError, match="component_authoring session"):
        anyio.run(lambda: agent_run(agent, strategy_session, delegation, request))
    assert not model.requests and not client.calls


@pytest.mark.parametrize("operation", ["sector", "numerical", "bars"])
def test_signal_interface_reaches_engineering_before_any_candidate_write(operation):
    """The first model turn receives the actual installed interface and a matching factory."""
    from inspect import getsource

    from trader.predictions import SessionSignal
    from trader_research.methodology.signal_interfaces import NamedObservationSignal
    from trader.signals import Bar, Signal, SignalEvaluation
    from tests.trader_research.experiments.support.component_authoring import _setup, bar_context, qualified_context

    canonical = {"sector": lambda: _setup("momentum"), "numerical": qualified_context, "bars": bar_context}[operation]()
    _, catalogue, session, delegation, request = context(canonical)
    client = ComponentClient(canonical, catalogue, request)
    model = script([conclusion(client, status="blocked")])
    anyio.run(lambda: agent_run(StrategyEngineeringAgent(model, binding(client), catalogue),
                                session, delegation, request))
    packet = json.loads(next(message.content for message in model.requests[0].messages if message.type == "human"))
    interface = packet["lifecycle"]["signal_interface"]
    if operation == "bars":
        from trader_standard.bar_signals import compute_signal_evaluations

        assert packet["lifecycle"]["bar_assignment"] == {
            "calculation": "Latest close minus the preceding close.", "window": 2, "horizon_sessions": 1, "output_units": "price",
            "score_comparison": "relative",
        }
        for cls in (Bar, Signal, SignalEvaluation, compute_signal_evaluations):
            assert getsource(cls) in interface["source"]
        assert interface["caller"] == "trader_standard.bar_signals.compute_signal_evaluations"
        assert "class CloseChange(Signal)" in interface["example"]
    else:
        assert interface["source"] == getsource(SessionSignal if operation == "sector" else NamedObservationSignal)
    assert "def build_component(parameters)" in interface["example"]


def test_component_prerequisites_are_accounted_before_the_first_model_choice():
    """The first model choice has verified authority and meaning without two model calls."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    model = script([conclusion(client, status="blocked")])
    result = anyio.run(lambda: agent_run(StrategyEngineeringAgent(model, binding(client), catalogue),
                                       session, delegation, request))
    assert [name for name, _ in client.calls] == [
        "research_get_component_work", "research_get_component_brief", "research_search_implementations"]
    packet = json.loads(next(message.content for message in model.requests[0].messages if message.type == "human"))
    assert packet["lifecycle"]["component_brief_verified"]
    assert packet["lifecycle"]["component_authority_verified"]
    assert packet["budget_used"]["tool_calls"] >= 2
    assert result.budget_used.model_calls == 1
    assert "research_search_implementations" in model.requests[0].tool_names
    assert "choose_build" in model.requests[0].tool_names
    assert result.status.value == "failed"
    assert result.blockers[0].code == "engineering_work_unfinished"


def test_unavailable_runner_stops_before_another_model_call_and_cleans_workspace():
    """Infrastructure failure returns a blocker without spending inference on source repairs."""
    canonical, catalogue, session, delegation, request = context()

    class UnavailableRunnerClient(ComponentClient):
        async def call_tool(self, name, arguments, **kwargs):
            result = await super().call_tool(name, arguments, **kwargs)
            if name == "coding_run_check":
                result.isError = True
                result.structuredContent.update(ok=False, data={}, errors=[{
                    "code": "coding_check_unavailable", "message": "Runner unavailable."}])
            return result

    client = UnavailableRunnerClient(canonical, catalogue, request)
    responses = [turn("choose_build", {"build_decision": "author"}),
                 *construction(1)]
    model = script(responses)
    result = anyio.run(lambda: agent_run(StrategyEngineeringAgent(model, binding(client), catalogue),
                                       session, delegation, request))
    assert result.status.value == "failed"
    assert result.blockers[0].code == "engineering_infrastructure_unavailable"
    assert len(model.requests) == len(responses)
    assert client.submissions == 0
    assert client.calls[-1][0] == "coding_destroy_workspace"


@pytest.mark.parametrize("operation,allowed", [("coding_create_workspace", False), ("unsupported_solver", True)])
def test_missing_capability_must_not_be_an_existing_work_step(operation, allowed):
    """Known operations remain work to do, while an absent required capability may block."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    final = conclusion(client, status="blocked")
    final.tool_calls[0]["args"]["blockers"] = [{"code": "capability_unavailable", "message": "Required capability unavailable.",
                                              "details": {"operation": operation}}]
    result = anyio.run(lambda: agent_run(StrategyEngineeringAgent(script([final]), binding(client), catalogue),
                                       session, delegation, request))
    assert result.status.value == ("blocked" if allowed else "failed")
    assert client.submissions == 0


def test_component_semantic_question_can_stop_without_inventing_a_definition():
    """A specific unresolved mathematical choice goes back to its owner without coding."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    final = conclusion(client, status="blocked")
    final.tool_calls[0]["args"].update(
        blockers=[{"code": "definition_decision_required", "message": "The interface cannot express the required timing."}],
        unresolved_questions=["Which permitted input supplies the required information cutoff?"])
    result = anyio.run(lambda: agent_run(StrategyEngineeringAgent(script([final]), binding(client), catalogue),
                                       session, delegation, request))
    assert result.status.value == "blocked"
    assert client.submissions == 0


def test_preparation_rechecks_permission_before_the_first_model_call():
    """Revocation after a prerequisite read stops before another tool or model call."""
    from trader_agents.mcp.policy import PolicyViolation
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    model = script([])
    async def guard(_request):
        if client.calls:
            raise PolicyViolation("work_revoked", "Work permission was revoked.")
    result = anyio.run(lambda: agent_run(
        StrategyEngineeringAgent(model, binding(client), catalogue, request_guard=guard),
        session, delegation, request))
    assert result.status.value == "failed"
    assert [name for name, _ in client.calls] == ["research_get_component_work"]
    assert not model.requests


def test_interrupted_prerequisite_reopens_with_original_tool_accounting():
    """A lost read is charged and replayed before model judgment, with no candidate effect."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    original = client.call_tool
    interrupted = False
    async def lose_read(name, arguments=None, **kwargs):
        nonlocal interrupted
        result = await original(name, arguments, **kwargs)
        if name == "research_get_component_work" and not interrupted:
            interrupted = True
            raise asyncio.CancelledError()
        return result
    client.call_tool = lose_read
    saver = InMemorySaver()
    first_model = script([])
    async def run():
        with pytest.raises(asyncio.CancelledError):
            await agent_run(StrategyEngineeringAgent(first_model, binding(client), catalogue),
                            session, delegation, request, checkpointer=saver)
        model = script([conclusion(client, status="blocked")])
        result = await agent_run(StrategyEngineeringAgent(model, binding(client), catalogue),
                                 session, delegation, request, checkpointer=saver)
        assert result.budget_used.tool_calls >= 4
        assert model.requests[0].public_context["lifecycle"]["component_brief_verified"]
    anyio.run(run)
    assert not first_model.requests and client.submissions == 0
    assert [name for name, _ in client.calls].count("research_get_component_work") == 2


def test_native_batch_admits_only_first_call_without_retaining_omitted_source():
    """A valid multi-proposal response advances one effect, charging no omitted commands."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    build = construction(1)
    batch = build[0].model_copy(deep=True)
    omitted = build[0].model_copy(deep=True)
    omitted.tool_calls[0]["args"]["content"] = "omitted-source-never-persisted"
    batch.tool_calls.extend(omitted.tool_calls)
    model = script([turn("choose_build", {"build_decision": "author"}),
                    batch, *build[1:]])
    saver = InMemorySaver()
    result = anyio.run(lambda: agent_run(StrategyEngineeringAgent(model, binding(client), catalogue),
                                       session, delegation, request, checkpointer=saver))
    assert result.status.value == "ready", result
    assert result.budget_used.model_calls == 1 + len(build)
    writes = [args for name, args in client.calls if name == "coding_write_candidate_file"]
    assert len(writes) == 1 and writes[0]["content"] == "candidate_source_1"
    assert "omitted-source-never-persisted" not in repr((saver.storage, saver.blobs, saver.writes))
    assert "executes ONLY THE FIRST proposal" in model.requests[0].messages[0].content
    assert all("omitted-source-never-persisted" not in str(r.messages) for r in model.requests)


def test_unknown_batch_member_rejects_all_model_selected_work():
    """A valid first proposal does not conceal a foreign operation later in the batch."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    batch = turn("choose_build", {"build_decision": "author"})
    batch.tool_calls.append({"name": "foreign_operation", "args": {}, "id": "foreign"})
    model = script([batch])
    result = anyio.run(lambda: agent_run(StrategyEngineeringAgent(model, binding(client), catalogue),
                                       session, delegation, request))
    assert result.status.value == "failed"
    assert [name for name, _ in client.calls] == ["research_get_component_work", "research_get_component_brief", "research_search_implementations"]
    assert result.budget_used.model_calls == 1 and client.submissions == 0


@pytest.mark.parametrize("kind", ["oversized", "unauthorised_first"])
def test_native_batch_does_not_skip_rejected_first_or_exceed_bound(kind):
    """Admission preserves order and its limit instead of searching a batch for a usable effect."""
    canonical, catalogue, session, delegation, request = context()
    client = ComponentClient(canonical, catalogue, request)
    search = turn("choose_build", {"build_decision": "author"})
    if kind == "oversized":
        batch = search.model_copy(deep=True)
        batch.tool_calls = [search.tool_calls[0].copy() for _ in range(9)]
    else:
        batch = turn("research_search_implementations", {"implementation_kinds": ["signal"]})
        batch.tool_calls.extend(search.tool_calls)
    result = anyio.run(lambda: agent_run(StrategyEngineeringAgent(script([batch]), binding(client), catalogue),
                                       session, delegation, request))
    assert result.status.value == "failed" and result.budget_used.model_calls == 1
    assert [name for name, _ in client.calls] == ["research_get_component_work", "research_get_component_brief", "research_search_implementations"]
