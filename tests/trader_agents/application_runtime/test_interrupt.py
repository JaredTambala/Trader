"""Lifecycle contract for an owning operator pause and fresh-process resume.

Subject: Application interruption, durable public pause and replay-safe resume.
Level: In-process lifecycle integration.
Collaborators: Real LangGraph, SDK MCP and canonical artifacts with an explicit native model fixture.
Guarantees: Operator cancellation of current work persists one pause and applies a typed response.
Non-goals: PostgreSQL command leasing, HTTP authority and live provider execution.
"""

import anyio

from trader_agents import OperatorInterruption, OperatorResponse, coordinator_thread_config
from tests.trader_agents.support.coordinator_runtime import CoordinatorTools, clarification_steps, lifecycle_session
from tests.trader_agents.support.native_model import native_final


def test_runtime_interrupt_persists_public_pause_and_resumes() -> None:
    """A fresh runtime materializes the saved public pause and accepts only typed input."""
    session = lifecycle_session("session-runtime-interruption")
    tools = CoordinatorTools()
    agenda, ask = clarification_steps()
    def answer(request):
        assert request.public_context["operator_response"]["answer"] == "Stop and review the evidence."
        return native_final("CoordinatorDecision", {
            "action": "stop_fail_closed", "summary": "The operator stopped further research.",
            "reviewed_delegation_ids": [], "cited_evidence_refs": [],
            "criteria_applied": ["honor the original stop"], "affected_task_ids": [],
            "blockers": [{"code": "operator_declined", "message": "The operator declined further work."}],
        })

    async def exercise():
        async with tools.runtime(session, (agenda, ask)) as runtime:
            first = await runtime.start(session)
            assert first.kind == "operator_clarification_required"
            graph = runtime.coordinator.build_graph(session=session, checkpointer=runtime.checkpointer)
            # Install the last completed research transition before the explicit host pause.
            await graph.aupdate_state(coordinator_thread_config(session.session_id),
                {"pending_interrupt": {}, "status": "running", "phase": "interpret"}, as_node="commit_decision")
            paused = await runtime.interrupt(session, OperatorInterruption(
                operator_id=session.operator_id, reason="Review the public trajectory before continuing."))
            assert paused.kind == "operator_pause"
            saver = runtime.checkpointer
        async with tools.runtime(session, (agenda, answer), checkpointer=saver) as recovered:
            resumed = await recovered.resume(session, response=OperatorResponse(
                approved=False, answer="Stop and review the evidence.", operator_id=session.operator_id))
            assert resumed.status == "blocked"
            assert (await recovered.inspect(session))["pending_interrupt"] == {}
            assert len(recovered.coordinator.model.requests) == 2

    anyio.run(exercise)
