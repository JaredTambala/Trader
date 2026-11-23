"""Public conversation execution over actual Coordinator, specialist and MCP loops.

Subject: Idea-first conversation dispatch, attribution and exact public replies.
Level: Agent application integration.
Collaborators: Real initialized MCP streams, scoped domain services and in-memory
operational checkpoints; explicitly scripted public model responses.
Guarantees: Real specialist ownership, immutable turns, no automatic human
decisions, and exact snapshot/answer context.
Non-goals: Real-model quality, PostgreSQL durability and managed source admission.
"""

import anyio
import pytest

from trader_research.governance import AttemptStatus, PublicIntent, TurnCommand
from tests.trader_agents.application_runtime.support.conversation import (
    ask_operator, delegate, question, setup, start, proposal_sequence,
)


def test_actual_methods_question_is_published_and_old_attempt_finishes():
    """An actual Methods question retains its attribution and releases the answer fence."""
    _, service, worker, script, contexts, calls = setup([delegate, question, ask_operator])
    state = start(service)
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert result.active_attempt_id is None, result
    assert result.attempts[0].status is AttemptStatus.SUCCEEDED, result.attempts[0]
    assert [turn.role for turn in result.turns] == ["human", "quant_methods_agent", "research_coordinator"]
    actual_question = result.turns[1]
    assert actual_question.question.owner_role == "quant_methods_agent"
    assert actual_question.question.asked_against_revision == state.turns[0].revision
    assert len(script.requests) == 3
    assert [context.role for context, _ in contexts] == ["research_coordinator", "quant_methods_agent"]
    assert [name for _, name, _ in calls] == ["research_create_agent_session", "research_record_agent_decision"]
    # An identical turn is a durable read; it cannot call the model again.
    recovered = anyio.run(worker.run_turn, state.conversation_id, state.turns[0].turn_id)
    assert recovered == result and len(script.requests) == 3


def test_answer_reenters_methods_with_actual_question_and_original_idea():
    """A later human answer resolves the retained semantic field without default inference."""
    _, service, worker, script, _, _ = setup([delegate, question, ask_operator, delegate, question, ask_operator])
    state = start(service)
    first = anyio.run(worker.run_pending, state.conversation_id)
    asked = first.turns[1]
    service.submit(state.conversation_id, TurnCommand(operation_key="answer", expected_revision=first.revision,
        intent=PublicIntent.ANSWER, text="63 completed sessions", context=asked.context, question=asked.question))
    final = anyio.run(worker.run_pending, state.conversation_id)
    assert len(final.attempts) == 2 and final.active_attempt_id is None
    request = script.contexts[4]["request"]
    answer = request["question_answers"][0]
    assert answer["question_id"] == asked.question.question_id
    assert answer["field_path"] == asked.question.unresolved_field
    assert answer["answer_event_id"] == final.turns[3].turn_id
    assert answer["answer"] == "63 completed sessions"
    assert state.turns[0].text in "".join(request["entry"]["constraints"])


def test_answer_can_retain_methods_proposal_without_engineering_authority():
    """A real answer permits semantic evidence writes without accepting or coding the rule."""
    canonical, service, worker, script, _, calls = setup(
        [delegate, question, ask_operator, *proposal_sequence()])
    state = start(service)
    asked_state = anyio.run(worker.run_pending, state.conversation_id)
    asked = asked_state.turns[1]
    service.submit(state.conversation_id, TurnCommand(operation_key="formalize-answer",
        expected_revision=asked_state.revision, intent=PublicIntent.ANSWER,
        text="Use 63 completed sessions and retain a formal proposal for review; no implementation grant.",
        context=asked.context, question=asked.question))
    completed = anyio.run(worker.run_pending, state.conversation_id)
    authority = script.contexts[3]["authority_facts"]
    assert authority["definition_work_authorized"] is True
    assert authority["human_meaning_receipt_id"] is None
    assert authority["human_authoring_receipt_id"] is None
    assert completed.attempts[-1].status is AttemptStatus.SUCCEEDED
    reply = next(turn for turn in reversed(completed.turns) if turn.role == "quant_methods_agent")
    definition = next(pin for pin in reply.context.evidence_refs if pin.artifact_type == "component_definition")
    working = canonical["human"].read(definition.uri.rsplit("/", 1)[-1])
    assert not working.receipts and not working.attempts
    assert [name for role, name, _ in calls if role == "quant_methods_agent"] == [
        "research_define_component", "research_validate_component", "research_get_component_brief"]
    assert all(role != "strategy_engineering_agent" for role, _, _ in calls)


def test_explanation_uses_saved_snapshot_without_dispatch_or_mcp():
    """Explaining an earlier revision cannot silently read current mutable progress."""
    def explain(public):
        return {"invocation_id": public["invocation_id"], "explanation": "Explain the saved revision.",
            "action": "explain_snapshot", "snapshot_explanation": {
                "snapshot_revision": public["snapshot"]["revision"], "text": "At that revision, your idea was waiting to be investigated."}}
    _, service, worker, script, contexts, calls = setup([explain])
    state = start(service)
    receipt = service.submit(state.conversation_id, TurnCommand(operation_key="explain", expected_revision=state.revision,
        intent=PublicIntent.EXPLAIN, text="What was happening at this point?"))
    later = service.read(state.conversation_id)
    service.submit(state.conversation_id, TurnCommand(operation_key="later", expected_revision=later.revision,
        intent=PublicIntent.PROPOSE, text="Also investigate reversal."))
    result = anyio.run(worker.run_turn, state.conversation_id, receipt.turn_id)
    assert result.turns[-1].snapshot.revision == state.revision
    assert script.contexts[0]["snapshot"]["revision"] == state.revision
    assert not result.attempts and not contexts and not calls


def test_actual_formal_proposal_opens_root_without_human_acceptance():
    """Real Methods evidence opens a reviewable working root and never selects or accepts it."""
    canonical, service, worker, _, contexts, calls = setup(proposal_sequence())
    state = start(service)
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert result.attempts[0].status is AttemptStatus.SUCCEEDED, result.attempts
    assert result.context.selected_ref is None
    reply = next(turn for turn in result.turns if turn.role == "quant_methods_agent")
    assert {pin.artifact_type for pin in reply.context.evidence_refs} == {
        "component_definition", "component_formal_report", "component_reference_cases"}
    definition = next(pin for pin in reply.context.evidence_refs if pin.artifact_type == "component_definition")
    working = canonical["human"].read(definition.uri.rsplit("/", 1)[-1])
    assert working.definition_ref == definition
    assert working.revision == 0 and not working.receipts and not working.attempts
    assert contexts[1][0].definition_ref is None
    assert [name for role, name, _ in calls if role == "quant_methods_agent"] == [
        "research_define_component", "research_validate_component", "research_get_component_brief"]
    assert sum(name == "research_read_artifact" for _, name, _ in calls) == 3


@pytest.mark.parametrize("role,kind,code", [
    ("strategy_engineering", None, "authoring_human_authority_required"),
    ("quant_methods_agent", "allocation", "authoring_selected_kind_changed"),
])
def test_specialist_dispatch_respects_actual_selected_authority(role, kind, code):
    """Source execution and component kind cannot be widened by the Coordinator's choice."""
    canonical, service, worker, script, contexts, _ = setup([
        lambda public: delegate(public, role=role, kind=kind, mutation=True)])
    state = start(service, selected=canonical["definition"])
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert result.attempts[0].status is AttemptStatus.FAILED
    assert len(contexts) == 1 and len(script.requests) == 1
    assert code in str(result.attempts[0].outcome) or code in str(anyio.run(worker._checkpoint, result.attempts[0].session_id))
