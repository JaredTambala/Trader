"""Concrete conversation host authority through actual PostgreSQL and MCP.

Subject: Host-owned connections, canonical context and live attempt fencing.
Level: Application composition integration on the guarded development database.
Collaborators: Actual PostgreSQL stores/checkpoints, Governance services and
    initialized MCP SDK memory transport; explicitly scripted model choices.
Guarantees: Genuine formal proposals survive fresh host startup without repeat
    effects; scoped polling, stop/replacement and exact evidence fence tool work.
Non-goals: Model judgment, actual inference, source admission and release qualification.
"""

import asyncio
from dataclasses import replace
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
import pytest

from trader_agents import StructuredModelRunner, development_model_profiles, first_slice_programs, open_postgres_checkpointer
from trader_agents.contracts.authoring import AuthoringHostPolicy, AuthoringInvocation
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.conversation_runtime import PostgresAuthoringHost, _services, open_conversation_runtime
from trader_console_api.repositories.conversation_worker import ConversationWorkRepository
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.protocol.authoring import AuthoringToolContext, AuthoringToolDenied
from trader_mcp.protocol.contracts import SideEffect
from trader_research.foundation import ArtifactReference, ResearchArtifactNotFound
from trader_research.governance import AgentBudget, AttemptStatus, ConversationContext, PublicIntent, TurnCommand
from trader_research.infrastructure import validate_component_conversation_context
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore, PostgresComponentDecisionStore, PostgresConversationStore
from trader_research.methodology import ComponentServices
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from tests.trader_research.methodology.component_fixtures import definition_payload
from tests.trader_agents.application_runtime.support.conversation import ask_operator, delegate, proposal_sequence, question
from tests.trader_agents.specialists.support.methods import PublicScript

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


def test_actual_mcp_connection_persists_root_and_rechecks_stop_before_next_tool(authoring_host):
    """A separately connected SDK channel retains real meaning and loses tool authority after stop."""
    host, artifacts = authoring_host
    invocation, context = _attempt(host)

    async def exercise():
        async with host.open_mcp(context, invocation) as client:
            names = {tool.name for tool in await client.list_tools()}
            assert "research_define_component" in names
            result = (await client.call_tool("research_define_component", {"definition": definition_payload()}))["structuredContent"]
            assert result["ok"], result["errors"]
            pin = ArtifactReference(**result["artifacts"]["definition"])
            assert artifacts.load_artifact("component_definition", pin.uri.rsplit("/", 1)[-1])["name"] == "Momentum"
            state = host.conversations.read(invocation.conversation_id)
            host.conversations.submit(invocation.conversation_id, TurnCommand(operation_key="stop",
                expected_revision=state.revision, intent=PublicIntent.STOP, text="Stop this investigation.", context=state.context))
            with pytest.raises(AuthoringToolDenied, match="no longer authorized"):
                await client.call_tool("research_get_component", {"definition_ref": pin.to_dict()})
            with pytest.raises(AuthoringToolDenied, match="no longer authorized"):
                await client.call_tool("research_read_artifact", {"artifact_ref": pin.to_dict()})
    asyncio.run(exercise())


def test_old_channel_cannot_attach_itself_to_a_replacement_attempt(authoring_host):
    """An old specialist identity stays fenced when another turn owns the same conversation."""
    host, _ = authoring_host
    invocation, context = _attempt(host)

    async def exercise():
        async with host.open_mcp(context, invocation) as client:
            host.conversations.resolve_attempt(invocation.conversation_id, attempt_id=invocation.attempt_id,
                writer_id=invocation.writer_id, status=AttemptStatus.SUCCEEDED, outcome="No further work required.")
            state = host.conversations.read(invocation.conversation_id)
            receipt = host.conversations.submit(state.conversation_id, TurnCommand(operation_key="follow-up",
                expected_revision=state.revision, intent=PublicIntent.PROPOSE, text="Consider reversal too.", context=state.context))
            host.conversations.reserve_attempt(state.conversation_id, turn_id=receipt.turn_id,
                writer_id="replacement-writer", expected_revision=receipt.revision)
            with pytest.raises(AuthoringToolDenied, match="no longer authorized"):
                await client.call_tool("research_define_component", {"definition": definition_payload()})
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


def test_actual_worker_publishes_formal_proposal_and_fresh_host_does_not_repeat(authoring_host):
    """Real PostgreSQL checkpoints and SDK specialists retain one proposal across host recreation."""
    host, _ = authoring_host
    state, _ = host.conversations.start(TurnCommand(operation_key="full-proposal", expected_revision=0,
        intent=PublicIntent.PROPOSE, text="Investigate a completed-session momentum rule."))
    programs = first_slice_programs()
    policy = AuthoringHostPolicy(model_profile_id=programs.public_manifest()["programs"][0]["model_profile_id"],
        validator_sha256=component_validator_digest(), python_quality_guide="docs/python_code_quality.md",
        budget=AgentBudget(max_model_calls=24, max_tool_calls=48, max_tokens=32_000,
            max_duration_seconds=300, max_mutations=24, max_revisions=2, concurrency_limit=1))
    arguments = dict(settings=host.settings, requested_by=OWNER, environment=host.environment,
        policy=policy, checkpoint_dsn=host.settings.database_url.get_secret_value(), model_environment={},
        programs=programs, model_profiles=development_model_profiles())
    script = PublicScript(proposal_sequence())

    async def exercise():
        async with open_postgres_checkpointer(dsn=arguments["checkpoint_dsn"], setup=True):
            pass
        async with open_conversation_runtime(**arguments, model_runner=StructuredModelRunner(script)) as worker:
            completed = await worker.run_pending(state.conversation_id)
        assert completed.active_attempt_id is None
        assert completed.attempts[0].status is AttemptStatus.SUCCEEDED, completed.attempts[0].outcome
        reply = next(turn for turn in completed.turns if turn.role == "quant_methods_agent")
        assert {pin.artifact_type for pin in reply.context.evidence_refs} == {
            "component_definition", "component_formal_report", "component_reference_cases"}
        definition = next(pin for pin in reply.context.evidence_refs if pin.artifact_type == "component_definition")
        working = host.decisions.read(definition.uri.rsplit("/", 1)[-1])
        assert not working.receipts and not working.attempts and working.revision == 0
        no_calls = PublicScript([])
        async with open_conversation_runtime(**arguments, model_runner=StructuredModelRunner(no_calls)) as fresh:
            assert await fresh.run_pending(state.conversation_id) == completed
        assert not no_calls.requests
    asyncio.run(exercise())
    assert len(script.requests) == 6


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


def test_explicit_setup_and_once_host_consume_only_owned_ledger_work(authoring_host, monkeypatch):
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
        validator_sha256=component_validator_digest(), python_quality_guide="docs/python_code_quality.md",
        budget=AgentBudget(max_model_calls=8, max_tool_calls=16, max_tokens=32_000,
            max_duration_seconds=120, max_mutations=4, max_revisions=1, concurrency_limit=1))
    script = PublicScript([delegate, question, ask_operator])
    for name, value in {"TRADER_CONSOLE_DATABASE_URL": host.settings.database_url.get_secret_value(),
        "TRADER_CONSOLE_SCOPE_ID": SCOPE, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest",
        "TRADER_CONVERSATION_OWNER": OWNER,
        "TRADER_AGENTS_CHECKPOINT_DSN": host.settings.database_url.get_secret_value()}.items():
        monkeypatch.setenv(name, value)

    def verified_runtime(**arguments):
        return open_conversation_runtime(**arguments, model_runner=StructuredModelRunner(script))
    monkeypatch.setattr(entrypoint, "open_conversation_runtime", verified_runtime)

    async def exercise():
        await entrypoint.provision(settings=host.settings, checkpoint_dsn=host.settings.database_url.get_secret_value())
        assert host.conversations.read(first.conversation_id) == first
        await entrypoint.run_worker(policy=policy, env_path=Path("env.template"), once=True)
        completed = host.conversations.read(first.conversation_id)
        assert completed.attempts[0].status is AttemptStatus.SUCCEEDED
        assert foreign.read(other.conversation_id) == other
        await entrypoint.run_worker(policy=policy, env_path=Path("env.template"), once=True)
        assert host.conversations.read(first.conversation_id) == completed
    asyncio.run(exercise())
    assert len(script.requests) == 3
