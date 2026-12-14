"""Concrete conversation host authority through actual PostgreSQL and MCP.

Subject: Host-owned connections, canonical context and live attempt fencing.
Level: Application composition integration on the guarded development database.
Collaborators: Actual PostgreSQL stores/checkpoints, Governance services and
    initialized MCP SDK memory transport; explicitly scripted model choices.
Guarantees: Genuine formal proposals survive fresh host startup without repeat
    effects; scoped polling, stop/replacement and exact evidence fence tool work.
    Private marked text cannot enter native checkpoints or tool effects.
Non-goals: Model judgment, actual inference, source admission and release qualification.
Cohesion: Cases share the private Console host, guarded Postgres and native worker composition.
"""

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
import json
import os
import subprocess
import sys
from dataclasses import asdict, replace
from uuid import uuid4

import httpx
from langchain_core.messages import AIMessage
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
import pytest

from trader_agents import development_model_profiles, first_slice_programs, first_slice_tool_catalogue, open_postgres_checkpointer
from trader_agents.contracts.authoring import AuthoringHostPolicy, AuthoringInvocation
from trader_agents.contracts.domain import AgentPhase, AgentRole, build_delegation
from trader_agents.mcp.policy import BudgetLedger, PolicyContext
from trader_agents.mcp.runtime import McpDispatchError, invoke_role_tool, load_role_tools
from trader_agents.model_runtime.profiles import HY4_FLASH_EVALUATION_MODEL_PROFILE_ID
from trader_agents.observability.tracing import TraceCorrelation
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.conversation_runtime import PostgresAuthoringHost, _services, open_conversation_runtime
from trader_console_api.repositories.agent_sessions_schema import INSTALL_PUBLIC_STATE_SQL
from trader_console_api.repositories.conversation_worker import ConversationWorkRepository
from trader_console_api.repositories.database import ConsoleDatabase
from trader_console_api.repositories.research_authoring import ResearchAuthoringRepository
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.protocol.authoring import AuthoringToolContext, AuthoringToolDenied
from trader_mcp.protocol.contracts import SideEffect
from trader_research.foundation import ArtifactReference, ResearchArtifactNotFound, json_payload_hash
from trader_research.governance import AgentBudget, AttemptStatus, ConversationContext, PublicIntent, TurnCommand
from trader_research.infrastructure import validate_component_conversation_context
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore, PostgresComponentDecisionStore, PostgresConversationStore
from trader_research.methodology import ComponentServices
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from tests.trader_research.methodology.component_fixtures import definition_payload
from tests.trader_agents.application_runtime.support.conversation import ask_operator, delegate, proposal_sequence, propose, question
from tests.trader_agents.support.native_model import ScriptedChatModel, native_final
from tests.trader_agents.support.runtime_contracts import _session, _task
from tests.trader_console_api.routers.test_research_authoring_router_postgres import app_for

pytestmark = pytest.mark.postgres
OWNER, SCOPE = "human:conversation-host", "host-verification"


@pytest.fixture
def authoring_host(development_postgres_settings):
    """Provision a unique guarded schema while normal host composition performs no DDL."""
    schema = "conversation_host_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            dsn = make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
            PostgresResearchArtifactStore(dsn=dsn).close()
            with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as connection:
                PostgresComponentDecisionStore(connection).ensure_schema()
                PostgresConversationStore(connection).ensure_schema()
                connection.execute(INSTALL_PUBLIC_STATE_SQL)
                settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": dsn,
                    "TRADER_CONSOLE_SCOPE_ID": SCOPE, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
                artifacts, decisions, conversations = _services(connection, settings, OWNER, actor="conversation_host")
                async def reconciliation_ready(invocation):
                    return False
                host = PostgresAuthoringHost(settings, OWNER, load_local_environment("env.template"),
                                             conversations, decisions, 30, reconciliation_ready)
                yield host, artifacts
                artifacts.close()
        finally:
            assert_selected_development_connection(admin)
            admin.execute(sql.SQL(
                "DELETE FROM console_app.agent_session_public_states WHERE scope_id = %s "
                "AND session_id IN (SELECT session_id FROM {}.research_agent_sessions)"
            ).format(sql.Identifier(schema)), [SCOPE])
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def _attempt(host, operation="idea"):
    state, receipt = host.conversations.start(TurnCommand(operation_key=operation, expected_revision=0,
        intent=PublicIntent.PROPOSE, text="Investigate a new momentum rule."))
    attempt = host.conversations.reserve_attempt(state.conversation_id, turn_id=receipt.turn_id,
        writer_id="logical-host-writer", expected_revision=state.revision)
    invocation = AuthoringInvocation(conversation_id=state.conversation_id, scope_id=SCOPE,
        turn_id=receipt.turn_id, turn_revision=receipt.revision, attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id, intent=PublicIntent.PROPOSE, text=state.turns[0].text,
        context=state.context, definition_work_authorized=True, validator_sha256=component_validator_digest())
    context = AuthoringToolContext(requested_by=OWNER, scope_id=SCOPE, actor="agent:methods:host-verification",
        role="quant_methods_agent", conversation_id=state.conversation_id, attempt_id="specialist-attempt",
        delegation_id="specialist-delegation", capabilities=frozenset({"research_define_component", "research_get_component"}),
        effects=frozenset({SideEffect.READ_ONLY, SideEffect.LOCAL_MUTATING}))
    return invocation, context


async def _admitted_tools(binding, invocation):
    """Load actual role tools and the exact host-side context for boundary tests."""
    catalogue = first_slice_tool_catalogue()
    role = binding.role
    program = first_slice_programs().for_role(role)
    session = replace(
        _session(session_id=invocation.attempt_id), purpose="component_authoring", operator_id=OWNER,
        implementation_specification=None, implementation_ref=None, scope_envelope={},
        approval_policy={"component_definition_work": True}, model_profile_id=program.model_profile_id,
    )
    ledger = BudgetLedger(session.budget)
    delegation = None
    if role is AgentRole.QUANTITATIVE_METHODS:
        delegation = build_delegation(
            session_id=session.session_id, branch_id="host-boundary", task=_task(
                "host-methods", role.value, work_kind="define", mutation_requested=True,
            ),
            required_input_refs=[], permitted_side_effects=["read_only", "local_mutating"],
            reserved_model_calls=2, reserved_tool_calls=4, reserved_tokens=4_000, reserved_duration_ms=60_000,
            reserved_mutations=2, reserved_revisions=1, attempt=1,
        )
    policy = PolicyContext(
        session=session, role=role, phase=AgentPhase.CONSTRUCT if delegation else AgentPhase.REVIEW,
        program_id=program.program_id, tool_catalogue=catalogue, usage=ledger.usage, runtime_state={},
        loop_fingerprints={}, delegation=delegation,
    )
    trace = TraceCorrelation(
        session_id=session.session_id, branch_id="host-boundary", program_id=program.program_id,
        model_profile_id=program.model_profile_id, tool_catalog_id=catalogue.catalogue_id,
        delegation_id=delegation.delegation_id if delegation else None, attempt_id=delegation.attempt_id if delegation else None,
    )
    tools = await load_role_tools(binding, catalogue=catalogue)

    async def invoke(name, arguments, *, phase=policy.phase, reason=None):
        return await invoke_role_tool(
            tools, tool_name=name, arguments=arguments, call_id=f"host-{name}", context=replace(policy, phase=phase),
            ledger=ledger, correlation=trace, mutation_reason=reason,
        )

    return tools, invoke


def _scripted_model(profile, steps):
    """Bind scripted choices to the same native model interface the worker borrows."""
    return ScriptedChatModel(model_name=profile.model, steps=[
        (lambda request, callback=step: callback(request.public_context)) if callable(step) else step
        for step in steps
    ])


def test_actual_mcp_connection_persists_root_and_rechecks_stop_before_next_tool(authoring_host):
    """A separately connected SDK channel retains real meaning and loses tool authority after stop."""
    host, artifacts = authoring_host
    invocation, context = _attempt(host)

    async def exercise():
        coordinator = replace(context, role="research_coordinator", capabilities=frozenset(),
                              effects=frozenset({SideEffect.READ_ONLY}))
        async with AsyncExitStack() as stack:
            methods = await stack.enter_async_context(host.open_mcp(context, invocation))
            general = await stack.enter_async_context(host.open_mcp(coordinator, invocation))
            tools, invoke_methods = await _admitted_tools(methods, invocation)
            _, invoke_general = await _admitted_tools(general, invocation)
            assert "research_define_component" in tools.registered_names
            result = await invoke_methods("research_define_component", {"definition": definition_payload()},
                                          reason="Retain the exact proposed meaning.")
            assert result.observation.ok
            reference, = result.observation.evidence_refs
            pin = ArtifactReference(artifact_type=reference.artifact_type, uri=reference.uri,
                                    metadata={"payload_sha256": reference.payload_sha256})
            assert artifacts.load_artifact("component_definition", reference.artifact_id)["name"] == "Momentum"
            state = host.conversations.read(invocation.conversation_id)
            host.conversations.submit(invocation.conversation_id, TurnCommand(operation_key="stop",
                expected_revision=state.revision, intent=PublicIntent.STOP, text="Stop this investigation.", context=state.context))
            with pytest.raises(McpDispatchError) as denied:
                await invoke_methods("research_get_component", {"definition_ref": pin.to_dict()}, phase=AgentPhase.INVESTIGATE)
            assert denied.value.code == "mcp_dispatch_unavailable" and not denied.value.dispatched
            with pytest.raises(McpDispatchError) as denied:
                await invoke_general("research_read_artifact", {
                    "artifact_ref": pin.uri, "expected_artifact_type": pin.artifact_type,
                })
            assert denied.value.code == "mcp_dispatch_unavailable" and not denied.value.dispatched
            with pytest.raises(AuthoringToolDenied, match="no longer authorized"):
                await methods.list_tools()
    asyncio.run(exercise())


def test_old_channel_cannot_attach_itself_to_a_replacement_attempt(authoring_host):
    """An old specialist identity stays fenced when another turn owns the same conversation."""
    host, _ = authoring_host
    invocation, context = _attempt(host)

    async def exercise():
        async with host.open_mcp(context, invocation) as binding:
            _, invoke = await _admitted_tools(binding, invocation)
            host.conversations.resolve_attempt(invocation.conversation_id, attempt_id=invocation.attempt_id,
                writer_id=invocation.writer_id, status=AttemptStatus.SUCCEEDED, outcome="No further work required.")
            state = host.conversations.read(invocation.conversation_id)
            receipt = host.conversations.submit(state.conversation_id, TurnCommand(operation_key="follow-up",
                expected_revision=state.revision, intent=PublicIntent.PROPOSE, text="Consider reversal too.", context=state.context))
            host.conversations.reserve_attempt(state.conversation_id, turn_id=receipt.turn_id,
                writer_id="replacement-writer", expected_revision=receipt.revision)
            with pytest.raises(McpDispatchError) as denied:
                await invoke("research_define_component", {"definition": definition_payload()},
                             reason="Retain the exact proposed meaning.")
            assert denied.value.code == "mcp_dispatch_unavailable" and not denied.value.dispatched
    asyncio.run(exercise())


def test_every_cited_context_reference_requires_owner_scope_and_complete_hash(authoring_host):
    """Evidence-only context cannot bypass the same ownership and digest checks as selected meaning."""
    _, artifacts = authoring_host
    methods = ComponentServices(artifacts, requested_by=OWNER, scope_id=SCOPE, actor="quant_methods_agent")
    result = methods.define(definition_payload())
    pin = ArtifactReference(**result.artifacts["definition"])
    context = ConversationContext(evidence_refs=(pin,))
    validate_component_conversation_context(artifacts, context, requested_by=OWNER, scope_id=SCOPE)
    with pytest.raises(ResearchArtifactNotFound, match="owner/scope"):
        validate_component_conversation_context(artifacts, context, requested_by="human:foreign", scope_id=SCOPE)
    changed = replace(pin, metadata={"payload_sha256": "b" * 64})
    with pytest.raises(ValueError, match="exact content pin"):
        validate_component_conversation_context(artifacts, ConversationContext(evidence_refs=(changed,)),
            requested_by=OWNER, scope_id=SCOPE)


def test_actual_worker_publishes_formal_proposal_and_fresh_process_does_not_repeat(authoring_host):
    """An attributed answer shows actual tool activity and survives a new process."""
    host, artifacts = authoring_host
    state, _ = host.conversations.start(TurnCommand(operation_key="full-proposal", expected_revision=0,
        intent=PublicIntent.PROPOSE, text="Investigate a completed-session momentum rule."))
    profiles, programs = development_model_profiles(), first_slice_programs()
    profile = profiles.get(programs.for_role(AgentRole.RESEARCH_COORDINATOR).model_profile_id)
    budget = AgentBudget(max_model_calls=24, max_tool_calls=48, max_tokens=150_000,
        max_duration_seconds=600, max_mutations=24, max_revisions=2, concurrency_limit=1)
    policy = AuthoringHostPolicy(model_profile_id=profile.profile_id, validator_sha256=component_validator_digest(),
                                python_quality_guide="src/trader_research/coding/component_authoring.md", budget=budget)
    dsn = host.settings.database_url.get_secret_value()
    arguments = dict(settings=host.settings, requested_by=OWNER, environment=host.environment,
        policy=policy, checkpoint_dsn=dsn, model_environment={}, programs=programs, model_profiles=profiles)
    script = _scripted_model(profile, [delegate, question, ask_operator, *proposal_sequence()])

    async def exercise():
        async with open_postgres_checkpointer(dsn=dsn, setup=True):
            pass
        async with (
            AsyncConnectionPool(dsn, min_size=1, max_size=2, open=False) as pool,
            open_conversation_runtime(**arguments, model=script) as worker,
            AsyncExitStack() as stack,
        ):
            app = app_for(ResearchAuthoringRepository(ConsoleDatabase(pool, host.settings), SCOPE))
            app.state.authentication_provider.principal = OWNER
            client = await stack.enter_async_context(
                httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test"))
            base = f"/api/research/conversations/{state.conversation_id}"
            open_sdk = worker.open_mcp
            observed_activity = []

            @asynccontextmanager
            async def observe_activity(context, invocation):
                async with open_sdk(context, invocation) as binding:
                    original = binding.session.call_tool

                    async def verify_activity(name, *args, **kwargs):
                        result = await original(name, *args, **kwargs)
                        if name == "research_define_component":
                            response = await client.get(base)
                            assert response.status_code == 200, response.text
                            public = response.json()
                            assert public["active_attempt"]["attempt_id"] == invocation.attempt_id
                            assert public["activity"] == {
                                "role": "quant_methods_agent", "stage": "tool_started",
                                "tool_name": "research_define_component",
                            }
                            roles = {item["role"]: item for item in public["agent_activities"]}
                            assert roles["quant_methods_agent"]["stage"] == "tool_started"
                            assert roles["quant_methods_agent"]["observed_at"]
                            assert "research_coordinator" in roles
                            app.state.authentication_provider.principal = "human:other"
                            try:
                                assert (await client.get(base)).status_code == 404
                            finally:
                                app.state.authentication_provider.principal = OWNER
                            observed_activity.append(public["activity"])
                        return result

                    binding.session.call_tool = verify_activity
                    yield binding

            worker.open_mcp = observe_activity
            asked_state = await worker.run_pending(state.conversation_id)
            asked = next(turn for turn in asked_state.turns if turn.question is not None and turn.role == "quant_methods_agent")
            assert asked_state.attempts[0].status is AttemptStatus.SUCCEEDED
            answer = host.conversations.submit(state.conversation_id, TurnCommand(
                operation_key="confirmed-lookback", expected_revision=asked_state.revision,
                intent=PublicIntent.ANSWER, text="Use 63 completed sessions. Retain a proposal for review.",
                context=asked.context, question=asked.question,
            ))
            completed = await worker.run_pending(state.conversation_id)
            checkpoint = await worker._checkpoint(completed.attempts[-1].session_id)
            assert len(observed_activity) == 1
            final = (await client.get(base)).json()
            assert final["activity"] is None and final["agent_activities"] == []
            first = (await client.get(base + "/turns", params={"limit": 1})).json()
            second = (await client.get(base + "/turns", params={
                "limit": 1, "after_sequence": first["next_after_sequence"]})).json()
            assert first["items"][0]["turn"]["role"] == "human"
            assert second["items"][0]["turn"]["question"]["owner_role"] == "quant_methods_agent"
        assert completed.active_attempt_id is None
        assert len(completed.attempts) == 2 and completed.attempts[-1].status is AttemptStatus.SUCCEEDED
        assert completed.context.selected_ref is None
        actual_answer, = script.requests[4].public_context["request"]["question_answers"]
        assert actual_answer["question_id"] == asked.question.question_id
        assert actual_answer["answer_event_id"] == answer.turn_id
        assert actual_answer["answer"].startswith("Use 63 completed sessions.")
        reply = next(turn for turn in reversed(completed.turns) if turn.role == "quant_methods_agent")
        assert {pin.artifact_type for pin in reply.context.evidence_refs} == {
            "component_definition", "component_formal_report", "component_reference_cases"}
        definition = next(pin for pin in reply.context.evidence_refs if pin.artifact_type == "component_definition")
        working = host.decisions.read(definition.uri.rsplit("/", 1)[-1])
        assert not working.receipts and not working.attempts and working.revision == 0
        assert working.definition_ref == definition
        cases = next(pin for pin in reply.context.evidence_refs if pin.artifact_type == "component_reference_cases")
        manifest = artifacts.load_artifact(cases.artifact_type, cases.uri.rsplit("/", 1)[-1])
        assert manifest["required_case_names"]
        return completed, checkpoint["decision_receipt_ref"]["uri"]

    completed, decision_uri = asyncio.run(exercise())
    assert len(script.requests) == 9
    report = _fresh_process_reopen(dsn, policy, completed.conversation_id)
    assert report == {
        "conversation_sha256": json_payload_hash(completed.model_dump(mode="json")),
        "decision_receipt_uri": decision_uri, "model_calls": 0, "sdk_connections": 0,
    }


@pytest.mark.parametrize("output", [
    "plain", "typed", "unclosed", "invalid-schema", "exact-tool", "methods-final",
])
def test_worker_admits_only_public_model_output(authoring_host, output, capsys):
    """Remove only marked prose and reject contaminated exact state before persistence or effects."""
    host, artifacts = authoring_host
    marker = "INERT_PRIVATE_MODEL_MARKER_957"
    public = "Accept x < y and [r_t > 0]. Leave a <threshold> literal intact."
    marked = f"<THINK>inactive <analysis>{marker}</analysis> outer</THINK>"
    profiles, programs = development_model_profiles(), first_slice_programs()
    # The injected model exercises the auto-response branch without opening a provider.
    if output == "plain":
        programs = first_slice_programs(model_profile_id=HY4_FLASH_EVALUATION_MODEL_PROFILE_ID)
    profile = profiles.get(programs.for_role(AgentRole.RESEARCH_COORDINATOR).model_profile_id)
    budget = AgentBudget(max_model_calls=12, max_tool_calls=24, max_tokens=100_000,
        max_duration_seconds=360, max_mutations=12, max_revisions=2, concurrency_limit=1)
    policy = AuthoringHostPolicy(model_profile_id=profile.profile_id, validator_sha256=component_validator_digest(),
                                python_quality_guide="src/trader_research/coding/component_authoring.md", budget=budget)

    def exact_tool(public_context):
        choice = propose(public_context)
        choice.tool_calls[0]["args"]["definition"]["purpose"] += marked
        return choice

    def methods_final(public_context):
        return native_final("MethodsFinal", {"conclusion": {"status": "blocked",
            "blockers": [{"code": "fixture", "message": public + marked}]}})

    def review_stop(public_context):
        returns = public_context["specialist_returns"]
        assert [issue["code"] for issue in returns[0]["blockers"]] == ["model_private_output_rejected"]
        return native_final("AuthoringDecision", {"action": "stop_fail_closed", "summary": public,
            "reviewed_delegation_ids": [item["delegation_id"] for item in returns],
            "criteria_applied": ["Observed exact specialist stop"],
            "blockers": [{"code": "model_private_output_rejected", "message": "The output was not public."}]})

    clean_final = native_final("AuthoringDecision", {
        "action": "reply", "summary": public, "criteria_applied": ["Answered"],
    })
    steps = {
        "plain": [AIMessage(content=f"{marked}\n{public}",
            usage_metadata={"input_tokens": 300, "output_tokens": 30, "total_tokens": 330})],
        "typed": [native_final("AuthoringDecision", {"action": "reply", "summary": marked + public,
            "criteria_applied": ["Answered"]}).model_copy(update={"content": marked})],
        "unclosed": [AIMessage(content=f"{public}<reasoning>{marker}",
            usage_metadata={"input_tokens": 300, "output_tokens": 30, "total_tokens": 330})],
        "invalid-schema": [native_final("AuthoringDecision", {"action": "reply", "summary": {"value": marked},
            "criteria_applied": ["Answered"]}), clean_final],
        "exact-tool": [lambda context: delegate(context, mutation=True), exact_tool, review_stop],
        "methods-final": [lambda context: delegate(context, mutation=True), methods_final, review_stop],
    }[output]
    specialist = output in {"exact-tool", "methods-final"}
    script = _scripted_model(profile, steps)
    dsn = host.settings.database_url.get_secret_value()
    state, _ = host.conversations.start(TurnCommand(operation_key=f"public-output-{output}", expected_revision=0,
        intent=PublicIntent.PROPOSE if specialist else PublicIntent.EXPLORE,
        text="Investigate a completed-session momentum rule." if specialist else "Explain this notation."))

    async def exercise():
        async with open_postgres_checkpointer(dsn=dsn, setup=True):
            pass
        async with open_conversation_runtime(settings=host.settings, requested_by=OWNER, environment=host.environment,
                policy=policy, checkpoint_dsn=dsn, model_environment={}, model=script, programs=programs,
                model_profiles=profiles) as worker:
            return await worker.run_pending(state.conversation_id)

    completed = asyncio.run(exercise())
    assert len(script.requests) == len(steps)
    assert all(marker not in repr(request.messages) for request in script.requests)
    logs = capsys.readouterr()
    assert marker not in logs.out + logs.err
    assert marker not in completed.model_dump_json()
    assert not artifacts.list_artifacts(artifact_type="component_definition")
    assert not artifacts.list_artifacts(artifact_type="component_formal_report")
    if output in {"plain", "typed", "invalid-schema"}:
        assert completed.attempts[0].status is AttemptStatus.SUCCEEDED
        assert completed.turns[-1].text == public
    else:
        assert any("model_private_output_rejected" in turn.text
                   or "could not be admitted as public research content" in turn.text
                   or "The output was not public." in turn.text for turn in completed.turns)
    with psycopg.connect(dsn) as connection:
        records = connection.execute("SELECT checkpoint, metadata FROM checkpoints").fetchall()
        blobs = connection.execute("SELECT blob FROM checkpoint_blobs UNION ALL "
                                   "SELECT blob FROM checkpoint_writes").fetchall()
    assert records and blobs
    assert marker not in repr(records)
    assert all(marker.encode() not in blob for (blob,) in blobs if blob is not None)
    if output in {"plain", "typed", "invalid-schema"}:
        assert any(public.encode() in blob for (blob,) in blobs if blob is not None)


def test_lost_semantic_acknowledgement_reopens_in_a_fresh_console_process(authoring_host, monkeypatch):
    """The same paid-for definition command survives a lost SDK reply on actual PostgreSQL."""
    host, _ = authoring_host
    state, receipt = host.conversations.start(TurnCommand(operation_key="lost-definition-ack", expected_revision=0,
        intent=PublicIntent.PROPOSE, text="Retain a reviewable 63-session momentum definition."))
    profiles, programs = development_model_profiles(), first_slice_programs()
    profile = profiles.get(programs.for_role(AgentRole.RESEARCH_COORDINATOR).model_profile_id)
    policy = AuthoringHostPolicy(
        model_profile_id=profile.profile_id, validator_sha256=component_validator_digest(),
        python_quality_guide="src/trader_research/coding/component_authoring.md", budget=AgentBudget(
            max_model_calls=24, max_tool_calls=48, max_tokens=150_000, max_duration_seconds=600,
            max_mutations=24, max_revisions=2, concurrency_limit=1,
        ),
    )
    dsn = host.settings.database_url.get_secret_value()
    script = _scripted_model(profile, proposal_sequence()[:2])
    retained = []
    open_actual = PostgresAuthoringHost.open_mcp

    @asynccontextmanager
    async def lose_acknowledgement(self, context, invocation):
        async with open_actual(self, context, invocation) as binding:
            actual_call = binding.session.call_tool

            async def drop_after_commit(name, arguments=None, **kwargs):
                response = await actual_call(name, arguments, **kwargs)
                if context.role == AgentRole.QUANTITATIVE_METHODS.value and name == "research_define_component":
                    assert binding.read_timeout_seconds == 60
                    assert response.structuredContent["ok"] is True
                    retained.append({
                        "arguments_sha256": json_payload_hash(arguments),
                        "artifacts_sha256": json_payload_hash(response.structuredContent["artifacts"]),
                        "working_id": response.structuredContent["data"]["working_id"],
                    })
                    raise TimeoutError("The fixture lost the acknowledgement after the real commit.")
                return response

            binding.session.call_tool = drop_after_commit
            yield binding

    monkeypatch.setattr(PostgresAuthoringHost, "open_mcp", lose_acknowledgement)

    async def dispatch_until_lost_reply():
        async with open_postgres_checkpointer(dsn=dsn, setup=True):
            pass
        async with open_conversation_runtime(
            settings=host.settings, requested_by=OWNER, environment=host.environment, policy=policy,
            checkpoint_dsn=dsn, model_environment={}, model=script, programs=programs, model_profiles=profiles,
        ) as worker:
            return await worker.run_turn(state.conversation_id, receipt.turn_id)

    interrupted = asyncio.run(dispatch_until_lost_reply())
    assert len(script.requests) == 2
    assert interrupted.active_attempt_id == interrupted.attempts[0].attempt_id
    assert interrupted.attempts[0].status is AttemptStatus.RUNNING
    first_dispatch, = retained
    before = host.decisions.read(first_dispatch["working_id"])
    assert before.revision == 0 and not before.receipts and not before.attempts
    resumed = _fresh_process_reopen(dsn, policy, interrupted.conversation_id, resume_lost_write=True)
    assert resumed["definition_dispatches"] == [first_dispatch]
    assert resumed["model_calls"] == 4
    assert resumed["specialist_budget"]["tool_calls"] == 4
    assert resumed["specialist_budget"]["mutations"] == 3
    assert resumed["specialist_budget"]["revisions"] == 1
    assert resumed["specialist_budget"]["duration_ms"] >= 60_000
    completed = host.conversations.read(interrupted.conversation_id)
    assert completed.active_attempt_id is None and len(completed.attempts) == 1
    assert completed.attempts[0].attempt_id == interrupted.active_attempt_id
    assert completed.attempts[0].status is AttemptStatus.SUCCEEDED
    assert completed.context.selected_ref is None
    reply, = (turn for turn in completed.turns if turn.role == AgentRole.QUANTITATIVE_METHODS.value)
    assert {pin.artifact_type for pin in reply.context.evidence_refs} == {
        "component_definition", "component_formal_report", "component_reference_cases",
    }
    assert host.decisions.read(first_dispatch["working_id"]) == before


def _fresh_process_reopen(dsn, policy, conversation_id, *, resume_lost_write=False):
    """Reopen an actual Console worker in a separate process with prescribed remaining choices."""
    script = """
import asyncio
from contextlib import asynccontextmanager
import json
import os

from trader_agents import development_model_profiles
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.conversation_runtime import open_conversation_runtime
from trader_mcp.catalogue.policy import load_local_environment
from trader_research.foundation import json_payload_hash
from trader_research.governance import AgentBudget
from tests.trader_agents.application_runtime.support.conversation import proposal_sequence
from tests.trader_console_api.application.test_conversation_runtime_postgres import _scripted_model

async def reopen():
    dsn = os.environ["TRADER_TEST_CONVERSATION_DSN"]
    settings = ConsoleApiSettings.from_environment({
        "TRADER_CONSOLE_DATABASE_URL": dsn, "TRADER_CONSOLE_SCOPE_ID": os.environ["TRADER_TEST_CONVERSATION_SCOPE"],
        "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest",
    })
    raw_policy = json.loads(os.environ["TRADER_TEST_CONVERSATION_POLICY"])
    policy = AuthoringHostPolicy(**{**raw_policy, "budget": AgentBudget.from_dict(raw_policy["budget"])})
    profile = development_model_profiles().get(policy.model_profile_id)
    resume = os.environ["TRADER_TEST_CONVERSATION_RESUME"] == "1"
    model = _scripted_model(profile, proposal_sequence()[2:] if resume else [])
    opened = 0
    definition_dispatches = []
    async with open_conversation_runtime(settings=settings, requested_by=os.environ["TRADER_TEST_CONVERSATION_OWNER"],
        environment=load_local_environment("env.template"), policy=policy, checkpoint_dsn=dsn,
        model_environment={}, model=model) as worker:
        open_actual = worker.open_mcp
        @asynccontextmanager
        async def count_connection(*args, **kwargs):
            nonlocal opened
            opened += 1
            async with open_actual(*args, **kwargs) as binding:
                actual_call = binding.session.call_tool
                async def record_definition(name, arguments=None, **kwargs):
                    response = await actual_call(name, arguments, **kwargs)
                    if name == "research_define_component":
                        assert response.structuredContent["ok"] is True
                        definition_dispatches.append({
                            "arguments_sha256": json_payload_hash(arguments),
                            "artifacts_sha256": json_payload_hash(response.structuredContent["artifacts"]),
                            "working_id": response.structuredContent["data"]["working_id"],
                        })
                    return response
                binding.session.call_tool = record_definition
                yield binding
        worker.open_mcp = count_connection
        state = await worker.run_pending(os.environ["TRADER_TEST_CONVERSATION_ID"])
        checkpoint = await worker._checkpoint(state.attempts[-1].session_id)
    result = {"conversation_sha256": json_payload_hash(state.model_dump(mode="json")),
              "decision_receipt_uri": checkpoint["decision_receipt_ref"]["uri"],
              "model_calls": len(model.requests), "sdk_connections": opened}
    if resume:
        specialist, = checkpoint["specialist_returns"]
        result.update(definition_dispatches=definition_dispatches, specialist_budget=specialist["budget_used"])
    return result

print(json.dumps(asyncio.run(reopen()), sort_keys=True))
"""
    child = subprocess.run(
        [sys.executable, "-c", script], check=False, capture_output=True, text=True, timeout=30,
        env={**os.environ, "TRADER_TEST_CONVERSATION_DSN": dsn,
             "TRADER_TEST_CONVERSATION_SCOPE": SCOPE, "TRADER_TEST_CONVERSATION_OWNER": OWNER,
             "TRADER_TEST_CONVERSATION_POLICY": json.dumps(asdict(policy)), "TRADER_TEST_CONVERSATION_ID": conversation_id,
             "TRADER_TEST_CONVERSATION_RESUME": str(int(resume_lost_write))},
    )
    assert child.returncode == 0, "The fresh Console process could not reopen the retained public proposal."
    return json.loads(child.stdout)


def test_discovery_pages_actual_work_and_keeps_ambiguity_fenced(authoring_host):
    """Scoped keyset discovery includes retained explanations while excluding ambiguous execution."""
    host, _ = authoring_host
    invocation, _ = _attempt(host, "first")
    second, _ = host.conversations.start(TurnCommand(operation_key="second", expected_revision=0,
        intent=PublicIntent.PROPOSE, text="Investigate reversal as a distinct rule."))
    repository = ConversationWorkRepository(host.conversations.store._connection,
                                          requested_by=OWNER, scope_id=SCOPE)
    first_page = repository.pending(limit=1)
    second_page = repository.pending(after=first_page[-1], limit=1)
    assert repository.pending(held=first_page, limit=1) == second_page
    assert set(first_page + second_page) == {invocation.conversation_id, second.conversation_id}
    assert not ConversationWorkRepository(host.conversations.store._connection,
                                         requested_by="human:another", scope_id=SCOPE).pending()
    host.conversations.resolve_attempt(invocation.conversation_id, attempt_id=invocation.attempt_id,
        writer_id=invocation.writer_id, status=AttemptStatus.AMBIGUOUS, outcome="Actual source outcome is unknown.")
    # Discovery includes reconciliation candidates; the worker proves exact
    # terminal source evidence before permitting another SDK or model call.
    assert invocation.conversation_id in repository.pending()
    with pytest.raises(AuthoringToolDenied, match="no longer authorized"):
        host._guard(_attempt_context(invocation), invocation, host.conversations, host.decisions)
    state = host.conversations.read(invocation.conversation_id)
    host.conversations.submit(state.conversation_id, TurnCommand(operation_key="explain-ambiguity",
        expected_revision=state.revision, intent=PublicIntent.EXPLAIN, text="Explain this retained state."))
    assert invocation.conversation_id in repository.pending()


def _attempt_context(invocation):
    return AuthoringToolContext(requested_by=OWNER, scope_id=SCOPE, actor="agent:host-test",
        role="research_coordinator", conversation_id=invocation.conversation_id,
        attempt_id=invocation.attempt_id, delegation_id=invocation.attempt_id,
        capabilities=frozenset(), effects=frozenset({SideEffect.READ_ONLY}))


def test_explicit_setup_and_once_host_consume_only_owned_ledger_work(authoring_host, monkeypatch, capsys):
    """The actual poll entrypoint serves retained owner turns and leaves foreign work untouched."""
    from pathlib import Path
    from trader_console_api import conversation_worker_entrypoint as entrypoint

    host, _ = authoring_host
    first, _ = host.conversations.start(TurnCommand(operation_key="poll-owned", expected_revision=0,
        intent=PublicIntent.PROPOSE, text="Which lookback should this momentum idea use?"))
    _, _, foreign = _services(host.conversations.store._connection, host.settings, "human:foreign", actor="conversation_host")
    other, _ = foreign.start(TurnCommand(operation_key="poll-foreign", expected_revision=0,
        intent=PublicIntent.PROPOSE, text="Investigate my separate research question."))
    policy = AuthoringHostPolicy(model_profile_id=first_slice_programs().public_manifest()["programs"][0]["model_profile_id"],
        validator_sha256=component_validator_digest(), python_quality_guide="src/trader_research/coding/component_authoring.md",
        budget=AgentBudget(max_model_calls=8, max_tool_calls=16, max_tokens=150_000,
            max_duration_seconds=600, max_mutations=4, max_revisions=1, concurrency_limit=1))
    profile = development_model_profiles().get(policy.model_profile_id)
    script = _scripted_model(profile, [delegate, question, ask_operator])
    for name, value in {"TRADER_CONSOLE_DATABASE_URL": host.settings.database_url.get_secret_value(),
        "TRADER_CONSOLE_SCOPE_ID": SCOPE, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest",
        "TRADER_CONVERSATION_OWNER": OWNER,
        "TRADER_AGENTS_CHECKPOINT_DSN": host.settings.database_url.get_secret_value()}.items():
        monkeypatch.setenv(name, value)

    def verified_runtime(**arguments):
        return open_conversation_runtime(**arguments, model=script)
    monkeypatch.setattr(entrypoint, "open_conversation_runtime", verified_runtime)

    async def exercise():
        await entrypoint.provision(settings=host.settings, checkpoint_dsn=host.settings.database_url.get_secret_value())
        await entrypoint.show_pending(policy, held=(first.conversation_id,))
        preview = json.loads(capsys.readouterr().out)
        assert preview["held"] == [first.conversation_id] and preview["eligible"] == []
        numerical = preview["numerical_environment"]
        assert numerical["available"] and set(numerical["packages"]) == {"numpy", "pandas", "scipy"}
        assert all(numerical["packages"].values()) and len(numerical["trader_code_digest"]) == 64
        await entrypoint.show_pending(policy, held=())
        preview = json.loads(capsys.readouterr().out)
        assert preview["eligible"] == [first.conversation_id] and not preview["more_eligible"]
        assert preview["model_profile_id"] == policy.model_profile_id and preview["turn_budget"] == policy.budget.to_dict()
        with monkeypatch.context() as missing_environment:
            def missing_scipy():
                raise ValueError("Qualified numerical environment unavailable: missing scipy")

            missing_environment.setattr(entrypoint, "capture_python_environment", missing_scipy)
            await entrypoint.show_pending(policy, held=())
            unavailable = json.loads(capsys.readouterr().out)
            assert unavailable["numerical_environment"] == {
                "available": False, "reason": "Qualified numerical environment unavailable: missing scipy",
            }
            assert unavailable["eligible"] == [first.conversation_id]
        assert not script.requests
        assert host.conversations.read(first.conversation_id) == first
        await entrypoint.run_worker(policy=policy, env_path=Path("env.template"), once=True)
        completed = host.conversations.read(first.conversation_id)
        assert completed.attempts[0].status is AttemptStatus.SUCCEEDED
        assert foreign.read(other.conversation_id) == other
        await entrypoint.run_worker(policy=policy, env_path=Path("env.template"), once=True)
        assert host.conversations.read(first.conversation_id) == completed
    asyncio.run(exercise())
    assert len(script.requests) == 3
