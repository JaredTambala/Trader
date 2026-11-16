"""Consume durable human turns through the existing Coordinator and specialists.

The HTTP boundary records intent. This worker owns bounded execution, uses the
existing session writer and checkpoints, and appends only deliberate public
replies. Human component decisions remain separate authenticated commands.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver

from trader_research.foundation import stable_research_id
from trader_research.governance import (
    AttemptStatus, ComponentDecisionService, ConversationContext, ConversationConflict,
    ConversationService, DispatchStatus, PublicConversation, PublicIntent, PublicTurn,
    QuestionReference, ResearchSession,
)

from trader_agents.checkpointing import coordinator_thread_config
from trader_agents.checkpointing.session_writer import SessionWriterBusyError, SessionWriterLostError
from trader_agents.contracts.authoring import AuthoringCheckpoint, AuthoringHostPolicy, AuthoringInvocation
from trader_agents.contracts.domain import AgentRole, AgenticSliceResult, SpecialistReturn
from trader_agents.contracts.methods import MethodsQuestion, MethodsQuestionAnswer
from trader_agents.coordination.coordinator import ResearchCoordinator
from trader_agents.mcp.catalogue import ToolCatalogue
from trader_agents.mcp.policy import PolicyViolation
from trader_agents.model_runtime.profiles import AgentProgramRegistry, ModelProfileRegistry
from trader_agents.model_runtime.structured import StructuredModelRunner
from trader_agents.specialists.component_engineering import ComponentSubmissionUncertain

from .authoring_binding import (
    BoundAuthoringExecution, COMPONENT_EVIDENCE_TYPES, OpenAuthoringMcp, artifact_reference, tool_context,
    authoring_reconciliation_ready,
    terminal_authoring_reservations,
)
from .runtime import AgenticResearchRuntime
from .ownership import hold_execution_writer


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
    model_runner: StructuredModelRunner
    tool_catalogue: ToolCatalogue
    programs: AgentProgramRegistry
    model_profiles: ModelProfileRegistry
    policy: AuthoringHostPolicy
    open_mcp: OpenAuthoringMcp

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
            async with self.open_mcp(context, invocation) as client:
                coordinator = ResearchCoordinator(self.model_runner, client, None, None, self.tool_catalogue,
                    self.programs, self.model_profiles, authoring_execution=binding)
                runtime = AgenticResearchRuntime(coordinator, self.checkpointer, self.tool_catalogue,
                                                 self.programs, self.model_profiles)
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
        except ComponentSubmissionUncertain:
            self.conversations.resolve_attempt(conversation_id, attempt_id=attempt.attempt_id,
                writer_id=writer, status=AttemptStatus.AMBIGUOUS,
                outcome="Source acknowledgement was interrupted. Its exact reservation must be reconciled before any new work.")
        except ExceptionGroup as exc:
            cause = exc
            while isinstance(cause, ExceptionGroup) and len(cause.exceptions) == 1:
                cause = cause.exceptions[0]
            if isinstance(cause, (SessionWriterBusyError, SessionWriterLostError)):
                raise cause
            if not isinstance(cause, (ComponentSubmissionUncertain, PolicyViolation, ValueError, RuntimeError, OSError)):
                raise
            await self._resolve_failure(invocation, cause)
        except (PolicyViolation, ValueError, RuntimeError, OSError) as exc:
            await self._resolve_failure(invocation, exc)
        return self.conversations.read(conversation_id)

    async def _resolve_failure(self, invocation: AuthoringInvocation, error: Exception) -> None:
        """Classify actual retained effects without copying transport/provider details."""
        state = self.conversations.read(invocation.conversation_id)
        actual = next(item for item in state.attempts if item.attempt_id == invocation.attempt_id)
        if actual.status not in {AttemptStatus.RESERVED, AttemptStatus.RUNNING, AttemptStatus.AMBIGUOUS}:
            return
        if await self._close_superseded_terminal(invocation):
            return
        pending = self._unresolved_authoring(invocation) or isinstance(error, ComponentSubmissionUncertain)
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
        if invocation.working_id:
            working = self.decisions.read(invocation.working_id)
            stale = stale or (working.definition_ref != invocation.context.selected_ref
                or working.meaning_receipt_id != invocation.meaning_receipt_id
                or working.authorization_receipt_id != invocation.authorization_receipt_id
                or any(item.revision > invocation.working_revision for item in working.receipts))
        if not attempt.stop_requested and not stale:
            return False
        terminal = await terminal_authoring_reservations(invocation, self.decisions, self.checkpointer)
        if not terminal:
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
        return await authoring_reconciliation_ready(invocation, self.decisions, self.checkpointer)

    async def authoring_actors(self, invocation: AuthoringInvocation) -> frozenset[str]:
        """Read exact checkpointed Engineering actors allowed to advance this attempt."""
        state = await self._checkpoint(self.session_id(invocation.attempt_id))
        return frozenset("agent:" + item["attempt_id"] for item in state.get("delegations", ())
            if item["task"]["role"] == AgentRole.STRATEGY_ENGINEERING.value)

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

    def _invocation(self, state: PublicConversation, turn: PublicTurn, attempt_id: str, writer: str) -> AuthoringInvocation:
        self.conversations.validate_context(turn.context)
        selected, current = None, None
        if turn.context.selected_ref is not None:
            selected = self.decisions.evidence.get_definition(turn.context.selected_ref)
            root = selected
            seen = set()
            while root.predecessor is not None:
                if root.definition_id in seen or len(seen) >= 128:
                    raise ValueError("component lineage is cyclic or exceeds the bounded lookup")
                seen.add(root.definition_id)
                root = self.decisions.evidence.get_definition(root.predecessor)
            current = self.decisions.read(root.definition_id)
            if current.definition_ref != turn.context.selected_ref:
                raise ConversationConflict("selected immutable definition is not the current human working selection")
        answer, question_text, original_idea = None, None, None
        if turn.intent is PublicIntent.ANSWER:
            asked = next((item for item in state.turns if item.role != "human" and item.question == turn.question), None)
            if (asked is None or asked.context.selected_ref != turn.context.selected_ref
                    or asked.question.owner_role != AgentRole.QUANTITATIVE_METHODS.value
                    or asked.delegation_id != turn.question.delegation_id
                    or asked.revision >= turn.revision or asked.question.asked_against_revision >= turn.revision):
                raise ConversationConflict("answer lacks its actual earlier Methods question and exact context")
            original = next((item for item in state.turns if item.turn_id == asked.in_reply_to_turn_id), None)
            if original is None or original.role != "human":
                raise ConversationConflict("question lost its original admitted human basis")
            answer = MethodsQuestionAnswer(question_id=asked.question.question_id,
                field_path=asked.question.unresolved_field, asked_against_revision=asked.question.asked_against_revision,
                answer_event_id=turn.turn_id, resulting_revision=turn.revision, answer=turn.text)
            question_text, original_idea = asked.text, original.text
        return AuthoringInvocation(conversation_id=state.conversation_id, scope_id=state.scope_id,
            turn_id=turn.turn_id, turn_revision=turn.revision, attempt_id=attempt_id, writer_id=writer,
            intent=turn.intent, text=turn.text, context=turn.context, question=turn.question, answer=answer,
            question_text=question_text, original_idea=original_idea,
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
        return any(item.revision > invocation.working_revision and item.status in {"reserved", "ambiguous"}
                   for item in state.attempts)

    async def _publish(self, binding: BoundAuthoringExecution, turn: PublicTurn,
                       result: AgenticSliceResult, checkpoint: dict[str, Any]) -> None:
        invocation = binding.invocation
        verified = set(AuthoringCheckpoint.model_validate(checkpoint["authoring"]).verified_delegation_ids)
        for payload in checkpoint["specialist_returns"]:
            returned = SpecialistReturn.model_validate(payload)
            if returned.delegation_id not in verified:
                continue
            await binding.validate_evidence(returned.evidence_refs)
            refs = tuple(artifact_reference(ref) for ref in returned.evidence_refs if ref.artifact_type in COMPONENT_EVIDENCE_TYPES)
            question = None
            text = "\n".join([*returned.findings, *returned.unresolved_questions]) or returned.status.value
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
            role=AgentRole.RESEARCH_COORDINATOR.value, text=result.summary,
            context=ConversationContext(selected_ref=turn.context.selected_ref, evidence_refs=refs), invocation=invocation)

    def _reply(self, conversation_id: str, turn: PublicTurn, *, operation_key: str, role: str, text: str,
               context: ConversationContext, invocation: AuthoringInvocation | None = None,
               delegation_id: str | None = None, question: QuestionReference | None = None) -> None:
        for _ in range(8):
            state = self.conversations.read(conversation_id)
            existing = next((item for item in state.turns if item.operation_key == operation_key), None)
            if existing is not None:
                if (existing.in_reply_to_turn_id != turn.turn_id or existing.role != role or existing.text != text
                        or existing.context != context or existing.question != question or existing.delegation_id != delegation_id):
                    raise ConversationConflict("retained public reply conflicts with exact recovered evidence")
                return
            try:
                self.conversations.record_reply(conversation_id, operation_key=operation_key,
                    expected_revision=state.revision, basis_turn_id=turn.turn_id, role=role, text=text, context=context,
                    attempt_id=invocation.attempt_id if invocation else None,
                    writer_id=invocation.writer_id if invocation else None,
                    delegation_id=delegation_id, question=question)
                return
            except ConversationConflict:
                if self.conversations.read(conversation_id).revision == state.revision:
                    raise
        raise ConversationConflict("conversation continued changing during bounded public publication; retry exact reply")

    async def _explain(self, state: PublicConversation, turn: PublicTurn) -> None:
        from .explanation import explain_snapshot
        await explain_snapshot(self, state, turn)
