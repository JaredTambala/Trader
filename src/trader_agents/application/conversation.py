"""Consume durable human turns through the existing Coordinator and specialists.

The HTTP boundary records intent. This worker owns bounded execution, uses the
existing session writer and checkpoints, and appends only deliberate public
replies. Human component decisions remain separate authenticated commands.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langchain_core.language_models import BaseChatModel

from trader_research.foundation import BookLink, stable_research_id
from trader_research.governance import (
    AttemptStatus, ComponentDecisionDenied, ComponentDecisionService, ConversationAttempt, ConversationContext, ConversationConflict,
    ConversationService, DispatchStatus, PublicConversation, PublicIntent, PublicTurn,
    QuestionReference, ResearchSession,
)

from trader_agents.checkpointing import coordinator_thread_config
from trader_agents.checkpointing.session_writer import SessionWriterBusyError, SessionWriterLostError
from trader_agents.contracts.authoring import (
    AuthoringCheckpoint, AuthoringDelegationChoice, AuthoringHostPolicy, AuthoringInvocation, PriorClarification, PriorExplorationTurn,
)
from trader_agents.contracts.domain import AgentRole, AgenticSliceResult, SpecialistDelegation, SpecialistReturn
from trader_agents.contracts.methods import MethodsQuestion, MethodsQuestionAnswer
from trader_agents.coordination.assignment import selected_result
from trader_agents.coordination.source_review import observed_books
from trader_agents.coordination.coordinator import ResearchCoordinator
from trader_agents.coordination.proposal_review import ProposalReview
from trader_agents.mcp.catalogue import ToolCatalogue
from trader_agents.mcp.policy import PolicyViolation
from trader_agents.model_runtime.middleware import NativeEffectUncertain, validate_pending_command
from trader_agents.model_runtime.native_state import AgentInvocationPins, NATIVE_CHECKPOINT_VERSION
from trader_agents.model_runtime.profiles import AgentProgramRegistry, ModelProfileRegistry
from trader_agents.observability.emitter import AgentEventEmitter

from .authoring_binding import (
    BoundAuthoringExecution, COMPONENT_EVIDENCE_TYPES, OpenAuthoringMcp, artifact_reference, tool_context,
    authoring_reconciliation_ready,
    terminal_authoring_reservations,
)
from .runtime import AgenticResearchRuntime
from .ownership import hold_execution_writer


def _clarification_history(state: PublicConversation, turn: PublicTurn) -> tuple[PublicTurn, list[PriorClarification]]:
    """Follow only this reply chain, newest answer first, to its opening human turn."""
    clarifications: list[PriorClarification] = []
    basis = turn
    by_id = {item.turn_id: item for item in state.turns}
    questions = {item.question.question_id: item for item in state.turns
                 if item.question and item.role == AgentRole.QUANTITATIVE_METHODS.value}
    while True:
        if basis.intent is PublicIntent.REVISE:
            previous = next((item for item in reversed(state.turns)
                             if item.role == "human" and item.sequence < basis.sequence), None)
            if (previous is not None and previous.intent is PublicIntent.ANSWER and previous.context == basis.context
                    and any(attempt.turn_id == previous.turn_id and attempt.status is AttemptStatus.FAILED
                            for attempt in state.attempts)):
                basis = previous
        if basis.intent is not PublicIntent.ANSWER:
            break
        asked = questions.get(basis.question.question_id) if basis.question else None
        if (asked is None or asked.question is None or basis.question is None or asked.question != basis.question
                or asked.context.selected_ref != basis.context.selected_ref
                or asked.question.owner_role != AgentRole.QUANTITATIVE_METHODS.value
                or asked.delegation_id != basis.question.delegation_id
                or asked.revision >= basis.revision):
            raise ConversationConflict("answer lacks its actual earlier Methods question and exact context")
        original = by_id.get(asked.in_reply_to_turn_id) if asked.in_reply_to_turn_id else None
        if (original is None or original.role != "human"
                or original.revision != asked.question.asked_against_revision
                or original.revision >= asked.revision):
            raise ConversationConflict("question lost its original admitted human basis")
        reply = MethodsQuestionAnswer(question_id=asked.question.question_id,
            field_path=asked.question.unresolved_field, asked_against_revision=original.revision,
            answer_event_id=basis.turn_id, resulting_revision=basis.revision, answer=basis.text)
        clarifications.append(PriorClarification(question_text=asked.text, reply=reply))
        basis = original
    return basis, clarifications


def _recent_exploration(state: PublicConversation, turn: PublicTurn) -> tuple[PublicTurn, ...]:
    if turn.intent not in {PublicIntent.EXPLORE, PublicIntent.PROPOSE}:
        return ()
    prior = tuple(item for item in state.turns if item.sequence < turn.sequence)
    editions = turn.context.document_editions
    explorations = {item.turn_id for item in prior if item.role == "human" and item.intent is PublicIntent.EXPLORE
                    and (not editions or item.context.document_editions and
                         set(item.context.document_editions).issubset(editions))}
    if not explorations:
        return ()
    return tuple(item for item in prior if
        item.turn_id in explorations
        or (not editions and item.role == "human" and item.intent in {PublicIntent.DEFER, PublicIntent.DECLINE})
        or (item.role == AgentRole.RESEARCH_COORDINATOR.value and item.in_reply_to_turn_id in explorations)
    )[-6:]


@dataclass(kw_only=True)
class ConversationAuthoringWorker:
    """Execute pending owned turns using explicit host ports and bounded policy.

    Args:
        open_mcp: Actual SDK client context manager taking trusted role context
            and the immutable parent invocation. Neither value is model input
            authority. Production composition rechecks them before every call.
        checkpointer: Existing session-writer-aware Postgres saver in production.
        policy: Exact local profile, independent validator and resource ceilings.
    """

    conversations: ConversationService
    decisions: ComponentDecisionService
    checkpointer: BaseCheckpointSaver[Any]
    model: BaseChatModel
    tool_catalogue: ToolCatalogue
    programs: AgentProgramRegistry
    model_profiles: ModelProfileRegistry
    policy: AuthoringHostPolicy
    open_mcp: OpenAuthoringMcp
    event_emitter: AgentEventEmitter = field(default_factory=AgentEventEmitter)

    @staticmethod
    def session_id(attempt_id: str) -> str:
        """Link one actual session deterministically before any external effect."""
        return stable_research_id("research_session", {"conversation_attempt_id": attempt_id})

    async def run_pending(self, conversation_id: str) -> PublicConversation:
        """Serve saved explanations and at most 32 queued research turns in order.

        An ambiguous prior execution keeps its fence. Fresh submissions remain
        usable while the worker runs; every next dispatch reads committed state.
        """
        for _ in range(32):
            state = self.conversations.read(conversation_id)
            explained = {turn.in_reply_to_turn_id for turn in state.turns if turn.role != "human"}
            explanation = next((turn for turn in state.turns
                if turn.intent is PublicIntent.EXPLAIN and turn.turn_id not in explained), None)
            if explanation is not None:
                await self.run_turn(conversation_id, explanation.turn_id)
                continue
            if state.active_attempt_id:
                attempt = next(item for item in state.attempts if item.attempt_id == state.active_attempt_id)
                updated = await self.run_turn(conversation_id, attempt.turn_id)
                if updated == state:
                    return state
                continue
            pending = next((item for item in state.dispatches
                if item.status in {DispatchStatus.READY, DispatchStatus.QUEUED}), None)
            if pending is None:
                return state
            await self.run_turn(conversation_id, pending.turn_id)
        return self.conversations.read(conversation_id)

    async def run_turn(self, conversation_id: str, turn_id: str) -> PublicConversation:
        """Recover or execute one admitted public turn without granting human choices."""
        state = self.conversations.read(conversation_id)
        turn = next((item for item in state.turns if item.turn_id == turn_id and item.role == "human"), None)
        if turn is None:
            raise ConversationConflict("worker requires an actual admitted human turn")
        if turn.intent is PublicIntent.EXPLAIN:
            await self._explain(state, turn)
            return self.conversations.read(conversation_id)
        if turn.intent is PublicIntent.STOP:
            if state.active_attempt_id:
                active = next(item for item in state.attempts if item.attempt_id == state.active_attempt_id)
                await self.run_turn(conversation_id, active.turn_id)
            return self.conversations.read(conversation_id)
        writer = stable_research_id("conversation_writer", {"conversation_id": conversation_id, "turn_id": turn_id})
        attempt = self.conversations.reserve_attempt(conversation_id, turn_id=turn_id,
            writer_id=writer, expected_revision=state.revision)
        if attempt.status not in {AttemptStatus.RESERVED, AttemptStatus.RUNNING, AttemptStatus.AMBIGUOUS}:
            return self.conversations.read(conversation_id)
        session_id = self.session_id(attempt.attempt_id)
        async with hold_execution_writer(self.checkpointer, session_id):
            current = self.conversations.read(conversation_id)
            actual = next(item for item in current.attempts if item.attempt_id == attempt.attempt_id)
            if actual.status not in {AttemptStatus.RESERVED, AttemptStatus.RUNNING, AttemptStatus.AMBIGUOUS}:
                return current
            return await self._run_owned_turn(current, turn, actual, writer, session_id)

    async def _run_owned_turn(self, state, turn, attempt, writer, session_id) -> PublicConversation:
        """Capture/recover context and classify failures only under the actual writer."""
        conversation_id, turn_id = state.conversation_id, turn.turn_id
        if turn.intent is PublicIntent.CHECK_RETAINED:
            from .retained_check import check_saved_candidate
            return await check_saved_candidate(self, state, turn, attempt, writer)
        saved = await self._checkpoint(session_id)
        if saved:
            invocation = AuthoringCheckpoint.model_validate(saved["authoring"]).invocation
            if (invocation.turn_id != turn_id or invocation.attempt_id != attempt.attempt_id
                    or invocation.writer_id != writer or invocation.context != turn.context):
                raise ConversationConflict("saved execution belongs to a different exact public turn")
        else:
            if attempt.status is AttemptStatus.AMBIGUOUS:
                return self.conversations.read(conversation_id)
            try:
                invocation = self._invocation(state, turn, attempt.attempt_id, writer)
                previous = await self._previous_result(state, turn)
                if previous is not None:
                    invocation = invocation.model_copy(update={"previous_result": previous})
            except (ValueError, RuntimeError):
                self.conversations.resolve_attempt(conversation_id, attempt_id=attempt.attempt_id,
                    writer_id=writer, status=AttemptStatus.FAILED,
                    outcome="The admitted context is no longer current; review the selected meaning before continuing.")
                return self.conversations.read(conversation_id)
        if await self._close_superseded_terminal(invocation):
            return self.conversations.read(conversation_id)
        reconciling = attempt.status is AttemptStatus.AMBIGUOUS
        if reconciling and not await self.reconciliation_ready(invocation):
            return self.conversations.read(conversation_id)
        binding = BoundAuthoringExecution(invocation, self.conversations, self.decisions, self, reconciling=reconciling)
        session = self._session(invocation)
        context = tool_context(invocation, requested_by=self.conversations.requested_by,
                               role=AgentRole.RESEARCH_COORDINATOR)
        try:
            await binding.guard()
            async with self.open_mcp(context, invocation) as mcp_binding:
                coordinator = ResearchCoordinator(
                    model=self.model, mcp_binding=mcp_binding, data_agent=None, strategy_agent=None,
                    tool_catalogue=self.tool_catalogue, programs=self.programs, model_profiles=self.model_profiles,
                    event_emitter=self.event_emitter, authoring_execution=binding,
                )
                runtime = AgenticResearchRuntime(
                    coordinator, self.checkpointer, self.tool_catalogue, self.programs, self.model_profiles,
                    event_emitter=self.event_emitter,
                )
                runtime._validate_session(session)
                await binding.guard()
                if not reconciling:
                    self.conversations.link_execution(conversation_id, attempt_id=attempt.attempt_id,
                        writer_id=writer, session_id=session_id)
                result = await runtime._start_unlocked(session)
                if not isinstance(result, AgenticSliceResult):
                    raise ValueError("a public authoring turn must finish before the next answer dispatch")
                await binding.guard(publishing=True)
                final = await self._checkpoint(session_id)
                await self._publish(binding, turn, result, final)
                pending = self._unresolved_authoring(invocation)
                self.conversations.resolve_attempt(conversation_id, attempt_id=attempt.attempt_id,
                    writer_id=writer, status=(AttemptStatus.AMBIGUOUS if pending else
                        AttemptStatus.FAILED if result.status == "blocked" else AttemptStatus.SUCCEEDED),
                    outcome=("Source execution remains unresolved; inspect its retained reservation before continuing."
                             if pending else result.summary))
        except (SessionWriterBusyError, SessionWriterLostError):
            raise
        except NativeEffectUncertain as exc:
            await self._retain_native_uncertainty(invocation, exc)
        except ExceptionGroup as exc:
            cause = exc
            while isinstance(cause, ExceptionGroup) and len(cause.exceptions) == 1:
                cause = cause.exceptions[0]
            if isinstance(cause, (SessionWriterBusyError, SessionWriterLostError)):
                raise cause
            if isinstance(cause, NativeEffectUncertain):
                await self._retain_native_uncertainty(invocation, cause)
            elif isinstance(cause, (PolicyViolation, ValueError, RuntimeError, OSError)):
                await self._resolve_failure(invocation, cause)
            else:
                raise
        except (PolicyViolation, ValueError, RuntimeError, OSError) as exc:
            await self._resolve_failure(invocation, exc)
        return self.conversations.read(conversation_id)

    async def _retain_native_uncertainty(self, invocation: AuthoringInvocation, error: NativeEffectUncertain) -> None:
        source_pending = error.requires_source_reconciliation
        if not source_pending and invocation.working_id is not None:
            working = self.decisions.read(invocation.working_id)
            actors = await self.authoring_actors(invocation)
            source_pending = any(
                item.actor in actors and item.authorization_receipt_id == invocation.authorization_receipt_id
                and item.revision > invocation.selected_revision and item.status in {"reserved", "ambiguous"}
                for item in working.attempts
            )
        if source_pending:
            self.conversations.resolve_attempt(
                invocation.conversation_id, attempt_id=invocation.attempt_id, writer_id=invocation.writer_id,
                status=AttemptStatus.AMBIGUOUS,
                outcome="Source execution remains unresolved; inspect its retained reservation before continuing.",
            )
        # Without a source reservation, keep the same active conversation
        # attempt so its durable native command can be reopened and reconciled.

    async def _resolve_failure(self, invocation: AuthoringInvocation, error: Exception) -> None:
        """Classify actual retained effects without copying transport/provider details."""
        state = self.conversations.read(invocation.conversation_id)
        actual = next(item for item in state.attempts if item.attempt_id == invocation.attempt_id)
        if actual.status not in {AttemptStatus.RESERVED, AttemptStatus.RUNNING, AttemptStatus.AMBIGUOUS}:
            return
        if await self._close_superseded_terminal(invocation):
            return
        pending = self._unresolved_authoring(invocation)
        code = error.code if isinstance(error, PolicyViolation) else "authoring_execution_interrupted"
        status = (AttemptStatus.AMBIGUOUS if pending else AttemptStatus.CANCELLED
            if code == "authoring_stop_requested" or actual.stop_requested else AttemptStatus.FAILED)
        self.conversations.resolve_attempt(invocation.conversation_id, attempt_id=invocation.attempt_id,
            writer_id=invocation.writer_id, status=status, outcome=(
                "Source execution remains unresolved; inspect the retained reservation before continuing."
                if pending else f"This attempt stopped ({code}). Retained work remains available for review."))

    async def _close_superseded_terminal(self, invocation: AuthoringInvocation) -> bool:
        """Release stopped/stale conversation work while preserving actual source results."""
        state = self.conversations.read(invocation.conversation_id)
        attempt = next(item for item in state.attempts if item.attempt_id == invocation.attempt_id)
        stale = state.context.selected_ref != invocation.context.selected_ref
        working = None
        if invocation.working_id:
            working = self.decisions.read(invocation.working_id)
            stale = stale or (working.definition_ref != invocation.context.selected_ref
                or working.meaning_receipt_id != invocation.meaning_receipt_id
                or working.authorization_receipt_id != invocation.authorization_receipt_id
                or any(item.revision > invocation.selected_revision for item in working.receipts))
        if working is None or not attempt.stop_requested and not stale:
            return False
        terminal = await terminal_authoring_reservations(invocation, self)
        if not terminal:
            return False
        try:
            for item in terminal:
                if item.implementation_ref and item.report_ref and self.decisions.evidence.check(
                    working, item.implementation_ref, item.report_ref, passed=item.status == "completed",
                ) != item:
                    return False
        except ComponentDecisionDenied:
            return False
        completed = sum(item.status == "completed" for item in terminal)
        failed = sum(item.status == "failed" for item in terminal)
        message = ("Stopped." if attempt.stop_requested else "This attempt was superseded by a newer human decision.")
        message += (f" Retained source checks: {completed} completed, {failed} failed. "
                    "Their actual results remain available for historical review.")
        references = tuple(ref for item in terminal for ref in (item.implementation_ref, item.report_ref) if ref is not None)
        basis = next(item for item in state.turns if item.turn_id == invocation.turn_id)
        self._reply(invocation.conversation_id, basis, operation_key="terminal-source-status-" + invocation.attempt_id,
            role="system", text=message,
            context=ConversationContext(selected_ref=invocation.context.selected_ref, evidence_refs=references),
            invocation=invocation)
        self.conversations.resolve_attempt(invocation.conversation_id, attempt_id=invocation.attempt_id,
            writer_id=invocation.writer_id, status=AttemptStatus.CANCELLED if attempt.stop_requested else AttemptStatus.FAILED,
            outcome=message)
        return True

    async def reconciliation_ready(self, invocation: AuthoringInvocation) -> bool:
        """Admit only a terminal exact source reservation to owned review recovery."""
        return await authoring_reconciliation_ready(invocation, self)

    async def authoring_actors(self, invocation: AuthoringInvocation) -> frozenset[str]:
        """Read only Engineering actors sealed by this exact native Supervisor."""
        return frozenset("agent:" + item.attempt_id for item in await self.authoring_delegations(invocation))

    async def authoring_delegations(self, invocation: AuthoringInvocation) -> tuple[SpecialistDelegation, ...]:
        """Read exact Engineering delegations from the current native Supervisor."""
        session = self._session(invocation)
        program = self.programs.for_role(AgentRole.RESEARCH_COORDINATOR)
        profile = self.model_profiles.get(session.model_profile_id)
        pins = AgentInvocationPins(
            session_id=session.session_id, session_digest=session.session_digest,
            invocation_id=invocation.invocation_id, role=AgentRole.RESEARCH_COORDINATOR,
            program_id=program.program_id, program_digest=program.program_digest,
            model_profile_id=profile.profile_id, model_profile_digest=profile.profile_digest,
            tool_catalog_id=self.tool_catalogue.catalogue_id,
        )
        thread_id = f"{session.session_id}:supervisor:{invocation.invocation_id}"
        saved = await self.checkpointer.aget_tuple({"configurable": {"thread_id": thread_id}})
        if saved is None:
            return ()
        try:
            state = saved.checkpoint["channel_values"]
            role = state["role_state"]
            if (type(state.get("checkpoint_version")) is not int
                    or state["checkpoint_version"] != NATIVE_CHECKPOINT_VERSION
                    or state["pins"] != pins.model_dump(mode="json") or role["session_id"] != session.session_id
                    or AuthoringCheckpoint.model_validate(role["authoring"]).invocation != invocation):
                raise ValueError("different native authoring identity")
            delegations = [SpecialistDelegation.model_validate(item) for item in role["delegations"]]
            command = validate_pending_command(state)
            if command is not None and command.recovery == "reconcile":
                if set(command.arguments) != {"choice", "delegation", "support_duration_ms", "review_request_tokens"}:
                    raise ValueError("pending Supervisor command lacks its exact specialist grant")
                choice = AuthoringDelegationChoice.model_validate(command.arguments["choice"])
                delegation = SpecialistDelegation.model_validate(command.arguments["delegation"])
                if choice.agenda_task().model_dump(mode="json") != delegation.task.model_dump(mode="json"):
                    raise ValueError("pending specialist differs from its sealed choice")
                delegations.append(delegation)
            if any(item.session_id != session.session_id for item in delegations):
                raise ValueError("different specialist session")
        except (KeyError, TypeError, ValueError):
            raise ConversationConflict("saved Supervisor does not match the exact authoring actor scope") from None
        engineering = {item.delegation_id: item for item in delegations
            if item.task.role == AgentRole.STRATEGY_ENGINEERING.value}
        if any(item.task.role == AgentRole.STRATEGY_ENGINEERING.value and engineering[item.delegation_id] != item
               for item in delegations):
            raise ConversationConflict("saved Supervisor retained conflicting Engineering delegations")
        return tuple(engineering.values())

    async def _previous_result(self, state: PublicConversation, turn: PublicTurn):
        """Bind a follow-up to an owner-visible specialist reply and its verified evidence."""
        selected_id = turn.context.result_turn_id
        if selected_id is None and turn.intent not in {PublicIntent.REVISE, PublicIntent.ANSWER}:
            return None
        history = [item for item in state.turns if item.sequence < turn.sequence and item.delegation_id]
        if selected_id is not None:
            candidates = [item for item in history if item.turn_id == selected_id]
        elif turn.question:
            candidates = [item for item in history if item.delegation_id == turn.question.delegation_id]
        elif turn.context.selected_ref:
            candidates = [item for item in history if turn.context.selected_ref in item.context.evidence_refs]
        else:
            candidates = []
        if not candidates and selected_id is None:
            return None
        if len(candidates) != 1:
            raise ConversationConflict("Select the exact specialist reply to continue")
        reply = candidates[0]
        if turn.context.selected_ref and turn.context.selected_ref not in (
            *reply.context.evidence_refs, reply.context.selected_ref
        ):
            raise ConversationConflict("The selected version does not belong to this specialist reply")
        if selected_id and any(
            ref.artifact_type == "component_formal_report" and ref not in reply.context.evidence_refs
            for ref in turn.context.evidence_refs
        ):
            raise ConversationConflict("The selected formal report does not belong to this specialist reply")
        prior, request_id = await self._reply_checkpoint(reply)
        if not prior or request_id not in prior["authoring"]["verified_delegation_ids"]:
            raise ConversationConflict("The selected result has no verified public handoff")
        result = selected_result(prior, request_id)
        for later in history:
            if later.sequence <= reply.sequence or later.role != reply.role:
                continue
            next_checkpoint, next_request_id = await self._reply_checkpoint(later)
            if next_checkpoint:
                successor = selected_result(next_checkpoint, next_request_id)
                if successor.assignment_id == result.assignment_id:
                    raise ConversationConflict("The assignment has a newer result; select its current revision")
        return result

    async def _reply_checkpoint(self, reply: PublicTurn) -> tuple[dict[str, Any], str]:
        """Resolve the exact worker attempt and specialist request behind a public reply."""
        if not reply.attempt_id or not reply.delegation_id:
            raise ConversationConflict("The specialist reply lacks its attempt or delegation identity")
        return await self._checkpoint(self.session_id(reply.attempt_id)), reply.delegation_id

    async def _checkpoint(self, session_id: str) -> dict[str, Any]:
        saved = await self.checkpointer.aget_tuple(coordinator_thread_config(session_id))
        return dict(saved.checkpoint["channel_values"]) if saved else {}

    def _session(self, invocation: AuthoringInvocation) -> ResearchSession:
        return ResearchSession(session_id=self.session_id(invocation.attempt_id), purpose="component_authoring",
            objective=invocation.text, success_definition="Answer this exact public turn using verified specialist evidence; preserve human decisions.",
            operator_id=self.conversations.requested_by,
            approval_policy={"component_definition_work": invocation.definition_work_authorized,
                "coding_workspace": bool(invocation.authorization_receipt_id)},
            scope_envelope={"authoring": invocation.model_dump(mode="json")},
            implementation_specification=None, implementation_ref=None,
            python_quality_guide=self.policy.python_quality_guide, model_profile_id=self.policy.model_profile_id,
            agent_program_ids=tuple(self.programs.for_role(role).program_id for role in AgentRole),
            tool_catalog_id=self.tool_catalogue.catalogue_id, budget=self.policy.budget)

    def selected_work(self, reference):
        """Resolve a selected immutable definition and its owner-scoped working lineage."""
        selected, current = None, None
        if reference is not None:
            selected = self.decisions.evidence.get_definition(reference)
            root = selected
            seen: set[str] = set()
            while root.predecessor is not None:
                if root.definition_id in seen or len(seen) >= 128:
                    raise ValueError("component lineage is cyclic or exceeds the bounded lookup")
                seen.add(root.definition_id)
                root = self.decisions.evidence.get_definition(root.predecessor)
            current = self.decisions.read(root.definition_id)
        return selected, current

    def _invocation(self, state: PublicConversation, turn: PublicTurn, attempt_id: str, writer: str) -> AuthoringInvocation:
        self.conversations.validate_context(turn.context)
        selected, current = self.selected_work(turn.context.selected_ref)
        if current and current.definition_ref != turn.context.selected_ref:
            raise ConversationConflict("selected immutable definition is not the current human working selection")
        if turn.intent is None:
            raise ConversationConflict("An authoring turn requires an explicit human intent.")
        basis, clarifications = _clarification_history(state, turn)
        original_idea = basis.text if clarifications else None
        current_answer = clarifications.pop(0) if turn.intent is PublicIntent.ANSWER else None
        last_read = next((reply.book_links for reply in reversed(state.turns)
                          if reply.sequence < turn.sequence and reply.book_links), ())
        exploration = _recent_exploration(state, turn)
        discussions = tuple(PriorExplorationTurn(
            turn_id=item.turn_id, speaker="human" if item.role == "human" else "research_coordinator",
            text=item.text[:1500], intent=item.intent,
        ) for item in exploration)
        exploration_books = tuple(link for item in reversed(exploration) for link in item.book_links)
        prior = tuple(dict.fromkeys((*(selected.book_links if selected else ()), *last_read, *exploration_books)))[:32]
        if turn.context.document_editions:
            permitted = {(item.source_id, item.content_sha256) for item in turn.context.document_editions}
            prior = tuple(link for link in prior if (link.source_id, link.file_sha256) in permitted)
        return AuthoringInvocation(prior_books=prior, prior_exploration=discussions,
            conversation_id=state.conversation_id, scope_id=state.scope_id,
            turn_id=turn.turn_id, turn_revision=turn.revision, attempt_id=attempt_id, writer_id=writer,
            intent=turn.intent, text=turn.text, context=turn.context, question=turn.question,
            answer=current_answer.reply if current_answer else None,
            question_text=current_answer.question_text if current_answer else None,
            original_idea=original_idea, prior_clarifications=tuple(reversed(clarifications)),
            working_id=current.working_id if current else None, working_revision=current.revision if current else None,
            selected_kind=selected.kind if selected else None,
            meaning_receipt_id=current.meaning_receipt_id if current else None,
            authorization_receipt_id=current.authorization_receipt_id if current else None,
            definition_work_authorized=turn.intent in {PublicIntent.PROPOSE, PublicIntent.REVISE, PublicIntent.ANSWER},
            validator_sha256=self.policy.validator_sha256)

    def _unresolved_authoring(self, invocation: AuthoringInvocation) -> bool:
        if invocation.working_id is None:
            return False
        state = self.decisions.read(invocation.working_id)
        return any(item.revision > invocation.selected_revision and item.status in {"reserved", "ambiguous"}
                   for item in state.attempts)

    async def _publish(self, binding: BoundAuthoringExecution, turn: PublicTurn,
                       result: AgenticSliceResult, checkpoint: dict[str, Any]) -> None:
        invocation = binding.invocation
        lifecycle = AuthoringCheckpoint.model_validate(checkpoint["authoring"])
        verified = set(lifecycle.verified_delegation_ids)
        for payload in checkpoint["specialist_returns"]:
            returned = SpecialistReturn.model_validate(payload)
            if returned.delegation_id not in verified:
                continue
            await binding.validate_evidence(returned.evidence_refs)
            refs = tuple(artifact_reference(ref) for ref in returned.evidence_refs if ref.artifact_type in COMPONENT_EVIDENCE_TYPES)
            question = None
            text = "\n".join([*returned.findings, *returned.unresolved_questions]) or returned.status.value
            stopped = lifecycle.methods_stop_review
            if stopped and returned.delegation_id == stopped.delegation_id:
                text = stopped.finding
                refs = tuple(artifact_reference(ref) for ref in stopped.evidence_refs)
            questions = [MethodsQuestion.model_validate(issue.details["question"]) for issue in returned.blockers
                         if issue.code == "methods_needs_human" and "question" in issue.details]
            if questions:
                if returned.role != AgentRole.QUANTITATIVE_METHODS.value or len(questions) != 1:
                    raise ValueError("specialist return contains incompatible public question attribution")
                actual = questions[0]
                if actual.delegation_id != returned.delegation_id or actual.asked_against_revision != invocation.turn_revision:
                    raise ValueError("Methods question belongs to a different exact turn revision")
                question = QuestionReference(question_id=actual.question_id, owner_role=returned.role,
                    delegation_id=returned.delegation_id, asked_against_revision=actual.asked_against_revision,
                    unresolved_field=actual.field_path,
                    alternatives=tuple(option.label + ": " + option.proposal for option in actual.options))
                text = actual.question + "\n\n" + actual.reason
            await binding.guard(publishing=True)
            self._reply(invocation.conversation_id, turn, operation_key="specialist-public-" + returned.delegation_id, role=returned.role,
                text=text[:12_000], context=ConversationContext(selected_ref=turn.context.selected_ref, evidence_refs=refs[:24]),
                invocation=invocation, delegation_id=returned.delegation_id, question=question)
        await binding.validate_evidence(result.decision.cited_evidence_refs)
        refs = tuple(artifact_reference(ref) for ref in result.decision.cited_evidence_refs
                     if ref.artifact_type in COMPONENT_EVIDENCE_TYPES)
        await binding.guard(publishing=True)
        self._reply(invocation.conversation_id, turn, operation_key="coordinator-public-" + invocation.attempt_id,
            role=AgentRole.RESEARCH_COORDINATOR.value,
            book_links=observed_books(lifecycle.observations, invocation.conversation_id),
            text=proposal.public_reply(result.decision) if (proposal := ProposalReview.from_checkpoint(checkpoint)) else result.summary,
            context=ConversationContext(selected_ref=turn.context.selected_ref, evidence_refs=refs), invocation=invocation)

    def _reply(self, conversation_id: str, turn: PublicTurn, *, operation_key: str, role: str, text: str,
               context: ConversationContext, invocation: AuthoringInvocation | ConversationAttempt | None = None,
               delegation_id: str | None = None, question: QuestionReference | None = None,
               book_links: tuple[BookLink, ...] = ()) -> None:
        for _ in range(8):
            state = self.conversations.read(conversation_id)
            existing = next((item for item in state.turns if item.operation_key == operation_key), None)
            if existing is not None:
                if (existing.in_reply_to_turn_id != turn.turn_id or existing.role != role or existing.text != text
                        or existing.book_links != book_links or existing.context != context or existing.question != question or existing.delegation_id != delegation_id):
                    raise ConversationConflict("retained public reply conflicts with exact recovered evidence")
                return
            try:
                self.conversations.record_reply(conversation_id, operation_key=operation_key,
                    expected_revision=state.revision, basis_turn_id=turn.turn_id, role=role, text=text, context=context,
                    attempt_id=invocation.attempt_id if invocation else None,
                    writer_id=invocation.writer_id if invocation else None,
                    delegation_id=delegation_id, question=question, book_links=book_links)
                return
            except ConversationConflict:
                if self.conversations.read(conversation_id).revision == state.revision:
                    raise
        raise ConversationConflict("conversation continued changing during bounded public publication; retry exact reply")

    async def _explain(self, state: PublicConversation, turn: PublicTurn) -> None:
        from .explanation import explain_snapshot
        await explain_snapshot(self, state, turn)
