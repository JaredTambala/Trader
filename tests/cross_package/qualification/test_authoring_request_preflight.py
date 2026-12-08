"""Exercise the single-signal authoring budget before any hosted inference.

Subject: The accepted two-close price-change turn and its supervised Nemotron handoff.
Level: Application and SDK wire integration.
Collaborators: Real research services, MCP, role graphs and provider adapter,
    with an in-memory store and HTTPX responses in place of hosted inference.
Guarantees: Each settlement case preserves final review and stops the first
    unaffordable Engineering request before physical dispatch.
Non-goals: Model judgment, typical token usage, and candidate validation.
"""

import asyncio
from dataclasses import replace
import json

import httpx
import pytest

from trader_agents.model_runtime import middleware
from trader_agents.model_runtime.profiles import NEMOTRON_ULTRA_MODEL_PROFILE_ID, development_model_profiles
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.model_runtime.request_budget import wire_input_bound
from tests.cross_package.qualification.support import paired_authoring_campaign as campaign
from tests.trader_agents.model_runtime.test_native_provider_models import _hosted_response


@pytest.mark.parametrize("usage_case", ["maximum-admitted", "retained-nemotron-usage", "optimistic-current-size"])
def test_single_signal_budget_stops_before_unfunded_engineering(tmp_path, monkeypatch, usage_case):
    """An insufficient grant stops Engineering before a source write and preserves final review."""
    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    monkeypatch.setattr(campaign, "BUDGET", replace(campaign.BUDGET, max_model_calls=12, max_tokens=150_000 if usage_case == "maximum-admitted" else 96_000))
    calls = []
    engineering_requests = []
    prepared_bound = middleware.prepared_request_bound

    def observe_preparation(messages, tools, final_schema, **kwargs):
        bound = prepared_bound(messages, tools, final_schema, **kwargs)
        public = json.loads(messages[1].content)
        if "build_contract" in public:
            engineering_requests.append((
                public["phase"],
                bound + profile.max_output_tokens,
                public["delegation"]["reserved_tokens"] - (
                    public["budget_used"]["input_tokens"] + public["budget_used"]["output_tokens"]
                ),
            ))
        return bound

    monkeypatch.setattr(middleware, "prepared_request_bound", observe_preparation)

    def reply(request):
        body = json.loads(request.content)
        public = json.loads(body["messages"][1]["content"])
        offered = [tool["function"]["name"] for tool in body["tools"]]
        input_bound = wire_input_bound(request.content)
        output_bound = body["max_tokens"]
        # Model the high-use endpoint of the admitted request, never inferred usage.
        input_tokens = min(input_bound, profile.context_window_tokens - output_bound)
        call_number = len(calls) + 1
        phase = public.get("phase")
        calls.append((phase, None))
        # Prior Nemotron provider responses for exactly these choices, from
        # nemotron-concrete-authoring-01/budget.jsonl. Inputs have since changed.
        if usage_case == "optimistic-current-size":
            # Favorable sensitivity case, below the observed comparable input ratios.
            input_tokens, output_tokens = len(request.content) * 19 // 100, 60
        elif usage_case == "retained-nemotron-usage" and call_number <= 2:
            input_tokens, output_tokens = ((18_504, 572), (14_187, 46))[call_number - 1]
        else:
            output_tokens = output_bound
        if call_number == 1:
            name = "task"
            arguments = {"task": {"task_id": "implement-accepted-signal",
                "role": "strategy_engineering", "work_kind": "construct",
                "required_evidence": ["implementation_version", "implementation_validation_report"],
                "expected_information_gain": "Determine whether the accepted signal passes the independent checks."}}
        elif "build_contract" in public:
            assert call_number == 2 and phase == "investigate"
            name = "choose_build"
            arguments = {"build_decision": "author"}
        else:
            assert offered == ["AuthoringDecision"]
            assert output_bound == min(3_072, profile.max_output_tokens)
            specialist, = public["specialist_returns"]
            assert specialist["status"] in {"blocked", "failed"}
            assert specialist["blockers"][0]["code"] == "request_budget_exhausted"
            name = "AuthoringDecision"
            arguments = {"action": "stop_fail_closed", "summary": "Insufficient budget for the required Engineering request.",
                "criteria_applied": ["Independent evidence and admitted remaining budget"],
                "reviewed_delegation_ids": [specialist["delegation_id"]], "blockers": specialist["blockers"]}
        assert name in offered
        calls[-1] = (phase, name)
        result = _hosted_response(profile.model, upstream=profile.openrouter_route.upstream,
            content=None, tool_name=name, arguments=arguments)
        result["usage"] = {"prompt_tokens": input_tokens, "completion_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens}
        return httpx.Response(200, json=result)

    async def exercise():
        async with open_chat_model(profile, environment={"TRADER_AGENTS_LLM_API_KEY": "offline-fixture"},
                transport=httpx.MockTransport(reply)) as model:
            worker, canonical, conversation, mcp_calls, _ = campaign.compose_close_change(tmp_path, "supervised", model, {
                "profile": profile.to_dict(), "repository": str(campaign.ROOT), "source": {},
                "image": "test@sha256:" + "a" * 64})
            result = await worker.run_pending(conversation.conversation_id)
            assert not canonical["human"].read(canonical["working_id"]).attempts
            tools_called = {call["tool"] for call in mcp_calls}
            assert tools_called.isdisjoint({
                "research_get_component_evidence", "coding_search_repository", "coding_read_repository_file",
                "coding_read_candidate_file", "coding_write_candidate_file",
            })
            workspace_calls = [call["ok"] for call in mcp_calls if call["tool"] == "coding_create_workspace"]
            assert workspace_calls == ([True] if ("investigate", "choose_build") in calls else [])
            return result

    result = asyncio.run(exercise())
    engineering_dispatches = [call for call in calls if call[0] is not None]
    assert engineering_dispatches in ([], [("investigate", "choose_build")])
    assert calls == [(None, "task"), *engineering_dispatches, (None, "AuthoringDecision")]
    assert len(engineering_requests) == len(engineering_dispatches) + 1
    for _, requested, remaining in engineering_requests[:-1]:
        assert requested <= remaining
    blocked_phase, requested, remaining = engineering_requests[-1]
    assert blocked_phase == ("construct" if engineering_dispatches else "investigate")
    assert requested > remaining, f"Expected Engineering to exceed its remaining grant ({requested=} {remaining=})"
    attempt, = result.attempts
    assert attempt.status.value == "failed"
    assert result.turns[-1].text.split("\n\n") == [
        "Insufficient budget for the required Engineering request.",
        "The complete prepared request and output allowance do not fit the admitted budget. "
        "No provider request was sent; review the context and remaining allowance.",
    ]
