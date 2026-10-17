"""Observe MCP dispatch and bind validated request identities into research."""
import asyncio
from time import monotonic
from typing import Any
from uuid import uuid4

from mcp.server.fastmcp import FastMCP
from trader_logging import bind_context
from trader_research.experiments import research_logging
from trader.market_data.diagnostics import data_logging
from trader_mcp.protocol.diagnostics import CORRELATION_META_KEY, diagnostic_context
from .console import McpConsoleLogger


class ObservedFastMCP(FastMCP):
    """Preserve SDK dispatch and schemas while adding scoped diagnostic context."""

    def __init__(self, name: str, *, console: McpConsoleLogger | None = None) -> None:
        """Compose the host-owned logger before SDK handler registration."""
        self.console = console or McpConsoleLogger()
        super().__init__(name)

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        """Join the request to research diagnostics without logging raw tool data."""
        context = self.get_context()
        try:
            meta = context.request_context.meta
        except ValueError:  # Direct embedded calls do not have an MCP request.
            meta = None
        values = meta.model_dump() if meta is not None else {}
        identities = diagnostic_context(values.get(CORRELATION_META_KEY))
        identities.setdefault('operation_id', uuid4().hex)
        identities.setdefault('call_id', uuid4().hex)
        identities['process_id'] = self.console.process_instance_id
        # Tool names are logged only after catalogue membership is established.
        tool = self._tool_manager.get_tool(name)
        safe_name = name if tool is not None else 'unknown'
        started = monotonic()
        with bind_context(identities, replace=True), research_logging(self.console.runtime_logger), data_logging(self.console.runtime_logger):
            self.console.info('trader.mcp.tool.started', tool_name=safe_name)
            try:
                result = await super().call_tool(name, arguments)
            except asyncio.CancelledError:
                self.console.write('trader.mcp.tool.cancelled', 'WARNING', tool_name=safe_name)
                raise
            except Exception:
                self.console.write('trader.mcp.tool.failed', 'ERROR', tool_name=safe_name)
                raise
            is_error = bool(getattr(result, 'isError', False))
            self.console.write('trader.mcp.tool.completed', 'ERROR' if is_error else 'INFO',
                               tool_name=safe_name, is_error=is_error,
                               elapsed_seconds=monotonic()-started)
            return result
