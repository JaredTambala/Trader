"""Lifecycle contract for application-owned Agent session cancellation.

Subject: Runtime cancellation authority, canonical receipt recording, terminal state, and replay safety.
Level: In-process application workflow.
Collaborators: Real application runtime and Coordinator graph with in-memory checkpointing, static models, and MCP doubles.
Guarantees: Only a valid cancellation becomes terminal and repeated lifecycle calls cannot duplicate canonical mutation.
Non-goals: Postgres recovery, provider behavior, live MCP transport, and operator user-interface concerns."""

from __future__ import annotations
from collections.abc import Mapping
from typing import Any
import anyio
import asyncio
from dataclasses import replace
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from trader_agents import (
    AgentEventEmitter,
    AgentEventName,
    AgenticResearchRuntime,
    DataResearchAgent,
    OperatorCancellation,
    RecordingObservabilityEventSink,
    RecordingTraceSink,
    ResearchCoordinator,
    StaticJsonLlmClient,
    StrategyEngineeringAgent,
    StructuredModelRunner,
    development_model_profiles,
    first_slice_programs,
    first_slice_tool_catalogue,
)
from tests.trader_agents.support.coordinator_runtime import _CoordinatorMcpClient
from tests.trader_agents.support.data_runtime import _DataLoopMcpClient
from tests.trader_agents.support.runtime_contracts import _evidence_payload, _session
from tests.trader_agents.support.strategy_runtime import _StrategyLoopMcpClient


def test_runtime_cancellation_is_terminal_canonical_and_replay_safe() -> None:
    """The owning operator can cancel an interrupted session exactly once."""
    session = _session(session_id="session-runtime-cancellation")
    session_ref = _evidence_payload(
        "research_session",
        session.session_id,
        domain_owner="Orchestration",
    )
    responses = (
        {
            "objective_summary": "A material strategy rule is unspecified.",
            "material_ambiguities": ["Define the missing material rule."],
            "tasks": [],
        },
        {
            "action": "ask_operator",
            "summary": "The session requires operator clarification.",
            "reviewed_delegation_ids": [],
            "cited_evidence_refs": [],
            "criteria_applied": ["do not invent material semantics"],
            "affected_task_ids": [],
            "operator_question": "Provide or decline the missing material rule.",
            "blockers": [],
            "permitted_next_actions": ["answer or cancel"],
        },
    )
    model = StaticJsonLlmClient(responses)
    catalogue = first_slice_tool_catalogue()
    programs = first_slice_programs()
    profiles = development_model_profiles()
    traces = RecordingTraceSink()
    mcp = _CoordinatorMcpClient(session_ref=session_ref, artifacts={})
    coordinator = ResearchCoordinator(
        model_runner=StructuredModelRunner(model, trace_sink=traces),
        mcp_client=mcp,
        data_agent=DataResearchAgent(
            model_runner=StructuredModelRunner(StaticJsonLlmClient(())),
            mcp_client=_DataLoopMcpClient({}, {}),
            tool_catalogue=catalogue,
        ),
        strategy_agent=StrategyEngineeringAgent(
            model_runner=StructuredModelRunner(StaticJsonLlmClient(())),
            mcp_client=_StrategyLoopMcpClient({}, {}),
            tool_catalogue=catalogue,
        ),
        tool_catalogue=catalogue,
        programs=programs,
        model_profiles=profiles,
        trace_sink=traces,
    )
    lifecycle_sink = RecordingObservabilityEventSink()
    lifecycle_emitter = AgentEventEmitter(
        sink=lifecycle_sink,
        process_instance_id="runtime-lifecycle-process",
    )
    runtime = AgenticResearchRuntime(
        coordinator=coordinator,
        checkpointer=InMemorySaver(),
        tool_catalogue=catalogue,
        programs=programs,
        model_profiles=profiles,
        trace_sink=traces,
        event_emitter=lifecycle_emitter,
    )

    async def _run() -> tuple[Any, Any, Any, Mapping[str, Any]]:
        interrupted = await runtime.start(session)
        cancelled = await runtime.cancel(
            session,
            OperatorCancellation(
                operator_id=session.operator_id,
                reason="Stop this session before any further research work.",
            ),
        )
        replayed = await runtime.start(session)
        inspected = await runtime.inspect(session)
        return interrupted, cancelled, replayed, inspected

    interrupted, cancelled, replayed, inspected = anyio.run(_run)

    assert interrupted.kind == "operator_clarification_required"
    assert cancelled.status == "cancelled"
    assert cancelled.decision.blockers[0].code == "operator_cancelled"
    assert replayed == cancelled
    assert inspected["status"] == "cancelled"
    assert inspected["pending_interrupt"] == {}
    assert len(model.requests) == 2
    assert len(mcp.decision_payloads) == 2
    assert mcp.decision_payloads[-1]["status"] == "cancelled"
    lifecycle_names = [
        span["name"]
        for span in traces.spans
        if span["name"].startswith("agent.session.")
    ]
    assert lifecycle_names == [
        "agent.session.start",
        "agent.session.cancel",
        "agent.session.start",
        "agent.session.inspect",
    ]
    process_ids = {
        span["attributes"]["trader.process_instance_id"]
        for span in traces.spans
        if span["name"].startswith("agent.session.")
    }
    assert len(process_ids) == 1
    assert len(next(iter(process_ids))) == 32
    semantic_lifecycle_names = [event.name for event in lifecycle_sink.events]
    assert AgentEventName.SESSION_STARTED in semantic_lifecycle_names
    assert AgentEventName.SESSION_INTERRUPTED in semantic_lifecycle_names
    assert AgentEventName.SESSION_CANCELLED in semantic_lifecycle_names
    assert AgentEventName.SESSION_RESUMED in semantic_lifecycle_names
    assert AgentEventName.SESSION_INSPECTED in semantic_lifecycle_names
    assert AgentEventName.CHECKPOINT_SAVED in semantic_lifecycle_names
    assert AgentEventName.CHECKPOINT_RECOVERED in semantic_lifecycle_names


def test_exhausted_crash_allowance_still_allows_local_operator_cancellation() -> None:
    """A fully charged interrupted run stops locally without an unfunded receipt."""
    from tests.trader_agents.application_runtime.test_interrupt import _runtime
    from trader_agents.checkpointing import coordinator_thread_config
    from trader_agents.checkpointing.budget import ExecutionReservation, add_usage
    from trader_agents.contracts.domain import BudgetUsage

    runtime, session = _runtime("session-exhausted-cancel")
    session = replace(session, budget=replace(session.budget, max_duration_seconds=300))

    async def run():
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
        before = len(runtime.coordinator.mcp_client.decision_payloads)
        stopped = await replace(runtime).cancel(session, OperatorCancellation(operator_id=session.operator_id,
            reason="Stop after the interrupted allowance was exhausted."))
        assert len(runtime.coordinator.mcp_client.decision_payloads) == before
        assert stopped.status == "cancelled" and stopped.decision_receipt_ref is None
        assert stopped.budget_used == charged
        assert any(issue.code == "cancellation_receipt_unverified_budget_exhausted" for issue in stopped.decision.blockers)
        assert await runtime.start(session) == stopped
    anyio.run(run)


def test_uncertain_cancellation_reuses_original_receipt_payload(monkeypatch) -> None:
    """A lost cancellation acknowledgement preserves its exact receipt and charged attempt."""
    from tests.trader_agents.application_runtime.test_interrupt import _runtime
    runtime, session = _runtime("session-uncertain-cancel")
    mcp = runtime.coordinator.mcp_client
    original = mcp.call_tool
    interrupted = False

    async def lose_reply(name, arguments):
        nonlocal interrupted
        result = await original(name, arguments)
        if name == "research_record_agent_decision" and arguments["receipt"]["status"] == "cancelled" and not interrupted:
            interrupted = True
            raise asyncio.CancelledError()
        return result

    monkeypatch.setattr(mcp, "call_tool", lose_reply)
    command = OperatorCancellation(operator_id=session.operator_id, reason="Stop with one exact receipt.")

    async def run():
        await runtime.start(session)
        with pytest.raises(asyncio.CancelledError):
            await runtime.cancel(session, command)
        charged = (await runtime.inspect(session))["budget_usage"]
        with pytest.raises(ValueError, match="original operator command"):
            await replace(runtime).cancel(session, command.model_copy(update={"reason": "Changed command"}))
        stopped = await replace(runtime).cancel(session, command)
        assert stopped.status == "cancelled" and stopped.decision_receipt_ref
        assert stopped.budget_used.duration_ms >= charged["duration_ms"]
        receipts = [payload for payload in mcp.decision_payloads if payload["status"] == "cancelled"]
        assert len(receipts) == 2 and receipts[0] == receipts[1]
    anyio.run(run)
