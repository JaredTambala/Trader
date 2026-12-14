"""Qualify a stopped Methods result through a restarted worker and signed-in Console.

Subject: TRD-890's saved definition and exact formal finding after lost publication.
Level: Cross-package PostgreSQL, SDK, worker process, HTTP and Chromium journey.
Collaborators: Guarded private PG, real worker runtime and SDK, real Console
    auth/routes and built frontend. Model replies and the later report are fixtures.
Guarantees: Owner-visible original report, stable turns/usage, no duplicate
    definition or Engineering permission, and a distinct later-report control.
Non-goals: Live provider accuracy, source ingestion, or deployment qualification.
"""

import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess

from fastapi import FastAPI
import psycopg
from psycopg_pool import AsyncConnectionPool
import pytest
import uvicorn

from trader_agents import development_model_profiles, first_slice_programs, open_postgres_checkpointer
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_agents.contracts.domain import AgentRole
from trader_console_api.authentication import LocalAuthenticationSettings, LocalBasicAuthenticationProvider
from trader_console_api.conversation_runtime import open_conversation_runtime
from trader_console_api.repositories.component_library import ComponentLibraryRepository
from trader_console_api.repositories.database import ConsoleDatabase
from trader_console_api.repositories.research_authoring import ResearchAuthoringRepository
from trader_console_api.routers import context_router
from trader_console_api.routers.authentication import router as authentication_router
from trader_console_api.routers.component_library import router as library_router
from trader_console_api.routers.research_authoring import router as authoring_router
from trader_console_api.services import ContextService
from trader_console_api.services.component_library import ComponentLibraryService
from trader_console_api.services.research_authoring import ResearchAuthoringService
from trader_research.foundation import build_artifact_record, json_payload_hash, stable_research_id
from trader_research.governance import AgentBudget, AttemptStatus, PublicIntent, TurnCommand
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.workflows.console_stack import REPO_ROOT, server
from tests.trader_agents.application_runtime.support.conversation import ask_operator, delegate, formal_call, propose, question
from tests.trader_agents.support.native_model import native_final, native_tool_call
from tests.trader_console_api.application.test_conversation_runtime_postgres import (
    OWNER, SCOPE, _fresh_process_reopen, _scripted_model, authoring_host as authoring_host,
)


LATER_BLOCKER = "Synthetic later recheck must not replace the originating formal finding."


class PublicationLost(BaseException):
    """Terminate the test worker just before it persists its public reply."""


def _lost(error):
    if isinstance(error, BaseExceptionGroup):
        return any(_lost(child) for child in error.exceptions)
    return isinstance(error, PublicationLost)


def _short_history(public):
    call = propose(public).tool_calls[0]
    call["args"]["definition"]["input_contract"]["history_sessions"] = 2
    return native_tool_call(call["name"], call["args"], call_id="fixture-short-history")


def _provider_interrupted(_public):
    raise ConnectionError("Scripted Methods provider interruption after formal validation.")


def _stale_coordinator_summary(public):
    return native_final("AuthoringDecision", {
        "action": "stop_fail_closed", "summary": "No definition was saved.",
        "criteria_applied": ["Review the stopped specialist outcome"],
        "blockers": [public["specialist_rejection"]],
        "reviewed_delegation_ids": public["verified_delegation_ids"],
    })


def _artifact_counts(dsn):
    with psycopg.connect(dsn) as db:
        return dict(db.execute(
            "SELECT artifact_type, count(*) FROM research_artifacts WHERE requested_by=%s "
            "AND artifact_type IN ('component_definition','component_formal_report') GROUP BY artifact_type",
            (OWNER,),
        ).fetchall())


def _retain_later_report(artifacts, original_id):
    first = artifacts.load_artifact_record("component_formal_report", original_id)
    payload = {**first.payload, "blockers": [LATER_BLOCKER]}
    digest = json_payload_hash(payload)
    return artifacts.save_immutable_artifact(build_artifact_record(
        artifact_type=first.artifact_type, artifact_id=stable_research_id("component_formal", payload),
        domain_owner=first.domain_owner, producer_tool=first.producer_tool, requested_by=OWNER,
        actor="qualification-later-check", status=first.status,
        metadata={"scope_id": SCOPE, "payload_sha256": digest},
        source_hash=digest, payload=payload,
    )).reference().to_dict()


def _run_chromium(origin, scenario):
    app = REPO_ROOT / "apps/trader-console"
    environment = {key: os.environ[key] for key in (
        "PATH", "HOME", "LANG", "TMPDIR", "PLAYWRIGHT_BROWSERS_PATH", "TRADER_DEV_OUTPUT_DIR",
        "TRADER_CONSOLE_API_ORIGIN", "PORT",
    ) if key in os.environ}
    environment["NEXT_TELEMETRY_DISABLED"] = "1"
    entry = Path(__file__).with_name("support") / "stopped_methods_browser.cjs"
    with server(
        ["node", "node_modules/next/dist/bin/next", "start", "--hostname", "127.0.0.1", "--port", environment["PORT"]],
        origin + "/signals", environment=environment, cwd=app,
    ):
        subprocess.run(["node", str(entry)], input=json.dumps(scenario), text=True,
                       env=environment, cwd=app, check=True, timeout=60)


async def _open_signed_in_console(host, scenario):
    dsn = host.settings.database_url.get_secret_value()
    api_origin = os.environ["TRADER_CONSOLE_API_ORIGIN"]
    browser_origin = f"http://127.0.0.1:{os.environ['PORT']}"
    assert api_origin == f"http://127.0.0.1:{os.environ['UVICORN_PORT']}"
    password = secrets.token_urlsafe(32)
    authentication = LocalAuthenticationSettings(
        principal_id=OWNER, username="trd890", password=password, scope_id=SCOPE,
        api_origin=api_origin, browser_origin=browser_origin,
    )
    async with AsyncConnectionPool(dsn, min_size=1, max_size=2, open=False) as pool:
        database = ConsoleDatabase(pool, host.settings)
        app = FastAPI()
        app.state.scope = host.settings.scope
        app.state.context_service = ContextService(host.settings.scope)
        app.state.authentication_provider = LocalBasicAuthenticationProvider(authentication, SCOPE)
        app.state.research_authoring_service = ResearchAuthoringService(ResearchAuthoringRepository(database, SCOPE))
        app.state.component_library_service = ComponentLibraryService(ComponentLibraryRepository(database, SCOPE))
        for router in (authentication_router, context_router, authoring_router, library_router):
            app.include_router(router)

        port = int(os.environ["UVICORN_PORT"])
        api = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", port))
            task = asyncio.create_task(api.serve(sockets=[listener]))
            try:
                async with asyncio.timeout(10):
                    while not api.started:
                        if task.done():
                            await task
                            raise RuntimeError("TRD-890 API stopped before startup")
                        await asyncio.sleep(0.05)
                await asyncio.to_thread(_run_chromium, browser_origin, {
                    **scenario, "origin": browser_origin, "username": "trd890",
                    "password": password, "owner": OWNER, "scope": SCOPE,
                })
            finally:
                api.should_exit = True
                await asyncio.wait_for(task, timeout=15)


@pytest.mark.postgres
@pytest.mark.skipif(os.environ.get("TRADER_890_BROWSER") != "1", reason="Select TRD-890's isolated browser journey")
@pytest.mark.parametrize("revise", [False, True], ids=["reopen", "request-revision"])
def test_owner_opens_the_exact_stopped_methods_report_after_worker_restart(authoring_host, monkeypatch, revise):
    """A later check cannot replace the report cited by a recovered public turn."""
    host, artifacts = authoring_host
    dsn = host.settings.database_url.get_secret_value()
    conversation, _ = host.conversations.start(TurnCommand(
        operation_key="trd890-stopped-methods", expected_revision=0, intent=PublicIntent.PROPOSE,
        text="Save one synthetic momentum rule for a formal comparison.",
    ))
    profiles = development_model_profiles()
    profile = profiles.get(first_slice_programs().for_role(AgentRole.RESEARCH_COORDINATOR).model_profile_id)
    policy = AuthoringHostPolicy(
        model_profile_id=profile.profile_id, validator_sha256=component_validator_digest(),
        python_quality_guide="src/trader_research/coding/component_authoring.md",
        budget=AgentBudget(max_model_calls=24, max_tool_calls=48, max_tokens=150_000,
                          max_duration_seconds=600, max_mutations=24, max_revisions=2, concurrency_limit=1),
    )
    arguments = dict(settings=host.settings, requested_by=OWNER, environment=host.environment,
                     policy=policy, checkpoint_dsn=dsn, model_environment={})
    script = _scripted_model(profile, [
        lambda public: delegate(public, mutation=True), _short_history,
        lambda public: formal_call(public, "research_validate_component"),
        _provider_interrupted, _stale_coordinator_summary,
    ])
    saved = []

    async def interrupt():
        async with open_postgres_checkpointer(dsn=dsn, setup=True):
            pass
        async with open_conversation_runtime(**arguments, model=script) as worker:
            open_sdk = worker.open_mcp
            original_reply = worker.conversations.record_reply

            @asynccontextmanager
            async def observe_check(context, invocation):
                async with open_sdk(context, invocation) as binding:
                    call = binding.session.call_tool

                    async def record(name, *args, **kwargs):
                        response = await call(name, *args, **kwargs)
                        if name == "research_validate_component":
                            saved.append(response.structuredContent)
                        return response

                    binding.session.call_tool = record
                    yield binding

            def lose_reply(*args, **kwargs):
                if kwargs["role"] == AgentRole.RESEARCH_COORDINATOR.value:
                    raise PublicationLost()
                return original_reply(*args, **kwargs)

            worker.open_mcp = observe_check
            monkeypatch.setattr(worker.conversations, "record_reply", lose_reply)
            with pytest.raises(BaseException) as caught:
                await worker.run_pending(conversation.conversation_id)
            assert _lost(caught.value)
            state = host.conversations.read(conversation.conversation_id)
            return await worker._checkpoint(state.attempts[0].session_id)

    before = asyncio.run(interrupt())
    checked, = saved
    assert len(script.requests) == 5
    report = checked["data"]["formal_report"]
    assert not report["valid"] and report["blockers"]
    definition_pin = report["definition"]
    original_pin = checked["artifacts"]["formal_report"]
    definition_id = definition_pin["uri"].rsplit("/", 1)[-1]
    report_id = original_pin["uri"].rsplit("/", 1)[-1]
    count_before = _artifact_counts(dsn)
    assert count_before == {"component_definition": 1, "component_formal_report": 1}

    restarted = _fresh_process_reopen(dsn, policy, conversation.conversation_id)
    assert restarted["model_calls"] == 0
    reopened = host.conversations.read(conversation.conversation_id)
    assert reopened.active_attempt_id is None and len(reopened.attempts) == 1
    assert reopened.attempts[0].status is AttemptStatus.FAILED
    assert len(reopened.turns) == 3
    for turn in reopened.turns[1:]:
        pins = [(item.uri, item.metadata["payload_sha256"]) for item in turn.context.evidence_refs]
        assert pins == [(pin["uri"], pin["metadata"]["payload_sha256"]) for pin in (definition_pin, original_pin)]
        assert report["blockers"][0] in turn.text

    async def terminal_usage():
        async with open_conversation_runtime(**arguments, model=_scripted_model(profile, [])) as worker:
            return await worker._checkpoint(reopened.attempts[0].session_id)

    after = asyncio.run(terminal_usage())
    terminal = _fresh_process_reopen(dsn, policy, conversation.conversation_id)
    assert terminal["conversation_sha256"] == restarted["conversation_sha256"]
    assert terminal["decision_receipt_uri"] == restarted["decision_receipt_uri"]
    assert terminal["model_calls"] == terminal["sdk_connections"] == 0
    assert before["budget_usage"] == after["budget_usage"]
    assert after["decision"]["blockers"][0]["code"] == "model_call_failed"
    assert not after["decision"]["permitted_next_actions"]
    assert [item["task"]["role"] for item in after["delegations"]] == [AgentRole.QUANTITATIVE_METHODS.value]
    assert _artifact_counts(dsn) == count_before
    later = _retain_later_report(artifacts, report_id)
    working_before = host.decisions.read(definition_id)
    assert not working_before.receipts and not working_before.attempts
    asyncio.run(_open_signed_in_console(host, {
        "revise": revise, "resultId": reopened.turns[1].turn_id,
        "conversationId": conversation.conversation_id, "definitionId": definition_id,
        "original": original_pin, "later": later, "originalBlocker": report["blockers"][0],
        "laterBlocker": LATER_BLOCKER, "turnCount": len(reopened.turns),
    }))
    assert _artifact_counts(dsn) == {"component_definition": 1, "component_formal_report": 2}
    assert host.decisions.read(definition_id) == working_before
    if revise:
        continuation = _scripted_model(profile, [delegate, question, ask_operator])

        async def continue_selected():
            async with open_conversation_runtime(**arguments, model=continuation) as worker:
                return await worker.run_pending(conversation.conversation_id)

        updated = asyncio.run(continue_selected())
        assert updated.attempts[-1].status is AttemptStatus.SUCCEEDED, updated.attempts[-1]
        assert updated.turns[len(reopened.turns)].intent is PublicIntent.REVISE
        request = continuation.contexts[1]["request"]
        assert request["predecessor_ref"]["uri"] == definition_pin["uri"]
        failure = request["failed_check"]
        assert failure["report_ref"]["uri"] == original_pin["uri"]
        assert failure["report_ref"]["payload_sha256"] == original_pin["metadata"]["payload_sha256"]
        assert failure["blockers"] == report["blockers"]
        assert host.decisions.read(definition_id) == working_before
    else:
        assert host.conversations.read(conversation.conversation_id) == reopened
    print(json.dumps({
        "definition": definition_pin, "original_formal_report": original_pin, "later_formal_report": later,
        "public_turns": len(reopened.turns), "initial_model_requests": len(script.requests),
        "restart_model_requests": restarted["model_calls"], "restart_sdk_connections": restarted["sdk_connections"],
        "terminal_sdk_connections": terminal["sdk_connections"], "retained_usage": after["budget_usage"],
        "engineering_reservations": 0, "result": after["decision"]["blockers"][0]["code"],
    }, sort_keys=True))
