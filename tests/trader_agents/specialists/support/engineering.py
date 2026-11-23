"""Native model choices and explicit SDK fixture adapters for Strategy Engineering tests."""

from trader_agents import AgentRole
from trader_agents.mcp.runtime import McpSessionBinding, MUTATION_REASON_FIELD
from tests.trader_agents.support.native_model import native_tool_call


def strategy_call(call_id, tool_name, arguments, *, mutation_reason=None):
    """Prescribe one native Strategy Engineering tool selection."""
    payload = dict(arguments)
    if mutation_reason is not None:
        payload[MUTATION_REASON_FIELD] = mutation_reason
    return native_tool_call(tool_name, payload, call_id=call_id)


def strategy_binding(client):
    """Attach the real SDK-facing adapter to controlled test observations."""
    return McpSessionBinding(client, AgentRole.STRATEGY_ENGINEERING, client.read_timeout_seconds)
