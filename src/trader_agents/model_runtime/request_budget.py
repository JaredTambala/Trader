"""Conservative text-request bounds shared by production and qualification.

The bound counts UTF-8 wire bytes, not estimated characters per token. The
supported text protocols add a fixed framing allowance. Output is separately
limited in the actual provider request. This deliberately over-reserves ordinary
text; it does not claim to be the provider's exact tokenizer.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
import json

from langchain.agents.structured_output import OutputToolBinding, ProviderStrategy, ToolStrategy
from langchain_core.messages import BaseMessage, convert_to_openai_messages
from langchain_core.tools import BaseTool
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import BaseModel

from trader_agents.mcp.policy import PolicyViolation

from .profiles import ResponseStrategy


_FRAMING_BYTES = 4_096
_active_allowance: ContextVar[tuple[int, int | None] | None] = ContextVar("trader_request_token_allowance", default=None)


def wire_input_bound(content: bytes) -> int:
    """Bound a supported JSON text request, rejecting unaccounted media inputs."""
    body = json.loads(content)
    if not isinstance(body, dict) or not isinstance(body.get("messages"), list):
        raise ValueError("A bounded model request requires a JSON message list.")
    for message in body["messages"]:
        if not isinstance(message, dict) or not isinstance(message.get("content", ""), (str, type(None))):
            raise ValueError("The research token budget admits text messages only.")
        if any(key in message for key in ("images", "audio", "video")):
            raise ValueError("Media requires a separately admitted token accounting contract.")
    return len(content) + _FRAMING_BYTES


def prepared_request_bound(
    messages: Sequence[BaseMessage], tools: Sequence[BaseTool], final_schema: type[BaseModel] | None,
    *, response_strategy: ResponseStrategy = "tool_strategy",
) -> int:
    """Bound native messages and schemas before the durable model grant is saved.

    Extra framing covers the native provider's request options and structured
    response wrapper. The physical request must fit this grant before dispatch.
    """
    body = prepared_request_body(messages, tools, final_schema, response_strategy=response_strategy)
    encoded = json.dumps(body, ensure_ascii=True).encode()
    return wire_input_bound(encoded) + 1_024


def prepared_request_body(
    messages: Sequence[BaseMessage], tools: Sequence[BaseTool], final_schema: type[BaseModel] | None,
    *, response_strategy: ResponseStrategy,
) -> dict[str, object]:
    """Project actual native tool and final declarations before provider framing."""
    body: dict[str, object] = {"messages": convert_to_openai_messages(messages)}
    provider_format = final_schema is not None and response_strategy == "provider_strategy"
    declarations = [convert_to_openai_tool(tool, strict=True if provider_format else None) for tool in tools]
    if final_schema is not None:
        if response_strategy == "provider_strategy":
            body.update(ProviderStrategy(final_schema).to_model_kwargs())
        else:
            # ToolStrategy inlines references when binding each output tool.
            declarations.extend(convert_to_openai_tool(OutputToolBinding.from_schema_spec(spec).tool)
                                for spec in ToolStrategy(final_schema).schema_specs)
    body["tools"] = declarations
    return body


@contextmanager
def request_token_allowance(tokens: int, *, output_limit: int | None = None) -> Iterator[None]:
    """Bind one persisted input-plus-output allowance to its physical request."""
    token = _active_allowance.set((tokens, output_limit))
    try:
        yield
    finally:
        _active_allowance.reset(token)


def validate_wire_allowance(content: bytes, *, output_tokens: int) -> int:
    """Reject a physical request before dispatch if its conservative bound cannot fit."""
    bound = wire_input_bound(content)
    total = bound + output_tokens
    allowance = _active_allowance.get()
    if allowance is not None:
        ceiling, output_limit = allowance
        if total > ceiling or (output_limit is not None and output_tokens > output_limit):
            raise PolicyViolation("request_budget_exhausted", "The prepared model request exceeds its admitted token allowance.")
    return bound


def context_breakdown(body: Mapping[str, object]) -> dict[str, object]:
    """Describe the request's input costs without retaining its contents."""
    def size(value: object) -> int:
        return len(json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode())

    messages = body.get("messages", [])
    counts: dict[str, int] = {}
    public_fields: dict[str, int] = {}
    for message in messages if isinstance(messages, list) else []:
        if not isinstance(message, dict):
            continue
        role = str(message.get("role", "unknown"))
        counts[role] = counts.get(role, 0) + size(message)
        if role == "user" and isinstance(message.get("content"), str):
            try:
                public = json.loads(message["content"])
            except ValueError:
                continue
            if isinstance(public, dict):
                public_fields.update({key: size(value) for key, value in public.items()})
    return {"message_bytes_by_role": counts, "public_field_bytes": public_fields,
            "tool_schema_bytes": size(body.get("tools", [])),
            "response_schema_bytes": size(body.get("response_format", {}))}
