"""Observable native Coordinator-to-Data handoff.

Subject: Data-only delegation, canonical rereads and correlated public events.
Level: In-process coordination integration.
Collaborators: Native model fixtures, actual SDK sessions, local market data,
    in-memory artifacts and LangGraph checkpointing.
Guarantees: The Supervisor verifies the specialist's evidence and commits
    the result in one correlated public trajectory without Engineering work.
Non-goals: Live model judgment, PostgreSQL recovery and release qualification.
"""

from dataclasses import replace
import os

import anyio
from langgraph.checkpoint.memory import InMemorySaver
from trader_logging import resolve_config

from trader_agents import (
    AgentEventEmitter, AgentEventLevel, AgentEventName, AgenticSliceResult, AgentRole,
    CompositeObservabilityEventSink, ConsoleObservabilityEventSink, RecordingObservabilityEventSink,
    development_model_profiles, first_slice_programs, first_slice_tool_catalogue,
)
from trader_agents.mcp.client import McpSessionBinding
from trader_research.foundation import InMemoryResearchArtifactStore
from tests.cross_package.qualification.support.local_data_loop import DataLoopFixture, compose_data_runtime, open_data_channel
from tests.cross_package.qualification.support.local_data_replay import NoExternalWork
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader_agents.support.native_data import (
    conclusion, data_request, inventory, phase, quality, seed_bars, snapshot,
)
from tests.trader_agents.support.native_model import ScriptedChatModel, native_final
from tests.trader_agents.support.runtime_contracts import _task


def test_runtime_data_handoff_emits_correlated_observability_trajectory(tmp_path) -> None:
    """Prove one actual Data return is accepted, reread, then recorded in the public trajectory."""
    request = data_request(session_id="session-data-only")
    session = replace(
        request["session"],
        objective="Establish whether the approved multi-asset Data scope is ready.",
        success_definition="Return exact manifest and quality evidence.",
        approval_policy={},
        implementation_specification=None,
        implementation_ref="research://implementation_version/existing-input",
    )
    catalogue = first_slice_tool_catalogue()
    programs = first_slice_programs()
    profiles = development_model_profiles()
    profile = profiles.get(session.model_profile_id)
    agenda_task = _task("data-readiness", "data_research", mutation_requested=True, scope_item_ids=["prices"])
    agenda = native_final("StrategyResearchAgenda", {
        "objective_summary": session.objective, "material_ambiguities": [], "tasks": [agenda_task.model_dump(mode="json")],
    })

    def review(request):
        context = request.public_context
        returned, = context["all_specialist_returns"]
        return native_final("CoordinatorDecision", {
            "action": "conclude", "summary": "The approved Data scope is ready for downstream research.",
            "reviewed_delegation_ids": [returned["delegation_id"]], "cited_evidence_refs": returned["evidence_refs"],
            "criteria_applied": ["complete coverage and canonical quality evidence"],
            "affected_task_ids": [agenda_task.task_id], "permitted_next_actions": ["use the exact Data snapshot"],
        })

    model = ScriptedChatModel(
        model_name=profile.model,
        steps=[agenda, inventory(), quality(), phase("review"), snapshot(), conclusion("ready"), review],
    )
    event_sink = RecordingObservabilityEventSink()
    event_emitter = AgentEventEmitter(
        sink=CompositeObservabilityEventSink((
            ConsoleObservabilityEventSink(config=resolve_config(environ=os.environ)), event_sink,
        )),
        process_instance_id="foundation-process",
    )
    events = DuckDBEventStore(str(tmp_path / "observability.duckdb"))
    fixture = DataLoopFixture("", session, events, InMemoryResearchArtifactStore(), "offline")

    async def exercise():
        async with (
            open_data_channel(fixture, AgentRole.RESEARCH_COORDINATOR) as supervisor,
            open_data_channel(fixture, AgentRole.DATA_RESEARCH) as data,
        ):
            runtime = compose_data_runtime(
                coordinator_binding=supervisor, data_binding=data,
                strategy_binding=McpSessionBinding(NoExternalWork(), AgentRole.STRATEGY_ENGINEERING, 60),
                model=model, programs=programs, profiles=profiles, checkpointer=InMemorySaver(), emitter=event_emitter,
            )
            return await runtime.start(session)

    try:
        seed_bars(events)
        result = anyio.run(exercise)
    finally:
        events.close()

    assert isinstance(result, AgenticSliceResult) and result.status == "completed", result
    data_return = result.data_return
    assert data_return is not None and result.strategy_return is None
    assert {ref.artifact_type for ref in data_return.evidence_refs} == {"dataset_manifest", "data_quality_report"}
    assert {ref.uri: ref for ref in result.decision.cited_evidence_refs} == {ref.uri: ref for ref in data_return.evidence_refs}
    assert [role for role, _ in fixture.artifact_reads] == [AgentRole.RESEARCH_COORDINATOR.value] * 2
    assert {uri for _, uri in fixture.artifact_reads} == {ref.uri for ref in data_return.evidence_refs}
    assert result.budget_used.model_calls == len(model.requests) == 7
    assert sum(name == "research_record_agent_decision" for _, name in fixture.tool_calls) == 1
    events = event_sink.events
    event_names = {event.name for event in events}
    assert {
        AgentEventName.SESSION_STARTED,
        AgentEventName.AGENDA_ACCEPTED,
        AgentEventName.SCHEDULING_COMPLETED,
        AgentEventName.DELEGATION_STARTED,
        AgentEventName.MODEL_CALL_COMPLETED,
        AgentEventName.ACTION_DOMAIN_ACCEPTED,
        AgentEventName.TOOL_EXECUTION_COMPLETED,
        AgentEventName.PHASE_CHANGED,
        AgentEventName.CHECKPOINT_SAVED,
        AgentEventName.SPECIALIST_RETURNED,
        AgentEventName.JOIN_COMPLETED,
        AgentEventName.SPECIALIST_RETURN_ACCEPTED,
        AgentEventName.EVIDENCE_REVIEW_STARTED,
        AgentEventName.EVIDENCE_REVIEW_COMPLETED,
        AgentEventName.DECISION_COMMITTED,
        AgentEventName.SESSION_COMPLETED,
    }.issubset(event_names)
    assert [event.sequence for event in events] == list(range(1, len(events) + 1))
    assert {event.correlation.session_id for event in events} == {session.session_id}
    assert {event.correlation.process_instance_id for event in events} == {
        "foundation-process"
    }
    assert {event.correlation.role for event in events} == {
        AgentRole.RESEARCH_COORDINATOR.value,
        AgentRole.DATA_RESEARCH.value,
    }
    assert not {event.level for event in events}.intersection(
        {AgentEventLevel.WARNING, AgentEventLevel.ERROR}
    )
    assert {event.correlation.model_profile_id for event in events} == {
        session.model_profile_id
    }
    assert {event.correlation.tool_catalog_id for event in events} == {
        catalogue.catalogue_id
    }
    assert {
        event.correlation.program_id
        for event in events
        if event.correlation.role == AgentRole.RESEARCH_COORDINATOR.value
    } == {programs.for_role(AgentRole.RESEARCH_COORDINATOR).program_id}
    assert {
        event.correlation.program_id
        for event in events
        if event.correlation.role == AgentRole.DATA_RESEARCH.value
    } == {programs.for_role(AgentRole.DATA_RESEARCH).program_id}

    delegation_events = [
        event for event in events if event.correlation.delegation_id is not None
    ]
    assert {event.correlation.delegation_id for event in delegation_events} == {
        data_return.delegation_id
    }
    assert {event.correlation.attempt_id for event in delegation_events} == {
        data_return.attempt_id
    }

    session_started = next(
        event for event in events if event.name is AgentEventName.SESSION_STARTED
    )
    delegation_started = next(
        event for event in events if event.name is AgentEventName.DELEGATION_STARTED
    )
    decision_committed = next(
        event for event in events if event.name is AgentEventName.DECISION_COMMITTED
    )
    session_completed = next(
        event for event in events if event.name is AgentEventName.SESSION_COMPLETED
    )
    assert session_started.fields == {
        "lifecycle_operation": "start",
        "recovered": False,
    }
    assert delegation_started.fields["task_id"] == agenda_task.task_id
    assert delegation_started.fields["join_mode"] == "hard"
    assert decision_committed.fields["receipt_ref"] == result.decision_receipt_ref.uri  # type: ignore[union-attr]
    assert session_completed.fields["status"] == "completed"
    assert (
        session_completed.fields["decision_receipt_ref"]
        == result.decision_receipt_ref.uri  # type: ignore[union-attr]
    )

    def _position(
        name: AgentEventName,
        *,
        role: AgentRole | None = None,
    ) -> int:
        """Return the first matching event position in the recorded stream."""
        return next(
            index
            for index, event in enumerate(events)
            if event.name is name
            and (role is None or event.correlation.role == role.value)
        )

    milestone_positions = [
        _position(AgentEventName.SESSION_STARTED),
        _position(AgentEventName.AGENDA_ACCEPTED),
        _position(AgentEventName.DELEGATION_STARTED),
        _position(AgentEventName.SPECIALIST_RETURNED),
        _position(AgentEventName.JOIN_COMPLETED),
        _position(AgentEventName.SPECIALIST_RETURN_ACCEPTED),
        _position(AgentEventName.EVIDENCE_REVIEW_STARTED),
        _position(AgentEventName.EVIDENCE_REVIEW_COMPLETED),
        _position(AgentEventName.DECISION_COMMITTED),
        _position(
            AgentEventName.CHECKPOINT_SAVED,
            role=AgentRole.RESEARCH_COORDINATOR,
        ),
        _position(AgentEventName.SESSION_COMPLETED),
    ]
    assert milestone_positions == sorted(milestone_positions)

    for started_name, completed_name in (
        (
            AgentEventName.MODEL_CALL_STARTED,
            AgentEventName.MODEL_CALL_COMPLETED,
        ),
        (
            AgentEventName.TOOL_EXECUTION_STARTED,
            AgentEventName.TOOL_EXECUTION_COMPLETED,
        ),
    ):
        started_events = [event for event in events if event.name is started_name]
        completed_events = [event for event in events if event.name is completed_name]
        assert {
            (event.correlation.role, event.correlation.call_id)
            for event in started_events
        } == {
            (event.correlation.role, event.correlation.call_id)
            for event in completed_events
        }
