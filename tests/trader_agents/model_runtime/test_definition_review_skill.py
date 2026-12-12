"""Exercise on-demand review through the real Supervisor and outgoing SDK request.

Subject: The scoped definition-review skill, retained identity and request budget.
Level: In-process application and provider-wire integration.
Collaborators: Real Deep Agents and LangChain middleware, OpenRouter adapter,
    MCP SDK, and in-memory checkpoint and research stores. HTTP replies are scripted.
Guarantees: Bounded discovery, precise tool exposure, on-demand text, request
    accounting, and rejection when installed or retained identity changes.
Non-goals: Hosted model judgment, PostgreSQL behavior and numerical validation.
"""

from dataclasses import replace
import json

import httpx
import pytest

from trader_agents import first_slice_programs
from trader_agents.contracts.authoring import AuthoringCheckpoint
from trader_agents.coordination import authoring
from trader_agents.mcp.policy import PolicyViolation
from trader_agents.model_runtime import definition_review_skill as skills
from trader_agents.model_runtime.middleware import NativeEffectUncertain
from trader_agents.model_runtime.profiles import HY4_FLASH_EVALUATION_MODEL_PROFILE_ID
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.model_runtime.request_budget import wire_input_bound
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.events import AgentEventName, RecordingObservabilityEventSink
from trader_research.governance import AttemptStatus
from tests.trader_agents.application_runtime.support.conversation import setup, start
from tests.trader_agents.support.native_model import native_final, native_tool_call
from tests.trader_research.governance.support.component_decisions import authorize


_GUIDE_MARKER = "Check the information cutoff against when each input is available."
_INDEX_MARKER = "Available reviewed skill: definition-review v1.0.0."
_FINAL = {"action": "ask_operator", "summary": "The current request needs one choice.",
          "criteria_applied": ["Exact user scope"], "operator_question": "Which component should we review next?"}


@pytest.mark.parametrize("case", ["selected", "unselected", "accepted", "missing"])
@pytest.mark.anyio
async def test_definition_review_skill_reaches_only_eligible_wire_requests(case, monkeypatch, tmp_path):
    """The real wire carries an indexed or loaded guide only on the applicable authoring call."""
    canonical, service, worker, _, contexts, mcp_calls = setup([])
    selected = None
    if case == "accepted":
        authorize(canonical)
        selected = canonical["definition"]
    if case == "missing":
        monkeypatch.setattr(skills, "files", lambda _: tmp_path)
    conversation = start(service, selected=selected)
    profile = worker.model_profiles.get(HY4_FLASH_EVALUATION_MODEL_PROFILE_ID)
    worker.programs = first_slice_programs(model_profile_id=profile.profile_id)
    worker.policy = replace(worker.policy, model_profile_id=profile.profile_id)
    emitted = RecordingObservabilityEventSink()
    worker.event_emitter = AgentEventEmitter(sink=emitted)
    wire_requests = []

    def reply(request):
        wire_requests.append(request.content)
        name, args = ((skills.DEFINITION_REVIEW_TOOL, {}) if case == "selected" and len(wire_requests) == 1
                      else ("AuthoringDecision", _FINAL))
        return httpx.Response(200, json={
            "id": f"skill-wire-{len(wire_requests)}", "object": "chat.completion", "created": 1,
            "model": profile.model, "provider": "Tencent", "system_fingerprint": "fixture",
            "usage": {"prompt_tokens": 120, "completion_tokens": 9, "total_tokens": 129},
            "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
                "role": "assistant", "content": None, "tool_calls": [{
                    "id": f"choice-{len(wire_requests)}", "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)},
                }],
            }}],
        })

    async with open_chat_model(profile, environment={"TRADER_AGENTS_LLM_API_KEY": "fixture"},
                               transport=httpx.MockTransport(reply)) as model:
        worker.model = model
        outcome = await worker.run_pending(conversation.conversation_id)

    attempt = outcome.attempts[0]
    assert all(call[1] != skills.DEFINITION_REVIEW_TOOL for call in mcp_calls)
    if case == "missing":
        assert not wire_requests
        assert attempt.status is AttemptStatus.FAILED
        assert "packaged definition-review guide is unavailable" in attempt.outcome
        return

    assert attempt.status is AttemptStatus.SUCCEEDED
    assert len(wire_requests) == (2 if case == "selected" else 1)
    calls = [json.loads(request) for request in wire_requests]
    first_system = calls[0]["messages"][0]["content"]
    first_tools = {tool["function"]["name"]: tool["function"] for tool in calls[0]["tools"]}
    assert not {"read_file", "write_file", "edit_file", "ls", "grep", "glob", "execute"} & first_tools.keys()
    assert _GUIDE_MARKER not in first_system
    invocation = contexts[0][1]
    config = {"configurable": {"thread_id": f"{worker.session_id(attempt.attempt_id)}:supervisor:{invocation.invocation_id}"}}
    saved = await worker.checkpointer.aget_tuple(config)
    assert saved is not None
    checkpoint = saved.checkpoint["channel_values"]
    retained = AuthoringCheckpoint.model_validate(checkpoint["role_state"]["authoring"])
    assert _GUIDE_MARKER not in repr(checkpoint)

    if case == "accepted":
        assert _INDEX_MARKER not in first_system
        assert skills.DEFINITION_REVIEW_TOOL not in first_tools
        public = json.loads(calls[0]["messages"][1]["content"])
        assert public["turn"]["context"]["selected_ref"] == selected.to_dict()
        assert public["authority_facts"]["human_meaning_receipt_id"] == invocation.meaning_receipt_id
        assert invocation.meaning_receipt_id and invocation.authorization_receipt_id
        assert retained.definition_review_skill is None
        return

    assert first_system.count(_INDEX_MARKER) == 1
    index = first_system.partition(_INDEX_MARKER)[2].split("\n\n", 1)[0]
    assert len(index) < 250
    assert set(first_tools) == {
        "AuthoringDecision", "task", skills.DEFINITION_REVIEW_TOOL,
        "research_get_conversation", "research_get_conversation_history",
        "research_browse_component_evidence", "research_search_component_evidence", "research_get_component_evidence",
    }
    search = first_tools["research_search_component_evidence"]["parameters"]
    assert "source_ids" in search["properties"] and "source_ids" not in search.get("required", [])
    assert first_tools[skills.DEFINITION_REVIEW_TOOL]["parameters"]["properties"] == {}
    if case == "unselected":
        assert retained.definition_review_skill is None
        return

    second_system = calls[1]["messages"][0]["content"]
    assert _GUIDE_MARKER in second_system
    assert _INDEX_MARKER not in second_system
    assert skills.DEFINITION_REVIEW_TOOL not in {tool["function"]["name"] for tool in calls[1]["tools"]}
    assert retained.definition_review_skill is not None
    assert retained.definition_review_skill.sha256 in second_system
    before_read, after_read = [json.loads(call["messages"][1]["content"])["budget_used"] for call in calls]
    assert after_read["tool_calls"] == before_read["tool_calls"] + 1
    assert after_read["mutations"] == before_read["mutations"]
    starts = [event for event in emitted.events if event.name is AgentEventName.MODEL_CALL_STARTED]
    assert len(starts) == 2
    for event, request in zip(starts, wire_requests, strict=True):
        assert event.fields["reserved_tokens"] >= wire_input_bound(request) + profile.max_output_tokens
    system_bytes = [event.fields["context_breakdown"]["message_bytes_by_role"]["system"] for event in starts]
    assert system_bytes[1] - system_bytes[0] > 900
    assert starts[1].fields["reserved_tokens"] > starts[0].fields["reserved_tokens"]

    restored = skills.DefinitionReviewSkill()
    restored.validate(invocation, retained.definition_review_skill)
    assert _GUIDE_MARKER in restored.review_prompt(invocation, retained.definition_review_skill)
    changed = retained.definition_review_skill.model_copy(update={"sha256": "f" * 64})
    with pytest.raises(PolicyViolation, match="retained definition-review identity"):
        restored.validate(invocation, changed)
    unrelated = invocation.model_copy(update={"meaning_receipt_id": "accepted"})
    with pytest.raises(PolicyViolation, match="cannot use a prior"):
        restored.validate(unrelated, retained.definition_review_skill)
    monkeypatch.setattr(skills, "files", lambda _: tmp_path)
    with pytest.raises(PolicyViolation, match="packaged definition-review guide is unavailable"):
        restored.validate(invocation, retained.definition_review_skill)


@pytest.mark.parametrize("installed", ["same", "missing", "changed"])
@pytest.mark.anyio
async def test_supervisor_reopens_after_the_skill_read_without_reselecting(installed, monkeypatch, tmp_path):
    """A new graph rehydrates a settled skill pin, or blocks before another model call."""
    _, service, worker, model, _, _ = setup([
        native_tool_call(skills.DEFINITION_REVIEW_TOOL, {}, call_id="skill-read"),
        native_final("AuthoringDecision", _FINAL),
    ])
    conversation = start(service)
    compile_agent = authoring.create_supervisor_agent
    interrupted = False

    def interrupt_once(**kwargs):
        agent = compile_agent(**kwargs)
        if interrupted:
            return agent
        invoke = agent.ainvoke

        async def invoke_until_acknowledged(graph_input, config, **kwargs):
            nonlocal interrupted
            await invoke(graph_input, config, interrupt_after=["tools"], **kwargs)
            interrupted = True
            raise NativeEffectUncertain()

        agent.ainvoke = invoke_until_acknowledged
        return agent

    monkeypatch.setattr(authoring, "create_supervisor_agent", interrupt_once)
    pending = await worker.run_turn(conversation.conversation_id, conversation.turns[0].turn_id)
    assert pending.attempts[0].status is AttemptStatus.RUNNING
    assert len(model.requests) == 1
    if installed != "same":
        monkeypatch.setattr(skills, "files", lambda _: tmp_path)
        if installed == "changed":
            changed = tmp_path / "skills/definition-review/SKILL.md"
            changed.parent.mkdir(parents=True)
            changed.write_text("Changed guide.\n", encoding="utf-8")

    resumed = await replace(worker).run_pending(conversation.conversation_id)
    assert len(resumed.attempts) == 1
    attempt = resumed.attempts[0]
    if installed == "same":
        assert attempt.status is AttemptStatus.SUCCEEDED
        assert len(model.requests) == 2
        assert _GUIDE_MARKER in model.requests[1].messages[0].content
        assert skills.DEFINITION_REVIEW_TOOL not in model.requests[1].tool_names
    else:
        assert attempt.status is AttemptStatus.FAILED
        code = "definition_review_unavailable" if installed == "missing" else "definition_review_changed"
        assert code in attempt.outcome
        assert len(model.requests) == 1
