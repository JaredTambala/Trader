"""Methods semantic effect recovery, exact invocation pins and bounded resources.

Subject: Checkpoint boundaries around immutable Methods MCP writes.
Level: In-process workflow with real MCP and component repositories.
Collaborators: Actual LangGraph MemorySaver and formal services; scripted model
responses and explicit process interruption after a real committed effect.
Guarantees: Exact replay preserves immutable records, uncertain attempts remain
charged, no duplicate model decisions on reopen, and stale invocations stop.
Non-goals: Real model judgment, Postgres checkpoint durability and host leases.
"""

import json

import anyio
from langgraph.checkpoint.memory import MemorySaver
import pytest

from trader_agents.checkpointing import specialist_thread_config
from trader_agents.contracts.methods import MethodsRequest
from tests.trader_agents.specialists.support.methods import authoring, call, proposal, result, run, setup, turn


class ProcessInterrupted(BaseException):
    """Simulate process termination after a real committed semantic write."""


def test_commit_before_lost_reply_recovers_exact_content_and_charges_both_calls():
    """An uncertain semantic write replays identical content without creating new meaning."""
    ctx = setup()
    # Discovery and dispatch each have a60-second bound. A lost acknowledgement
    # retains that120-second reservation; fund recovery before the first call.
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
        assert state["lifecycle"]["pending"]["proposal"]["arguments"] == client.calls[0][1]
        assert state["budget_usage"]["tool_calls"] == 1
        assert not state["evidence_refs"]
        client.after_call = None
        outcome, resumed_model = await run(ctx, [*authoring(request)[1:], result(request)], checkpointer=saver)
        assert outcome.status.value == "partial", outcome
        assert client.calls[0] == client.calls[1]
        assert client.results[0]["artifacts"] == client.results[1]["artifacts"]
        assert outcome.budget_used.tool_calls == 4 and outcome.budget_used.mutations == 3
        assert outcome.budget_used.model_calls == 4 and len(resumed_model.requests) == 3
        assert 120_000 <= outcome.budget_used.duration_ms <= 300_000
        finished = await saver.aget(specialist_thread_config(session_id=ctx[2].session_id,
            delegation_id=request.delegation.delegation_id))
        serialized = json.dumps(finished["channel_values"])
        defined = finished["channel_values"]["observations"][0]["summary"]
        assert "definition_summary" in defined and "definition" not in defined
        assert finished["channel_values"]["lifecycle"]["pending"] is None
        assert '"lookback_sessions"' not in serialized
        assert '"hidden_reasoning"' not in serialized and '"representative_cases"' not in serialized
        return outcome
    anyio.run(exercise)


def test_terminal_reopen_returns_retained_public_result_without_model_or_effect():
    """The exact completed invocation is stable on reopen and is not reauthored."""
    ctx = setup()
    saver = MemorySaver()
    async def exercise():
        first, _ = await run(ctx, [*authoring(ctx[3]), result(ctx[3])], checkpointer=saver)
        calls = len(ctx[4].calls)
        second, script = await run(ctx, [], checkpointer=saver)
        assert second == first and not script.requests and len(ctx[4].calls) == calls
    anyio.run(exercise)


def test_reopen_rejects_changed_semantic_request_even_with_same_delegation():
    """A successor question cannot reuse the previous invocation's terminal result."""
    ctx = setup()
    saver = MemorySaver()
    async def exercise():
        await run(ctx, [*authoring(ctx[3]), result(ctx[3])], checkpointer=saver)
        changed = MethodsRequest.model_validate({**ctx[3].model_dump(mode="json"), "working_revision": 1})
        with pytest.raises(ValueError, match="request revision differs"):
            await run((*ctx[:3], changed, ctx[4]), [], checkpointer=saver)
    anyio.run(exercise)


def test_revision_budget_applies_to_direct_tool_actions_as_well_as_proposals():
    """Choosing the generic call-tool action cannot avoid the semantic revision ceiling."""
    ctx = setup()
    payload = ctx[3].model_dump(mode="json")
    payload["budget"]["max_revisions"] = 0
    request = MethodsRequest.model_validate(payload)
    changed = (*ctx[:3], request, ctx[4])
    outcome, _ = anyio.run(run, changed, [call(request, "research_define_component", {"definition": proposal(request)})])
    assert outcome.status.value == "blocked" and not ctx[4].calls
    assert outcome.blockers[0].code == "session_budget_exceeded"


def test_repeated_equivalent_reads_stop_at_the_shared_loop_limit():
    """The model cannot consume an unbounded stream of equivalent formal reads."""
    ctx = setup(accepted=True)
    args = {"definition_ref": ctx[0]["definition"].to_dict()}
    actions = [call(ctx[3], "research_get_component", args)] * 3
    outcome, _ = anyio.run(run, ctx, actions)
    assert outcome.blockers[0].code == "low_information_loop"
    assert len(ctx[4].calls) == 2


def test_runtime_request_mutation_during_model_call_cannot_change_effect():
    """Mutating a nested request value cannot retarget the original invocation."""
    ctx = setup()
    def mutate(public):
        ctx[3].delegation.task.required_evidence.append("mutated after delegation")
        return turn(ctx[3], "propose_definition", definition=proposal(ctx[3]))
    outcome, _ = anyio.run(run, ctx, [mutate])
    assert outcome.status.value == "blocked" and not ctx[4].calls
    assert outcome.blockers[0].code == "methods_request_changed"
