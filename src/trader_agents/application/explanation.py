"""Produce one typed explanation from an immutable conversation snapshot."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, NoReturn, TYPE_CHECKING

from pydantic import BaseModel

from trader_research.foundation import json_payload_hash, stable_research_id
from trader_research.governance import AttemptStatus, ComponentDecisionNotFound, ConversationContext, ConversationConflict, PublicConversation, PublicIntent, PublicTurn
from trader_research.governance import public_text

from trader_agents.checkpointing import coordinator_thread_config
from trader_agents.checkpointing.session_writer import check_session_writer
from trader_agents.contracts.authoring import SnapshotExplanation
from trader_agents.coordination.proposal_review import ProposalAssessment, ProposalReview
from .authoring_binding import artifact_reference
from trader_agents.contracts.domain import AgentRole, PublicIssue
from trader_agents.mcp.policy import BudgetLedger, PolicyViolation
from trader_agents.model_runtime.middleware import AgentLifecycle, ModelTurn, ResearchAgentMiddleware
from trader_agents.model_runtime.supervisor_harness import create_supervisor_agent
from trader_agents.model_runtime.native_state import AgentInvocationPins, initial_agent_state
from trader_agents.model_runtime.providers import capture_model_response
from trader_agents.observability.tracing import TraceCorrelation

from .ownership import hold_execution_writer

if TYPE_CHECKING:
    from .conversation import ConversationAuthoringWorker


async def _saved_proposal(worker, conversation: PublicConversation, turn: PublicTurn) -> ProposalReview | None:
    """Reopen only the selected, still-unaccepted proposal from a failed final review."""
    selection = turn.context.selected_ref
    snapshot = turn.snapshot
    if snapshot is None or selection is None or selection.artifact_type != "component_definition" or snapshot.active_attempt_id:
        return None
    # Explanation retries refer to the last research outcome, including across failed read-only replies.
    basis = next((item for item in reversed(conversation.turns)
                  if item.sequence <= snapshot.last_turn_sequence and item.role == "human"
                  and item.intent is not PublicIntent.EXPLAIN), None)
    terminal = next((item for item in reversed(conversation.turns)
                     if basis and item.sequence <= snapshot.last_turn_sequence
                     and item.in_reply_to_turn_id == basis.turn_id and item.attempt_id), None)
    if (terminal is None or terminal.role != AgentRole.RESEARCH_COORDINATOR.value
            or selection not in terminal.context.evidence_refs or not terminal.attempt_id):
        return None
    attempt = next((item for item in conversation.attempts if item.attempt_id == terminal.attempt_id), None)
    if attempt is None or attempt.status is not AttemptStatus.FAILED or not attempt.session_id:
        return None
    checkpoint = await worker._checkpoint(attempt.session_id)
    if not checkpoint or checkpoint.get("status") != "blocked":
        return None
    source = checkpoint["authoring"]["invocation"]
    if (source["conversation_id"], source["turn_id"], source["attempt_id"]) != (
            conversation.conversation_id, terminal.in_reply_to_turn_id, attempt.attempt_id):
        raise ConversationConflict("review checkpoint differs from the saved conversation turn")
    review = ProposalReview.from_checkpoint(checkpoint)
    if review is None or selection not in tuple(map(artifact_reference, review.refs)):
        return None
    if not _pending_meaning(worker, selection):
        return None
    worker.conversations.validate_context(ConversationContext(selected_ref=selection,
        evidence_refs=tuple(map(artifact_reference, review.refs))))
    return review


def _pending_meaning(worker, selection) -> bool:
    try:
        _, work = worker.selected_work(selection)
    except ComponentDecisionNotFound:
        return True  # The immutable proposal can be inspected before its first working record is opened.
    return work.definition_ref == selection and work.meaning_receipt_id is None


async def explain_snapshot(
    worker: ConversationAuthoringWorker, conversation: PublicConversation, turn: PublicTurn,
) -> None:
    """Recover or publish one exact public explanation under its separate writer.

    The saved revision and admitting turn determine every model input. The
    checkpoint records their digest, model usage, and the typed public answer.
    """
    snapshot = turn.snapshot
    if snapshot is None:
        raise ConversationConflict("explanation has no actual retained snapshot")
    worker.conversations.validate_context(turn.context)
    operation = "explanation-" + turn.turn_id
    identity = stable_research_id(
        "explanation", {"conversation_id": conversation.conversation_id, "turn_id": turn.turn_id},
    )
    program = worker.programs.for_role(AgentRole.RESEARCH_COORDINATOR)
    profile = worker.model_profiles.get(worker.policy.model_profile_id)
    instruction = program.instruction_for("snapshot_explanation")
    basis: dict[str, object] = {
        "turn_id": turn.turn_id,
        "text": turn.text,
        "snapshot": snapshot.model_dump(mode="json"),
        "context": turn.context.model_dump(mode="json"),
    }
    review = await _saved_proposal(worker, conversation, turn)
    if review:
        basis["pending_proposal"] = review.model_context()
        basis["evidence_refs"] = [ref.model_dump(mode="json") for ref in review.refs]
        basis["attempt_ids"] = [item.delegation_id for item in review.attempts]
        instruction = program.instruction_for("proposal_review")
    basis_digest = json_payload_hash(basis)
    invocation_id = "explanation_" + basis_digest
    scope: dict[str, object] = {"basis_sha256": basis_digest}
    if review:
        scope["reviewed_delegation_ids"] = basis["attempt_ids"]
    pins = AgentInvocationPins(
        session_id=identity,
        session_digest=json_payload_hash({"basis_sha256": basis_digest, "budget": worker.policy.budget.to_dict()}),
        invocation_id=invocation_id,
        role=AgentRole.RESEARCH_COORDINATOR,
        program_id=program.program_id,
        program_digest=program.program_digest,
        model_profile_id=profile.profile_id,
        model_profile_digest=profile.profile_digest,
        tool_catalog_id=worker.tool_catalogue.catalogue_id,
    )

    async def guard(state: Mapping[str, Any]) -> None:
        if dict(state) != scope:
            raise ConversationConflict("explanation checkpoint differs from its original saved snapshot")
        worker.conversations.validate_context(turn.context)
        if review and not _pending_meaning(worker, turn.context.selected_ref):
            raise ConversationConflict("the selected proposal is no longer awaiting this meaning review")

    async def prepare(_state: Mapping[str, Any], _ledger: BudgetLedger) -> ModelTurn:
        return ModelTurn(
            public_context={
                "purpose": "component_authoring",
                "invocation_id": invocation_id,
                "text": turn.text,
                "snapshot": basis["snapshot"],
                **({"pending_proposal": basis["pending_proposal"]} if review else {}),
            },
            system_instruction=instruction if review else None,
            instruction=None if review else instruction,
        )

    def validate_final(final: BaseModel, _state: Mapping[str, Any]) -> None:
        if review:
            if not isinstance(final, ProposalAssessment):
                raise ValueError("expected a Supervisor decision for the saved proposal")
            review.decision(final)
            return
        if not isinstance(final, SnapshotExplanation) or final.snapshot_revision != snapshot.revision:
            raise ValueError("explanation differs from its admitted snapshot revision")
        if public_text(final.text) != final.text.strip():
            raise ValueError("explanation must contain deliberate public text")

    middleware = ResearchAgentMiddleware(
        pins=pins,
        profile=profile,
        program=program,
        budget=worker.policy.budget,
        lifecycle=AgentLifecycle(
            prepare_model=prepare,
            guard=guard,
            validate_final=validate_final,
            seal_tool=_deny_tool,
            execute_tool=_deny_tool_execution,
            tool_allowance=_deny_tool,
        ),
        capture_model_response=capture_model_response,
        correlation=TraceCorrelation(
            session_id=identity, branch_id=turn.turn_id, program_id=program.program_id,
            model_profile_id=profile.profile_id, tool_catalog_id=pins.tool_catalog_id,
        ),
        event_emitter=worker.event_emitter,
    )
    graph = create_supervisor_agent(
        model=worker.model, tools=(), final_schema=ProposalAssessment if review else SnapshotExplanation,
        middleware=middleware, checkpointer=worker.checkpointer, name="snapshot_explanation",
    )
    config = coordinator_thread_config(identity)
    async with hold_execution_writer(worker.checkpointer, identity):
        latest = worker.conversations.read(conversation.conversation_id)
        if any(item.operation_key == operation for item in latest.turns):
            return
        saved = await graph.aget_state(config)
        if saved.values:
            try:
                await middleware.validate_checkpoint(saved.values)
            except (KeyError, ValueError):
                raise ConversationConflict("explanation checkpoint differs from its original snapshot or runtime") from None
            current = await graph.ainvoke(None, config, durability="sync") if saved.next else saved.values
        else:
            current = await graph.ainvoke(initial_agent_state(pins, scope), config, durability="sync")
        await check_session_writer(identity)
        reply_context = turn.context
        if review and current.get("failure") is None:
            await guard(scope)
            decision = review.decision(current["structured_response"])
            reply_role, text = AgentRole.RESEARCH_COORDINATOR.value, review.public_reply(decision)
            reply_context = ConversationContext(selected_ref=turn.context.selected_ref,
                evidence_refs=tuple(map(artifact_reference, decision.cited_evidence_refs)))
            worker.conversations.validate_context(reply_context)
        else:
            reply_role, text = _public_reply(current)
        worker._reply(
            conversation.conversation_id, turn, operation_key=operation,
            role=reply_role, text=text, context=reply_context,
        )


def _deny_tool(*_args: object) -> NoReturn:
    raise PolicyViolation("explanation_tool_denied", "Saved explanations cannot use research tools.")


async def _deny_tool_execution(*args: object) -> NoReturn:
    _deny_tool(*args)


def _public_reply(state: Mapping[str, Any]) -> tuple[str, str]:
    failure = state.get("failure")
    if failure is not None:
        code = PublicIssue.model_validate(failure).code
        code = {
            "model_call_failed": "explanation_provider_failed",
            "model_contract_invalid": "explanation_invalid_response",
        }.get(code, code)
        return (
            "system",
            f"This saved explanation could not be completed ({code}). "
            "Research can continue; request another explanation when ready.",
        )
    result = state.get("structured_response")
    if not isinstance(result, SnapshotExplanation):
        raise ConversationConflict("explanation ended without its saved public outcome")
    return AgentRole.RESEARCH_COORDINATOR.value, result.text
