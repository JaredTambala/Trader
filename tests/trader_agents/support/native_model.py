"""Script native model messages while exercising the real framework tool loop.

This collaborator replaces the provider only. It never executes tools, selects
research actions from production inputs, or supplies successful service results.
Tests prescribe native tool calls or structured finals and inspect the actual
bounded context supplied by the role. Model judgment requires separate live
qualification.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
import json
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import Field


@dataclass(frozen=True)
class NativeModelRequest:
    """The actual provider-visible messages and native binding in one test call."""

    messages: tuple[BaseMessage, ...]
    tools: tuple[dict[str, Any], ...]
    settings: Mapping[str, Any]

    @property
    def public_context(self) -> dict[str, Any]:
        """Read model-visible facts from the public JSON and its latest tool result."""
        human = [message for message in self.messages if isinstance(message, HumanMessage)]
        if not human or not isinstance(human[-1].content, str):
            raise AssertionError("native role request has no public JSON context")
        value = json.loads(human[-1].content)
        if not isinstance(value, dict):
            raise AssertionError("native public context must be an object")
        for message in self.messages:
            if isinstance(message, ToolMessage):
                value["observations"].append(json.loads(message.content))
        return value

    @property
    def tool_names(self) -> tuple[str, ...]:
        """Return the exact tool names admitted to this physical model call."""
        return tuple(tool["function"]["name"] for tool in self.tools)


NativeStep = AIMessage | Callable[[NativeModelRequest], AIMessage]


class ScriptedChatModel(BaseChatModel):
    """Return prescribed native messages without simulating tool execution."""

    steps: list[Any] = Field(exclude=True)
    model_name: str
    requests: list[NativeModelRequest] = Field(default_factory=list, exclude=True)

    @property
    def contexts(self) -> list[dict[str, Any]]:
        """Expose only the public inputs observed at the native provider boundary."""
        return [request.public_context for request in self.requests]

    @property
    def _llm_type(self) -> str:
        return "scripted-native-test-model"

    def bind_tools(self, tools: Sequence[Any], *, tool_choice=None, **kwargs: Any):
        """Use normal runnable binding so the framework controls tool choices."""
        return self.bind(
            tools=[convert_to_openai_tool(tool) for tool in tools],
            tool_choice=tool_choice,
            **kwargs,
        )

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        request = NativeModelRequest(tuple(messages), tuple(kwargs.pop("tools", ())), dict(kwargs))
        self.requests.append(request)
        if not self.steps:
            raise AssertionError("unexpected model call after the prescribed terminal result")
        step = self.steps.pop(0)
        message = step(request) if callable(step) else step
        if not isinstance(message, AIMessage):
            raise AssertionError("a native model fixture must return AIMessage")
        metadata = {"model_name": self.model_name, "finish_reason": "tool_calls" if message.tool_calls else "stop"}
        message = message.model_copy(update={
            "response_metadata": {**metadata, **message.response_metadata},
            "usage_metadata": message.usage_metadata or {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
        })
        return ChatResult(generations=[ChatGeneration(message=message)])

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        return self._generate(messages, stop=stop, run_manager=run_manager, **kwargs)


def native_tool_call(name: str, arguments: Mapping[str, Any], *, call_id: str) -> AIMessage:
    """Prescribe one native tool choice whose execution remains real."""
    return AIMessage(content="", tool_calls=[{"name": name, "args": dict(arguments), "id": call_id}])


def native_final(schema_name: str, value: Mapping[str, Any], *, provider_strategy: bool = False) -> AIMessage:
    """Prescribe a final response for an explicitly selected framework strategy."""
    if provider_strategy:
        return AIMessage(content=json.dumps(dict(value)))
    return native_tool_call(schema_name, value, call_id="final-result")
