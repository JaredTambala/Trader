"""Concrete PostgreSQL and MCP composition for the conversational research worker.

The Console host owns connections and configured identities. Decision graphs see
the existing service ports and initialized MCP clients, never a database handle.
Normal startup uses provisioned schemas; it neither installs tables nor grants
human meaning acceptance or implementation authority.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import AsyncExitStack, asynccontextmanager, nullcontext
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING

from langchain_core.language_models import BaseChatModel
import psycopg
from psycopg.rows import DictRow, dict_row
from psycopg.types.json import Jsonb
from trader_console_api.investigation_editors import editor_key
from trader_logging import resolve_config

from trader.runtime.operator_control import is_human_operator_principal
from trader_agents import (
    development_model_profiles, first_slice_programs, first_slice_tool_catalogue, open_postgres_checkpointer,
)
from trader_agents.contracts.authoring import AuthoringHostPolicy, AuthoringInvocation
from trader_agents.contracts.domain import AgentRole
from trader_agents.mcp.catalogue import ToolCatalogue
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.model_runtime.profiles import AgentProgramRegistry, ModelProfileRegistry
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.observability.console import CompositeObservabilityEventSink, ConsoleObservabilityEventSink
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.events import AgentEventName, AgentObservabilityEvent
from trader_mcp.catalogue.policy import McpEnvironment
from trader_mcp.protocol.authoring import AuthoringToolContext, AuthoringToolDenied
from trader_mcp.runtime.authoring_transport import open_authoring_session
from trader_mcp.runtime.composition import build_authoring_service_provider, build_coding_workspace_service_provider
from trader_research.governance import AttemptStatus, ComponentDecisionService, ConversationService
from trader_research.infrastructure import CanonicalComponentEvidence
from trader_research.infrastructure.postgres import (
    PostgresComponentDecisionStore, PostgresConversationStore, PostgresKnowledgeStore, PostgresResearchArtifactStore,
)
from trader_research.knowledge.component_evidence import configured_component_evidence
from trader_research.knowledge.embeddings import build_embedding_provider_from_env
from trader_research.methodology.component_reference import component_validator_digest

from .configuration import ConsoleApiSettings
from .repositories.document_editions import validate_turn_context
from .diagnostics import emit
from .research_authoring_contracts import ActivityStage, ConversationActivity, ObservedAgentActivity

if TYPE_CHECKING:
    from trader_agents.application.conversation import ConversationAuthoringWorker


_AUTHORING_MCP_READ_TIMEOUT_SECONDS = 60

_TOOL_ACTIVITY: dict[AgentEventName, ActivityStage] = {
    AgentEventName.TOOL_EXECUTION_STARTED: "tool_started",
    AgentEventName.TOOL_EXECUTION_COMPLETED: "tool_completed",
    AgentEventName.TOOL_EXECUTION_FAILED: "tool_failed",
}


@dataclass(frozen=True)
class _ConversationActivitySink:
    connection: psycopg.Connection[DictRow]
    scope_id: str
    owner: str
    catalogue: ToolCatalogue

    def emit(self, event: AgentObservabilityEvent) -> None:
        """Record the latest public observation for each participating runtime role."""
        if event.correlation.role not in {role.value for role in AgentRole}:
            return
        role = AgentRole(event.correlation.role)
        tool_name = None
        if event.name in _TOOL_ACTIVITY:
            stage = _TOOL_ACTIVITY[event.name]
            tool_name = event.fields.get("tool_name")
            if not isinstance(tool_name, str) or tool_name not in self.catalogue.names_for_role(role):
                return
        elif event.name is AgentEventName.MODEL_CALL_STARTED:
            stage = "working"
        elif event.name is AgentEventName.MODEL_CALL_FAILED:
            stage = "model_failed"
        elif event.name is AgentEventName.SPECIALIST_RETURNED:
            stage = "returned"
        else:
            return
        activity = ConversationActivity(role=role.value, stage=stage, tool_name=tool_name)
        try:
            self._write(event.correlation.session_id, activity,
                        ObservedAgentActivity(**activity.model_dump(), observed_at=event.timestamp))
        except psycopg.Error:
            emit("console.conversation.activity_unavailable", "Current conversation activity could not be updated",
                 level="WARNING")

    def _write(self, session_id: str, activity: ConversationActivity, observed: ObservedAgentActivity) -> None:
        scope_authoring = "session.payload->'scope_envelope'->'authoring'"
        self.connection.execute(
            "INSERT INTO console_app.agent_session_public_states AS stored "
            "(scope_id, session_id, session_digest, operator_id, public_state) "
            "SELECT c.scope_id, session.session_id, session.payload->>'session_digest', session.operator_id, %s "
            "FROM research_agent_sessions session JOIN research_conversations c "
            f"ON c.conversation_id = {scope_authoring}->>'conversation_id' "
            "WHERE session.session_id = %s AND session.operator_id = %s AND c.requested_by = session.operator_id "
            "AND session.payload->>'purpose' = 'component_authoring' AND c.scope_id = %s "
            f"AND c.scope_id = {scope_authoring}->>'scope_id' "
            f"AND c.projection->>'active_attempt_id' = {scope_authoring}->>'attempt_id' "
            "AND EXISTS (SELECT FROM jsonb_array_elements(c.projection->'attempts') attempt "
            "WHERE attempt->>'attempt_id' = c.projection->>'active_attempt_id' "
            "AND attempt->>'session_id' = session.session_id AND attempt->>'status' = 'running') "
            "ON CONFLICT (scope_id, session_id) DO UPDATE "
            "SET public_state = stored.public_state || EXCLUDED.public_state || jsonb_build_object('agent_activities', "
            "COALESCE(stored.public_state->'agent_activities', '{}'::jsonb) || (EXCLUDED.public_state->'agent_activities')), "
            "updated_at = transaction_timestamp() "
            "WHERE stored.operator_id = EXCLUDED.operator_id AND stored.session_digest = EXCLUDED.session_digest "
            "AND COALESCE((stored.public_state->'agent_activities'->%s->>'observed_at')::timestamptz, "
            "'-infinity'::timestamptz) <= %s",
            [Jsonb({"conversation_activity": activity.model_dump(mode="json"),
                    "agent_activities": {activity.role: observed.model_dump(mode="json")}}),
             session_id, self.owner, self.scope_id, activity.role, observed.observed_at],
        )


@dataclass(frozen=True)
class PostgresAuthoringHost:
    """Owner-bound services and a separately connected MCP channel for each role."""

    settings: ConsoleApiSettings
    requested_by: str
    environment: McpEnvironment
    conversations: ConversationService
    decisions: ComponentDecisionService
    timeout_seconds: float
    reconciliation_ready: Callable[[AuthoringInvocation], Awaitable[bool]]

    def _channel_timeout(self, context: AuthoringToolContext, decisions: ComponentDecisionService) -> float:
        """Keep ordinary reads bounded and leave reply time for a granted, check-only call."""
        if context.retained_candidate is None:
            return min(self.timeout_seconds, _AUTHORING_MCP_READ_TIMEOUT_SECONDS)
        if context.role != "strategy_engineering_agent" or context.authorization_receipt_id is None:
            raise AuthoringToolDenied("A retained check requires the current Engineering grant.")
        grant = decisions.get_authoring_authority(context.require_working(), context.authorization_receipt_id)
        if grant.command.budget is None:
            raise AuthoringToolDenied("There is no execution allowance for this check.")
        return min(self.timeout_seconds, 600, grant.command.budget.max_wall_time_seconds + 15)

    def _guard(self, context: AuthoringToolContext, invocation: AuthoringInvocation,
               conversations: ConversationService, decisions: ComponentDecisionService,
               *, reconciled_revision: int | None = None) -> None:
        if (context.requested_by != self.requested_by or context.scope_id != self.settings.scope.scope_id
                or invocation.scope_id != context.scope_id or context.conversation_id != invocation.conversation_id):
            raise AuthoringToolDenied("MCP connection does not match its host owner/scope/conversation")
        state = conversations.read(invocation.conversation_id)
        attempt = next((item for item in state.attempts if item.attempt_id == invocation.attempt_id), None)
        if (state.active_attempt_id != invocation.attempt_id or attempt is None
                or attempt.writer_id != invocation.writer_id or attempt.turn_id != invocation.turn_id
                or attempt.context != invocation.context or attempt.stop_requested
                or attempt.status not in {AttemptStatus.RESERVED, AttemptStatus.RUNNING}
                and not (attempt.status is AttemptStatus.AMBIGUOUS and reconciled_revision is not None)):
            raise AuthoringToolDenied("The exact conversation attempt is no longer authorized to call tools")
        if context.retained_candidate and state.context.selected_ref != invocation.context.selected_ref:
            raise AuthoringToolDenied("The selected definition changed before the retained check")
        conversations.validate_context(invocation.context)
        if invocation.working_id is not None:
            revision = invocation.working_revision
            if revision is None:
                raise AuthoringToolDenied("The working identity has no admitted revision")
            working = decisions.read(invocation.working_id)
            if (working.definition_ref != invocation.context.selected_ref
                    or working.meaning_receipt_id != invocation.meaning_receipt_id
                    or working.authorization_receipt_id != invocation.authorization_receipt_id
                    or any(receipt.revision > revision for receipt in working.receipts)):
                raise AuthoringToolDenied("Human meaning, selection or authority changed after this attempt began")
            # Reservation progress increments the same projection counter. It
            # must not make an unchanged, correctly authorized attempt stale.
            if working.revision < revision:
                raise AuthoringToolDenied("The working revision moved behind its admitted version")
            if reconciled_revision is not None and working.revision != reconciled_revision:
                raise AuthoringToolDenied("Reconciled source evidence changed before the tool call")

    @asynccontextmanager
    async def open_mcp(self, context: AuthoringToolContext,
                       invocation: AuthoringInvocation) -> AsyncIterator[McpSessionBinding]:
        """Open actual SDK transport with live host checks before every tool.

        The immutable parent invocation is separate from a specialist attempt
        identity. A later conversation attempt cannot inherit an old channel.
        Each channel owns its PostgreSQL connection, so concurrent role threads
        never share a connection's transaction boundary.
        """
        role = {
            "research_coordinator": AgentRole.RESEARCH_COORDINATOR,
            "quant_methods_agent": AgentRole.QUANTITATIVE_METHODS,
            "strategy_engineering_agent": AgentRole.STRATEGY_ENGINEERING,
        }[context.role]
        async with _connection(self.settings) as connection, AsyncExitStack() as library_resources:
            @lru_cache(maxsize=1)
            def open_book_library():
                if self.settings.book_library_dsn is None:
                    raise AuthoringToolDenied("No book library is configured")
                library = library_resources.enter_context(psycopg.connect(
                    self.settings.book_library_dsn.get_secret_value(), connect_timeout=5, row_factory=dict_row,
                    options=f"-c default_transaction_read_only=on -c statement_timeout={self.settings.statement_timeout_ms}",
                    autocommit=True))
                return (PostgresKnowledgeStore.from_connection(library),
                        build_embedding_provider_from_env(self.environment.embeddings_env()))

            @lru_cache(maxsize=1)
            def open_attachment_index():
                return library_resources.enter_context(psycopg.connect(
                    self.settings.database_url.get_secret_value(), connect_timeout=5, row_factory=dict_row,
                    options=f"-c default_transaction_read_only=on -c statement_timeout={self.settings.statement_timeout_ms}",
                    autocommit=True))

            artifacts, decisions, conversations = _services(connection, self.settings, self.requested_by,
                                                            actor=context.actor)
            source_root = self.settings.research_editor_source_root
            sources = None
            pool = self.settings.investigation_editors()
            key = editor_key(invocation.conversation_id, self.requested_by, self.settings.research_editor_ports, pool)
            if pool and not key and context.role == "strategy_engineering_agent":
                raise AuthoringToolDenied("No local editor is assigned. Add a private editor slot before coding.")
            if source_root is not None and key:
                root = source_root.resolve()
                sources = root / key
                if sources.parent != root or sources.resolve() != sources:
                    raise AuthoringToolDenied("Investigation source directory is outside its configured root")
            if sources is not None and context.role == "strategy_engineering_agent":
                from trader_research.coding.investigation_review import editor_revision

                self._guard(context, invocation, conversations, decisions)
                if context.authorization_receipt_id is None:
                    raise AuthoringToolDenied("Engineering requires an exact authorization receipt.")
                grant = decisions.get_authoring_authority(context.require_working(), context.authorization_receipt_id)
                if (grant.pins is None or grant.pins.definition_ref is None or grant.pins.formal_report_ref is None
                        or grant.pins.definition_ref != context.definition_ref):
                    raise AuthoringToolDenied("The editor revision differs from the Engineering grant.")
                brief = decisions.evidence.get_brief(grant.pins.definition_ref, grant.pins.formal_report_ref)
                sources = editor_revision(sources, brief)
            coding = build_coding_workspace_service_provider(self.environment, investigation_sources=sources)
            def evidence_for(active: AuthoringToolContext):
                if invocation.context.document_editions:
                    if self.settings.source_attachment_root is None:
                        raise AuthoringToolDenied("Selected PDF index is unavailable.")
                    from .source_attachment_composition import selected_document_evidence

                    return selected_document_evidence(open_attachment_index(), invocation.context,
                        owner=active.requested_by, scope=active.scope_id,
                        embedding_env=self.environment.embeddings_env())
                configured = configured_component_evidence(
                    self.environment.component_corpus_path, PostgresKnowledgeStore.from_connection(connection),
                    requested_by=active.requested_by, scope_id=active.scope_id, conversation_id=active.conversation_id,
                    open_book_library=open_book_library if self.settings.book_library_dsn else None,
                )
                if self.settings.source_attachment_root is None:
                    return configured
                from .source_attachment_composition import attached_component_evidence

                return attached_component_evidence(open_attachment_index(), owner=active.requested_by,
                                                   scope=active.scope_id, library=configured)

            provider = build_authoring_service_provider(artifact_store_provider=lambda: artifacts,
                component_decision_store=decisions.store, conversation_store=conversations.store,
                coding_workspace_service_provider=coding, component_evidence_provider=evidence_for)
            reconciled_revision = None

            async def guard() -> None:
                nonlocal reconciled_revision
                reconciled_revision = None
                state = conversations.read(invocation.conversation_id)
                attempt = next((item for item in state.attempts if item.attempt_id == invocation.attempt_id), None)
                if (attempt is not None and attempt.status is AttemptStatus.AMBIGUOUS
                        and invocation.working_id is not None and await self.reconciliation_ready(invocation)):
                    reconciled_revision = decisions.read(invocation.working_id).revision
                self._guard(context, invocation, conversations, decisions, reconciled_revision=reconciled_revision)

            def current_context() -> AuthoringToolContext:
                self._guard(context, invocation, conversations, decisions, reconciled_revision=reconciled_revision)
                return context

            await guard()
            try:
                timeout = self._channel_timeout(context, decisions)
                async with open_authoring_session(environment=self.environment, context_provider=current_context,
                    service_provider=provider, artifact_store_provider=lambda: artifacts,
                    coding_workspace_service_provider=coding, timeout_seconds=timeout) as session:
                    yield McpSessionBinding(
                        session=session, role=role, read_timeout_seconds=timeout, guard=guard,
                    )
            finally:
                artifacts.close()


@asynccontextmanager
async def _connection(settings: ConsoleApiSettings) -> AsyncIterator[psycopg.Connection[DictRow]]:
    connection = await asyncio.to_thread(psycopg.connect, settings.database_url.get_secret_value(),
                                         autocommit=True, connect_timeout=5, row_factory=dict_row)
    try:
        connection.execute("SELECT set_config('statement_timeout', %s, false)", [str(settings.statement_timeout_ms)])
        yield connection
    finally:
        await asyncio.to_thread(connection.close)


def _services(connection: psycopg.Connection[DictRow], settings: ConsoleApiSettings, owner: str, *, actor: str
              ) -> tuple[PostgresResearchArtifactStore, ComponentDecisionService, ConversationService]:
    artifacts = PostgresResearchArtifactStore.from_connection(connection)
    scope = settings.scope.scope_id
    evidence = CanonicalComponentEvidence(artifacts, requested_by=owner, scope_id=scope, actor=actor)
    decisions = ComponentDecisionService(PostgresComponentDecisionStore(connection), artifacts,
        requested_by=owner, scope_id=scope, actor=actor, evidence=evidence, is_human=is_human_operator_principal)
    conversations = ConversationService(PostgresConversationStore(connection), requested_by=owner, scope_id=scope,
        validate_context=lambda selected: validate_turn_context(
            connection, artifacts, selected, owner=owner, scope=scope))
    return artifacts, decisions, conversations


@asynccontextmanager
async def open_conversation_runtime(
    *, settings: ConsoleApiSettings, requested_by: str, environment: McpEnvironment,
    policy: AuthoringHostPolicy, checkpoint_dsn: str, model_environment: Mapping[str, str],
    model: BaseChatModel | None = None,
    programs: AgentProgramRegistry | None = None, model_profiles: ModelProfileRegistry | None = None,
) -> AsyncIterator[ConversationAuthoringWorker]:
    """Compose the actual owner-scoped worker without schema or approval effects.

    Args:
        settings: Existing Console database and trusted scope configuration.
        requested_by: Human owner selected by the trusted queue/CLI host.
        environment: Existing MCP capability and isolated coding configuration.
        policy: Explicit host budget, model identity, validator and quality guide.
        checkpoint_dsn: Dedicated explicit checkpoint connection, never inferred.
        model_environment: Trusted host settings for the pinned provider.
        model: Optional borrowed native model for controlled verification.
        programs: Explicit versioned registry for a controlled qualification.
        model_profiles: Explicit profile registry for a controlled qualification.

    Yields:
        Worker bound to actual services, persistent checkpoints and SDK MCP.
        All borrowed stores and owned connections close with this context.
    """
    from trader_agents.application.conversation import ConversationAuthoringWorker

    if not is_human_operator_principal(requested_by):
        raise ValueError("Conversation execution requires its authenticated human owner")
    if not checkpoint_dsn.strip():
        raise ValueError("An explicit dedicated checkpoint DSN is required")
    if policy.validator_sha256 != component_validator_digest():
        raise ValueError("The configured independent validator differs from installed source")
    profiles = model_profiles if model_profiles is not None else development_model_profiles()
    profile = profiles.get(policy.model_profile_id)
    registry = programs if programs is not None else first_slice_programs(model_profile_id=profile.profile_id)
    if any(item["model_profile_id"] != profile.profile_id for item in registry.public_manifest()["programs"]):
        raise ValueError("Every conversation role must bind the selected model profile")
    model_scope = open_chat_model(profile, environment=model_environment) if model is None else nullcontext(model)
    async with model_scope as chat_model, _connection(settings) as connection:
        artifacts, decisions, conversations = _services(connection, settings, requested_by, actor="conversation_host")
        try:
            async with open_postgres_checkpointer(dsn=checkpoint_dsn, setup=False) as saver:
                catalogue = first_slice_tool_catalogue()
                event_emitter = AgentEventEmitter(sink=CompositeObservabilityEventSink(sinks=(
                    ConsoleObservabilityEventSink(config=resolve_config(environ=model_environment)),
                    _ConversationActivitySink(connection, settings.scope.scope_id, requested_by, catalogue),
                )))

                async def reconciliation_ready(invocation: AuthoringInvocation) -> bool:
                    return await worker.reconciliation_ready(invocation)

                # The session ceiling covers accumulated work including replay after
                # a lost acknowledgement. One unknown call retains its full charge.
                host = PostgresAuthoringHost(settings, requested_by, environment, conversations, decisions,
                    policy.budget.max_duration_seconds, reconciliation_ready)
                worker = ConversationAuthoringWorker(conversations=conversations, decisions=decisions,
                    checkpointer=saver, model=chat_model, tool_catalogue=catalogue,
                    programs=registry, model_profiles=profiles, policy=policy, open_mcp=host.open_mcp,
                    event_emitter=event_emitter)
                yield worker
        finally:
            artifacts.close()
