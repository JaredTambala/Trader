"""Verify matched diagnostic composition without using paid inference.

Subject: Direct Engineering versus supervised authoring entrypoints.
Level: Application integration.
Collaborators: Real native graphs, MCP services and in-memory stores; scripted
    model refusal and mocked HTTP. No candidate or broker is executed.
Guarantees: Same meaning/authority/budget, genuine specialist invocation and
    a fail-closed direct endpoint with shared physical accounting.
Non-goals: Model capability, Docker source admission, persistence and profitability.
"""

import asyncio
from decimal import Decimal
from hashlib import sha256
import json
from unittest.mock import patch

import anyio
import httpx
import pytest

from trader_agents.mcp.runtime import MUTATION_REASON_FIELD
from trader_agents.model_runtime.profiles import OPENAI_MINI_MODEL_PROFILE_ID, NEMOTRON_ULTRA_MODEL_PROFILE_ID, development_model_profiles
from trader_mcp.catalogue.definitions import MCP_CONFIG_TOOL
from trader_mcp.runtime.server import create_server
from tests.cross_package.qualification.support import paired_authoring_campaign as paired
from tests.cross_package.qualification.support.model_budget import qualification_budget, qualification_transport
from tests.cross_package.qualification.test_campaign_control import _campaign, _request, _result
from tests.cross_package.qualification.support import campaign_control as control
from tests.trader_agents.application_runtime.support.conversation import ask_operator, delegate
from tests.trader_agents.support.native_model import ScriptedChatModel, native_final, native_tool_call
from trader_research.coding import CodingWorkspaceService, ContainerExecution, DockerContainerRunner


def test_paired_workspace_advertised_check_reaches_pinned_runner(tmp_path, monkeypatch):
    """Diagnostic composition wires advertised checks to the production isolated runner."""
    services = []
    executions = []

    def capture_service(policy, **kwargs):
        service = CodingWorkspaceService(policy, **kwargs)
        services.append(service)
        return service

    def run(runner, **kwargs):
        executions.append((runner, kwargs))
        return ContainerExecution(exit_code=0, stdout="", stderr="")

    monkeypatch.setattr(paired, "CodingWorkspaceService", capture_service)
    monkeypatch.setattr(DockerContainerRunner, "run", run)
    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    image = "test@sha256:" + "a" * 64
    model = ScriptedChatModel(model_name=profile.model, steps=[])
    paired.compose_close_change(tmp_path, "supervised", model, {
        "profile": profile.to_dict(), "repository": str(paired.ROOT), "source": {}, "image": image,
    })
    service, = services
    created = service.create_workspace(attempt_id="fixture-attempt", build_contract_id="fixture-contract")
    workspace_id = created.data["workspace"]["workspace_id"]
    assert service.write_candidate_file(workspace_id, "implementation.py", "value = 1\n").ok
    checked = service.run_check(workspace_id, "compile")
    assert checked.ok and checked.data["check"]["status"] == "passed"
    runner, arguments = executions[0]
    assert len(executions) == 1 and runner.container_image == image
    assert arguments["check_name"] == "compile"
    assert arguments["workspace_path"].is_relative_to(service.policy.workspace_root)


@pytest.mark.parametrize("profile_id", [OPENAI_MINI_MODEL_PROFILE_ID, NEMOTRON_ULTRA_MODEL_PROFILE_ID])
@pytest.mark.parametrize("arm", ["direct", "supervised"])
def test_both_arms_reach_real_specialist_under_identical_authority(tmp_path, arm, profile_id):
    """An explicit specialist refusal returns through either real graph without source or adoption."""
    def choose(request):
        public = request.public_context
        if "build_contract" in public:
            assert MCP_CONFIG_TOOL not in request.tool_names
            return native_final("SpecialistConclusion", {"status": "blocked", "findings": ["Deliberate offline refusal"],
                "blockers": [{"code": "definition_decision_required", "message": "An interface convention is unresolved"}],
                "unresolved_questions": ["Which input supplies the required observation time?"]})
        if not public["specialist_returns"]:
            return delegate(public, role="strategy_engineering", mutation=True)
        return ask_operator(public)

    profile = development_model_profiles().get(profile_id)
    model = ScriptedChatModel(model_name=profile.model, steps=[choose] * 6)
    manifest = {"profile": profile.to_dict(), "repository": str(paired.ROOT), "source": {}, "image": "test@sha256:" + "a" * 64}
    worker, canonical, conversation, _, _ = paired.compose_close_change(tmp_path, arm, model, manifest)
    with patch.object(paired, "open_authoring_session", wraps=paired.open_authoring_session) as sessions:
        if arm == "direct":
            outcome = asyncio.run(paired.run_direct(worker, conversation))
        else:
            asyncio.run(worker.run_pending(conversation.conversation_id))
            outcome, = model.contexts[-1]["specialist_returns"]
    assert outcome["status"] == "blocked"
    assert [issue["code"] for issue in outcome["blockers"]] == ["definition_decision_required"]
    engineering, = [item for item in model.contexts if "build_contract" in item]
    assert engineering["build_contract"]["max_repairs"] == 0

    # Inspect the actual Engineering environment through the host's configuration
    # tool. The role-scoped authoring channel deliberately excludes this tool.
    environment, = [call.kwargs["environment"] for call in sessions.call_args_list
                    if call.kwargs["context_provider"]().role == "strategy_engineering_agent"]
    assert environment.coding_workspace_root == tmp_path / arm / "workspaces"
    assert environment.coding_repository_root == paired.ROOT
    config = asyncio.run(create_server(environment).call_tool(MCP_CONFIG_TOOL, {}))
    assert config.structuredContent and config.structuredContent["ok"]
    runtime = config.structuredContent["data"]["coding_workspace_runtime"]
    assert runtime["allowed"] and runtime["workspace_root_configured"] and runtime["repository_root_configured"]
    assert runtime["container_image"] == manifest["image"]
    assert runtime["repository_revision"] == sha256(json.dumps(manifest["source"], sort_keys=True).encode()).hexdigest()
    current = canonical["human"].read(canonical["working_id"])
    assert current.receipts[-1].command.budget.max_attempts == 1
    assert current.adoption_receipt_id is None and not current.attempts
    assert worker.policy.budget == paired.BUDGET


def test_first_arm_cannot_spend_the_second_arms_allowance(tmp_path):
    """A fresh declared arm gets the same limit while the aggregate never resets."""
    journal, profile, plan = _campaign(tmp_path, max_calls=4, attempt_max_calls=1, repeated_failure_limit=2)
    control.start_attempt(journal, "direct")
    calls = []
    _request(journal, profile, calls)
    with pytest.raises(RuntimeError, match="this attempt"):
        _request(journal, profile, calls)
    control.record_attempt_result(journal, _result(plan, verdict="inconclusive", classification="insufficient_evidence",
        failure_signature="allowance", unresolved_claim="No independently checked candidate"))
    control.start_attempt(journal, "supervised")
    _request(journal, profile, calls)
    assert len(calls) == control.campaign_report(journal)["physical_usage_including_prior_attempts"]["calls"] == 2


def test_direct_openai_meter_binds_host_and_charges_native_usage(tmp_path):
    """Only the selected OpenAI endpoint is allowed and usage uses its verified rate."""
    journal, _, plan = _campaign(tmp_path)
    profile = development_model_profiles().get(OPENAI_MINI_MODEL_PROFILE_ID)
    limits = qualification_budget(profile, "full_authoring")
    rows = [json.loads(line) for line in journal.read_text().splitlines()]
    rows[0] = {"kind": "limits", **limits}
    journal.write_text("".join(json.dumps(row) + "\n" for row in rows))
    control.start_attempt(journal, "direct")
    sent = []

    def network(request):
        sent.append(request)
        return httpx.Response(200, json={"usage": {"prompt_tokens": 100, "completion_tokens": 10}})

    meter = qualification_transport(profile, "full_authoring", journal, transport=httpx.MockTransport(network))
    with pytest.raises(RuntimeError, match="endpoint"):
        anyio.run(meter.handle_async_request, httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions"))
    anyio.run(meter.handle_async_request, httpx.Request("POST", limits["endpoint"], json={"messages": [], "max_tokens": 512}))
    report = control.campaign_report(journal)
    assert len(sent) == 1
    assert Decimal(report["physical_usage_including_prior_attempts"]["charged_usd"]) == Decimal("0.000120")


@pytest.mark.parametrize("reported_cost", [None, "0.01"])
def test_free_route_retains_token_and_spending_limits(tmp_path, reported_cost):
    """Free requests keep unknown token reservations and stop on calls or unexpected billing."""
    journal, _, _ = _campaign(tmp_path, max_cost_usd=Decimal(0), attempt_max_cost_usd=Decimal(0),
        attempt_max_calls=1 if reported_cost is None else 2)
    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    rows = [json.loads(line) for line in journal.read_text().splitlines()]
    rows[0] = {"kind": "limits", **qualification_budget(profile, "full_authoring")}
    journal.write_text("".join(json.dumps(row) + "\n" for row in rows))
    control.start_attempt(journal, "direct")
    sent = []

    def network(request):
        sent.append(request)
        usage = {} if reported_cost is None else {"prompt_tokens": 10, "completion_tokens": 5, "cost": reported_cost}
        return httpx.Response(200, json={"usage": usage})

    meter = qualification_transport(profile, "full_authoring", journal, transport=httpx.MockTransport(network))
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions", json={"messages": [], "max_tokens": 512})
    anyio.run(meter.handle_async_request, request)
    usage = control.campaign_report(journal)["physical_usage_including_prior_attempts"]
    assert usage["tokens_or_reserved"] == (len(request.content) + 4_096 + 512 if reported_cost is None else 15)
    assert Decimal(usage["charged_usd"]) == Decimal(reported_cost or "0")
    with pytest.raises(RuntimeError, match="this attempt"):
        anyio.run(meter.handle_async_request, request)
    assert len(sent) == 1


def test_unsupported_prerequisite_claim_cannot_trigger_repeated_engineering(tmp_path):
    """Reject an unobserved prerequisite claim without repeating Engineering or authoring work."""
    engineering = []

    def choose(request):
        public = request.public_context
        if "build_contract" in public:
            engineering.append(public)
            return native_final("SpecialistConclusion", {"status": "blocked", "findings": ["Prerequisite unavailable"],
                "blockers": [{"code": "component_prerequisite_required", "message": "Read current work authority"}]})
        response = delegate(public, role="strategy_engineering", mutation=True)
        arguments = response.tool_calls[0]["args"]
        brief = arguments
        brief["task"]["task_id"] = "attempt-" + str(len(public["specialist_returns"]))
        return response

    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    model = ScriptedChatModel(model_name=profile.model, steps=[choose] * 6)
    manifest = {"profile": profile.to_dict(), "repository": str(paired.ROOT), "source": {}, "image": "test@sha256:" + "a" * 64}
    worker, canonical, conversation, calls, events = paired.compose_close_change(tmp_path, "supervised", model, manifest)
    result = asyncio.run(worker.run_pending(conversation.conversation_id))
    assert len(engineering) == 1
    assert "Authorised work remains" in result.turns[-1].text
    assert "supported missing decision, capability or observed failure" in result.turns[-1].text
    assert "Read current work authority" not in result.turns[-1].text
    assert not canonical["human"].read(canonical["working_id"]).attempts


def test_repeated_candidate_read_returns_to_review_without_a_new_build(tmp_path):
    """After a real candidate read loop, the next Supervisor choice can only review its result."""
    def choose(request):
        public = request.public_context
        if "build_contract" in public:
            if "choose_build" in request.tool_names:
                return native_tool_call("choose_build", {"build_decision": "author"}, call_id="choose")
            path = {"workspace_id": public["lifecycle"]["workspace_id"], "relative_path": "implementation.py"}
            if "ready_to_check" not in request.tool_names:
                return native_tool_call("coding_write_candidate_file", {
                    **path, "content": "# Offline handoff fixture.\n",
                    MUTATION_REASON_FIELD: "Write a candidate to exercise the post-write decision.",
                }, call_id="write")
            assert "coding_read_repository_file" not in request.tool_names
            return native_tool_call("coding_read_candidate_file", path, call_id="reread")
        if not public["specialist_returns"]:
            return delegate(public, role="strategy_engineering", mutation=True)
        child, = public["specialist_returns"]
        assert request.tool_names == ("AuthoringDecision",)
        issue, = child["blockers"]
        assert issue["code"] == "low_information_loop"
        return native_final("AuthoringDecision", {
            "action": "stop_fail_closed", "summary": issue["message"], "blockers": [issue],
            "reviewed_delegation_ids": [child["delegation_id"]], "criteria_applied": ["No independent check."],
        })

    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    model = ScriptedChatModel(model_name=profile.model, steps=[choose] * 12)
    worker, canonical, conversation, calls, _ = paired.compose_close_change(tmp_path, "supervised", model, {
        "profile": profile.to_dict(), "repository": str(paired.ROOT), "source": {}, "image": "test@sha256:" + "a" * 64,
    })
    result = asyncio.run(worker.run_pending(conversation.conversation_id))
    assert "repeat allowance" in result.turns[-1].text
    names = [call["tool"] for call in calls]
    assert names.count("coding_create_workspace") == names.count("coding_destroy_workspace") == 1
    assert names.count("coding_write_candidate_file") == 1 and names.count("coding_read_candidate_file") == 2
    assert not canonical["human"].read(canonical["working_id"]).attempts


@pytest.mark.parametrize("mixed_error", [False, True], ids=["repeated-question", "question-and-invalid-authority-field"])
def test_redundant_question_correction_stops_without_delegating(tmp_path, mixed_error):
    """Repeating redundant prose exhausts one correction; an authority-field error blocks immediately."""
    marker = "unaccepted-brief-canary " * 50
    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    assignment = delegate({}, role="strategy_engineering", mutation=True)
    fields = assignment.tool_calls[0]["args"]["task"]
    fields["question"] = marker
    if mixed_error:
        fields["authorization_receipt_id"] = "invented"
    model = ScriptedChatModel(model_name=profile.model, steps=[assignment, assignment])
    worker, canonical, conversation, _, _ = paired.compose_close_change(tmp_path, "supervised", model, {
        "profile": profile.to_dict(), "repository": str(paired.ROOT), "source": {}, "image": "test@sha256:" + "a" * 64,
    })
    result = asyncio.run(worker.run_pending(conversation.conversation_id))
    assert len(model.requests) == (1 if mixed_error else 2)
    assert result.attempts[-1].status.value == "failed"
    if not mixed_error:
        assert "Omit task.question for Engineering" in result.turns[-1].text
    checkpoint = asyncio.run(worker._checkpoint(result.attempts[-1].session_id))
    assert not checkpoint["delegations"] and not canonical["human"].read(canonical["working_id"]).attempts
    assert marker not in result.model_dump_json() + str(checkpoint)
