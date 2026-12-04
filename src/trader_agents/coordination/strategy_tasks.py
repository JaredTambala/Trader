"""Dispatch a previously checkpointed strategy agenda through Deep Agents."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Coroutine, Sequence

from deepagents import CompiledSubAgent
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableLambda
from langgraph.prebuilt import ToolNode
from langgraph.runtime import Runtime
from langgraph.types import Command

from trader_agents.contracts.domain import SpecialistDelegation, SpecialistReturn
from trader_agents.contracts.responsibilities import responsibilities_for
from trader_agents.model_runtime.supervisor_harness import SupervisorTasks


def strategy_task_dispatcher(
    active: Sequence[SpecialistDelegation], run: Callable[[SpecialistDelegation], Awaitable[SpecialistReturn]],
) -> Callable[[SpecialistDelegation], Coroutine[None, None, SpecialistReturn]]:
    """Bind this ready set to the SDK. Each child receives only its host-issued assignment."""
    grants = {grant.delegation_id: grant for grant in active}

    def compiled(role: str, description: str) -> CompiledSubAgent:
        async def child(state: dict) -> dict:
            (message,) = state["messages"]
            if not isinstance(message, HumanMessage) or not isinstance(message.content, str):
                raise ValueError("specialist task requires a saved assignment")
            grant = grants.get(message.content)
            if grant is None or grant.task.role != role:
                raise ValueError("specialist task has no matching admitted assignment")
            result = await run(grant)
            return {"messages": [AIMessage(content=result.model_dump_json())]}

        return CompiledSubAgent(name=role, description=description, runnable=RunnableLambda(child))

    tasks = SupervisorTasks(
        [compiled(item.role, item.description) for item in responsibilities_for("strategy_research")],
        task_description="Run the admitted specialist assignment.",
    )
    node = ToolNode([tasks.tool], handle_tool_errors=False)

    async def dispatch(grant: SpecialistDelegation) -> SpecialistReturn:
        call_id = grant.delegation_id
        call = {"name": "task", "id": call_id, "args": {"subagent_type": grant.task.role, "description": call_id}}
        results = await node.ainvoke({"messages": [AIMessage(content="", tool_calls=[call])]}, runtime=Runtime())
        (command,) = results
        if not isinstance(command, Command) or not isinstance(command.update, dict) or set(command.update) != {"messages"}:
            raise ValueError("unexpected update from the specialist task")
        (message,) = command.update["messages"]
        if not isinstance(message, ToolMessage) or message.tool_call_id != call_id or not isinstance(message.content, str):
            raise ValueError("specialist task returned an unrelated response")
        return SpecialistReturn.model_validate_json(message.content)

    return dispatch
