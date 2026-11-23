"""Methods semantic effect recovery, exact invocation pins and bounded resources.

Subject: Checkpoint boundaries around immutable Methods MCP writes.
Level: In-process workflow with real MCP and component repositories.
Collaborators: Actual LangGraph MemorySaver and formal services; scripted model
responses and explicit process interruption after a real committed effect.
Guarantees: Exact replay preserves immutable records, uncertain attempts remain
charged, no duplicate model decisions on reopen, and stale invocations stop.
Non-goals: Real model judgment, Postgres checkpoint durability and host leases.
"""

import anyio
from langgraph.checkpoint.memory import MemorySaver
import pytest

from trader_agents.checkpointing import specialist_thread_config
from trader_agents.contracts.methods import MethodsRequest
from trader_agents.mcp.runtime import MUTATION_REASON_FIELD
from tests.trader_agents.specialists.support.methods import authoring, call, observed, proposal, result, run, setup


class ProcessInterrupted(BaseException):
    """Simulate process termination after a real committed semantic write."""


def test_commit_before_lost_reply_recovers_exact_content_and_charges_both_calls():
    """An uncertain semantic write replays identical content without creating new meaning."""
    ctx = setup()
    # Fund recovery within the original time grant after the first dispatch reservation remains charged.
    request = MethodsRequest.model_validate({**ctx[3].model_dump(mode="json"),
        "budget": {**ctx[3].budget.model_dump(mode="json"), "max_duration_seconds": 300}})
    ctx = (*ctx[:3], request, ctx[4])
    saver = MemorySaver()
    client = ctx[4]
    def crash(name):
        if name == "research_define_component":
            raise ProcessInterrupted()
    client.after_call = crash
    async def exercise():
        with pytest.raises(ProcessInterrupted):
            await run(ctx, authoring(request), checkpointer=saver)
        persisted = await saver.aget(specialist_thread_config(session_id=ctx[2].session_id,
            delegation_id=request.delegation.delegation_id))
        state = persisted["channel_values"]
        pending = state["pending_command"]
        assert pending["tool_name"] == client.calls[0][0]
        assert {key: value for key, value in pending["arguments"].items()
                if key != MUTATION_REASON_FIELD} == client.calls[0][1]
        assert state["budget_usage"]["tool_calls"] == 1
        assert not state["role_state"]["evidence_refs"]
        client.after_call = None
        outcome, resumed_model = await run(ctx, [*authoring(request)[1:], result()], checkpointer=saver)
        assert outcome.status.value == "partial", outcome
        assert client.calls[0] == client.calls[1]
        assert client.results[0]["artifacts"] == client.results[1]["artifacts"]
        assert outcome.budget_used.tool_calls == 4 and outcome.budget_used.mutations == 3
        assert outcome.budget_used.model_calls == 4 and len(resumed_model.requests) == 3
        assert 60_000 <= outcome.budget_used.duration_ms <= 300_000
        finished = await saver.aget(specialist_thread_config(session_id=ctx[2].session_id,
            delegation_id=request.delegation.delegation_id))
        serialized = repr(finished["channel_values"])
        defined = finished["channel_values"]["role_state"]["observations"][0]["summary"]
        assert "definition_summary" in defined and "definition" not in defined
        assert finished["channel_values"]["pending_command"] is None
        summaries = [item["summary"] for item in finished["channel_values"]["role_state"]["observations"]]
        assert all("definition" not in summary for summary in summaries)
        assert all("parameters" not in summary.get("definition_summary", {}) for summary in summaries)
        # The canonical calculation explanation may name a parameter without retaining its authored value.
        meaning = next(summary["operation_meaning"] for summary in summaries if "operation_meaning" in summary)
        assert "lookback_sessions" in meaning["calculation"]
        assert "hidden_reasoning" not in serialized and "representative_cases" not in serialized
        return outcome
    anyio.run(exercise)


def test_terminal_reopen_returns_retained_public_result_without_model_or_effect():
    """The exact completed invocation is stable on reopen and is not reauthored."""
    ctx = setup()
    saver = MemorySaver()
    async def exercise():
        first, _ = await run(ctx, [*authoring(ctx[3]), result()], checkpointer=saver)
        calls, discoveries = len(ctx[4].calls), len(ctx[4].discoveries)
        second, script = await run(ctx, [], checkpointer=saver)
        assert second == first and not script.requests and len(ctx[4].calls) == calls
        assert len(ctx[4].discoveries) == discoveries
    anyio.run(exercise)


def test_resume_restores_exact_meaning_after_an_already_acknowledged_definition():
    """The first resumed model sees the original definition while its checkpoint stays compact."""
    ctx = setup()
    request = MethodsRequest.model_validate({**ctx[3].model_dump(mode="json"),
        "budget": {**ctx[3].budget.model_dump(mode="json"), "max_duration_seconds": 300}})
    ctx = (*ctx[:3], request, ctx[4])
    saver = MemorySaver()
    client = ctx[4]

    def crash(name):
        if name == "research_validate_component":
            raise ProcessInterrupted()

    async def exercise():
        client.after_call = crash
        actions = authoring(request)
        with pytest.raises(ProcessInterrupted):
            await run(ctx, actions, checkpointer=saver)
        original = client.results[0]["data"]["definition"]
        client.after_call = None
        outcome, script = await run(ctx, [actions[-1], result()], checkpointer=saver)
        assert outcome.status.value == "partial", outcome
        prepared = script.requests[0].public_context
        definition_ref = observed(prepared, "component_definition")
        assert client.calls[3] == ("research_get_component", {"definition_ref": definition_ref})
        assert [item["summary"]["definition"] for item in prepared["observations"]
                if "definition" in item["summary"]] == [original]
        assert outcome.budget_used.tool_calls == 5

    anyio.run(exercise)


def test_reopen_rejects_changed_semantic_request_even_with_same_delegation():
    """A successor question cannot reuse the previous invocation's terminal result."""
    ctx = setup()
    saver = MemorySaver()
    async def exercise():
        await run(ctx, [*authoring(ctx[3]), result()], checkpointer=saver)
        changed = MethodsRequest.model_validate({**ctx[3].model_dump(mode="json"), "working_revision": 1})
        with pytest.raises(ValueError, match="exact invocation pins"):
            await run((*ctx[:3], changed, ctx[4]), [], checkpointer=saver)
    anyio.run(exercise)


def test_revision_budget_applies_to_native_definition_tool():
    """Choosing the native definition tool cannot avoid the semantic revision ceiling."""
    ctx = setup()
    payload = ctx[3].model_dump(mode="json")
    payload["budget"]["max_revisions"] = 0
    request = MethodsRequest.model_validate(payload)
    changed = (*ctx[:3], request, ctx[4])
    outcome, _ = anyio.run(run, changed, [call("research_define_component", {"definition": proposal(request)})])
    assert outcome.status.value == "blocked" and not ctx[4].calls
    assert outcome.blockers[0].code == "session_budget_exceeded"


def test_repeated_equivalent_reads_stop_at_the_shared_loop_limit():
    """The model cannot consume an unbounded stream of equivalent formal reads."""
    ctx = setup(accepted=True)
    args = {"definition_ref": ctx[0]["definition"].to_dict()}
    actions = [call("research_get_component", args)] * 3
    outcome, _ = anyio.run(run, ctx, actions)
    assert outcome.blockers[0].code == "low_information_loop"
    assert len(ctx[4].calls) == 2


def test_runtime_request_mutation_during_model_call_cannot_change_effect():
    """Mutating a nested request value cannot retarget the original invocation."""
    ctx = setup()
    def mutate(_invocation):
        ctx[3].delegation.task.required_evidence.append("mutated after delegation")
        return call("research_define_component", {"definition": proposal(ctx[3])})
    outcome, _ = anyio.run(run, ctx, [mutate])
    assert outcome.status.value == "blocked" and not ctx[4].calls
    assert outcome.blockers[0].code == "methods_request_changed"
