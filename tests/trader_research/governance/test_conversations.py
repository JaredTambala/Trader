"""Continuing public conversation application contracts.

Subject: Idea-first history, admission, ownership, exact context and recovery.
Level: Deterministic application integration with the real in-memory store.
Collaborators: Canonical artifact references and a resolving context policy;
no model, HTTP/MCP adapter, executor or provider transcript.
Guarantees: Immutable receipts/turns, one attempt writer, explicit queued/stale
work, truthful stop races and bounded redacted public state.
Non-goals: Model judgment and Postgres durability (covered by the adapter suite).
Cohesion: The scenarios exercise one admission state machine; retaining them
together makes the distinction between history and attempt state reviewable.
"""

from dataclasses import replace

import pytest
from pydantic import ValidationError

from trader_research.foundation.artifacts.domain import ArtifactReference
from trader_research.governance.agentic.conversation import (
    AttemptStatus,
    ConversationBusy,
    ConversationConflict,
    ConversationContext,
    ConversationNotFound,
    DispatchStatus,
    PublicIntent,
    QuestionReference,
    TurnCommand,
)
from trader_research.governance.agentic.conversation_services import ConversationService
from trader_research.infrastructure.conversations import InMemoryConversationStore
from trader_research.foundation.artifacts import InMemoryResearchArtifactStore
from trader_research.methodology import ComponentServices
from tests.trader_research.methodology.component_fixtures import definition_payload


def _reference(name: str = "component_a", digest: str = "a" * 64) -> ArtifactReference:
    return ArtifactReference(
        artifact_type="component_definition",
        uri=f"research://postgres/component_definition/{name}",
        metadata={"payload_sha256": digest},
    )


@pytest.fixture
def conversation_setup():
    """Supply a real policy which resolves the permitted exact reference set."""
    known = {_reference().uri: _reference()}
    store = InMemoryConversationStore()

    def validate(context: ConversationContext) -> None:
        for reference in (
            *context.evidence_refs,
            *((context.selected_ref,) if context.selected_ref else ()),
        ):
            if known.get(reference.uri) != reference:
                raise ConversationConflict("reference is stale or outside scope")

    service = ConversationService(
        store, scope_id="private", requested_by="human:jared", validate_context=validate
    )
    return service, store, known


def _command(
    key: str = "idea",
    revision: int = 0,
    intent: PublicIntent = PublicIntent.PROPOSE,
    **values,
) -> TurnCommand:
    return TurnCommand(
        operation_key=key,
        expected_revision=revision,
        intent=intent,
        text=values.pop("text", "Combine momentum and reversal"),
        **values,
    )


def _start_running(
    service: ConversationService, context: ConversationContext = ConversationContext()
):
    state, receipt = service.start(_command(context=context))
    attempt = service.reserve_attempt(
        state.conversation_id,
        turn_id=receipt.turn_id,
        writer_id="worker:one",
        expected_revision=state.revision,
    )
    return state.conversation_id, receipt, attempt


def test_idea_has_no_dummy_artifacts_and_retry_reconnects(conversation_setup) -> None:
    """An idea needs no implementation and exact retry preserves its one turn."""
    service, _, _ = conversation_setup
    command = _command()
    state, receipt = service.start(command)
    assert state.context.selected_ref is None
    assert state.attempts == ()
    assert len(state.turns) == 1
    assert service.start(command) == (state, receipt)
    with pytest.raises(ConversationConflict, match="different content"):
        service.start(_command(text="Changed idea"))
    assert service.read(state.conversation_id) == state


def test_stale_submission_conflicts_but_exact_old_receipt_remains_valid(
    conversation_setup,
) -> None:
    """An acknowledgement can be recovered after later turns without replay."""
    service, _, _ = conversation_setup
    state, first = service.start(_command())
    service.submit(state.conversation_id, _command("next", 1, text="Try equal weights"))
    assert service.submit(state.conversation_id, _command()) == first
    with pytest.raises(ConversationConflict, match="expected revision"):
        service.submit(state.conversation_id, _command("stale", 1))
    assert len(service.read(state.conversation_id).turns) == 2


def test_authentication_scope_protects_reads_writes_and_receipt_replays(
    conversation_setup,
) -> None:
    """Neither another human nor another scope can infer or mutate a conversation."""
    service, store, _ = conversation_setup
    state, _ = service.start(_command())
    for scope, owner in (("private", "human:other"), ("other", "human:jared")):
        outsider = ConversationService(
            store, scope_id=scope, requested_by=owner, validate_context=lambda _: None
        )
        with pytest.raises(ConversationNotFound):
            outsider.read(state.conversation_id)
        with pytest.raises(ConversationNotFound):
            outsider.submit(state.conversation_id, _command())
        with pytest.raises(ConversationNotFound):
            outsider.history(state.conversation_id)


def test_explanation_records_bounded_snapshot_without_competing_writer(
    conversation_setup,
) -> None:
    """Busy explanation names the observed revision and cannot reserve execution."""
    service, _, _ = conversation_setup
    conversation_id, _, attempt = _start_running(service)
    before = service.read(conversation_id)
    receipt = service.submit(
        conversation_id,
        _command(
            "explain", before.revision, PublicIntent.EXPLAIN, text="What is happening?"
        ),
    )
    state = service.read(conversation_id)
    explanation = state.turns[-1]
    assert receipt.disposition == "snapshot"
    assert explanation.snapshot.revision == before.revision
    assert explanation.snapshot.active_attempt_id == attempt.attempt_id
    assert state.attempts == before.attempts
    assert "turns" not in explanation.snapshot.model_dump()
    service.record_reply(
        conversation_id,
        operation_key="reply",
        expected_revision=state.revision,
        basis_turn_id=receipt.turn_id,
        role="research_coordinator",
        text="The reserved attempt is waiting to start.",
        context=ConversationContext(),
    )
    assert service.read(conversation_id).turns[-1].snapshot == explanation.snapshot
    with pytest.raises(ConversationBusy):
        service.reserve_attempt(
            conversation_id,
            turn_id=receipt.turn_id,
            writer_id="worker:two",
            expected_revision=service.read(conversation_id).revision,
        )


def test_busy_mutation_queues_then_creates_a_distinct_attempt(
    conversation_setup,
) -> None:
    """Completed attempts remain linked when a follow-up starts a new bounded run."""
    service, _, _ = conversation_setup
    conversation_id, _, attempt = _start_running(service)
    service.link_execution(
        conversation_id,
        attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id,
        session_id="session:one",
        job_ids=("job:one",),
    )
    receipt = service.submit(
        conversation_id, _command("followup", service.read(conversation_id).revision)
    )
    assert receipt.disposition == "queued"
    with pytest.raises(ConversationBusy):
        service.reserve_attempt(
            conversation_id,
            turn_id=receipt.turn_id,
            writer_id="worker:two",
            expected_revision=service.read(conversation_id).revision,
        )
    service.resolve_attempt(
        conversation_id,
        attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id,
        status=AttemptStatus.SUCCEEDED,
        outcome="First checks completed.",
    )
    second = service.reserve_attempt(
        conversation_id,
        turn_id=receipt.turn_id,
        writer_id="worker:two",
        expected_revision=service.read(conversation_id).revision,
    )
    state = service.read(conversation_id)
    assert len(state.attempts) == 2
    assert state.attempts[0].session_id == "session:one"
    assert state.attempts[0].job_ids == ("job:one",)
    assert second.attempt_id != attempt.attempt_id


def test_exact_context_is_frozen_and_revalidated_before_dispatch(
    conversation_setup,
) -> None:
    """Stale queued references never execute even when submission was valid."""
    service, _, known = conversation_setup
    reference = _reference()
    context = ConversationContext(selected_ref=reference)
    state, receipt = service.start(_command(context=context))
    reference.metadata["payload_sha256"] = "b" * 64
    assert context.selected_ref.metadata["payload_sha256"] == "a" * 64
    with pytest.raises(TypeError):
        context.selected_ref.metadata["payload_sha256"] = "c" * 64
    known.clear()
    with pytest.raises(ConversationConflict, match="no longer valid"):
        service.reserve_attempt(
            state.conversation_id,
            turn_id=receipt.turn_id,
            writer_id="worker:one",
            expected_revision=1,
        )
    recovered = service.read(state.conversation_id)
    assert recovered.dispatches[0].status is DispatchStatus.STALE
    assert recovered.attempts == ()
    assert recovered.turns == state.turns


def test_selection_in_another_turn_does_not_retarget_running_work(
    conversation_setup,
) -> None:
    """Selection changes leave captured attempt context untouched and stale old work."""
    service, _, known = conversation_setup
    first_context = ConversationContext(selected_ref=_reference())
    second_ref = _reference("component_b", "b" * 64)
    known[second_ref.uri] = second_ref
    conversation_id, _, attempt = _start_running(service, first_context)
    queued = service.submit(
        conversation_id,
        _command(
            "old-followup",
            service.read(conversation_id).revision,
            context=first_context,
        ),
    )
    service.submit(
        conversation_id,
        _command(
            "new-selection",
            service.read(conversation_id).revision,
            context=ConversationContext(selected_ref=second_ref),
        ),
    )
    assert service.read(conversation_id).attempts[0].context == first_context
    service.resolve_attempt(
        conversation_id,
        attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id,
        status=AttemptStatus.SUCCEEDED,
        outcome="Done.",
    )
    with pytest.raises(ConversationConflict, match="selected object/version changed"):
        service.reserve_attempt(
            conversation_id,
            turn_id=queued.turn_id,
            writer_id="worker:two",
            expected_revision=service.read(conversation_id).revision,
        )


def test_stop_cancels_queue_but_preserves_a_racing_success(conversation_setup) -> None:
    """Stop requests supported cancellation without inventing an execution result."""
    service, _, _ = conversation_setup
    conversation_id, _, attempt = _start_running(service)
    queued = service.submit(
        conversation_id, _command("queued", service.read(conversation_id).revision)
    )
    service.submit(
        conversation_id,
        _command(
            "stop",
            service.read(conversation_id).revision,
            PublicIntent.STOP,
            text="Stop here",
        ),
    )
    state = service.read(conversation_id)
    assert state.attempts[0].stop_requested
    assert state.attempts[0].status is AttemptStatus.RESERVED
    assert (
        next(item for item in state.dispatches if item.turn_id == queued.turn_id).status
        is DispatchStatus.CANCELLED
    )
    resolved = service.resolve_attempt(
        conversation_id,
        attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id,
        status=AttemptStatus.SUCCEEDED,
        outcome="Completed before cancellation.",
    )
    assert resolved.stop_requested and resolved.status is AttemptStatus.SUCCEEDED
    assert service.read(conversation_id).active_attempt_id is None
    with pytest.raises(ConversationConflict, match="not pending"):
        service.reserve_attempt(
            conversation_id,
            turn_id=queued.turn_id,
            writer_id="worker:two",
            expected_revision=service.read(conversation_id).revision,
        )


def test_ambiguous_recovery_retains_fence_until_observed_resolution(
    conversation_setup,
) -> None:
    """Losing a worker cannot silently release its conversation for replay."""
    service, store, _ = conversation_setup
    conversation_id, receipt, attempt = _start_running(service)
    restarted = ConversationService(
        store,
        scope_id=service.scope_id,
        requested_by=service.requested_by,
        validate_context=service.validate_context,
    )
    assert (
        restarted.reserve_attempt(
            conversation_id,
            turn_id=receipt.turn_id,
            writer_id=attempt.writer_id,
            expected_revision=0,
        )
        == attempt
    )
    restarted.resolve_attempt(
        conversation_id,
        attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id,
        status=AttemptStatus.AMBIGUOUS,
        outcome="Worker stopped before acknowledgement.",
    )
    queued = restarted.submit(
        conversation_id, _command("retry", restarted.read(conversation_id).revision)
    )
    with pytest.raises(ConversationBusy):
        restarted.reserve_attempt(
            conversation_id,
            turn_id=queued.turn_id,
            writer_id="worker:two",
            expected_revision=restarted.read(conversation_id).revision,
        )
    with pytest.raises(ConversationConflict, match="reconciliation"):
        restarted.link_execution(
            conversation_id,
            attempt_id=attempt.attempt_id,
            writer_id=attempt.writer_id,
            job_ids=("new",),
        )
    restarted.resolve_attempt(
        conversation_id,
        attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id,
        status=AttemptStatus.FAILED,
        outcome="Verified terminal job failure.",
    )
    assert restarted.read(conversation_id).active_attempt_id is None


def test_attempt_links_and_terminal_outcomes_cannot_be_rewritten(
    conversation_setup,
) -> None:
    """Identity drift, rival writers and terminal rewrites fail visibly."""
    service, _, _ = conversation_setup
    conversation_id, _, attempt = _start_running(service)
    service.link_execution(
        conversation_id,
        attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id,
        session_id="one",
    )
    with pytest.raises(ConversationConflict, match="identity cannot change"):
        service.link_execution(
            conversation_id,
            attempt_id=attempt.attempt_id,
            writer_id=attempt.writer_id,
            session_id="two",
        )
    with pytest.raises(ConversationConflict, match="this writer"):
        service.resolve_attempt(
            conversation_id,
            attempt_id=attempt.attempt_id,
            writer_id="rival",
            status=AttemptStatus.SUCCEEDED,
            outcome="Not my result",
        )
    service.resolve_attempt(
        conversation_id,
        attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id,
        status=AttemptStatus.FAILED,
        outcome="Failed.",
    )
    with pytest.raises(ConversationConflict, match="terminal"):
        service.resolve_attempt(
            conversation_id,
            attempt_id=attempt.attempt_id,
            writer_id=attempt.writer_id,
            status=AttemptStatus.SUCCEEDED,
            outcome="Changed result.",
        )


def test_specialist_answer_binds_question_role_delegation_and_exact_context(
    conversation_setup,
) -> None:
    """An answer cannot substitute another specialist or answer a stale successor."""
    service, _, _ = conversation_setup
    context = ConversationContext(selected_ref=_reference())
    conversation_id, basis, attempt = _start_running(service, context)
    question = QuestionReference(
        question_id="q:missing",
        owner_role="quantitative_methods",
        delegation_id="delegate:methods",
        asked_against_revision=2,
        unresolved_field="missing_signal",
        alternatives=("Keep cash; less exposure.", "Reject the run; no output."),
    )
    service.record_reply(
        conversation_id,
        operation_key="question",
        expected_revision=2,
        basis_turn_id=basis.turn_id,
        role=question.owner_role,
        delegation_id=question.delegation_id,
        text="How should missing reversal values behave?",
        context=context,
        question=question,
        attempt_id=attempt.attempt_id,
        writer_id=attempt.writer_id,
    )
    wrong = question.model_copy(update={"delegation_id": "other"})
    with pytest.raises(ConversationConflict, match="exact question"):
        service.submit(
            conversation_id,
            _command(
                "wrong-answer", 3, PublicIntent.ANSWER, question=wrong, context=context
            ),
        )
    answer = _command(
        "answer",
        3,
        PublicIntent.ANSWER,
        question=question,
        context=context,
        text="Keep cash",
    )
    receipt = service.submit(conversation_id, answer)
    assert receipt.disposition == "queued"
    assert service.submit(conversation_id, answer) == receipt
    with pytest.raises(ConversationConflict, match="already has an answer"):
        service.submit(
            conversation_id,
            _command(
                "double-answer",
                4,
                PublicIntent.ANSWER,
                question=question,
                context=context,
            ),
        )


def test_unknown_fields_hidden_blocks_and_reference_metadata_are_not_retained(
    conversation_setup,
) -> None:
    """The persistence boundary excludes provider envelopes and redacts public secrets."""
    service, _, _ = conversation_setup
    with pytest.raises(ValidationError, match="Extra inputs"):
        TurnCommand.model_validate(
            {**_command().model_dump(), "provider_messages": [{"reasoning": "hidden"}]}
        )
    with pytest.raises(ValidationError, match="metadata"):
        ConversationContext(
            selected_ref=replace(
                _reference(), metadata={**_reference().metadata, "prompt": "raw"}
            )
        )
    state, _ = service.start(
        _command(
            text="Public idea <think>private chain</think> api_key=abc123 Bearer xyz456"
        )
    )
    payload = state.model_dump_json()
    assert "private chain" not in payload
    assert "abc123" not in payload
    assert "xyz456" not in payload
    assert "[redacted]" in payload


def test_store_rejects_public_history_rewrites(conversation_setup) -> None:
    """Append-only invariants remain enforced beneath the application service."""
    service, store, _ = conversation_setup
    state, _ = service.start(_command())
    with pytest.raises(ConversationConflict, match="turns are immutable"):
        store.mutate(
            state.conversation_id,
            lambda current: current.model_copy(
                update={
                    "revision": current.revision + 1,
                    "turns": (
                        current.turns[0].model_copy(update={"text": "rewritten"}),
                    ),
                }
            ),
        )
    assert service.read(state.conversation_id) == state


def test_history_uses_stable_bounded_sequence_pages(conversation_setup) -> None:
    """New turns do not shift the cursor for an already-read history page."""
    service, _, _ = conversation_setup
    state, _ = service.start(_command())
    for index in range(1, 5):
        service.submit(
            state.conversation_id,
            _command(f"turn:{index}", index, PublicIntent.EXPLAIN),
        )
    assert [
        item.sequence for item in service.history(state.conversation_id, limit=2)
    ] == [1, 2]
    assert [
        item.sequence
        for item in service.history(state.conversation_id, after_sequence=2, limit=2)
    ] == [3, 4]
    with pytest.raises(ValueError, match="limit"):
        service.history(state.conversation_id, limit=101)


def test_actual_component_pin_is_accepted_without_an_identity_alias() -> None:
    """The component service's real reference passes directly through conversation context."""
    components = ComponentServices(
        InMemoryResearchArtifactStore(),
        requested_by="human:jared",
        scope_id="private",
        actor="methods",
    )
    defined = components.define(definition_payload())
    assert defined.ok
    reference = ArtifactReference(**defined.artifacts["definition"])
    assert set(reference.metadata) == {"payload_sha256"}

    def resolve(context):
        if context.selected_ref and not components.get(context.selected_ref).ok:
            raise ConversationConflict("component is unavailable")

    service = ConversationService(
        InMemoryConversationStore(),
        scope_id="private",
        requested_by="human:jared",
        validate_context=resolve,
    )
    state, _ = service.start(
        _command(context=ConversationContext(selected_ref=reference))
    )
    assert state.context.selected_ref.to_dict() == reference.to_dict()
