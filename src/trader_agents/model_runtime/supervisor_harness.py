"""Build the Deep Agents research Supervisor with its exact admitted capabilities."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from deepagents import CompiledSubAgent, SubAgentMiddleware
from deepagents.backends import StateBackend
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableLambda
from langgraph.types import Command
from langchain_core.tools import BaseTool, StructuredTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel

from trader_agents.contracts.domain import (
    AgentRole,
    SpecialistDelegation,
    SpecialistReturn,
)

from .middleware import ResearchAgentMiddleware
from .providers import response_format_for


class ComponentTaskDeclaration(StructuredTool):
    """Model-facing declaration. The SDK's executable tool receives only a sealed host grant."""

    @property
    def tool_call_schema(self) -> type[BaseModel]:
        """Expose the actual contract, including role-specific validation and forbidden extra fields."""
        assert isinstance(self.args_schema, type) and issubclass(
            self.args_schema, BaseModel
        )
        return self.args_schema


def assignment_worker(
    role: str,
    description: str,
    run: Callable[[SpecialistDelegation, dict], Awaitable[SpecialistReturn]],
) -> CompiledSubAgent:
    """Run one host-issued request on the named specialist without importing parent messages."""

    async def invoke(state: Mapping[str, Any]) -> dict:
        (message,) = state["messages"]
        if not isinstance(message, HumanMessage) or not isinstance(
            message.content, str
        ):
            raise ValueError("The specialist requires the host-issued assignment")
        payload = json.loads(message.content)
        grant = SpecialistDelegation.model_validate(payload["delegation"])
        if grant.task.role != role:
            raise ValueError("The assignment belongs to another specialist")
        result = await run(grant, payload)
        result.for_follow_up(
            grant
        )  # Verify return ownership before crossing back to the Coordinator.
        return {"messages": [AIMessage(content=result.model_dump_json())]}

    return CompiledSubAgent(
        name=role, description=description, runnable=RunnableLambda(invoke)
    )


def assignment_call(grant: SpecialistDelegation, **context: Any) -> dict[str, str]:
    """Serialize the admitted grant and its purpose-specific inputs for the one SDK task."""
    return {
        "subagent_type": grant.task.role,
        "description": json.dumps(
            {"delegation": grant.model_dump(mode="json"), **context},
            separators=(",", ":"),
        ),
    }


def assignment_return(command: Any, call_id: str) -> SpecialistReturn:
    """Read only the typed public result from the corresponding SDK tool message."""
    if (
        not isinstance(command, Command)
        or not isinstance(command.update, dict)
        or set(command.update) != {"messages"}
    ):
        raise ValueError("Unexpected state returned from the specialist")
    (message,) = command.update["messages"]
    if (
        not isinstance(message, ToolMessage)
        or message.tool_call_id != call_id
        or not isinstance(message.content, str)
    ):
        raise ValueError("The specialist returned an unrelated response")
    return SpecialistReturn.model_validate_json(message.content)


class SupervisorTasks(SubAgentMiddleware):
    """Expose one SDK task tool for the explicitly bound Trader specialists."""

    def __init__(
        self, subagents: Sequence[CompiledSubAgent], *, task_description: str
    ) -> None:
        """Bind existing specialist runnables without constructing child models."""
        roles = [AgentRole(child["name"]) for child in subagents]
        if AgentRole.RESEARCH_COORDINATOR in roles or len(set(roles)) != len(roles):
            raise ValueError("a Supervisor requires distinct specialist roles")
        if any("runnable" not in child for child in subagents):
            raise ValueError(
                "only preconfigured Trader specialist runnables may receive a task"
            )
        super().__init__(
            backend=StateBackend,
            subagents=subagents,
            system_prompt=None,
            task_description=task_description,
        )

    @property
    def tool(self) -> BaseTool:
        """Return the precise SDK declaration used in admission and dispatch."""
        (task,) = self.tools
        return task


def create_supervisor_agent(
    *,
    model: BaseChatModel,
    tools: Sequence[BaseTool],
    final_schema: type[BaseModel],
    middleware: ResearchAgentMiddleware,
    checkpointer: BaseCheckpointSaver[Any] | None,
    name: str,
    tasks: SupervisorTasks | None = None,
) -> CompiledStateGraph:
    """Compose Deep Agents' public middleware on the metered LangChain parent.

    Assemble only admitted middleware per invocation. The convenience harness adds
    filesystem and planning tools, an autonomous summarizer, and a default worker.
    A planning or evidence-review phase can have no specialist tool at all.
    """
    if middleware.pins.role is not AgentRole.RESEARCH_COORDINATOR:
        raise ValueError(
            "the Supervisor harness requires the research coordinator identity"
        )
    task_tools = [tool for tool in tools if tool.name == "task"]
    if (tasks is None and task_tools) or (
        tasks is not None and (len(task_tools) != 1 or task_tools[0] is not tasks.tool)
    ):
        raise ValueError("only the bound specialist task may enter the Supervisor menu")
    middleware.bind_request_contract(tools, final_schema, checkpointer)
    # The SDK registers its task through middleware. Registering a second tool
    # here could meter one declaration while dispatching another implementation.
    return create_agent(
        model,
        tools=[tool for tool in tools if tool.name != "task"],
        middleware=[tasks, middleware] if tasks is not None else [middleware],
        system_prompt=middleware.program.system_instruction,
        response_format=response_format_for(middleware.profile, final_schema),
        checkpointer=checkpointer,
        name=name,
    )
