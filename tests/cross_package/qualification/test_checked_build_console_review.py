"""Verify the Console review when Engineering returns a terminal blocker.

Subject: Same-turn Engineering handoff to the Supervisor and the user.
Level: Cross-package integration.
Collaborators: Real PostgreSQL, LangGraph, MCP, isolated runner, validator and Console
    HTTP router. A scripted model supplies choices and fixture code.
Guarantees: A funded Supervisor reviews one failed assignment, publishes its original reason,
    and reopens the same reply without inference.
Non-goals: Model judgment, profitability and human adoption.
"""

import asyncio
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path

import httpx
from psycopg_pool import AsyncConnectionPool
import pytest

from trader_agents import development_model_profiles, open_postgres_checkpointer
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_agents.mcp.runtime import MUTATION_REASON_FIELD
from trader_agents.model_runtime.profiles import NEMOTRON_ULTRA_MODEL_PROFILE_ID
from trader_console_api.conversation_runtime import _services, open_conversation_runtime
from trader_console_api.repositories.database import ConsoleDatabase
from trader_console_api.repositories.research_authoring import ResearchAuthoringRepository
from trader_research.foundation import json_payload_hash
from trader_research.governance import PublicIntent, TurnCommand
from tests.cross_package.qualification.support import paired_authoring_campaign as campaign
from tests.cross_package.qualification.support.accepted_momentum import accepted_momentum_turn
from tests.cross_package.qualification.support.component_verifier_calibration import ALTERNATE_MOMENTUM
from tests.trader_agents.support.native_model import ScriptedChatModel, native_final, native_tool_call
from tests.trader_console_api.application.test_conversation_runtime_postgres import (
    OWNER, SCOPE, _fresh_process_reopen, authoring_host as authoring_host,
)
from tests.trader_console_api.routers.test_research_authoring_router_postgres import app_for

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("first_failure", ["component_deadline_exceeded", "component_pin_mismatch"])
def test_verified_engineering_stop_reaches_console(authoring_host, tmp_path, first_failure):
    """A failed build returns its verified blocker without a second Engineering assignment."""
    image = os.environ.get("TRADER_OFFLINE_AUTHORING_CHECK_IMAGE")
    if not image:
        pytest.skip("Requires the pinned isolated check image")
    host, artifacts = authoring_host
    _, human, _ = _services(host.decisions.store._connection, host.settings, OWNER, actor=OWNER)
    turn, working_id, _, brief = accepted_momentum_turn(host.conversations, human, artifacts, owner=OWNER, scope=SCOPE)
    host.conversations.submit(turn.conversation_id, TurnCommand(operation_key="stop-fixture-proposal",
        expected_revision=turn.revision, intent=PublicIntent.STOP, text="Close the fixture proposal.", context=turn.context))
    current = host.conversations.read(turn.conversation_id)
    host.conversations.submit(turn.conversation_id, TurnCommand(operation_key="execute-accepted-definition",
        expected_revision=current.revision, intent=PublicIntent.EXECUTE, text="Build and check the accepted meaning.",
        context=turn.context))
    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    policy = AuthoringHostPolicy(model_profile_id=profile.profile_id, budget=campaign.BUDGET,
        validator_sha256=brief.data["reference_cases"]["validator_sha256"],
        python_quality_guide=(campaign.ROOT / "docs/python_code_quality.md").read_text())
    environment = replace(host.environment, allow_coding_workspace=True, coding_container_image=image,
                          coding_workspace_root=tmp_path / "workspaces", coding_repository_root=campaign.ROOT,
                          coding_repository_revision="offline-test")
    assigned = []
    review = {}
    reads = []

    def choose(request):
        public = request.public_context
        if "build_contract" in public:
            if first_failure == "component_pin_mismatch":
                pin = deepcopy(turn.context.selected_ref.to_dict())
                if reads:
                    pin["metadata"]["payload_sha256"] = "f" * 64
                reads.append(pin)
                return native_tool_call("research_get_component_brief", {
                    "definition_ref": pin, "formal_report_ref": brief.artifacts["formal_report"],
                }, call_id=f"read-{len(reads)}")
            if "choose_build" in request.tool_names:
                return native_tool_call("choose_build", {"build_decision": "author"}, call_id="choose")
            if "ready_to_check" not in request.tool_names:
                return native_tool_call("coding_write_candidate_file", {
                    "workspace_id": public["lifecycle"]["workspace_id"], "relative_path": "implementation.py",
                    "content": ALTERNATE_MOMENTUM, MUTATION_REASON_FIELD: "Write the offline fixture.",
                }, call_id="write")
            return native_tool_call("ready_to_check", {"implementation_path": "implementation.py",
                "version": "offline-v1", "factory_name": "build_component",
                "timeout_seconds": 301}, call_id="submit")
        returns = public["specialist_returns"]
        if not returns:
            assert public["engineering_handoff"]["tool"] == "task" and "task" in request.tool_names
            assert "specialist_capabilities" not in public
            if not public["observations"]:
                return native_tool_call("research_get_component", {"definition_ref": turn.context.selected_ref.to_dict()},
                                        call_id="read-selected-definition")
            assert "research_get_component" not in request.tool_names
            assigned.append("implementation")
            return native_tool_call("task", {"task": {"task_id": "implementation", "role": "strategy_engineering",
                "work_kind": "complete",
                "required_evidence": ["implementation_version", "implementation_validation_report"],
                "expected_information_gain": "Check the accepted implementation."}}, call_id="delegate")
        stopped, = returns
        reason = public["specialist_rejection"]
        assert reason["code"] == first_failure
        assert request.tool_names == ("AuthoringDecision",)
        assert public["verified_delegation_ids"] == [stopped["delegation_id"]]
        review.update(reason=reason, offered=list(request.tool_names))
        return native_final("AuthoringDecision", {"action": "stop_fail_closed", "summary": reason["message"],
            "reviewed_delegation_ids": public["verified_delegation_ids"], "blockers": [reason],
            "criteria_applied": ["Verified Engineering return."]})

    model = ScriptedChatModel(model_name=profile.model, steps=[choose] * 9)
    dsn = host.settings.database_url.get_secret_value()

    async def run():
        async with open_postgres_checkpointer(dsn=dsn, setup=True):
            pass
        async with open_conversation_runtime(settings=host.settings, requested_by=OWNER, environment=environment,
                policy=policy, checkpoint_dsn=dsn, model_environment={}, model=model) as worker:
            result = await worker.run_pending(turn.conversation_id)
            checkpoint = await worker._checkpoint(result.attempts[-1].session_id)
        return result, checkpoint

    async def console_reply():
        async with AsyncConnectionPool(dsn, min_size=1, max_size=2, open=False) as pool:
            app = app_for(ResearchAuthoringRepository(ConsoleDatabase(pool, host.settings), SCOPE))
            app.state.authentication_provider.principal = OWNER
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.get(f"/api/research/conversations/{turn.conversation_id}/turns")
                assert response.status_code == 200, response.text
                return response.json()["items"][-1]["turn"]

    result, checkpoint = asyncio.run(run())
    assert checkpoint["decision"]["action"] == "stop_fail_closed", checkpoint["decision"]
    assert len(assigned) == len(checkpoint["delegations"]) == 1
    assert checkpoint["decision"]["blockers"][0]["code"] == first_failure
    assert not host.decisions.read(working_id).attempts
    reply = asyncio.run(console_reply())
    assert reply["role"] == "research_coordinator" and reply["text"] == review["reason"]["message"]
    reopened = _fresh_process_reopen(dsn, policy, turn.conversation_id)
    assert reopened["model_calls"] == reopened["sdk_connections"] == 0
    assert reopened["conversation_sha256"] == json_payload_hash(result.model_dump(mode="json"))
    assert reopened["decision_receipt_uri"] == checkpoint["decision_receipt_ref"]["uri"]
    assert asyncio.run(console_reply()) == reply

    if destination := os.environ.get("TRADER_OFFLINE_AUTHORING_REPORT_DIRECTORY"):
        (Path(destination) / f"blocked-review-{first_failure}.json").write_text(json.dumps({
            "review": review, "console_turn": reply, "fresh_process": reopened, "external_model_calls": 0,
            "scripted_requests": len(model.requests),
            "prior_failure": first_failure,
        }, indent=2) + "\n")
