"""Native Engineering across actual MCP custody, admission and reply-loss recovery.

Subject: An accepted component from inert workspace source to checked handoff.
Level: Native agent integration through actual SDK and managed Linux workers.
Collaborators: Canonical Research services, real connected MCP sessions, real files
    and independent source admission. The model and candidate-check runner are scripted.
Guarantees: Exact byte recovery, one source admission, independent case pins,
    workspace cleanup and no self-adoption.
Non-goals: Docker candidate-check isolation, real-model judgment and production approval.
"""

from dataclasses import replace
import sys

import anyio
from langgraph.checkpoint.memory import InMemorySaver
from mcp.shared.memory import create_connected_server_and_client_session
import pytest

from trader_agents import AgentRole, StrategyEngineeringAgent, build_delegation, first_slice_tool_catalogue
from trader_agents.checkpointing import specialist_thread_config
from trader_agents.contracts.component_engineering import ComponentEngineeringRequest
from trader_agents.mcp.runtime import McpSessionBinding, MUTATION_REASON_FIELD
from trader_agents.model_runtime.middleware import NativeEffectUncertain
from trader_agents.model_runtime.profiles import development_model_profiles
from trader_agents.model_runtime.programs import first_slice_programs
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.runtime.composition import build_coding_workspace_service_provider
from trader_research.coding import ContainerExecution
from trader_research.governance import AgentBudget, ComponentPins
from tests.trader_agents.support.native_model import ScriptedChatModel, native_tool_call
from tests.trader_agents.support.runtime_contracts import _session, _task
from tests.trader_mcp.tools.experiments.test_authoring_tools import _setup
from tests.trader_research.experiments.support.component_authoring import SIGNAL


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual managed worker requires Linux")
_ROLE = AgentRole.STRATEGY_ENGINEERING
_WRITE = "coding_write_candidate_file"
_STATUS = "coding_get_candidate_write_status"
_SUBMIT = "research_submit_python_revision"
_SOURCE_SENTINEL = "from trader_standard.predictions import ranked_session_return"


class _CandidateCheckDouble:
    """Keep workspace-check output inert while independent managed admission runs real source."""

    def run(self, **kwargs):
        """Return an explicit in-process fixture result."""
        return ContainerExecution(0, "Candidate-check fixture", "")


class _RecoverableSdk:
    """Lose one selected acknowledgement after the real SDK completes dispatch."""

    def __init__(self, lose):
        self.lose = lose
        self.calls = []
        self.outputs = {}
        self.session = None

    async def list_tools(self, **kwargs):
        return await self.session.list_tools(**kwargs)

    async def call_tool(self, name, arguments, **kwargs):
        self.calls.append(name)
        result = await self.session.call_tool(name, arguments, **kwargs)
        assert result.structuredContent is not None
        self.outputs[name] = result.structuredContent
        if name == self.lose and self.calls.count(name) == 1:
            assert result.structuredContent["ok"] or result.structuredContent.get("data", {}).get("implementation_validation_report"), result.structuredContent
            raise ConnectionError("test-only loss after the actual tool returned")
        return result


def _steps(sdk, request, delegation, *, source=SIGNAL, version="1"):
    def command(name, arguments=None, *, effect=False):
        payload = dict(arguments or {})
        if effect:
            payload[MUTATION_REASON_FIELD] = "Perform the exact bounded candidate work."
        return native_tool_call(name, payload, call_id=name)

    def use_workspace(name, args=None):
        def step(public):
            workspace = sdk.outputs["coding_create_workspace"]["data"]["workspace"]
            assert workspace["attempt_id"] == delegation.attempt_id
            assert workspace["build_contract_id"] == request.contract_id
            assert _STATUS not in public.tool_names
            proposal = command(name, {"workspace_id": workspace["workspace_id"], **(args or {})}, effect=True)
            if name == _WRITE:
                omitted = command(name, {"workspace_id": workspace["workspace_id"],
                    "relative_path": "omitted.py", "content": "omitted-source-must-never-execute"}, effect=True)
                proposal.tool_calls.extend(omitted.tool_calls)
            return proposal
        return step

    def handoff(public):
        assert "ready_to_check" in public.tool_names
        return command("ready_to_check", {"implementation_path": "implementation.py", "version": version,
                       "factory_name": "build_component", "timeout_seconds": 120})

    return [
        command("choose_build", {"build_decision": "author"}),
        use_workspace(_WRITE, {"relative_path": "implementation.py", "content": source}),
        handoff,
    ]


@pytest.mark.parametrize("loss", [_WRITE, _SUBMIT, "repair", "rejected_reply_loss", "fresh_repair", "seed"])
def test_actual_component_graph_recovers_checked_source_without_reexecution(tmp_path, loss):
    """Recover exact effects or admit a fresh revision against the original managed checks."""
    sources = tmp_path / "visible"
    environment = replace(load_local_environment("env.template"), allow_coding_workspace=True,
        coding_workspace_root=tmp_path / "private", coding_repository_root=tmp_path / "repository",
        coding_repository_revision="review-fixture", coding_container_image="test@sha256:" + "a" * 64)
    (tmp_path / "repository").mkdir()
    coding = build_coding_workspace_service_provider(environment, investigation_sources=sources)()
    ctx, server, trusted, _, _, _ = _setup(tmp_path, "strategy_engineering_agent", accepted=True,
        selected=True, timeout=120, coding_service=coding)
    coding.runner = _CandidateCheckDouble()
    catalogue = first_slice_tool_catalogue()
    program = first_slice_programs().for_role(_ROLE)
    profile = development_model_profiles().get(program.model_profile_id)
    session = replace(_session(), purpose="component_authoring", implementation_specification=None,
                      implementation_ref=None, scope_envelope={}, tool_catalog_id=catalogue.catalogue_id, model_profile_id=profile.profile_id,
                      budget=AgentBudget(24, 24, 150_000, 600, 20, 2, 1))
    delegation = build_delegation(session_id=session.session_id, branch_id="actual-component",
        task=_task("component", _ROLE.value, mutation_requested=True), required_input_refs=[],
        permitted_side_effects=["read_only", "local_mutating"], reserved_model_calls=24, reserved_tool_calls=24,
        reserved_tokens=session.budget.max_tokens, reserved_duration_ms=600_000, reserved_mutations=20, reserved_revisions=2, attempt=1)
    trusted[0] = replace(trusted[0], delegation_id=delegation.delegation_id, attempt_id=delegation.attempt_id,
                         actor="agent:" + delegation.attempt_id)
    grant = ctx["human"].read(ctx["working_id"]).receipts[-1]
    request = ComponentEngineeringRequest(session_id=session.session_id, branch_id=delegation.branch_id,
        conversation_id=trusted[0].conversation_id, working_id=ctx["working_id"], pins=ComponentPins.model_validate(grant.pins.model_dump(mode="json")),
        expected_revision=2, authorization_receipt_id=grant.receipt_id, max_repairs=1)
    sdk, saver = _RecoverableSdk(_SUBMIT if loss == "rejected_reply_loss" else loss), InMemorySaver()

    async def reopen(steps):
        async with create_connected_server_and_client_session(server) as connection:
            sdk.session = connection
            model = ScriptedChatModel(steps=steps, model_name=profile.model)
            agent = StrategyEngineeringAgent(model, McpSessionBinding(sdk, _ROLE, 120), catalogue)
            try:
                return await agent.run(session=session, delegation=delegation, build_contract=request,
                                       program=program, profile=profile, checkpointer=saver)
            except NativeEffectUncertain as error:
                return error

    async def run():
        nonlocal delegation, request
        steps = _steps(sdk, request, delegation)
        if loss == "seed":
            from hashlib import sha256
            import json

            sources.mkdir(exist_ok=True)
            (sources / "draft-source.py").write_text(SIGNAL)
            (sources / "review.json").write_text(json.dumps({"implementation_seed": sha256(SIGNAL.encode()).hexdigest()}))
            return await reopen([steps[0], steps[-1]])
        if loss in {"repair", "rejected_reply_loss", "fresh_repair"}:
            broken = SIGNAL.replace("return ranked_session_return(inputs, **self.parameters)",
                                    'return ranked_session_return(inputs, **{**self.parameters, "negate": True})')
            bad = _steps(sdk, request, delegation, source=broken)
            if loss == "fresh_repair":
                await reopen(bad)
                previous = ctx["human"].read(ctx["working_id"]).attempts[-1]
                assert previous.status == "failed"
                delegation = delegation.model_copy(update={"attempt_id": "fresh", "delegation_id": "fresh-delegation"})
                trusted[0] = replace(trusted[0], delegation_id=delegation.delegation_id,
                                     attempt_id=delegation.attempt_id, actor="agent:" + delegation.attempt_id)
                request = request.model_copy(update={"expected_revision": previous.revision})
                correction = _steps(sdk, request, delegation, version="2")
                def choose(public):
                    lifecycle = public.public_context["lifecycle"]
                    assert lifecycle["failed_cases"]
                    assert lifecycle["repair_predecessor"] == previous.implementation_ref.to_dict()
                    return correction[0]
                return await reopen([choose, *correction[1:]])
            successor = _steps(sdk, request, delegation, version="2")
            def repair(public):
                evidence = [item["summary"]["implementation_validation_report"]
                    for item in public.public_context["observations"]
                    if "implementation_validation_report" in item.get("summary", {})]
                assert evidence, public.public_context
                cases = evidence[-1]["cases"]
                failed = [row for row in cases if row["status"] != "passed"]
                assert failed and failed[0]["actual"] and failed[0]["blockers"]
                assert "change_phase" in public.tool_names
                assert "validation report" in public.public_context["assignment"]["continuation"]
                assert public.public_context["lifecycle"]["workspace_destroyed"]
                # A source change must remain the model's choice, not an automatic resubmission.
                assert sdk.calls.count(_SUBMIT) == 1
                return native_tool_call("change_phase", {"next_phase": "construct"}, call_id="repair")
            if loss == "rejected_reply_loss":
                interrupted = await reopen(bad)
                assert isinstance(interrupted, NativeEffectUncertain), interrupted
                assert _SOURCE_SENTINEL not in repr((saver.storage, saver.blobs, saver.writes))
                result = await reopen([repair, *successor[1:]])
                calls = list(sdk.calls)
                assert await reopen([]) == result
                assert sdk.calls == calls
                return result
            return await reopen([*bad, repair, *successor[1:]])
        stop = 2 if loss == _WRITE else 3
        interrupted = await reopen(steps[:stop])
        assert isinstance(interrupted, NativeEffectUncertain), (interrupted, sdk.calls)
        config = specialist_thread_config(session_id=session.session_id, delegation_id=delegation.delegation_id)
        retained = await saver.aget_tuple(config)
        pending = retained.checkpoint["channel_values"]["pending_command"]
        assert pending["tool_name"] == loss
        assert "content" not in pending["arguments"]
        assert _SOURCE_SENTINEL in SIGNAL
        assert _SOURCE_SENTINEL not in repr((saver.storage, saver.blobs, saver.writes))
        assert "omitted-source-must-never-execute" not in repr((saver.storage, saver.blobs, saver.writes))
        return await reopen(steps[stop:])

    result = anyio.run(run)
    repaired = loss in {"repair", "rejected_reply_loss", "fresh_repair"}
    assert result.status.value == "ready", (result.blockers, sdk.outputs.get(_SUBMIT, {}).get("errors"),
                                             sdk.outputs.get(_SUBMIT, {}).get("data", {}).get("validation_report"))
    assert sdk.calls.count(_SUBMIT) == (2 if repaired else 1)
    assert sdk.calls.count(_WRITE) == (0 if loss == "seed" else sdk.calls.count(_SUBMIT))
    assert sdk.calls.count(_STATUS) == int(loss == _WRITE)
    state = ctx["human"].read(ctx["working_id"])
    assert [attempt.status for attempt in state.attempts] == (
        ["failed", "completed"] if repaired else ["completed"])
    assert all(attempt.pins == grant.pins for attempt in state.attempts)
    if repaired:
        workspace = sdk.outputs["coding_create_workspace"]["data"]["workspace"]
        if loss == "fresh_repair":
            assert workspace["attempt_id"] == "fresh"
        else:
            assert workspace["candidate_revision"] == 1
        assert sdk.calls.count("coding_destroy_workspace") == 2
    visible_revisions = list(sources.glob("*/candidate/implementation.py"))
    assert len(visible_revisions) == (2 if repaired else 1)
    assert any(path.read_text() == SIGNAL for path in visible_revisions)
    assert state.adoption_receipt_id is None
    assert sdk.calls[-1] == "coding_destroy_workspace"
    assert result.budget_used.tool_calls <= delegation.reserved_tool_calls == 24
    assert "research_get_implementation" not in sdk.calls
    print(f"{loss}: charged {result.budget_used.tool_calls}/24 tools; {len(sdk.calls)} MCP dispatches")
    assert {ref.uri for ref in result.evidence_refs} == {state.attempts[-1].implementation_ref.uri, state.attempts[-1].report_ref.uri}
