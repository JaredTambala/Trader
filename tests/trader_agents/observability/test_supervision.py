"""Exercise the public supervision stream without inventing worker progress.

Subject: Scoped, versioned plan, operation, and result observations.
Level: Agent contract and application integration.
Collaborators: Real worker and in-process MCP, scripted model, deterministic streams.
Guarantees: Distinct attempts, missing facts, selected projections and safe replay.
Non-goals: Console transport, context authorisation, concurrent runtime admission or live providers.
"""

import anyio
import pytest

from trader_agents.coordination import authoring
from trader_agents.specialists.quantitative_methods import QuantitativeMethodsAgent
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.events import AgentEventName as Name, RecordingObservabilityEventSink
from trader_agents.observability.supervision import SupervisionObservation, supervision_observations
from tests.trader_agents.application_runtime.support.conversation import ask_operator, delegate, question, setup, start
from tests.trader_agents.observability.support.supervision_v1 import branch_events, public_fixture


def test_real_methods_handoff_is_observed_separately_from_its_result():
    """The Coordinator, real Methods loop and admission each report their own facts."""
    _, service, worker, *_ = setup([delegate, question, ask_operator])
    recorder = RecordingObservabilityEventSink()
    worker.event_emitter = AgentEventEmitter(sink=recorder)
    state = start(service, text="Sensitive researcher instruction")
    result = anyio.run(worker.run_pending, state.conversation_id)
    attempt = result.attempts[0]
    rows = supervision_observations(attempt.session_id, recorder.events)
    assert rows[0].conversation_id == state.conversation_id
    assert rows[0].parent_attempt_id == attempt.attempt_id
    assert all("Sensitive researcher instruction" not in event.to_json() for event in recorder.events)
    names = [Name.AGENDA_ACCEPTED, Name.DELEGATION_ASSIGNED, Name.DELEGATION_STARTED,
             Name.SPECIALIST_RETURNED, Name.SPECIALIST_RETURN_ACCEPTED]
    selected = [row for row in rows if row.name in names]
    assert [row.name for row in selected] == names
    plan, grant, started, returned, admitted = selected
    assert plan.plan_revision == grant.plan_revision and plan.plan_revision
    assert grant.parent_branch_id == plan.correlation.branch_id
    assert plan.tasks[0].task_id == grant.task_id == started.task_id
    assert grant.assignment_id == started.assignment_id == returned.correlation.delegation_id
    assert len({row.correlation.attempt_id for row in selected[1:]}) == 1
    assert admitted.evidence_refs == returned.evidence_refs


def test_provider_failure_before_delegation_creates_no_specialist_activity():
    """A failed first choice has no fabricated plan, grant or worker acknowledgement."""
    def fail(_):
        raise TimeoutError("private error text")

    _, service, worker, *_ = setup([fail])
    recorder = RecordingObservabilityEventSink()
    worker.event_emitter = AgentEventEmitter(sink=recorder)
    state = start(service)
    result = anyio.run(worker.run_pending, state.conversation_id)
    rows = supervision_observations(result.attempts[0].session_id, recorder.events)
    assert Name.MODEL_CALL_FAILED in [row.name for row in rows]
    assert rows[-1].name is Name.SESSION_FAILED
    assert all(row.tasks is None and row.correlation.delegation_id is None for row in rows)
    assert all("private error text" not in row.model_dump_json() for row in rows)


def test_fixture_preserves_session_local_branches_and_changed_plan():
    """An interruption and an outstanding call do not imply a specialist return."""
    studies = public_fixture()["sessions"]
    owners = set()
    for session, records in studies.items():
        rows = [SupervisionObservation.model_validate(row) for row in records]
        assert {row.correlation.session_id for row in rows} == {session}
        assert [len(row.tasks) for row in rows if row.tasks] == [1, 2]
        grants = [row for row in rows if row.name is Name.DELEGATION_ASSIGNED]
        owners.add(grants[0].assignment_id)
        assert grants[0].plan_revision != grants[1].plan_revision
        assert [row.correlation.call_id for row in rows if row.name is Name.MODEL_CALL_STARTED] == ["call-m", "call-d"]
        assert [row.correlation.branch_id for row in rows if row.name is Name.SPECIALIST_RETURNED] == ["d"]
        assert rows[-1].name is Name.SESSION_INTERRUPTED
    assert len(owners) == 2
    with pytest.raises(ValueError, match="another session"):
        supervision_observations("first", branch_events("first") + branch_events("second"))


def test_redelivery_and_recovery_do_not_invent_a_second_return():
    """Deduplicate transport replay and checkpoint redelivery but reject conflicts."""
    events = branch_events("first")[:-1]
    returned = events[-1]
    replay = returned.model_copy(update={"sequence": returned.sequence + 1})
    rows = supervision_observations("first", [*events, returned, replay])
    assert len(rows) == len(events)
    altered = replay.model_copy(update={"fields": {"status": "blocked"}})
    with pytest.raises(ValueError, match="conflicting returns"):
        supervision_observations("first", [*events, altered])
    partial = supervision_observations("first", events[:3])
    assert partial[-1].name is Name.DELEGATION_ASSIGNED
    assert Name.DELEGATION_STARTED not in [row.name for row in partial]


def test_methods_reopen_reports_the_saved_outcome_without_restarting(monkeypatch):
    """The terminal checkpoint can restore a lost return without duplicating work."""
    run = QuantitativeMethodsAgent.run

    async def reopen(agent, **kwargs):
        first = await run(agent, **kwargs)
        recovered = await run(agent, **kwargs)
        assert first == recovered
        return recovered

    monkeypatch.setattr(QuantitativeMethodsAgent, "run", reopen)
    _, service, worker, *_ = setup([delegate, question, ask_operator])
    recorder = RecordingObservabilityEventSink()
    worker.event_emitter = AgentEventEmitter(sink=recorder)
    result = anyio.run(worker.run_pending, start(service).conversation_id)
    names = [event.name for event in recorder.events]
    assert names.count(Name.DELEGATION_STARTED) == 1
    assert names.count(Name.SPECIALIST_RETURNED) == 2
    rows = supervision_observations(result.attempts[0].session_id, recorder.events)
    assert [row.name for row in rows].count(Name.SPECIALIST_RETURNED) == 1
    assert Name.SPECIALIST_RETURN_ACCEPTED in names


def test_authoring_admission_rejects_foreign_identity_under_the_issued_grant(monkeypatch):
    """A mismatched return cannot supply the rejected observation's identity or evidence."""
    decode = authoring.assignment_return

    def foreign_reply(command, call_id):
        return decode(command, call_id).model_copy(update={"session_id": "foreign-session"})

    monkeypatch.setattr(authoring, "assignment_return", foreign_reply)
    _, service, worker, *_ = setup([delegate, question])
    recorder = RecordingObservabilityEventSink()
    worker.event_emitter = AgentEventEmitter(sink=recorder)
    result = anyio.run(worker.run_pending, start(service).conversation_id)
    rows = supervision_observations(result.attempts[0].session_id, recorder.events)
    grant, = [row for row in rows if row.name is Name.DELEGATION_ASSIGNED]
    rejected, = [row for row in rows if row.name is Name.SPECIALIST_RETURN_REJECTED]
    assert rejected.correlation.attempt_id == grant.correlation.attempt_id
    assert rejected.correlation.branch_id == grant.correlation.branch_id
    assert rejected.error_code == "specialist_return_rejected"
    assert rejected.evidence_refs is None
    assert Name.SPECIALIST_RETURN_ACCEPTED not in [row.name for row in rows]
