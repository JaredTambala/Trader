"""Reusable interruption doubles for Agent runtime contract tests.

Subject: Deterministic MCP collaborators that expose interruption and cleanup behavior.
Level: Test support.
Collaborators: In-memory response queues and explicit process-fault exceptions; no external service.
Guarantees: Runtime tests can stop at precise transport boundaries and inspect terminal handling.
Non-goals: Modeling provider quality, MCP protocol fidelity, subprocess behavior, or production retries.
Cohesion rationale: These doubles share the single purpose of injecting bounded runtime interruptions."""

from __future__ import annotations
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from mcp.types import CallToolResult, ListToolsResult, Tool
from trader_mcp.protocol.contracts import SCHEMA_VERSION


@dataclass
class _FakeMcpClient:
    """Small MCP transport fake with one Data inventory operation."""

    read_timeout_seconds = 60.0

    async def list_tools(self, params=None) -> ListToolsResult:
        """Return the exact test input schema."""
        return ListToolsResult(tools=[
            Tool(
                name="data_get_inventory",
                description="Inspect data inventory.",
                inputSchema={
                    "type": "object",
                    "required": [
                        "symbols",
                        "asset_class",
                        "timeframe",
                        "start",
                        "end",
                    ],
                    "properties": {
                        "symbols": {"type": "array"},
                        "asset_class": {"type": "string"},
                        "timeframe": {"type": "string"},
                        "start": {"type": "string"},
                        "end": {"type": "string"},
                    },
                    "additionalProperties": False,
                },
            ),
        ])

    async def call_tool(
        self,
        tool_name: str,
        arguments: Mapping[str, Any],
        **kwargs: Any,
    ) -> CallToolResult:
        """Return a valid bounded MCP application envelope."""
        assert tool_name == "data_get_inventory"
        assert arguments["symbols"] == ["BTC/USD", "ETH/USD"]
        return CallToolResult(content=[], structuredContent={
                "schema_version": SCHEMA_VERSION,
                "ok": True,
                "command": tool_name,
                "agent_owner": "Data Agent",
                "side_effect": "read_only",
                "data": {"coverage": "complete"},
                "artifacts": {},
                "warnings": [],
                "errors": [],
            }, isError=False)


class _TestProcessFault(BaseException):
    """Test-only process interruption outside agent exception handling."""


@dataclass
class _InterruptingMcpClient(_FakeMcpClient):
    """Expose a valid schema then interrupt instead of returning a response."""

    read_timeout_seconds = 60.0

    async def call_tool(
        self,
        tool_name: str,
        arguments: Mapping[str, Any],
        **kwargs: Any,
    ) -> CallToolResult:
        """Raise a process-level fault after runtime authorization."""
        del tool_name, arguments
        raise _TestProcessFault
