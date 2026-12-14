"""Project one authorised session's diagnostic events for research supervision.

The caller resolves the session from an authorised investigation and supplies
the events in original delivery order. This module neither grants access nor
replaces the conversation's durable attempt and evidence receipts.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Literal

from pydantic import Field

from trader_agents.contracts.domain import StrictPublicModel

from .events import (
    AgentEventCorrelation,
    AgentEventName,
    AgentObservabilityEvent,
    validate_agent_event_stream,
)


class PlannedTask(StrictPublicModel):
    """Public role and intended work, before the worker acknowledges a grant."""

    task_id: str
    role: str
    work_kind: str
    join_mode: str


class SupervisionObservation(StrictPublicModel):
    """A single observed fact. Absent fields are unknown, never inferred progress."""

    schema_version: Literal["1"] = "1"
    name: AgentEventName
    observed_at: datetime
    sequence: int = Field(ge=1)
    correlation: AgentEventCorrelation
    conversation_id: str | None = None
    turn_id: str | None = None
    parent_attempt_id: str | None = None
    parent_branch_id: str | None = None
    plan_revision: str | None = None
    tasks: tuple[PlannedTask, ...] | None = None
    assignment_id: str | None = None
    task_id: str | None = None
    tool_name: str | None = None
    status: str | None = None
    error_code: str | None = None
    evidence_refs: tuple[str, ...] | None = None
    evidence_ref_omitted_count: int | None = None


_VISIBLE = {
    AgentEventName.SESSION_STARTED, AgentEventName.SESSION_RESUMED,
    AgentEventName.SESSION_COMPLETED, AgentEventName.SESSION_FAILED,
    AgentEventName.SESSION_INTERRUPTED, AgentEventName.SESSION_CANCELLED,
    AgentEventName.AGENDA_ACCEPTED, AgentEventName.DELEGATION_ASSIGNED,
    AgentEventName.DELEGATION_STARTED, AgentEventName.SPECIALIST_RETURNED,
    AgentEventName.SPECIALIST_RETURN_ACCEPTED, AgentEventName.SPECIALIST_RETURN_REJECTED,
    AgentEventName.MODEL_CALL_STARTED, AgentEventName.MODEL_CALL_COMPLETED,
    AgentEventName.MODEL_CALL_FAILED, AgentEventName.TOOL_EXECUTION_STARTED,
    AgentEventName.TOOL_EXECUTION_COMPLETED, AgentEventName.TOOL_EXECUTION_FAILED,
}
_PUBLIC_FIELDS = {
    "conversation_id", "turn_id", "parent_attempt_id", "parent_branch_id",
    "plan_revision", "tasks", "assignment_id", "task_id", "tool_name",
    "status", "evidence_refs", "evidence_ref_omitted_count",
}


def supervision_observations(
    session_id: str, events: Sequence[AgentObservabilityEvent],
) -> tuple[SupervisionObservation, ...]:
    """Validate one session and project unique observations in delivery order.

    Identical transport duplicates are harmless. A checkpoint replay can also
    report a prior return at a new stream position. Preserve one public result
    per attempt, rejecting conflicting outcomes instead of choosing by time.
    """
    positions: dict[tuple[str, int], AgentObservabilityEvent] = {}
    for event in events:
        if event.correlation.session_id != session_id:
            raise ValueError("supervision events belong to another session")
        if positions.setdefault(event.stream_position, event) != event:
            raise ValueError("conflicting events at one stream position")

    results: dict[tuple[str, str], dict] = {}
    observations: list[SupervisionObservation] = []
    for event in validate_agent_event_stream(tuple(positions.values())):
        if event.name not in _VISIBLE:
            continue
        correlation = event.correlation
        if event.name is AgentEventName.SPECIALIST_RETURNED:
            if correlation.delegation_id is None or correlation.attempt_id is None:
                raise ValueError("specialist return requires an attempt")
            key = (correlation.delegation_id, correlation.attempt_id)
            if key in results:
                if results[key] != event.fields:
                    raise ValueError("conflicting returns for one specialist attempt")
                continue
            results[key] = event.fields
        observations.append(SupervisionObservation(
            name=event.name,
            observed_at=event.timestamp,
            sequence=event.sequence,
            correlation=correlation,
            error_code=event.error.code if event.error else None,
            **{key: value for key, value in event.fields.items() if key in _PUBLIC_FIELDS},
        ))
    return tuple(observations)
