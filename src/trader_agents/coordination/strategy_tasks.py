"""Dispatch a previously checkpointed strategy agenda through Deep Agents."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Coroutine, Sequence

from langchain_core.messages import AIMessage
from langgraph.prebuilt import ToolNode
from langgraph.runtime import Runtime

from trader_agents.contracts.domain import SpecialistDelegation, SpecialistReturn
from trader_agents.contracts.responsibilities import responsibilities_for
from trader_agents.model_runtime.supervisor_harness import (
    SupervisorTasks,
    assignment_call,
    assignment_return,
    assignment_worker,
)


def strategy_task_dispatcher(
    active: Sequence[SpecialistDelegation],
    run: Callable[[SpecialistDelegation], Awaitable[SpecialistReturn]],
) -> Callable[[SpecialistDelegation], Coroutine[None, None, SpecialistReturn]]:
    """Bind this ready set to the SDK. Each child receives only its host-issued assignment."""
    grants = {grant.delegation_id: grant for grant in active}

    async def perform(grant: SpecialistDelegation, _payload: dict) -> SpecialistReturn:
        if grants.get(grant.delegation_id) != grant:
            raise ValueError("The specialist has no matching admitted assignment")
        return await run(grant)

    tasks = SupervisorTasks(
        [
            assignment_worker(item.role, item.description, perform)
            for item in responsibilities_for("strategy_research")
        ],
        task_description="Run the admitted specialist assignment.",
    )
    node = ToolNode([tasks.tool], handle_tool_errors=False)

    async def dispatch(grant: SpecialistDelegation) -> SpecialistReturn:
        call_id = grant.delegation_id
        call = {"name": "task", "id": call_id, "args": assignment_call(grant)}
        results = await node.ainvoke(
            {"messages": [AIMessage(content="", tool_calls=[call])]}, runtime=Runtime()
        )
        (command,) = results
        return assignment_return(command, call_id)

    return dispatch
