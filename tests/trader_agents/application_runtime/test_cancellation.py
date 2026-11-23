"""Lifecycle contract for application-owned Agent session cancellation.

Subject: Runtime cancellation authority, canonical receipt recording and replay.
Level: In-process application workflow.
Collaborators: Real application runtime, SDK MCP, canonical records and checkpoints; scripted native model.
Guarantees: Exact cancellation terminates the session and refuses to duplicate or change a retained operation.
Non-goals: Postgres recovery, live provider behavior and operator interface.
"""

from dataclasses import replace
import asyncio

import anyio
import pytest

from trader_agents import (
    AgentEventEmitter, AgentEventName, OperatorCancellation, RecordingObservabilityEventSink,
    RecordingTraceSink, coordinator_thread_config,
)
from trader_agents.checkpointing.budget import ExecutionReservation, add_usage
from trader_agents.contracts.domain import BudgetUsage
from tests.trader_agents.support.coordinator_runtime import CoordinatorTools, clarification_steps, lifecycle_session


def test_runtime_cancellation_is_terminal_canonical_and_replay_safe() -> None:
    """The owning operator can cancel an interrupted session exactly once."""
    session = lifecycle_session("session-runtime-cancellation")
    tools = CoordinatorTools()
    traces = RecordingTraceSink()
    sink = RecordingObservabilityEventSink()
    emitter = AgentEventEmitter(sink=sink, process_instance_id="runtime-lifecycle-process")

    async def exercise():
        async with tools.runtime(session, clarification_steps(), trace_sink=traces, emitter=emitter) as runtime:
            paused = await runtime.start(session)
            assert paused.kind == "operator_clarification_required"
            cancelled = await runtime.cancel(session, OperatorCancellation(
                operator_id=session.operator_id, reason="Stop this session before any further research work."))
            assert cancelled.status == "cancelled"
            assert cancelled.decision.blockers[0].code == "operator_cancelled"
            assert cancelled.decision_receipt_ref is not None
            assert await runtime.start(session) == cancelled
            inspected = await runtime.inspect(session)
            assert inspected["status"] == "cancelled"
            assert inspected["pending_interrupt"] == {}
            assert len(runtime.coordinator.model.requests) == 2

    anyio.run(exercise)
    assert len(tools.decision_payloads) == 2
    assert tools.decision_payloads[-1]["status"] == "cancelled"
    lifecycle = [span for span in traces.spans if span["name"].startswith("agent.session.")]
    assert [span["name"] for span in lifecycle] == [
        "agent.session.start", "agent.session.cancel", "agent.session.start", "agent.session.inspect",
    ]
    process_ids = {span["attributes"]["trader.process_instance_id"] for span in lifecycle}
    assert len(process_ids) == 1 and len(next(iter(process_ids))) == 32
    assert {
        AgentEventName.SESSION_STARTED, AgentEventName.SESSION_INTERRUPTED, AgentEventName.SESSION_CANCELLED,
        AgentEventName.SESSION_RESUMED, AgentEventName.SESSION_INSPECTED, AgentEventName.CHECKPOINT_SAVED,
        AgentEventName.CHECKPOINT_RECOVERED,
    } <= {event.name for event in sink.events}


def test_exhausted_crash_allowance_still_allows_local_operator_cancellation() -> None:
    """A fully charged interrupted run stops locally without an unfunded receipt."""
    session = lifecycle_session("session-exhausted-cancel")
    session = replace(session, budget=replace(session.budget, max_duration_seconds=300))
    tools = CoordinatorTools()

    async def exercise():
        async with tools.runtime(session, clarification_steps()) as runtime:
            await runtime.start(session)
            graph = runtime.coordinator.build_graph(session=session, checkpointer=runtime.checkpointer)
            config = coordinator_thread_config(session.session_id)
            saved = await graph.aget_state(config)
            base = BudgetUsage.model_validate(saved.values["budget_usage"])
            allowance = BudgetUsage(duration_ms=300_000 - base.duration_ms)
            charged = add_usage(base, allowance)
            reservation = ExecutionReservation(reservation_id="interrupted-external-work", operation="review_evidence",
                base_usage=base, allowance=allowance)
            await graph.aupdate_state(config, {"budget_usage": charged.model_dump(mode="json"),
                "budget_reservation": reservation.model_dump(mode="json")}, as_node="reserve_review_evidence")
            saver = runtime.checkpointer
        before = len(tools.decision_payloads)
        async with tools.runtime(session, (), checkpointer=saver) as recovered:
            stopped = await recovered.cancel(session, OperatorCancellation(operator_id=session.operator_id,
                reason="Stop after the interrupted allowance was exhausted."))
            assert len(tools.decision_payloads) == before
            assert stopped.status == "cancelled" and stopped.decision_receipt_ref is None
            assert stopped.budget_used == charged
            assert any(issue.code == "cancellation_receipt_unverified_budget_exhausted" for issue in stopped.decision.blockers)
            assert await recovered.start(session) == stopped
            assert not recovered.coordinator.model.requests

    anyio.run(exercise)


def test_uncertain_cancellation_reuses_original_receipt_payload() -> None:
    """A lost cancellation acknowledgement preserves its exact receipt and charged attempt."""
    session = lifecycle_session("session-uncertain-cancel")
    tools = CoordinatorTools()
    command = OperatorCancellation(operator_id=session.operator_id, reason="Stop with one exact receipt.")

    def lose_reply(receipt):
        if receipt["status"] == "cancelled" and len(tools.decision_payloads) == 2:
            raise asyncio.CancelledError()

    async def exercise():
        tools.after_decision = lose_reply
        async with tools.runtime(session, clarification_steps()) as runtime:
            await runtime.start(session)
            with pytest.raises(asyncio.CancelledError):
                await runtime.cancel(session, command)
            charged = (await runtime.inspect(session))["budget_usage"]
            saver = runtime.checkpointer
        async with tools.runtime(session, (), checkpointer=saver) as recovered:
            with pytest.raises(ValueError, match="original operator command"):
                await recovered.cancel(session, command.model_copy(update={"reason": "Changed command"}))
            stopped = await recovered.cancel(session, command)
            assert stopped.status == "cancelled" and stopped.decision_receipt_ref
            assert stopped.budget_used.duration_ms >= charged["duration_ms"]
            receipts = [payload for payload in tools.decision_payloads if payload["status"] == "cancelled"]
            assert len(receipts) == 2 and receipts[0] == receipts[1]
            assert not recovered.coordinator.model.requests

    anyio.run(exercise)
