"""Checkpoint one deliberate public explanation without taking the research fence.

The existing Postgres session writer serializes this explanation turn. Only its
exact public snapshot, bounded usage reservation and chosen public answer are
retained; no provider messages or hidden reasoning enter operational state.
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from trader_research.foundation import json_payload_hash, stable_research_id
from trader_research.governance import ConversationConflict, PublicConversation, PublicTurn

from trader_agents.checkpointing import coordinator_thread_config
from trader_agents.checkpointing.budget import ReservedNode, initial_budget_checkpoint, validate_budget_checkpoint
from trader_agents.checkpointing.session_writer import check_session_writer, SessionWriterBusyError, SessionWriterLostError
from trader_agents.contracts.authoring import AuthoringCoordinatorTurn
from trader_agents.contracts.domain import AgentRole, BudgetUsage
from trader_agents.mcp.policy import BudgetLedger, PolicyViolation
from trader_agents.model_runtime.structured import StructuredOutputError
from trader_agents.observability.tracing import TraceCorrelation

from .ownership import hold_execution_writer


class ExplanationState(TypedDict):
    """Bounded public recovery state for one immutable explanation basis."""

    identity: str
    basis: dict[str, Any]
    runtime_digest: str
    budget_usage: dict[str, Any]
    budget_schema_version: int
    budget_reservation: dict[str, Any]
    budget_retry: bool
    budget_failure: dict[str, Any]
    answer: str | None
    error: str | None


async def explain_snapshot(worker, conversation: PublicConversation, turn: PublicTurn) -> None:
    """Recover or produce one public explanation from its saved snapshot only."""
    operation = "explanation-" + turn.turn_id
    if turn.snapshot is None:
        raise ConversationConflict("explanation has no actual retained snapshot")
    worker.conversations.validate_context(turn.context)
    identity = stable_research_id("explanation", {"conversation_id": conversation.conversation_id, "turn_id": turn.turn_id})
    program = worker.programs.for_role(AgentRole.RESEARCH_COORDINATOR)
    profile = worker.model_profiles.get(worker.policy.model_profile_id)
    basis = {"turn_id": turn.turn_id, "text": turn.text, "snapshot": turn.snapshot.model_dump(mode="json")}
    invocation_id = "explanation_" + json_payload_hash(basis)
    runtime_digest = json_payload_hash({"program": program.program_digest, "profile": profile.to_dict(),
        "catalogue": worker.tool_catalogue.catalogue_id, "budget": worker.policy.budget.to_dict()})

    async def generate(state):
        await check_session_writer(identity)
        ledger = BudgetLedger(worker.policy.budget, BudgetUsage.model_validate(state["budget_usage"]))
        try:
            result = await worker.model_runner.invoke(program=program, profile=profile, output_type=AuthoringCoordinatorTurn,
                ledger=ledger, correlation=TraceCorrelation(session_id=identity, branch_id=turn.turn_id,
                    program_id=program.program_id, model_profile_id=profile.profile_id,
                    tool_catalog_id=worker.tool_catalogue.catalogue_id),
                instruction=program.instruction_for("snapshot_explanation"),
                public_context={"purpose": "component_authoring", "invocation_id": invocation_id,
                    "text": turn.text, "snapshot": basis["snapshot"], "available_tools": [], "allowed_responsibilities": []})
            await check_session_writer(identity)
            output = result.output
            if (output.invocation_id != invocation_id or output.action != "explain_snapshot"
                    or output.snapshot_explanation.snapshot_revision != turn.snapshot.revision):
                raise ValueError("explanation attempted to leave its immutable public snapshot")
            return {"answer": output.snapshot_explanation.text, "budget_usage": ledger.usage.model_dump(mode="json")}
        except (SessionWriterBusyError, SessionWriterLostError):
            raise
        except (PolicyViolation, StructuredOutputError, ValueError, RuntimeError, OSError) as exc:
            code = exc.code if isinstance(exc, PolicyViolation) else "explanation_provider_failed"
            return {"answer": f"This saved explanation could not be completed ({code}). Research can continue; request another explanation when ready.",
                    "error": code, "budget_usage": ledger.usage.model_dump(mode="json")}

    graph = StateGraph(ExplanationState)
    reserved = ReservedNode("explanation", worker.policy.budget, generate,
        model_calls=program.max_schema_repairs + 1, tool_calls=0,
        token_ceiling=profile.context_window_tokens * (program.max_schema_repairs + 1),
        duration_ms=round(profile.timeout_seconds * 1000))
    graph.add_node("reserve", reserved.reserve)
    graph.add_node("generate", reserved.execute)
    graph.add_edge(START, "reserve")
    graph.add_edge("reserve", "generate")
    graph.add_conditional_edges("generate", lambda state: "reserve" if state["budget_retry"] else END)
    compiled = graph.compile(checkpointer=worker.checkpointer)
    config = coordinator_thread_config(identity)
    async with hold_execution_writer(worker.checkpointer, identity):
        latest = worker.conversations.read(conversation.conversation_id)
        if any(item.operation_key == operation for item in latest.turns):
            return
        saved = await compiled.aget_state(config)
        current = saved.values
        if current:
            validate_budget_checkpoint(current)
            if current["identity"] != identity or current["basis"] != basis or current["runtime_digest"] != runtime_digest:
                raise ConversationConflict("explanation checkpoint differs from its original snapshot or runtime")
        try:
            if current:
                if current["answer"] is None:
                    current = await compiled.ainvoke(None, config, durability="sync")
            else:
                current = await compiled.ainvoke({"identity": identity, "basis": basis, "runtime_digest": runtime_digest,
                    **initial_budget_checkpoint(), "budget_usage": BudgetUsage().model_dump(mode="json"),
                    "answer": None, "error": None}, config, durability="sync")
        except (SessionWriterBusyError, SessionWriterLostError):
            raise
        except (PolicyViolation, StructuredOutputError, ValueError, RuntimeError, OSError) as exc:
            await check_session_writer(identity)
            code = (exc.code if isinstance(exc, PolicyViolation) else "explanation_invalid_response"
                if isinstance(exc, (StructuredOutputError, ValueError)) else "explanation_provider_failed")
            message = f"This saved explanation could not be completed ({code}). Research can continue; request another explanation when ready."
            await compiled.aupdate_state(config, {"answer": message, "error": code}, as_node="generate")
            current = (await compiled.aget_state(config)).values
        await check_session_writer(identity)
        worker._reply(conversation.conversation_id, turn, operation_key=operation,
            role="system" if current["error"] else AgentRole.RESEARCH_COORDINATOR.value,
            text=current["answer"], context=turn.context)
