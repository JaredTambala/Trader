"""Conversation recovery, interruption and untrusted-return boundaries.

Subject: The same public worker reopening actual graph and domain state.
Level: Application workflow integration with explicit fault injection.
Collaborators: Real SDK transport, formal services and in-memory checkpoints;
scripted model choices and deliberately interrupted acknowledgements.
Guarantees: Exact immutable replay, no duplicate public reply, bounded explanation
execution, preserved negative evidence, and no stale or malformed dispatch.
Non-goals: Real-model quality, managed source execution and process durability.
"""

import asyncio
from contextlib import asynccontextmanager

import anyio
import httpx
import pytest

from trader_agents.specialists.quantitative_methods import QuantitativeMethodsAgent
from trader_agents.specialists.strategy_engineering import StrategyEngineeringAgent
from trader_agents.model_runtime.middleware import NativeEffectUncertain
from trader_agents.contracts.authoring import AuthoringCheckpoint
from trader_research.governance import AttemptStatus, PublicIntent, TurnCommand
from tests.trader_agents.application_runtime.support.conversation import (
    ask_operator, delegate, question, setup, start, proposal_sequence,
)
from tests.trader_agents.support.native_model import native_final, native_tool_call


class ProcessInterrupted(BaseException):
    """Test-only process loss after an actual committed domain effect."""


def contains_interruption(error):
    """Recognize the deliberate failure through actual SDK task-group cleanup."""
    return isinstance(error, ProcessInterrupted) or isinstance(error, BaseExceptionGroup) and any(
        contains_interruption(item) for item in error.exceptions)


def test_committed_semantic_write_recovers_through_real_transport():
    """A fresh worker replays the same immutable proposal after losing its reply."""
    def interrupt(role, name, result):
        if name == "research_define_component":
            assert result["structuredContent"]["ok"]
            raise ProcessInterrupted()
    # Exercise a 180-second SDK ceiling. Fund the original crash reservation
    # and bounded recovery upfront; resuming never increases the grant.
    canonical, service, worker, _, _, calls = setup(proposal_sequence()[:2], after_call=interrupt, duration_seconds=600, read_timeout_seconds=180)
    state = start(service)
    with pytest.raises(BaseException) as caught:
        anyio.run(worker.run_pending, state.conversation_id)
    assert contains_interruption(caught.value)
    assert service.read(state.conversation_id).active_attempt_id is not None
    _, _, recovered, script, _, replay_calls = setup(proposal_sequence()[2:], canonical=canonical,
        conversations=service.store, checkpointer=worker.checkpointer, duration_seconds=600, read_timeout_seconds=180)
    result = anyio.run(recovered.run_pending, state.conversation_id)
    assert result.attempts[0].status is AttemptStatus.SUCCEEDED, result.attempts
    original = next(item[2]["structuredContent"] for item in calls if item[1] == "research_define_component")
    replay = next(item[2]["structuredContent"] for item in replay_calls if item[1] == "research_define_component")
    assert replay["artifacts"] == original["artifacts"]
    assert replay["data"]["working_id"] == original["data"]["working_id"]
    assert len(script.requests) == 4 and len(result.attempts) == 1


def test_committed_semantic_write_cannot_replay_an_exhausted_crash_allowance():
    """An exhausted Methods grant admits neither new research nor another model choice."""
    def interrupt(role, name, result):
        if name == "research_define_component":
            assert result["structuredContent"]["ok"]
            raise ProcessInterrupted()
    # Preserve enough time for the required Supervisor review while capping
    # the Methods grant below one full 180-second MCP command reservation.
    duration_seconds = 480
    canonical, service, worker, _, _, calls = setup(proposal_sequence()[:2], after_call=interrupt,
        duration_seconds=duration_seconds, read_timeout_seconds=180)
    state = start(service)
    with pytest.raises(BaseException) as caught:
        anyio.run(worker.run_pending, state.conversation_id)
    assert contains_interruption(caught.value)
    _, _, recovered, script, _, replay_calls = setup([], canonical=canonical,
        conversations=service.store, checkpointer=worker.checkpointer, duration_seconds=duration_seconds, read_timeout_seconds=180)
    result = anyio.run(recovered.run_pending, state.conversation_id)
    assert result.attempts[0].status is AttemptStatus.FAILED
    assert not script.requests
    assert [name for _, name, _ in replay_calls] == ["research_record_agent_decision"]
    assert sum(name == "research_define_component" for _, name, _ in calls) == 1
    checkpoint = anyio.run(recovered._checkpoint, result.attempts[0].session_id)
    specialist, = checkpoint["specialist_returns"]
    delegation, = checkpoint["delegations"]
    assert specialist["budget_used"]["duration_ms"] == delegation["reserved_duration_ms"]
    assert specialist["blockers"][0]["code"] == "execution_budget_exhausted"
    assert checkpoint["budget_usage"]["duration_ms"] <= duration_seconds * 1_000


def test_lost_public_reply_reopens_terminal_graph_without_model_calls(monkeypatch):
    """A committed reply is recovered once before the original conversation fence is released."""
    canonical, service, worker, _, _, _ = setup([delegate, question, ask_operator])
    state = start(service)
    original = service.record_reply
    def interrupt(*args, **kwargs):
        result = original(*args, **kwargs)
        if kwargs["role"] == "research_coordinator":
            raise ProcessInterrupted()
        return result
    monkeypatch.setattr(service, "record_reply", interrupt)
    with pytest.raises(BaseException) as caught:
        anyio.run(worker.run_pending, state.conversation_id)
    assert contains_interruption(caught.value)
    _, _, recovered, script, _, calls = setup([], canonical=canonical,
        conversations=service.store, checkpointer=worker.checkpointer)
    result = anyio.run(recovered.run_pending, state.conversation_id)
    assert len(result.turns) == 3 and len(result.attempts) == 1
    assert result.attempts[0].status is AttemptStatus.SUCCEEDED and not script.requests and not calls


def test_answer_queued_during_publication_starts_after_original_attempt(monkeypatch):
    """A genuine question can be answered while its old attempt is finishing without a second writer."""
    _, service, worker, script, _, _ = setup([delegate, question, ask_operator, delegate, question, ask_operator])
    state = start(service)
    original = service.record_reply
    queued = []
    def answer_now(*args, **kwargs):
        result = original(*args, **kwargs)
        if kwargs.get("question") and not queued:
            current = service.read(state.conversation_id)
            assert current.active_attempt_id == kwargs["attempt_id"]
            receipt = service.submit(state.conversation_id, TurnCommand(operation_key="queued-answer",
                expected_revision=current.revision, intent=PublicIntent.ANSWER, text="63 sessions",
                context=kwargs["context"], question=kwargs["question"]))
            queued.append(receipt)
            assert receipt.disposition == "queued"
        return result
    monkeypatch.setattr(service, "record_reply", answer_now)
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert len(result.attempts) == 2 and not result.active_attempt_id
    assert all(item.status is AttemptStatus.SUCCEEDED for item in result.attempts)
    assert len(script.requests) == 6


def test_stop_after_thinking_prevents_semantic_write():
    """The actual owner stop flag is rechecked before a proposed semantic effect."""
    def stop(public):
        current = service.read(state.conversation_id)
        service.submit(state.conversation_id, TurnCommand(operation_key="stop", expected_revision=current.revision,
            intent=PublicIntent.STOP, text="Stop this attempt."))
        return question(public)
    _, service, worker, _, _, calls = setup([delegate, stop])
    state = start(service)
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert result.attempts[0].status is AttemptStatus.CANCELLED
    assert [name for _, name, _ in calls] == ["research_create_agent_session"]
    assert not any(turn.role != "human" for turn in result.turns)


@pytest.mark.parametrize("pin", [None, "not-a-reference", [], {"uri": "bad", "metadata": []}])
def test_malformed_model_read_stops_without_stranding_attempt(pin):
    """Malformed tool arguments become an actionable policy failure before transport dispatch."""
    def malformed(_public):
        return native_tool_call("research_get_component", {"definition_ref": pin}, call_id="read")
    _, service, worker, _, _, calls = setup([malformed])
    state = start(service)
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert result.attempts[0].status is AttemptStatus.FAILED and not result.active_attempt_id
    assert not any(name == "research_get_component" for _, name, _ in calls)


def test_wrong_specialist_pin_is_retained_as_failure_but_never_cited(monkeypatch):
    """Independent owner/hash verification prevents a corrupt return entering a decision receipt."""
    actual = QuantitativeMethodsAgent.run
    async def corrupt(self, **kwargs):
        returned = await actual(self, **kwargs)
        pins = list(returned.evidence_refs)
        pins[0] = pins[0].model_copy(update={"payload_sha256": "f" * 64})
        return returned.model_copy(update={"evidence_refs": pins})
    monkeypatch.setattr(QuantitativeMethodsAgent, "run", corrupt)
    _, service, worker, script, _, calls = setup(proposal_sequence()[:-1])
    state = start(service)
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert result.attempts[0].status is AttemptStatus.FAILED
    checkpoint = anyio.run(worker._checkpoint, result.attempts[0].session_id)
    assert checkpoint["specialist_returns"][0]["evidence_refs"][0]["payload_sha256"] == "f" * 64
    assert checkpoint["decision"]["cited_evidence_refs"] == []
    assert checkpoint["authoring"]["verified_delegation_ids"] == []
    assert not any(turn.role == "quant_methods_agent" for turn in result.turns)
    assert len(script.requests) == 5
    assert not any(name == "research_read_artifact" for _, name, _ in calls)


def test_competing_explanations_share_one_checkpoint():
    """Competing hosts share one model answer without taking the research attempt fence."""
    def explain(public):
        return native_final("SnapshotExplanation", {"snapshot_revision": public["snapshot"]["revision"],
            "text": "The saved idea was waiting for research."})
    canonical, service, worker, script, _, _ = setup([explain])
    state = start(service)
    receipt = service.submit(state.conversation_id, TurnCommand(operation_key="explain", expected_revision=state.revision,
        intent=PublicIntent.EXPLAIN, text="What happened at that point?"))
    _, _, second, empty, _, _ = setup([], canonical=canonical, conversations=service.store, checkpointer=worker.checkpointer)
    async def concurrent():
        first = asyncio.create_task(worker.run_turn(state.conversation_id, receipt.turn_id))
        await asyncio.sleep(0)
        following = asyncio.create_task(second.run_turn(state.conversation_id, receipt.turn_id))
        return await asyncio.gather(first, following)
    results = anyio.run(concurrent)
    assert results[0] == results[1] and len(script.requests) == 1 and not empty.requests
    assert len(results[0].turns) == 3 and not results[0].attempts


@pytest.mark.parametrize("stopped", [False, True])
def test_host_open_failure_is_resolved_under_the_existing_writer(stopped):
    """Connection admission failure cannot leave a stopped or unavailable turn reserved forever."""
    _, service, worker, script, _, _ = setup([])
    state = start(service)
    @asynccontextmanager
    async def unavailable(context, invocation):
        if stopped:
            current = service.read(state.conversation_id)
            service.submit(state.conversation_id, TurnCommand(operation_key="stop-at-open",
                expected_revision=current.revision, intent=PublicIntent.STOP, text="Stop before tools open."))
            raise ValueError("trusted host rejected the now-stopped attempt")
        raise OSError("tool transport unavailable")
        yield  # pragma: no cover - establishes the deliberately failed context protocol
    worker.open_mcp = unavailable
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert result.attempts[0].status is (AttemptStatus.CANCELLED if stopped else AttemptStatus.FAILED)
    assert result.active_attempt_id is None and not script.requests


def test_explanation_publication_loss_recovers_the_retained_answer(monkeypatch):
    """An answer already checkpointed before publication never spends another model call."""
    def explain(public):
        return native_final("SnapshotExplanation", {"snapshot_revision": public["snapshot"]["revision"],
            "text": "At that point, the idea was waiting for research."})
    canonical, service, worker, script, _, _ = setup([explain])
    state = start(service)
    receipt = service.submit(state.conversation_id, TurnCommand(operation_key="explain", expected_revision=state.revision,
        intent=PublicIntent.EXPLAIN, text="Explain the saved progress."))
    def interrupt(*args, **kwargs):
        raise ProcessInterrupted()
    monkeypatch.setattr(worker, "_reply", interrupt)
    with pytest.raises(ProcessInterrupted):
        anyio.run(worker.run_turn, state.conversation_id, receipt.turn_id)
    _, _, recovered, empty, _, calls = setup([], canonical=canonical,
        conversations=service.store, checkpointer=worker.checkpointer)
    result = anyio.run(recovered.run_turn, state.conversation_id, receipt.turn_id)
    assert len(script.requests) == 1 and not empty.requests and not calls
    assert result.turns[-1].text == "At that point, the idea was waiting for research."
    assert not result.attempts


def test_unknown_source_outcome_keeps_fence_without_automatic_research(monkeypatch):
    """An uncertain source boundary with no proven terminal reservation performs no recovery work."""
    from tests.trader_research.experiments.support.component_authoring import bar_context
    from tests.trader_research.governance.support.component_decisions import authorize, context
    canonical, service, worker, script, _, calls = setup([
        lambda public: delegate(public, role="strategy_engineering", kind=None, mutation=True)],
        canonical=bar_context(context(), with_grant=False))
    authorize(canonical)
    state = start(service, selected=canonical["definition"])
    async def uncertain(self, **kwargs):
        raise NativeEffectUncertain(requires_source_reconciliation=True)
    monkeypatch.setattr(StrategyEngineeringAgent, "run", uncertain)
    first = anyio.run(worker.run_turn, state.conversation_id, state.turns[0].turn_id)
    assert first.attempts[0].status is AttemptStatus.AMBIGUOUS and first.active_attempt_id
    checkpoint = anyio.run(worker._checkpoint, first.attempts[0].session_id)
    invocation = AuthoringCheckpoint.model_validate(checkpoint["authoring"]).invocation
    assert not anyio.run(worker.reconciliation_ready, invocation)
    counts = (len(script.requests), len(calls))
    again = anyio.run(worker.run_pending, state.conversation_id)
    assert again == first and (len(script.requests), len(calls)) == counts


def test_failed_explanation_is_a_system_reply_and_does_not_starve_research():
    """Provider failure retains charged usage while a fresh worker advances the queued idea."""
    from trader_agents.checkpointing import coordinator_thread_config
    from trader_agents.model_runtime.providers import open_chat_model
    from trader_research.foundation import stable_research_id
    canonical, service, worker, _, _, _ = setup([])
    profile = worker.model_profiles.get(worker.policy.model_profile_id)
    generations = []

    def unavailable(request):
        if request.method == "GET":
            return httpx.Response(200, json={"models": [{"name": profile.model, "digest": profile.model_revision}]})
        generations.append(request.url.path)
        raise httpx.ReadError("private provider diagnostic must not enter public history")

    state = start(service)
    receipt = service.submit(state.conversation_id, TurnCommand(operation_key="explain", expected_revision=state.revision,
        intent=PublicIntent.EXPLAIN, text="Explain the saved progress."))
    async def run_failed_request():
        async with open_chat_model(profile, environment={}, transport=httpx.MockTransport(unavailable)) as model:
            worker.model = model
            return await worker.run_turn(state.conversation_id, receipt.turn_id)

    failed = anyio.run(run_failed_request)
    notice = failed.turns[-1]
    assert notice.role == "system" and "explanation_provider_failed" in notice.text
    assert "private provider" not in str(failed)
    assert notice.snapshot.revision == state.revision and not failed.attempts
    identity = stable_research_id("explanation", {"conversation_id": state.conversation_id, "turn_id": receipt.turn_id})
    saved = anyio.run(worker.checkpointer.aget_tuple, coordinator_thread_config(identity))
    assert saved.checkpoint["channel_values"]["budget_usage"]["model_calls"] >= 1
    assert saved.checkpoint["channel_values"]["failure"]["code"] == "model_call_failed"
    _, _, recovered, successor, _, _ = setup([delegate, question, ask_operator], canonical=canonical,
        conversations=service.store, checkpointer=worker.checkpointer)
    result = anyio.run(recovered.run_pending, state.conversation_id)
    assert result.attempts[0].status is AttemptStatus.SUCCEEDED
    assert generations == ["/api/chat"] and len(successor.requests) == 3
    assert sum(item.in_reply_to_turn_id == receipt.turn_id for item in result.turns) == 1
