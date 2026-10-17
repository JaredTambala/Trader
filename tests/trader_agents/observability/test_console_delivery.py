"""Unit tests for configurable console delivery of public agent events.

Subject: Agent-owned configuration, rendering, filtering, sequencing, and fan-out for console observability.
Level: Unit contract.
Collaborators: Real event builders, emitter, and in-memory text/recording sinks; no runtime or external service.
Guarantees: INFO and DEBUG settings produce ordered, correlated, parseable, and severity-safe console output.
Non-goals: Full agent execution, MCP child-process logging, durable trace export, and provider behavior.
"""

from __future__ import annotations

from datetime import UTC, datetime
from io import StringIO
import json

import pytest
from trader_logging import LogConfig, resolve_config

from trader_agents import (
    AgentErrorCategory,
    AgentEventCorrelation,
    AgentEventError,
    AgentEventEmitter,
    AgentEventName,
    CompositeObservabilityEventSink,
    ConsoleObservabilityEventSink,
    RecordingObservabilityEventSink,
    TraceCorrelation,
    build_agent_observability_event,
)


EVENT_TIME = datetime(2026, 9, 4, 9, 30, tzinfo=UTC)


def test_console_config_defaults_and_cli_overrides_environment() -> None:
    """INFO human output is default and explicit CLI values take precedence."""
    assert resolve_config(environ={}) == LogConfig()
    assert resolve_config(
        environ={
            "TRADER_LOG_LEVEL": "INFO",
            "TRADER_LOG_FORMAT": "human",
        },
        level="debug",
        format="JSON",
    ) == LogConfig(
        level="DEBUG",
        format="json",
    )


@pytest.mark.parametrize(
    ("environment", "message"),
    [
        ({"TRADER_LOG_LEVEL": "INVALID"}, "logging requires"),
        ({"TRADER_LOG_FORMAT": "yaml"}, "logging requires"),
    ],
)
def test_console_config_rejects_unsupported_values(
    environment: dict[str, str],
    message: str,
) -> None:
    """Invalid console settings fail before runtime resources are opened."""
    with pytest.raises(ValueError, match=message):
        resolve_config(environ=environment)


def test_info_human_sink_filters_debug_and_labels_concurrency() -> None:
    """The default narrative is one line with role and process correlation."""
    stream = StringIO()
    sink = ConsoleObservabilityEventSink(stream=stream)
    sink.emit(_event(AgentEventName.SESSION_INSPECTED, sequence=1))
    sink.emit(
        _event(
            AgentEventName.SESSION_STARTED,
            sequence=2,
            fields={"operation": "start"},
        )
    )

    output = stream.getvalue()
    assert "agent.session.inspected" not in output
    assert output.count("\n") == 1
    assert "INFO trader_agents agent.session.started" in output
    assert '"session_id":"session-1"' in output
    assert '"branch_id":"branch-1"' in output
    assert '"role":"research_coordinator"' in output
    assert '"process_id":"process-1"' in output
    assert '"operation":"start"' in output


def test_debug_json_sink_writes_one_parseable_event_per_line() -> None:
    """DEBUG JSON output preserves the exact validated event representation."""
    stream = StringIO()
    sink = ConsoleObservabilityEventSink(
        config=LogConfig(
            level="DEBUG",
            format="json",
        ),
        stream=stream,
    )
    event = _event(AgentEventName.SESSION_INSPECTED, sequence=1)
    sink.emit(event)

    lines = stream.getvalue().splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload['event'] == event.name.value
    assert payload['fields']['sequence'] == event.sequence
    assert payload['correlation']['session_id'] == event.correlation.session_id
    assert payload['schema_version'] == 1


def test_info_threshold_keeps_warning_and_error_events_visible() -> None:
    """INFO filtering never suppresses explicit rejection or failure events."""
    stream = StringIO()
    sink = ConsoleObservabilityEventSink(stream=stream)
    error = AgentEventError(
        code="public_failure",
        category=AgentErrorCategory.DOMAIN_VALIDATION,
        message="A public boundary rejected the transition.",
    )

    sink.emit(
        _event(
            AgentEventName.MODEL_SCHEMA_REJECTED,
            sequence=1,
            call_id="model-call-1",
            error=error,
        )
    )
    sink.emit(
        _event(
            AgentEventName.SESSION_FAILED,
            sequence=2,
            error=error,
        )
    )

    output = stream.getvalue()
    assert "WARNING trader_agents agent.model.schema_rejected" in output
    assert "ERROR trader_agents agent.session.failed" in output


def test_process_emitter_allocates_sequence_and_fans_out() -> None:
    """One emitter gives console and recording sinks the same ordered events."""
    stream = StringIO()
    recording = RecordingObservabilityEventSink()
    emitter = AgentEventEmitter(
        sink=CompositeObservabilityEventSink(
            (
                ConsoleObservabilityEventSink(stream=stream),
                recording,
            )
        ),
        process_instance_id="process-shared",
        clock=lambda: EVENT_TIME,
    )
    correlation = TraceCorrelation(
        session_id="session-1",
        branch_id="branch-data",
        program_id="data-research-v1",
        model_profile_id="model-v1",
        tool_catalog_id="catalogue-v1",
        delegation_id="delegation-1",
        attempt_id="attempt-1",
    )

    first = emitter.emit(
        name=AgentEventName.DELEGATION_STARTED,
        correlation=correlation,
        role="data_research",
        fields={"task_id": "task-data"},
    )
    second = emitter.emit(
        name=AgentEventName.SPECIALIST_RETURNED,
        correlation=correlation,
        role="data_research",
        fields={"status": "ready"},
    )

    assert (first.sequence, second.sequence) == (1, 2)
    assert [event.to_dict() for event in recording.events] == [
        first.to_dict(),
        second.to_dict(),
    ]
    assert stream.getvalue().count("\n") == 2


def _event(
    name: AgentEventName,
    *,
    sequence: int,
    fields: dict[str, object] | None = None,
    call_id: str | None = None,
    error: AgentEventError | None = None,
):
    return build_agent_observability_event(
        name=name,
        timestamp=EVENT_TIME,
        sequence=sequence,
        correlation=AgentEventCorrelation(
            session_id="session-1",
            branch_id="branch-1",
            role="research_coordinator",
            program_id="research-coordinator-v1",
            model_profile_id="model-v1",
            tool_catalog_id="catalogue-v1",
            process_instance_id="process-1",
            call_id=call_id,
        ),
        fields=fields,
        error=error,
    )


def test_console_projects_counts_and_excludes_prose_without_changing_typed_event():
    """Useful counts survive shared scalar projection while typed evidence stays intact."""
    stream = StringIO()
    sink = ConsoleObservabilityEventSink(LogConfig(format='json'), stream)
    event = _event(AgentEventName.SESSION_STARTED, sequence=1, fields={
        'lifecycle_operation': 'start', 'recovered': False,
        'summary': 'untrusted-model-prose', 'evidence_refs': ['research://first', 'research://second'],
        'warning_codes': ['bounded_warning'],
    })
    original = event.to_dict()
    sink.emit(event)
    payload = json.loads(stream.getvalue())
    assert payload['fields']['visible_evidence_count'] == 2
    assert payload['fields']['warning_count'] == 1
    assert payload['fields']['lifecycle_operation'] == 'start'
    assert payload['fields']['omitted_field_count'] == 1
    assert 'untrusted-model-prose' not in stream.getvalue()
    assert event.to_dict() == original


def test_broken_console_does_not_prevent_typed_recording():
    """A failed console sink cannot discard the useful typed trajectory event."""
    class BrokenStream(StringIO):
        def write(self, value):
            raise OSError('private-sink-failure')
    console = ConsoleObservabilityEventSink(stream=BrokenStream())
    recording = RecordingObservabilityEventSink()
    sink = CompositeObservabilityEventSink((console, recording))
    event = _event(AgentEventName.SESSION_STARTED, sequence=1)
    sink.emit(event)
    assert console.runtime_logger.failure_count == 1
    assert len(recording.events) == 1
