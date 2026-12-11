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
from tests.trader_agents.support.native_model import native_final, native_tool_call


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


@pytest.mark.parametrize("intent", [PublicIntent.STOP, PublicIntent.REVISE])
def test_human_can_decline_or_revise_a_material_question(intent):
    """A human can end the discussion or change its brief without accepting the old question."""
    _, service, worker, model, _, _ = setup([delegate, question, ask_operator] * 2)
    idea = "Flag a close below its rolling median."
    initial = start(service, text=idea)
    asked = anyio.run(worker.run_pending, initial.conversation_id)
    original_question = asked.turns[1]
    assert original_question.question.owner_role == "quant_methods_agent"
    revised = "Use downside deviation instead of the median."
    service.submit(asked.conversation_id, TurnCommand(operation_key="human-disposition",
        expected_revision=asked.revision, intent=intent, context=original_question.context,
        text="Drop this idea." if intent is PublicIntent.STOP else revised))
    result = anyio.run(worker.run_pending, asked.conversation_id)
    assert result.turns[1] == original_question and result.active_attempt_id is None
    if intent is PublicIntent.STOP:
        assert len(model.requests) == 3 and len(result.attempts) == 1
    else:
        assert len(model.requests) == 6 and len(result.attempts) == 2
        request = model.contexts[4]["request"]
        assert revised in "".join(request["entry"]["constraints"])
        assert not request["question_answers"] and result.attempts[-1].status is AttemptStatus.SUCCEEDED


def test_answer_reenters_methods_with_actual_question_and_original_idea():
    """A later human answer resolves the retained semantic field without default inference."""
    _, service, worker, script, _, _ = setup([delegate, question, ask_operator] * 4)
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

    followup = final.turns[4]
    service.submit(state.conversation_id, TurnCommand(operation_key="another-answer", expected_revision=final.revision,
        intent=PublicIntent.ANSWER, text="Use completed sessions only", context=followup.context, question=followup.question))
    completed = anyio.run(worker.run_pending, state.conversation_id)
    assert completed.attempts[-1].status is AttemptStatus.SUCCEEDED
    followup_request = script.contexts[7]["request"]
    constraints = "".join(followup_request["entry"]["constraints"])
    assert "Original idea: " + state.turns[0].text in constraints
    assert asked.text in constraints and "Human answer: 63 completed sessions" in constraints
    assert [reply["answer"] for reply in followup_request["question_answers"]] == ["63 completed sessions", "Use completed sessions only"]

    service.submit(state.conversation_id, TurnCommand(operation_key="new-idea", expected_revision=completed.revision,
        intent=PublicIntent.PROPOSE, text="Investigate changes in volatility", context=followup.context))
    independent = anyio.run(worker.run_pending, state.conversation_id)
    assert independent.attempts[-1].status is AttemptStatus.SUCCEEDED
    fresh = script.contexts[10]["request"]
    assert fresh["entry"]["constraints"] == ["Human request: Investigate changes in volatility"]
    assert fresh["question_answers"] == []


def test_revise_failed_answer_delivers_saved_clarification_to_methods():
    """A new revision continues a failed answer with its original event and no source attribution."""
    invalid = delegate({}).tool_calls[0]["args"]
    invalid["task"]["source_rules"] = [{"origin": "operator_specified", "value": 63}]
    _, service, worker, script, _, _ = setup([
        delegate, question, ask_operator, native_tool_call("task", invalid, call_id="invalid"),
        *proposal_sequence(),
    ])
    state = start(service)
    asked_state = anyio.run(worker.run_pending, state.conversation_id)
    asked = asked_state.turns[1]
    receipt = service.submit(state.conversation_id, TurnCommand(operation_key="answer",
        expected_revision=asked_state.revision, intent=PublicIntent.ANSWER, text="Use 63 completed sessions.",
        context=asked.context, question=asked.question))
    saved = service.read(state.conversation_id).turns[-1]
    assert saved.turn_id == receipt.turn_id
    failed = anyio.run(worker.run_pending, state.conversation_id)
    assert failed.attempts[-1].status is AttemptStatus.FAILED
    service.submit(state.conversation_id, TurnCommand(operation_key="continue", expected_revision=failed.revision,
        intent=PublicIntent.REVISE, text="Continue with my saved clarification.", context=asked.context))
    finished = anyio.run(worker.run_pending, state.conversation_id)
    assert finished.attempts[-1].status is AttemptStatus.SUCCEEDED
    assert finished.turns[:len(failed.turns)] == failed.turns
    tool = next(tool["function"] for tool in script.requests[4].tools if tool["function"]["name"] == "task")
    methods, = [b for b in tool["parameters"]["properties"]["task"]["oneOf"]
                if b["properties"]["role"]["const"] == "quant_methods_agent"]
    assert "source_rules" not in methods["properties"]
    request = script.contexts[5]["request"]
    answer, = request["question_answers"]
    assert (answer["answer_event_id"], answer["resulting_revision"], answer["answer"]) == (
        saved.turn_id, saved.revision, saved.text)
    assert not request["entry"]["known_rules"]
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
        return native_final("SnapshotExplanation", {
            "snapshot_revision": public["snapshot"]["revision"],
            "text": "At that revision, your idea was waiting to be investigated.",
        }).model_copy(update={"additional_kwargs": {"reasoning_content": "private-explanation-reasoning"}})
    _, service, worker, script, contexts, calls = setup([explain])
    state = start(service)
    receipt = service.submit(state.conversation_id, TurnCommand(operation_key="explain", expected_revision=state.revision,
        intent=PublicIntent.EXPLAIN, text="What was happening at this point?"))
    later = service.read(state.conversation_id)
    service.submit(state.conversation_id, TurnCommand(operation_key="later", expected_revision=later.revision,
        intent=PublicIntent.PROPOSE, text="Also investigate reversal."))
    result = anyio.run(worker.run_turn, state.conversation_id, receipt.turn_id)
    assert result.turns[-1].role == "research_coordinator"
    assert result.turns[-1].text == "At that revision, your idea was waiting to be investigated."
    assert result.turns[-1].snapshot.revision == state.revision
    request = script.requests[0]
    assert request.public_context["snapshot"]["revision"] == state.revision
    assert request.tool_names == ("SnapshotExplanation",)
    assert "private-explanation-reasoning" not in repr((
        worker.checkpointer.storage, worker.checkpointer.blobs, worker.checkpointer.writes,
    ))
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


@pytest.mark.parametrize("resume_failed_review", [False, True])
def test_two_methods_attempts_yield_one_human_proposal_review(resume_failed_review):
    """Review both attempts, including after a failed final, without authorizing or rerunning work."""
    from trader_research.governance import ConversationContext

    def retry(public):
        call = delegate(public, mutation=True).tool_calls[0]
        call["args"]["task"]["task_id"] = "complete-proposal"
        return native_tool_call("task", call["args"], call_id="retry")

    def review(public):
        assert [item["status"] for item in public["pending_proposal"]["attempts"]] == ["blocked", "partial"]
        if resume_failed_review:
            return native_final("ProposalAssessment", {"outcome": "ask_for_meaning",
                "summary": "The first attempt asked for clarification. The later proposal passed its formal checks."})
        return ask_operator(public)

    steps = [lambda public: delegate(public, mutation=True), question, retry, *proposal_sequence()[1:-1]]
    if resume_failed_review:
        steps.append(native_final("AuthoringDecision", {"action": "conclude", "summary": "All finished.",
            "criteria_applied": ["Formal check"]}))
    steps.append(review)
    canonical, service, worker, script, _, calls = setup(steps)
    state = start(service)
    result = anyio.run(worker.run_pending, state.conversation_id)
    proposal = next(t for t in result.turns if t.role == "quant_methods_agent" and t.context.evidence_refs)
    definition = next(ref for ref in proposal.context.evidence_refs if ref.artifact_type == "component_definition")
    if resume_failed_review:
        assert result.attempts[-1].status is AttemptStatus.FAILED
        receipt = service.submit(result.conversation_id, TurnCommand(operation_key="review-exact",
            expected_revision=result.revision, intent=PublicIntent.EXPLAIN, text="Review the saved proposal.",
            context=ConversationContext(selected_ref=definition)))
        earlier = result
        result = anyio.run(worker.run_turn, result.conversation_id, receipt.turn_id)
        assert result.turns[:len(earlier.turns)] == earlier.turns
        assert result.attempts == earlier.attempts
        before = len(script.requests)
        reopened = anyio.run(worker.run_turn, result.conversation_id, receipt.turn_id)
        assert reopened == result and len(script.requests) == before
    else:
        assert result.attempts[-1].status is AttemptStatus.SUCCEEDED
        checkpoint = anyio.run(worker._checkpoint, result.attempts[-1].session_id)
        assert checkpoint["decision"]["reviewed_delegation_ids"] == [
            row["delegation_id"] for row in checkpoint["specialist_returns"]]
    assert result.turns[-1].text.endswith("Do you accept this definition, or would you like to revise it?")
    assert result.turns[-1].context.evidence_refs == proposal.context.evidence_refs
    assert script.requests[-1].tool_names == (("ProposalAssessment" if resume_failed_review else "AuthoringDecision"),)
    assert not canonical["human"].read(definition.uri.rsplit("/", 1)[-1]).receipts
    assert sum(name == "research_define_component" for _, name, _ in calls) == 1


def test_methods_seals_the_assigned_notes_before_the_mcp_write():
    """The model supplies the reversal rule; the saved definition carries the host's ordered evidence notes."""
    from tests.trader_agents.application_runtime.support.conversation import propose

    notes = ["Sources disagree on the horizon.", "No independent timing study was supplied."]

    def assign(public):
        call = delegate(public, mutation=True).tool_calls[0]
        call["args"]["task"]["evidence_notes"] = notes
        return native_tool_call("task", call["args"], call_id="delegate-reversal")

    def reversal(public):
        assert public["request"]["entry"]["evidence_notes"] == notes
        call = propose(public).tool_calls[0]
        definition = call["args"]["definition"]
        definition.update(name="Sector reversal", parameters={"lookback_sessions": 5, "negate": True})
        definition["input_contract"]["history_sessions"] = 6
        return native_tool_call("research_define_component", call["args"], call_id="define-reversal")

    canonical, service, worker, script, _, calls = setup([assign, reversal, *proposal_sequence()[2:]])
    state = start(service, text="Propose five-session sector reversal.")
    result = anyio.run(worker.run_pending, state.conversation_id)
    schema = next(tool["function"]["parameters"] for tool in script.requests[1].tools
                  if tool["function"]["name"] == "research_define_component")
    assert "evidence_notes" not in schema["properties"]["definition"]["properties"]
    defined, = [payload["structuredContent"] for _, name, payload in calls if name == "research_define_component"]
    assert defined["data"]["definition"]["evidence_notes"] == notes
    assert defined["data"]["definition"]["parameters"] == {"lookback_sessions": 5, "negate": True}
    assert result.turns[-1].text.endswith("Do you accept this definition, or would you like to revise it?")


def test_rejected_methods_delegation_does_not_publish_an_input_as_new_work():
    """Rejecting the requested component kind cannot create a draft or promote its supplied input."""
    canonical, service, worker, model, _, calls = setup([
        lambda public: delegate(public, kind="allocation", mutation=True),
    ])
    state = start(service, selected=canonical["definition"])
    result = anyio.run(worker.run_pending, state.conversation_id)
    human, supervisor = result.turns
    assert human.context.selected_ref == canonical["definition"]
    assert "created no new draft" in supervisor.text
    assert "changed the type" in supervisor.text
    assert not supervisor.context.evidence_refs
    assert not any(name == "research_define_component" for _, name, _ in calls)
    assert len(model.requests) == 1
    checkpoint = anyio.run(worker._checkpoint, result.attempts[0].session_id)
    assert not checkpoint["delegations"] and not checkpoint["specialist_returns"]
    assert checkpoint["decision"]["blockers"][0]["code"] == "authoring_selected_kind_changed"


@pytest.mark.parametrize("invalid_final", [False, True])
def test_methods_rejection_reaches_final_review_without_redispatch(invalid_final):
    """A genuine policy rejection survives both normal final review and an invalid attempt to delegate again."""
    from tests.trader_agents.application_runtime.support.conversation import propose

    def wrong_attribution(public):
        call = propose(public).tool_calls[0]
        call["args"]["definition"]["field_origins"]["parameters"]["reference"] = "different-request"
        return native_tool_call("research_define_component", call["args"], call_id="wrong-origin")

    def review(public):
        reason = public["specialist_rejection"]
        assert reason["code"] == "methods_proposal_origin_invalid"
        if invalid_final:
            return delegate(public, mutation=True)
        return native_final("AuthoringDecision", {"action": "stop_fail_closed", "summary": reason["message"],
            "criteria_applied": ["Verified specialist return"], "blockers": [reason],
            "reviewed_delegation_ids": public["verified_delegation_ids"]})

    _, service, worker, script, _, calls = setup([lambda p: delegate(p, mutation=True), wrong_attribution, review])
    state = start(service)
    result = anyio.run(worker.run_pending, state.conversation_id)
    assert len(script.requests) == 3 and script.requests[-1].tool_names == ("AuthoringDecision",)
    assert "Methods assigned a proposed rule to a different request." in result.turns[-1].text
    for turn in result.turns[-2:]:
        assert "No new Methods draft was verified" in turn.text
        assert not turn.context.evidence_refs
    assert not any(name == "research_define_component" for _, name, _ in calls)
    checkpoint = anyio.run(worker._checkpoint, result.attempts[-1].session_id)
    assert len(checkpoint["delegations"]) == 1
    assert checkpoint["decision"]["blockers"][0]["code"] == "methods_proposal_origin_invalid"


def test_closed_numerical_write_requires_same_grant_and_failed_predecessor():
    """Project only a single pinned correction of an earlier failed check into a new submission."""
    from types import SimpleNamespace

    from trader_agents.application.retained_check import _numerical_write

    def ref(kind):
        return SimpleNamespace(to_dict=lambda: {"uri": kind})

    pins = SimpleNamespace(definition_ref=ref("definition"), formal_report_ref=ref("formal"))
    grant = SimpleNamespace(pins=pins, receipt_id="grant", command=SimpleNamespace(
        budget=SimpleNamespace(max_wall_time_seconds=120)))
    previous = SimpleNamespace(revision=3, reservation_id="failed", authorization_receipt_id="grant",
        status="failed", pins=pins, implementation_ref=ref("bad"), report_ref=ref("report"))
    life = {"candidate_files": {"implementation.py": "a" * 64}, "workspace_id": "ws",
        "component_name": "distance", "component_kind": "signal", "numerical_assignment": {"selected": "distance"},
        "repair_predecessor": {"uri": "bad"}, "prior_failure": {"reservation_id": "failed"}}

    def recover(**changes):
        return _numerical_write({**life, **changes}, SimpleNamespace(working_revision=3),
                                SimpleNamespace(attempt_id="author"), grant, SimpleNamespace(attempts=[previous]))

    check = recover()
    assert check.candidate.closed_workspace_id == "ws" and check.candidate.source_hash == "a" * 64
    assert check.arguments["previous_implementation_ref"] == {"uri": "bad"}
    for changes in ({"candidate_files": {}}, {"repair_predecessor": None}, {"prior_failure": {}},
                    {"candidate_files": {"implementation.py": "a" * 64, "extra.py": "b" * 64}}):
        with pytest.raises(ValueError):
            recover(**changes)
    previous.authorization_receipt_id = "different"
    with pytest.raises(ValueError):
        recover()


def test_check_saved_candidate_without_failed_build_replies_without_delegation():
    """A check-only turn cannot open a new build or ask a model to invent a candidate."""
    _, service, worker, model, _, calls = setup([delegate, question, ask_operator])
    state = start(service)
    before = anyio.run(worker.run_pending, state.conversation_id)
    call_count = len(calls)
    service.submit(state.conversation_id, TurnCommand(operation_key="check-only", expected_revision=before.revision,
        intent=PublicIntent.CHECK_RETAINED, text="Check the saved candidate.", context=before.context))
    after = anyio.run(worker.run_pending, state.conversation_id)
    assert after.attempts[-1].status is AttemptStatus.FAILED
    assert "last build" in after.turns[-1].text and after.turns[-1].role == "system"
    assert len(model.requests) == 3 and len(calls) == call_count
    assert anyio.run(worker.run_pending, state.conversation_id) == after


@pytest.mark.parametrize("outcome", ["correct", "repeat", "mixed"])
def test_methods_question_length_uses_only_the_existing_correction(outcome):
    """A prose-only rejection allows one correction while preserving the user's full Methods brief."""
    rejected = "Private rejected delegation wording. " * 24
    brief = "Use the complete researcher's selection and allocation rules. " * 17

    def invalid(public):
        call = delegate(public, kind="allocation")
        task = call.tool_calls[0]["args"]["task"]
        task.update(question=rejected, unresolved_fields=[])
        if outcome == "mixed":
            task["component_kind"] = "another-role"
        return call

    def corrected(public):
        call = delegate(public, kind="allocation")
        call.tool_calls[0]["args"]["task"].update(question="What rules govern eligible positions?", unresolved_fields=[])
        return call

    steps = {"correct": [invalid, corrected, question, ask_operator], "repeat": [invalid, invalid],
             "mixed": [invalid]}[outcome]
    _, service, worker, model, contexts, _ = setup(steps)
    initial = start(service, text=brief)
    after = anyio.run(worker.run_pending, initial.conversation_id)
    assert len(model.requests) == len(steps)
    assert rejected not in str(model.requests[1:]) + after.model_dump_json()
    assert len([ctx for ctx, _ in contexts if ctx.role == "quant_methods_agent"]) == int(outcome == "correct")
    if outcome != "mixed":
        assert "Shorten task.question" in model.requests[1].messages[0].content
    if outcome == "correct":
        request = model.contexts[2]["request"]
        assert "".join(request["entry"]["constraints"]) == "Human request: " + brief.strip()
        assert request["purpose"] == "What rules govern eligible positions?"
    else:
        assert after.attempts[-1].status is AttemptStatus.FAILED
        assert len(after.turns) == 2


def test_rejected_package_recheck_requires_exact_source_refs_and_fresh_single_grant():
    """Only the closed, explicitly selected numerical submission can use one renewed check."""
    from types import SimpleNamespace as NS

    from trader_agents.application.retained_check import _failed_package
    from trader_research.foundation import ArtifactReference, json_payload_hash

    digest = "a" * 64
    record = {"name": "signal", "source_hash": digest, "entrypoint": {"factory_name": "build_component"}}
    def ref(kind):
        return ArtifactReference(artifact_type=kind, uri="research://postgres/" + kind + "/one",
                                 metadata={"payload_sha256": json_payload_hash(record)})

    impl, report = ref("implementation_version"), ref("implementation_validation_report")
    pins = NS(definition_ref=ref("component_definition"), formal_report_ref=ref("component_formal_report"))
    prior = NS(status="failed", authorization_receipt_id="old", actor="agent:author", pins=pins,
               revision=3, operation_key="submit")
    grant = NS(receipt_id="old", meaning_receipt_id="accepted", pins=pins)
    fresh = NS(revision=4, receipt_id="new", meaning_receipt_id="accepted", pins=pins,
               command=NS(action="authorize_work", budget=NS(max_attempts=1, max_wall_time_seconds=120)))
    worker = NS(decisions=NS(evidence=NS(check=lambda *a, **kw: prior),
                             artifacts=NS(load_artifact_record=lambda *a: NS(payload=record))))
    life = {"admission_failed": True, "admission_passed": False, "workspace_destroyed": True,
            "numerical_assignment": {"selected": "price"}, "checked_implementation": impl.to_dict(),
            "checked_report": report.to_dict(), "package_id": "package", "package_source_hash": digest,
            "candidate_files": {"implementation.py": digest}, "submission_history": [
                {"source_sha256": digest, "arguments": {"candidate_package_id": "package",
                 "operation_key": "submit", "implementation_kind": "signal", "factory_name": "build_component"}}]}

    def check(refs=(impl, report), receipts=(fresh,), **changes):
        return _failed_package(worker, NS(context=NS(evidence_refs=refs)), {**life, **changes},
                               NS(model_copy=lambda update: NS(**update)), NS(attempt_id="author"),
                               grant, NS(receipts=receipts))

    accepted = check()
    assert accepted.candidate.source_hash == digest and accepted.source.authorization_receipt_id == "new"
    assert accepted.arguments["previous_implementation_ref"] == impl.to_dict()
    for changes in ({"refs": ()}, {"refs": (report, impl)}, {"receipts": ()},
                    {"package_source_hash": "b" * 64}, {"workspace_destroyed": False},
                    {"admission_passed": True}, {"submission_history": []}):
        with pytest.raises(ValueError):
            check(**changes)
    retry = ref("implementation_version")
    retry = ArtifactReference(**{**retry.to_dict(), "uri": retry.uri + "-retry"})
    later = NS(status="failed", revision=5, pins=pins, operation_key="check:author:package:attempt")
    worker.decisions.evidence.check = lambda w, i, r, **kw: later if i == retry else prior
    renewal = NS(**{**vars(fresh), "revision": 6, "receipt_id": "final"})
    repeated = check(refs=(retry, report), receipts=(fresh, renewal))
    assert repeated.arguments["expected_revision"] == 6
    assert repeated.arguments["previous_implementation_ref"] == retry.to_dict()
    later.operation_key = "check:author:other:attempt"
    with pytest.raises(ValueError, match="same Engineering package"):
        check(refs=(retry, report), receipts=(fresh, renewal))
    fresh.command.budget.max_attempts = 2
    with pytest.raises(ValueError, match="single-check"):
        check()


def test_saved_check_refuses_a_channel_that_would_shorten_its_deadline():
    """A short read ceiling must leave the reservation unused instead of clipping its time."""
    from trader_agents.application.retained_check import _check_seconds

    assert _check_seconds(120, 135) == 120
    with pytest.raises(ValueError, match="No check was reserved"):
        _check_seconds(120, 60)
