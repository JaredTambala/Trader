"""Deterministic public inputs for a changed plan with two simultaneous branches."""

from datetime import UTC, datetime, timedelta

from trader_agents.observability.events import (
    AgentEventCorrelation,
    AgentEventName as Name,
    AgentObservabilityEvent,
    build_agent_observability_event,
)
from trader_agents.observability.supervision import supervision_observations


def branch_events(session: str) -> list[AgentObservabilityEvent]:
    """Supply overlapping calls, plan revision and interruption without model data."""
    events: list[AgentObservabilityEvent] = []
    roles = {"root": "research_coordinator", "m": "quant_methods_agent", "d": "data_research"}

    def emit(name: Name, branch: str = "root", *, call: str | None = None, **fields):
        seq = len(events) + 1
        identity = {} if branch == "root" else {
            "delegation_id": f"{session}-{branch}", "attempt_id": f"{session}-{branch}-1",
        }
        correlation = AgentEventCorrelation(
            session_id=session, branch_id=branch, role=roles[branch], program_id="program",
            tool_catalog_id="tools", model_profile_id="offline", process_instance_id="fixture-" + session,
            call_id=call, **identity,
        )
        events.append(build_agent_observability_event(
            name=name, timestamp=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=seq),
            sequence=seq, correlation=correlation, fields=fields,
        ))

    emit(Name.SESSION_STARTED, conversation_id="conversation-" + session,
         turn_id="question", parent_attempt_id="turn-attempt-" + session)
    tasks = [
        dict(task_id=k, role=roles[k], work_kind="complete", join_mode="hard") for k in ("m", "d")
    ]
    for index, key in enumerate(("m", "d"), start=1):
        revision = str(index) * 64
        emit(Name.AGENDA_ACCEPTED, tasks=tasks[:index], plan_revision=revision)
        grant = dict(task_id=key, assignment_id=f"{session}-{key}")
        emit(Name.DELEGATION_ASSIGNED, key, plan_revision=revision, parent_branch_id="root", **grant)
        emit(Name.DELEGATION_STARTED, key, **grant)
        emit(Name.MODEL_CALL_STARTED, key, call=f"call-{key}")
    emit(Name.MODEL_CALL_COMPLETED, "d", call="call-d")
    emit(Name.SPECIALIST_RETURNED, "d", status="ready", evidence_refs=["research://fixture/report"])
    emit(Name.SESSION_INTERRUPTED)
    return events


def public_fixture() -> dict:
    """Return a JSON-ready versioned fixture for downstream Console consumer tests."""
    return {"schema_version": "1", "sessions": {
        session: [row.model_dump(mode="json") for row in supervision_observations(session, branch_events(session))]
        for session in ("first", "second")
    }}
