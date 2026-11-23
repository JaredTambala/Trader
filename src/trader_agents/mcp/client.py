"""MCP transport clients used by the model-backed agent runtime."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from trader_mcp.protocol.diagnostics import diagnostic_meta

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.session import ProgressFnT
from mcp.types import CallToolResult, ListToolsResult, PaginatedRequestParams

from trader_agents.contracts.domain import AgentRole


@dataclass
class _Dispatch:
    """One authorization and dispatch marker, scoped to the calling task."""

    binding: McpSessionBinding
    name: str
    check_authority: Callable[[], Awaitable[None]]
    started: bool = False


_active_dispatch: ContextVar[_Dispatch | None] = ContextVar("trader_mcp_dispatch", default=None)


@dataclass(frozen=True)
class McpSessionBinding:
    """Bind an initialized SDK session to one trusted role and live host guard."""

    session: ClientSession
    role: AgentRole
    read_timeout_seconds: float
    guard: Callable[[], Awaitable[None]] | None = None

    def __post_init__(self) -> None:
        """Validate process-owned transport settings before discovery."""
        if not isinstance(self.role, AgentRole):
            raise ValueError("MCP session requires an admitted agent role")
        if isinstance(self.read_timeout_seconds, bool) or not 0 < self.read_timeout_seconds <= 600:
            raise ValueError("MCP session timeout must be greater than zero and at most 600 seconds")

    async def check_retained_candidate(
        self, arguments: dict[str, Any], *, check_authority: Callable[[], Awaitable[None]],
    ) -> CallToolResult:
        """Dispatch the single host-sealed check from a submission-only Engineering channel."""
        if self.role is not AgentRole.STRATEGY_ENGINEERING:
            raise ValueError("only Engineering can check a retained candidate")
        name = "research_submit_python_revision"
        token = _active_dispatch.set(_Dispatch(self, name, check_authority))
        try:
            return await self.call_tool(name, arguments)
        finally:
            _active_dispatch.reset(token)

    async def list_tools(self, cursor: str | None = None) -> ListToolsResult:
        """Discover a page of actual SDK descriptors under the live host guard."""
        if self.guard is not None:
            await self.guard()
        params = PaginatedRequestParams(cursor=cursor) if cursor is not None else None
        return await self.session.list_tools(params=params)

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        progress_callback: ProgressFnT | None = None,
    ) -> CallToolResult:
        """Send one admitted SDK request with trusted diagnostic metadata."""
        dispatch = _active_dispatch.get()
        if dispatch is None or dispatch.binding is not self or dispatch.name != name or dispatch.started:
            raise RuntimeError("MCP dispatch requires an exact unused role authorization")
        if self.guard is not None:
            await self.guard()
        await dispatch.check_authority()
        dispatch.started = True
        return await self.session.call_tool(
            name,
            arguments,
            meta=diagnostic_meta(),
            read_timeout_seconds=timedelta(seconds=self.read_timeout_seconds),
            progress_callback=progress_callback,
        )


@asynccontextmanager
async def open_stdio_role_session(
    *,
    role: AgentRole,
    command: str,
    args: Sequence[str],
    cwd: str | Path | None,
    env: Mapping[str, str] | None,
    read_timeout_seconds: float,
) -> AsyncIterator[McpSessionBinding]:
    """Open a persistent MCP SDK connection with the exact admitted settings."""
    environment = dict(env or {})
    environment["TRADER_MCP_SERVER_ROLE"] = role.value
    parameters = StdioServerParameters(command=command, args=list(args), cwd=cwd, env=environment)
    # The adapter's stdio helper expands environment values and logs unresolved
    # references. The SDK preserves the host-supplied values without logging them.
    async with (
        stdio_client(parameters) as (reads, writes),
        ClientSession(reads, writes, read_timeout_seconds=timedelta(seconds=read_timeout_seconds)) as session,
    ):
        await session.initialize()
        yield McpSessionBinding(session=session, role=role, read_timeout_seconds=read_timeout_seconds)
