"""Reopen a sealed Supervisor task at real process and source boundaries.

Subject: Console authoring recovery of one Engineering grant.
Level: Cross-package PostgreSQL integration.
Collaborators: Separate worker processes, real SDK graphs, PostgreSQL checkpoints,
    authenticated MCP and the real workspace journal. Only model choices are scripted.
Guarantees: Exact grant and candidate identity survive process loss. Terminal
    reopening dispatches no work, and cancellation prevents child execution.
Non-goals: Candidate admission, isolated container execution and model quality.
"""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from trader_agents import development_model_profiles, first_slice_programs, open_postgres_checkpointer
from trader_agents.checkpointing import specialist_thread_config
from trader_agents.contracts.authoring import AuthoringCheckpoint, AuthoringHostPolicy
from trader_agents.contracts.domain import AgentRole
from trader_agents.mcp.runtime import MUTATION_REASON_FIELD
from trader_agents.model_runtime.native_state import PendingCommand
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.conversation_runtime import _services, open_conversation_runtime
from trader_mcp.catalogue.policy import load_local_environment
from trader_research.governance import AgentBudget, ComponentDecisionCommand, PublicIntent, TurnCommand
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.accepted_momentum import accepted_momentum_turn
from tests.trader_agents.application_runtime.support.conversation import delegate
from tests.trader_agents.support.native_model import ScriptedChatModel, native_final, native_tool_call
from tests.trader_console_api.application.test_conversation_runtime_postgres import (
    OWNER, SCOPE, authoring_host as authoring_host,
)

pytestmark = pytest.mark.postgres
_WRITE = "coding_write_candidate_file"
_STATUS = "coding_get_candidate_write_status"
_SOURCE = "# Independently identified recovery fixture.\n"
_STOP = {"code": "definition_decision_required", "message": "Engineering requests human clarification."}


async def _run_process(config, phase):
    """Drive a single process, terminating at the requested committed boundary."""
    dsn = config["dsn"]
    root = Path(config["root"])
    report = {"calls": [], "choices": []}
    path = root / "process-result.json"

    def stop_at_boundary():
        path.write_text(json.dumps(report))
        os._exit(73)  # The database connection and session writer die with this process.

    def choose(request):
        public = request.public_context
        if "build_contract" in public:
            life = public["lifecycle"]
            if not life["catalogue_searched"]:
                name, args = "research_search_implementations", {"implementation_kinds": ["signal"]}
            elif life["build_decision"] is None:
                name, args = "choose_build", {"build_decision": "author"}
            elif not life["workspace_id"]:
                name, args = "coding_create_workspace", {MUTATION_REASON_FIELD: "Open the authorized candidate workspace."}
            elif "ready_to_check" not in request.tool_names:
                name, args = _WRITE, {"relative_path": "implementation.py", "workspace_id": life["workspace_id"],
                                      "content": _SOURCE, MUTATION_REASON_FIELD: "Write the exact candidate once."}
            else:
                name, args = "SpecialistConclusion", {"status": "blocked", "blockers": [_STOP],
                    "unresolved_questions": ["Should the fixture use the same lookback for every asset?"]}
        elif public["specialist_returns"]:
            specialist, = public["specialist_returns"]
            name, args = "AuthoringDecision", {"action": "stop_fail_closed", "summary": _STOP["message"],
                "criteria_applied": ["Independent checks remain outstanding."],
                "reviewed_delegation_ids": [specialist["delegation_id"]], "blockers": specialist["blockers"]}
        else:
            report["choices"].append("task")
            return delegate(public, role="strategy_engineering", kind=None, mutation=True)
        report["choices"].append(name)
        return (native_final(name, args) if name in {"SpecialistConclusion", "AuthoringDecision"}
                else native_tool_call(name, args, call_id=name))

    programs = first_slice_programs()
    profile = development_model_profiles().get(programs.for_role(AgentRole.RESEARCH_COORDINATOR).model_profile_id)
    policy = AuthoringHostPolicy(model_profile_id=profile.profile_id, validator_sha256=component_validator_digest(),
        python_quality_guide="Use small, inspectable functions.", budget=AgentBudget(max_model_calls=24,
            max_tool_calls=60, max_tokens=300_000, max_duration_seconds=1_800, max_mutations=30,
            max_revisions=2, concurrency_limit=1))
    model = ScriptedChatModel(model_name=profile.model, steps=[choose] * 24)
    settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": dsn,
        "TRADER_CONSOLE_SCOPE_ID": SCOPE, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
    environment = replace(load_local_environment("env.template"), allow_coding_workspace=True,
        coding_workspace_root=root / "workspaces", coding_repository_root=root / "repository",
        coding_repository_revision="offline-recovery", coding_container_image="unused@sha256:" + "a" * 64)
    async with open_conversation_runtime(settings=settings, requested_by=OWNER, environment=environment,
            policy=policy, checkpoint_dsn=dsn, model_environment={}, model=model) as worker:
        open_actual = worker.open_mcp

        @asynccontextmanager
        async def observe(context, invocation):
            if context.role == "strategy_engineering_agent":
                session = worker._session(invocation)
                delegation, = await worker.authoring_delegations(invocation)
                report["delegation"] = delegation.model_dump(mode="json")
                thread_id = f"{session.session_id}:supervisor:{invocation.invocation_id}"
                saved = await worker.checkpointer.aget_tuple({"configurable": {"thread_id": thread_id}})
                parent = saved.checkpoint["channel_values"]
                report["parent_command"] = PendingCommand.model_validate(parent["pending_command"]).argument_hash
                if phase == "before_dispatch":
                    assert await worker.checkpointer.aget_tuple(specialist_thread_config(
                        session_id=session.session_id, delegation_id=delegation.delegation_id)) is None
                    stop_at_boundary()
            async with open_actual(context, invocation) as binding:
                call = binding.session.call_tool

                async def capture(name, arguments=None, **kwargs):
                    result = await call(name, arguments, **kwargs)
                    report["calls"].append(name)
                    if name == "research_record_agent_decision":
                        assert result.structuredContent["ok"]
                        report["decision_artifacts"] = result.structuredContent["artifacts"]
                        if phase == "lost_receipt":
                            stop_at_boundary()
                    if name in {_WRITE, _STATUS}:
                        assert result.structuredContent["ok"], result.structuredContent
                        report["candidate"] = {k: result.structuredContent["data"][k] for k in (
                            "workspace_id", "operation_id", "relative_path", "content_sha256")}
                        if name == _STATUS:
                            report["candidate_status"] = result.structuredContent["data"]["status"]
                        if name == _WRITE and phase == "lost_write":
                            stop_at_boundary()
                    return result

                binding.session.call_tool = capture
                yield binding

        worker.open_mcp = observe
        state = await worker.run_pending(config["conversation"])
        report["attempt"] = state.attempts[0].model_dump(mode="json")
        checkpoint = await worker._checkpoint(state.attempts[0].session_id)
        report["receipt"] = checkpoint.get("decision_receipt_ref")
        if checkpoint.get("authoring"):
            invocation = AuthoringCheckpoint.model_validate(checkpoint["authoring"]).invocation
            report["retained"] = [item.model_dump(mode="json") for item in await worker.authoring_delegations(invocation)]
    path.write_text(json.dumps(report))


@pytest.mark.parametrize("fault", ["before_dispatch", "lost_write", "conflicting_bytes", "lost_receipt", "cancelled", "revoked"])
def test_native_child_grant_survives_fresh_process(authoring_host, tmp_path, fault):
    """Preserve the exact task and source operation, or honor the owner's intervening stop."""
    host, artifacts = authoring_host
    _, human, _ = _services(host.decisions.store._connection, host.settings, OWNER, actor=OWNER)
    state, working_id, _, _ = accepted_momentum_turn(host.conversations, human, artifacts, owner=OWNER, scope=SCOPE)
    dsn = host.settings.database_url.get_secret_value()
    config = {"dsn": dsn, "root": str(tmp_path), "conversation": state.conversation_id}
    (tmp_path / "repository").mkdir()

    async def provision():
        async with open_postgres_checkpointer(dsn=dsn, setup=True):
            pass
    asyncio.run(provision())

    def restart(phase, code):
        completed = subprocess.run([sys.executable, "-m", "tests.cross_package.qualification.test_postgres_supervisor_task_recovery", phase], input=json.dumps(config),
            capture_output=True, text=True, timeout=150)
        assert completed.returncode == code, completed.stderr[-5000:]
        return json.loads((tmp_path / "process-result.json").read_text())

    boundary = {"cancelled": "before_dispatch", "revoked": "before_dispatch", "conflicting_bytes": "lost_write"}
    interrupted = restart(boundary.get(fault, fault), 73)
    if fault == "conflicting_bytes":
        candidate = interrupted["candidate"]
        source = tmp_path / "workspaces" / candidate["workspace_id"] / "candidate" / candidate["relative_path"]
        assert source.read_text() == _SOURCE
        source.write_text("# Unrelated replacement.\n")
    if fault == "cancelled":
        current = host.conversations.read(state.conversation_id)
        host.conversations.submit(state.conversation_id, TurnCommand(operation_key="stop-child",
            expected_revision=current.revision, intent=PublicIntent.STOP, text="Stop before Engineering begins.",
            context=current.context))
    if fault == "revoked":
        _, human, _ = _services(host.decisions.store._connection, host.settings, OWNER, actor=OWNER)
        current = human.read(working_id)
        human.decide(working_id, ComponentDecisionCommand(operation_key="revoke-child", action="revoke_authority",
            expected_revision=current.revision, definition_ref=current.definition_ref, rationale="Stop authorized work."))
    recovered = restart("resume", 0)
    if fault in {"cancelled", "revoked"}:
        assert recovered["attempt"]["status"] == ("cancelled" if fault == "cancelled" else "failed")
        assert not recovered["calls"] and not recovered["choices"]
        return
    if fault == "lost_receipt":
        assert recovered["decision_artifacts"] == interrupted["decision_artifacts"]
        assert recovered["calls"] == ["research_record_agent_decision"] and not recovered["choices"]
    else:
        assert interrupted["delegation"] == recovered["delegation"]
        assert interrupted["parent_command"] == recovered["parent_command"]
    assert recovered["retained"] == [interrupted["delegation"]]
    assert "task" not in recovered["choices"]
    assert (interrupted["calls"] + recovered["calls"]).count(_WRITE) == 1
    if fault in {"lost_write", "conflicting_bytes"}:
        assert recovered["calls"].count(_STATUS) == 1
        assert recovered["candidate_status"] == ("conflict" if fault == "conflicting_bytes" else "accepted")
        if fault == "conflicting_bytes":
            assert recovered["choices"] == ["AuthoringDecision"]
        assert recovered["candidate"] == interrupted["candidate"]
    assert recovered["receipt"] and recovered["attempt"]["status"] == "failed"
    terminal = restart("terminal", 0)
    assert terminal["attempt"] == recovered["attempt"] and terminal["receipt"] == recovered["receipt"]
    assert not terminal["choices"] and not terminal["calls"]


if __name__ == "__main__":
    asyncio.run(_run_process(json.load(sys.stdin), sys.argv[1]))
