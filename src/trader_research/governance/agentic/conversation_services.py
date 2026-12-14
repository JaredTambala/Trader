"""Deterministic admission and recovery for continuing public conversations.

These services persist intent; they never interpret a brief, call a model or
launch a job. A runtime first reserves one attempt, then links the actual
session/jobs. A restart inspects those identities instead of replaying work.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime

from trader_research.foundation import BookLink
from trader_research.foundation.identity import json_payload_hash, stable_research_id

from .conversation import (
    AttemptStatus,
    ConversationAttempt,
    ConversationBusy,
    ConversationConflict,
    ConversationContext,
    ConversationNotFound,
    ConversationStore,
    DispatchStatus,
    PublicConversation,
    PublicIntent,
    PublicTurn,
    QuestionReference,
    TurnCommand,
    TurnDispatch,
    TurnReceipt,
    public_text,
)


class ConversationService:
    """Serve one authenticated owner/scope through an injected atomic store.

    Args:
        store: Durable operational adapter, or in-memory adapter for tests.
        scope_id: Trusted application scope, never taken from a model reply.
        requested_by: Authenticated human identity supplied by the adapter.
        validate_context: Resolve each reference and verify hash, owner and scope.
            It must raise on unavailable, stale or unauthorized evidence. It is
            called again under the conversation lock immediately before dispatch.
        clock: Injectable UTC clock; public history does not use provider time.
    """

    def __init__(
        self,
        store: ConversationStore,
        *,
        scope_id: str,
        requested_by: str,
        validate_context: Callable[[ConversationContext], None],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not scope_id.strip() or not requested_by.strip():
            raise ValueError("authenticated scope and requester are required")
        self.store = store
        self.scope_id = scope_id
        self.requested_by = requested_by
        self.validate_context = validate_context
        self.clock = clock

    def start(self, command: TurnCommand) -> tuple[PublicConversation, TurnReceipt]:
        """Start with an idea and reconnect an identical lost acknowledgement.

        No implementation, dataset or ResearchSession is synthesized. Start with
        source exploration or a direct proposal at revision zero.
        """
        if command.intent not in {PublicIntent.EXPLORE, PublicIntent.PROPOSE} or command.expected_revision != 0:
            raise ValueError("start requires exploration or a proposal at revision zero")
        conversation_id = stable_research_id(
            "conversation",
            {
                "scope_id": self.scope_id,
                "requested_by": self.requested_by,
                "operation_key": command.operation_key,
            },
        )
        self.store.create(
            PublicConversation(
                conversation_id=conversation_id,
                scope_id=self.scope_id,
                requested_by=self.requested_by,
            )
        )
        receipt = self.submit(conversation_id, command)
        return self.read(conversation_id), receipt

    def read(self, conversation_id: str) -> PublicConversation:
        """Read the durable state only for its exact authenticated owner."""
        state = self.store.load(conversation_id)
        self._authorize(state)
        return state

    def history(
        self, conversation_id: str, *, after_sequence: int = 0, limit: int = 50
    ) -> tuple[PublicTurn, ...]:
        """Read an ordered page without using a changing row offset."""
        if after_sequence < 0 or not 1 <= limit <= 100:
            raise ValueError("history requires a nonnegative cursor and limit 1–100")
        if self.store.owner(conversation_id) != (self.scope_id, self.requested_by):
            raise ConversationNotFound(
                "conversation is not available in this authenticated scope"
            )
        return self.store.history(conversation_id, after_sequence, limit)

    def submit(self, conversation_id: str, command: TurnCommand) -> TurnReceipt:
        """Admit a public turn atomically, queueing mutations while work runs.

        Exact receipt replay precedes revision validation. A changed request
        under the same key conflicts even if the original attempt has finished.
        Explanation records an immutable public snapshot and takes no writer.
        Stop, deferral and refusal cancel pending dispatches and request active
        cancellation without fabricating an outcome or adopting a racing completion.
        """
        digest = json_payload_hash(command.model_dump(mode="json"))

        def admit(state: PublicConversation) -> PublicConversation:
            self._authorize(state)
            if _replay(state, command.operation_key, digest):
                return state
            _revision(state, command.expected_revision)
            context = command.context
            if command.intent is PublicIntent.EXPLORE and context.document_editions is None:
                # Resolve under the same lock as admission, after exact receipt replay.
                prior = next((item.context.document_editions for item in reversed(state.turns)
                              if item.role == "human" and item.intent is PublicIntent.EXPLORE), None)
                context = context.model_copy(update={"document_editions": prior})
            self.validate_context(context)
            if command.question is not None:
                _answer_question(state, command)
            turn = PublicTurn(
                turn_id=stable_research_id(
                    "turn",
                    {
                        "conversation_id": conversation_id,
                        "operation_key": command.operation_key,
                    },
                ),
                sequence=len(state.turns) + 1,
                revision=state.revision + 1,
                operation_key=command.operation_key,
                actor=self.requested_by,
                role="human",
                intent=command.intent,
                text=command.text,
                context=context,
                question=command.question,
                created_at=self.clock(),
                snapshot=(
                    state.snapshot().model_copy(update={"selected": command.context})
                    if command.intent is PublicIntent.EXPLAIN
                    else None
                ),
            )
            dispatches, attempts = state.dispatches, state.attempts
            if command.intent is PublicIntent.EXPLAIN:
                disposition = "snapshot"
            elif command.intent in {PublicIntent.STOP, PublicIntent.DEFER, PublicIntent.DECLINE}:
                disposition, reason = {
                    PublicIntent.STOP: ("stop_requested", "stopped by owner"),
                    PublicIntent.DEFER: ("deferred", "deferred by owner"),
                    PublicIntent.DECLINE: ("declined", "declined by owner"),
                }[command.intent]
                dispatches = tuple(
                    item.model_copy(
                        update={"status": DispatchStatus.CANCELLED, "reason": reason}
                    )
                    if item.status in {DispatchStatus.READY, DispatchStatus.QUEUED}
                    else item
                    for item in dispatches
                )
                attempts = tuple(
                    item.model_copy(update={"stop_requested": True})
                    if item.attempt_id == state.active_attempt_id
                    else item
                    for item in attempts
                )
            else:
                status = (
                    DispatchStatus.QUEUED
                    if state.active_attempt_id
                    else DispatchStatus.READY
                )
                disposition = status.value
                dispatches += (TurnDispatch(turn_id=turn.turn_id, status=status),)
            receipt = TurnReceipt(
                operation_key=command.operation_key,
                request_sha256=digest,
                turn_id=turn.turn_id,
                revision=turn.revision,
                disposition=disposition,
            )
            return state.model_copy(
                update={
                    "revision": turn.revision,
                    "context": context,
                    "turns": state.turns + (turn,),
                    "receipts": state.receipts + (receipt,),
                    "dispatches": dispatches,
                    "attempts": attempts,
                }
            )

        state = self.store.mutate(conversation_id, admit)
        return next(
            item
            for item in state.receipts
            if item.operation_key == command.operation_key
        )

    def reserve_attempt(
        self,
        conversation_id: str,
        *,
        turn_id: str,
        writer_id: str,
        expected_revision: int,
    ) -> ConversationAttempt:
        """Fence one attempt before effects; an existing reservation is not replay.

        A caller receiving an existing reserved/running attempt must inspect its
        session/job receipts. Reservation never proves that effects did not run.
        An ambiguous prior attempt blocks new reservations until reconciliation.
        """
        if not writer_id.strip() or len(writer_id) > 200:
            raise ValueError("a bounded writer identity is required")
        failure: list[str] = []

        def reserve(state: PublicConversation) -> PublicConversation:
            self._authorize(state)
            existing = next(
                (item for item in state.attempts if item.turn_id == turn_id), None
            )
            if existing is not None:
                if existing.writer_id != writer_id:
                    raise ConversationBusy("turn already belongs to another writer")
                return state
            _revision(state, expected_revision)
            if state.active_attempt_id is not None:
                raise ConversationBusy(
                    "an active or ambiguous attempt still owns this conversation"
                )
            dispatch = next(
                (item for item in state.dispatches if item.turn_id == turn_id), None
            )
            if dispatch is None or dispatch.status not in {
                DispatchStatus.READY,
                DispatchStatus.QUEUED,
            }:
                raise ConversationConflict("turn is not pending dispatch")
            turn = next(item for item in state.turns if item.turn_id == turn_id)
            reason = None
            if turn.context.selected_ref != state.context.selected_ref:
                reason = "selected object/version changed since submission"
            else:
                try:
                    self.validate_context(turn.context)
                except (ValueError, ConversationConflict, ConversationNotFound):
                    reason = "original context is unavailable or no longer valid"
            if reason:
                failure.append(reason)
                return state.model_copy(
                    update={
                        "revision": state.revision + 1,
                        "dispatches": _dispatch_status(
                            state, turn_id, DispatchStatus.STALE, reason
                        ),
                    }
                )
            attempt = ConversationAttempt(
                attempt_id=stable_research_id(
                    "attempt", {"conversation_id": conversation_id, "turn_id": turn_id}
                ),
                turn_id=turn_id,
                writer_id=writer_id,
                context=turn.context,
            )
            return state.model_copy(
                update={
                    "revision": state.revision + 1,
                    "active_attempt_id": attempt.attempt_id,
                    "attempts": state.attempts + (attempt,),
                    "dispatches": _dispatch_status(
                        state, turn_id, DispatchStatus.DISPATCHED
                    ),
                }
            )

        state = self.store.mutate(conversation_id, reserve)
        if failure:
            raise ConversationConflict(failure[0])
        return next(item for item in state.attempts if item.turn_id == turn_id)

    def link_execution(
        self,
        conversation_id: str,
        *,
        attempt_id: str,
        writer_id: str,
        session_id: str | None = None,
        job_ids: tuple[str, ...] = (),
    ) -> ConversationAttempt:
        """Associate actual bounded execution identities without creating work.

        The runtime supplies canonical IDs after admission. Repeating an exact
        link is safe; an existing session cannot be swapped and jobs may only be
        appended. No link claims that the execution has succeeded.
        """
        if not session_id and not job_ids:
            raise ValueError("link requires an actual session or job identity")
        if any(
            not item.strip() or len(item) > 200
            for item in (*job_ids, *((session_id,) if session_id else ()))
        ):
            raise ValueError("execution identities must be bounded and nonblank")

        def link(
            state: PublicConversation, current: ConversationAttempt
        ) -> ConversationAttempt:
            if current.session_id and session_id not in {None, current.session_id}:
                raise ConversationConflict("attempt session identity cannot change")
            return current.model_copy(
                update={
                    "session_id": session_id or current.session_id,
                    "job_ids": tuple(dict.fromkeys((*current.job_ids, *job_ids))),
                    "status": AttemptStatus.RUNNING,
                }
            )

        return self._update_attempt(conversation_id, attempt_id, writer_id, link)

    def resolve_attempt(
        self,
        conversation_id: str,
        *,
        attempt_id: str,
        writer_id: str,
        status: AttemptStatus,
        outcome: str,
    ) -> ConversationAttempt:
        """Record observed outcome; ambiguity retains the execution fence.

        The runtime must reconcile its actual session/job receipts before this
        call. A completed result remains truthful even if stop raced completion.
        This operation never accepts/adopts a research component.
        """
        status = AttemptStatus(status)
        if status in {AttemptStatus.RESERVED, AttemptStatus.RUNNING}:
            raise ValueError("resolution requires a terminal or ambiguous outcome")
        summary = public_text(outcome)

        def resolve(
            state: PublicConversation, current: ConversationAttempt
        ) -> ConversationAttempt:
            return current.model_copy(update={"status": status, "outcome": summary})

        return self._update_attempt(
            conversation_id, attempt_id, writer_id, resolve, resolving=True
        )

    def record_reply(
        self,
        conversation_id: str,
        *,
        operation_key: str,
        expected_revision: int,
        basis_turn_id: str,
        role: str,
        text: str,
        context: ConversationContext,
        attempt_id: str | None = None,
        writer_id: str | None = None,
        delegation_id: str | None = None,
        question: QuestionReference | None = None,
        book_links: tuple[BookLink, ...] = (),
    ) -> TurnReceipt:
        """Append an explicit public reply from the trusted runtime adapter.

        Human adapters must not expose this runtime method. A reply names its
        actual role/delegation, exact attempt or a prior explanation snapshot.
        Provider transcripts and arbitrary metadata are not accepted arguments.
        """
        text = public_text(text)
        if not role.strip() or role == "human" or len(role) > 100:
            raise ValueError("runtime reply requires an actual agent role")
        if question and (
            question.owner_role != role or question.delegation_id != delegation_id
        ):
            raise ValueError("question owner must match actual reply attribution")
        digest = json_payload_hash(
            {
                "operation_key": operation_key,
                "expected_revision": expected_revision,
                "basis_turn_id": basis_turn_id,
                "role": role,
                **({"book_links": [asdict(link) for link in book_links]} if book_links else {}),
                "text": text,
                "context": context.model_dump(mode="json"),
                "attempt_id": attempt_id,
                "writer_id": writer_id,
                "delegation_id": delegation_id,
                "question": question.model_dump(mode="json") if question else None,
            }
        )

        def reply(state: PublicConversation) -> PublicConversation:
            self._authorize(state)
            if _replay(state, operation_key, digest):
                return state
            _revision(state, expected_revision)
            basis = next(
                (item for item in state.turns if item.turn_id == basis_turn_id), None
            )
            if basis is None or basis.role != "human":
                raise ConversationConflict("reply must name an admitted human turn")
            snapshot = None
            if attempt_id:
                current = _attempt(state, attempt_id, writer_id)
                if (
                    current.turn_id != basis_turn_id
                    or context.selected_ref != current.context.selected_ref
                ):
                    raise ConversationConflict(
                        "reply drifted from its dispatched context"
                    )
            elif basis.intent is PublicIntent.EXPLAIN:
                if (
                    context.selected_ref != basis.context.selected_ref
                    or question is not None
                ):
                    raise ConversationConflict(
                        "snapshot explanation cannot mutate research context"
                    )
                snapshot = basis.snapshot
            else:
                raise ConversationConflict(
                    "research reply requires its reserved attempt"
                )
            self.validate_context(context)
            if question:
                if question.asked_against_revision > state.revision:
                    raise ConversationConflict("question names a future revision")
                if any(
                    item.question and item.question.question_id == question.question_id
                    for item in state.turns
                ):
                    raise ConversationConflict("question identity already exists")
            turn = PublicTurn(
                turn_id=stable_research_id(
                    "turn",
                    {
                        "conversation_id": conversation_id,
                        "operation_key": operation_key,
                    },
                ),
                sequence=len(state.turns) + 1,
                revision=state.revision + 1,
                operation_key=operation_key,
                actor=writer_id or role,
                role=role,
                intent=None,
                text=text,
                context=context,
                created_at=self.clock(),
                attempt_id=attempt_id,
                delegation_id=delegation_id,
                question=question,
                snapshot=snapshot,
                in_reply_to_turn_id=basis_turn_id, book_links=book_links,
            )
            receipt = TurnReceipt(
                operation_key=operation_key,
                request_sha256=digest,
                turn_id=turn.turn_id,
                revision=turn.revision,
                disposition="recorded",
            )
            return state.model_copy(
                update={
                    "revision": turn.revision,
                    "turns": state.turns + (turn,),
                    "receipts": state.receipts + (receipt,),
                }
            )

        state = self.store.mutate(conversation_id, reply)
        return next(
            item for item in state.receipts if item.operation_key == operation_key
        )

    def _authorize(self, state: PublicConversation) -> None:
        if (state.scope_id, state.requested_by) != (self.scope_id, self.requested_by):
            raise ConversationNotFound(
                "conversation is not available in this authenticated scope"
            )

    def _update_attempt(
        self,
        conversation_id: str,
        attempt_id: str,
        writer_id: str,
        update: Callable[
            [PublicConversation, ConversationAttempt], ConversationAttempt
        ],
        *,
        resolving: bool = False,
    ) -> ConversationAttempt:
        def mutate(state: PublicConversation) -> PublicConversation:
            self._authorize(state)
            current = _attempt(state, attempt_id, writer_id)
            proposed = update(state, current)
            if proposed == current:
                return state
            if current.status not in {
                AttemptStatus.RESERVED,
                AttemptStatus.RUNNING,
                AttemptStatus.AMBIGUOUS,
            }:
                raise ConversationConflict("terminal attempt cannot be overwritten")
            if current.status is AttemptStatus.AMBIGUOUS and not resolving:
                raise ConversationConflict(
                    "ambiguous outcome requires reconciliation before new work"
                )
            active = state.active_attempt_id
            if resolving and proposed.status is not AttemptStatus.AMBIGUOUS:
                active = None
            return state.model_copy(
                update={
                    "revision": state.revision + 1,
                    "active_attempt_id": active,
                    "attempts": tuple(
                        proposed if item.attempt_id == attempt_id else item
                        for item in state.attempts
                    ),
                }
            )

        state = self.store.mutate(conversation_id, mutate)
        return next(item for item in state.attempts if item.attempt_id == attempt_id)


def _revision(state: PublicConversation, expected: int) -> None:
    if state.revision != expected:
        raise ConversationConflict(
            f"expected revision {expected}; current revision is {state.revision}"
        )


def _replay(state: PublicConversation, operation_key: str, digest: str) -> bool:
    receipt = next(
        (item for item in state.receipts if item.operation_key == operation_key), None
    )
    if receipt is None:
        return False
    if receipt.request_sha256 != digest:
        raise ConversationConflict(
            "operation key was already used for different content"
        )
    return True


def _dispatch_status(
    state: PublicConversation,
    turn_id: str,
    status: DispatchStatus,
    reason: str | None = None,
) -> tuple[TurnDispatch, ...]:
    return tuple(
        item.model_copy(update={"status": status, "reason": reason})
        if item.turn_id == turn_id
        else item
        for item in state.dispatches
    )


def _attempt(
    state: PublicConversation, attempt_id: str, writer_id: str | None
) -> ConversationAttempt:
    current = next(
        (item for item in state.attempts if item.attempt_id == attempt_id), None
    )
    if current is None or current.writer_id != writer_id:
        raise ConversationConflict("attempt does not belong to this writer")
    return current


def _answer_question(state: PublicConversation, command: TurnCommand) -> None:
    question = command.question
    asked = next(
        (
            item
            for item in state.turns
            if item.role != "human" and item.question == question
        ),
        None,
    )
    if asked is None or asked.context.selected_ref != command.context.selected_ref:
        raise ConversationConflict("answer does not match the exact question/context")
    if state.context.selected_ref != asked.context.selected_ref:
        raise ConversationConflict(
            "question is stale after the selected object changed"
        )
    if any(item.role == "human" and item.question == question for item in state.turns):
        raise ConversationConflict("question already has an answer")
