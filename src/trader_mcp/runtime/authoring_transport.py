"""Actual SDK transport for a host-composed, trusted authoring connection.

The bidirectional memory streams carry ordinary initialized MCP requests and
responses through the same registered server, schemas and role checks as stdio.
This is an in-process transport, not a shortcut to Research service methods.
Trusted caller context is closed over by composition and never sent as a tool
argument or accepted from model output.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from mcp import ClientSession
from mcp.shared.memory import create_connected_server_and_client_session

from trader_mcp.catalogue.policy import McpEnvironment
from trader_mcp.protocol.authoring import AuthoringContextProvider, AuthoringServiceProvider, ROLE_TOOL_POLICY, authoring_effect
from trader_mcp.runtime.composition import CodingWorkspaceServiceProvider, ResearchArtifactStoreProvider
from trader_mcp.runtime.server import create_server


@asynccontextmanager
async def open_authoring_session(
    *, environment: McpEnvironment, context_provider: AuthoringContextProvider,
    service_provider: AuthoringServiceProvider,
    artifact_store_provider: ResearchArtifactStoreProvider,
    coding_workspace_service_provider: CodingWorkspaceServiceProvider | None = None,
    timeout_seconds: float = 180,
) -> AsyncIterator[ClientSession]:
    """Open one real MCP channel with authority supplied solely by the host.

    Args:
        environment: Existing capability and coding configuration.
        context_provider: Trusted live role/delegation authority, checked per call.
        service_provider: Existing scoped canonical service composition.
        artifact_store_provider: Explicit actual canonical storage provider.
        coding_workspace_service_provider: Optional existing isolated coding service.
        timeout_seconds: Bounded response deadline for this connection.

    Yields:
        Initialized SDK client. Closing the context drains and closes its server.
    """
    if not 1 <= timeout_seconds <= 600:
        raise ValueError("authoring MCP timeout must be between 1 and 600 seconds")
    server = create_server(environment, research_artifact_store_provider=artifact_store_provider,
        coding_workspace_service_provider=coding_workspace_service_provider,
        authoring_context_provider=context_provider, authoring_service_provider=service_provider)
    context = context_provider()
    allowed: set[str] = set()
    if context is not None:
        allowed.update(name for name in ROLE_TOOL_POLICY[context.role] & context.capabilities
                       if authoring_effect(name) in context.effects)
        if context.role == "research_coordinator":
            # These operations are called by the host to verify evidence and record the turn.
            allowed.update({"research_create_agent_session", "research_get_agent_session", "research_read_artifact",
                            "research_record_agent_decision", "research_get_agent_decision"})
    for tool in await server.list_tools():
        if tool.name not in allowed:
            server.remove_tool(tool.name)
    async with create_connected_server_and_client_session(
        server, read_timeout_seconds=timedelta(seconds=timeout_seconds),
    ) as session:
        yield session
