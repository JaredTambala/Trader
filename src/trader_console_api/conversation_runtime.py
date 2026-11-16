"""Concrete PostgreSQL and MCP composition for the conversational research worker.

The Console host owns connections and configured identities. Decision graphs see
the existing service ports and initialized MCP clients, never a database handle.
Normal startup uses provisioned schemas; it neither installs tables nor grants
human meaning acceptance or implementation authority.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, TYPE_CHECKING

import psycopg
from psycopg.rows import dict_row

from trader.runtime.operator_control import is_human_operator_principal
from trader_agents import (
    StructuredModelRunner, RuntimeConfiguredLlmClient, development_model_profiles,
    first_slice_programs, first_slice_tool_catalogue, open_postgres_checkpointer,
    profile_environment,
)
from trader_agents.contracts.authoring import AuthoringHostPolicy, AuthoringInvocation
from trader_agents.mcp.client import McpToolClient, McpToolDescription, SessionMcpToolClient
from trader_agents.model_runtime.profiles import AgentProgramRegistry, ModelProfileRegistry
from trader_mcp.catalogue.policy import McpEnvironment
from trader_mcp.protocol.authoring import AuthoringToolContext, AuthoringToolDenied
from trader_mcp.runtime.authoring_transport import open_authoring_session
from trader_mcp.runtime.composition import build_authoring_service_provider, build_coding_workspace_service_provider
from trader_research.governance import AttemptStatus, ComponentDecisionService, ConversationService
from trader_research.infrastructure import CanonicalComponentEvidence, validate_component_conversation_context
from trader_research.infrastructure.postgres import (
    PostgresComponentDecisionStore, PostgresConversationStore, PostgresResearchArtifactStore,
)
from trader_research.methodology.component_reference import component_validator_digest

from .configuration import ConsoleApiSettings

if TYPE_CHECKING:
    from trader_agents.application.conversation import ConversationAuthoringWorker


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
        validate_component_conversation_context(decisions.artifacts, invocation.context,
            requested_by=self.requested_by, scope_id=self.settings.scope.scope_id)
        if invocation.working_id is not None:
            working = decisions.read(invocation.working_id)
            if (working.definition_ref != invocation.context.selected_ref
                    or working.meaning_receipt_id != invocation.meaning_receipt_id
                    or working.authorization_receipt_id != invocation.authorization_receipt_id
                    or any(receipt.revision > invocation.working_revision for receipt in working.receipts)):
                raise AuthoringToolDenied("Human meaning, selection or authority changed after this attempt began")
            # Reservation progress increments the same projection counter. It
            # must not make an unchanged, correctly authorized attempt stale.
            if working.revision < invocation.working_revision:
                raise AuthoringToolDenied("The working revision moved behind its admitted version")
            if reconciled_revision is not None and working.revision != reconciled_revision:
                raise AuthoringToolDenied("Reconciled source evidence changed before the tool call")

    @asynccontextmanager
    async def open_mcp(self, context: AuthoringToolContext,
                       invocation: AuthoringInvocation) -> AsyncIterator[McpToolClient]:
        """Open actual SDK transport with live host checks before every tool.

        The immutable parent invocation is separate from a specialist attempt
        identity. A later conversation attempt cannot inherit an old channel.
        Each channel owns its PostgreSQL connection, so concurrent role threads
        never share a connection's transaction boundary.
        """
        async with _connection(self.settings) as connection:
            artifacts, decisions, conversations = _services(connection, self.settings, self.requested_by,
                                                            actor=context.actor)
            coding = build_coding_workspace_service_provider(self.environment)
            provider = build_authoring_service_provider(artifact_store_provider=lambda: artifacts,
                component_decision_store=decisions.store, conversation_store=conversations.store,
                coding_workspace_service_provider=coding)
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
                async with open_authoring_session(environment=self.environment, context_provider=current_context,
                    service_provider=provider, artifact_store_provider=lambda: artifacts,
                    coding_workspace_service_provider=coding, timeout_seconds=self.timeout_seconds) as session:
                    yield _GuardedMcpClient(SessionMcpToolClient(session, self.timeout_seconds), guard)
            finally:
                artifacts.close()


@dataclass(frozen=True)
class _GuardedMcpClient:
    """Apply the live host boundary to generic as well as authoring SDK calls."""

    client: SessionMcpToolClient
    guard: Callable[[], Awaitable[None]]

    @property
    def read_timeout_seconds(self) -> float:
        """Forward the actual admitted SDK transport ceiling."""
        return self.client.read_timeout_seconds

    async def list_tools(self) -> Sequence[McpToolDescription]:
        """Discover real schemas only while the original attempt retains authority."""
        await self.guard()
        return await self.client.list_tools()

    async def call_tool(self, tool_name: str, arguments: Mapping[str, Any]) -> Mapping[str, Any]:
        """Fence the actual SDK request without changing its arguments or result."""
        await self.guard()
        return await self.client.call_tool(tool_name, arguments)


@asynccontextmanager
async def _connection(settings: ConsoleApiSettings) -> AsyncIterator[psycopg.Connection]:
    connection = await asyncio.to_thread(psycopg.connect, settings.database_url.get_secret_value(),
                                         autocommit=True, connect_timeout=5, row_factory=dict_row)
    try:
        connection.execute("SELECT set_config('statement_timeout', %s, false)", [str(settings.statement_timeout_ms)])
        yield connection
    finally:
        await asyncio.to_thread(connection.close)


def _services(connection: psycopg.Connection, settings: ConsoleApiSettings, owner: str, *, actor: str
              ) -> tuple[PostgresResearchArtifactStore, ComponentDecisionService, ConversationService]:
    artifacts = PostgresResearchArtifactStore.from_connection(connection)
    scope = settings.scope.scope_id
    evidence = CanonicalComponentEvidence(artifacts, requested_by=owner, scope_id=scope, actor=actor)
    decisions = ComponentDecisionService(PostgresComponentDecisionStore(connection), artifacts,
        requested_by=owner, scope_id=scope, actor=actor, evidence=evidence, is_human=is_human_operator_principal)
    conversations = ConversationService(PostgresConversationStore(connection), requested_by=owner, scope_id=scope,
        validate_context=lambda selected: validate_component_conversation_context(
            artifacts, selected, requested_by=owner, scope_id=scope))
    return artifacts, decisions, conversations


@asynccontextmanager
async def open_conversation_runtime(
    *, settings: ConsoleApiSettings, requested_by: str, environment: McpEnvironment,
    policy: AuthoringHostPolicy, checkpoint_dsn: str, model_environment: Mapping[str, str],
    model_runner: StructuredModelRunner | None = None,
    programs: AgentProgramRegistry | None = None, model_profiles: ModelProfileRegistry | None = None,
) -> AsyncIterator[ConversationAuthoringWorker]:
    """Compose the actual owner-scoped worker without schema or approval effects.

    Args:
        settings: Existing Console database and trusted scope configuration.
        requested_by: Human owner selected by the trusted queue/CLI host.
        environment: Existing MCP capability and isolated coding configuration.
        policy: Explicit host budget, model identity, validator and quality guide.
        checkpoint_dsn: Dedicated explicit checkpoint connection, never inferred.
        model_environment: Provider configuration; pinned profile values prevail.
        model_runner: Explicit trusted verification composition, when supplied.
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
    runner = model_runner if model_runner is not None else StructuredModelRunner(
        RuntimeConfiguredLlmClient(env={**model_environment, **profile_environment(profile)}))
    async with _connection(settings) as connection:
        artifacts, decisions, conversations = _services(connection, settings, requested_by, actor="conversation_host")
        try:
            async with open_postgres_checkpointer(dsn=checkpoint_dsn, setup=False) as saver:
                async def reconciliation_ready(invocation: AuthoringInvocation) -> bool:
                    return await worker.reconciliation_ready(invocation)

                host = PostgresAuthoringHost(settings, requested_by, environment, conversations, decisions,
                    min(600, policy.budget.max_duration_seconds), reconciliation_ready)
                worker = ConversationAuthoringWorker(conversations=conversations, decisions=decisions,
                    checkpointer=saver, model_runner=runner, tool_catalogue=first_slice_tool_catalogue(),
                    programs=registry, model_profiles=profiles, policy=policy, open_mcp=host.open_mcp)
                yield worker
        finally:
            artifacts.close()
