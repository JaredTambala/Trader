"""Direct OpenAI configuration and structured response contracts.

Subject: Hosted profile settings, credential isolation, request and response admission.
Level: In-process adapter and structured-runner integration.
Collaborators: Real registry, runner, budget and client; scripted HTTP responses only.
Guarantees: Explicit reasoning and output limits reach the provider; refusals,
    truncation, identity drift and missing usage cannot become accepted decisions.
Non-goals: Network access, model judgment, provider availability and live billing.
"""

from dataclasses import replace
import json

import anyio
import pytest

from trader_agents import (
    AgentRole, BudgetLedger, DataAgentTurn, OPENAI_MODEL_PROFILE_ID,
    RuntimeConfiguredLlmClient, StructuredModelRunner, development_model_profiles,
    first_slice_programs, profile_environment,
)
from trader_agents.model_runtime.client import (
    LlmConfigurationError, LlmJsonRequest, LlmMessage, LlmRequestError,
    build_llm_client_from_env,
)
from tests.trader_agents.support.runtime_contracts import _budget, _correlation


def _response():
    return {
        "model": "gpt-6.1-sol",
        "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
            "action": "change_phase", "public_rationale": "Review available evidence.",
            "next_phase": "review",
        })}}],
        "usage": {"prompt_tokens": 1200, "completion_tokens": 300,
            "completion_tokens_details": {"reasoning_tokens": 250}},
    }


class ResponseTransport:
    """Capture one request and return one supplied provider envelope."""

    def __init__(self, response):
        self.response = response
        self.calls = []

    async def post_json(self, url, payload, **kwargs):
        self.calls.append((url, payload, kwargs))
        return self.response


def _environment():
    return {**profile_environment(development_model_profiles().get(OPENAI_MODEL_PROFILE_ID)),
        "TRADER_AGENTS_LLM_API_KEY": "test-secret"}


def _request():
    return LlmJsonRequest(messages=(LlmMessage("user", "Return JSON."),),
        response_schema={"type": "object"}, temperature=None, reasoning_effort="medium", max_tokens=8192)


def test_hosted_runner_uses_profile_settings_and_counts_reasoning_once():
    """The production path carries settings and total completion usage without retaining reasoning."""
    profile = development_model_profiles().get(OPENAI_MODEL_PROFILE_ID)
    program = first_slice_programs(model_profile_id=profile.profile_id).for_role(AgentRole.DATA_RESEARCH)
    transport = ResponseTransport(_response())
    runner = StructuredModelRunner(RuntimeConfiguredLlmClient(env=_environment(), transport=transport))
    ledger = BudgetLedger(_budget())

    async def invoke():
        return await runner.invoke(program=program, profile=profile, output_type=DataAgentTurn,
            instruction="Choose the next action.", public_context={}, ledger=ledger,
            correlation=replace(_correlation(program.program_id), model_profile_id=profile.profile_id))

    result = anyio.run(invoke)
    assert result.output.next_phase == "review"
    assert ledger.usage.model_calls == 1
    assert (ledger.usage.input_tokens, ledger.usage.output_tokens) == (1200, 300)
    url, payload, options = transport.calls[0]
    assert url == "https://api.openai.com/v1/chat/completions"
    assert options["headers"] == {"Authorization": "Bearer test-secret"}
    assert 0 < options["timeout_seconds"] <= profile.timeout_seconds
    assert payload["reasoning_effort"] == "medium"
    assert payload["max_completion_tokens"] == 8192
    assert payload["store"] is False
    assert payload["response_format"] == {"type": "json_object"}
    assert not {"temperature", "max_tokens", "think", "options", "tools"}.intersection(payload)
    assert "test-secret" not in json.dumps(profile.to_dict())
    assert "test-secret" not in json.dumps(payload)
    assert "test-secret" not in repr(build_llm_client_from_env(_environment()))


@pytest.mark.parametrize("change,expected", [
    ("refusal", "refused"), ("length", "finish normally"),
    ("content_filter", "finish normally"), ("missing_finish", "finish normally"),
    ("model", "model identifier"), ("missing_model", "model identifier"),
    ("missing_usage", "token usage"), ("invalid_usage", "token usage"),
    ("invalid_json", "JSON"),
])
def test_hosted_failures_do_not_return_an_accepted_completion(change, expected):
    """Even valid-looking JSON is refused when provider completion evidence is invalid."""
    response = _response()
    if change == "refusal":
        response["choices"][0]["message"]["refusal"] = "provider refusal text"
    elif change in {"length", "content_filter", "missing_finish"}:
        response["choices"][0]["finish_reason"] = None if change == "missing_finish" else change
    elif change == "model":
        response["model"] = "unexpected-model"
    elif change == "missing_model":
        del response["model"]
    elif change == "missing_usage":
        del response["usage"]
    elif change == "invalid_usage":
        response["usage"]["completion_tokens"] = True
    else:
        response["choices"][0]["message"]["content"] = "not json"
    transport = ResponseTransport(response)
    client = build_llm_client_from_env(_environment(), transport=transport)

    async def invoke():
        with pytest.raises(LlmRequestError, match=expected):
            await client.complete_json_with_usage(_request())

    anyio.run(invoke)
    assert len(transport.calls) == 1


@pytest.mark.parametrize("override,expected", [
    ({"TRADER_AGENTS_LLM_API_KEY": ""}, "API_KEY"),
    ({"TRADER_AGENTS_LLM_BASE_URL": "https://elsewhere.invalid/v1"}, "Direct OpenAI"),
    ({"TRADER_AGENTS_LLM_MODEL_REVISION": "different-model"}, "model_revision"),
])
def test_direct_openai_configuration_fails_before_dispatch(override, expected):
    """A key, official endpoint and coherent provider identity are required."""
    with pytest.raises(LlmConfigurationError, match=expected):
        build_llm_client_from_env({**_environment(), **override})


def test_reasoning_profile_is_closed_and_digest_bound():
    """Reasoning settings change identity; unsupported or conflicting settings fail early."""
    profile = development_model_profiles().get(OPENAI_MODEL_PROFILE_ID)
    assert replace(profile, reasoning_effort="low").profile_digest != profile.profile_digest
    for changes in ({"reasoning_effort": "auto"}, {"temperature": 0},
        {"provider": "ollama"}, {"thinking": True}, {"model_revision": "different-model"}):
        with pytest.raises(ValueError):
            replace(profile, **changes)
    assert profile.model == profile.model_revision == "gpt-6.1-sol"
    assert profile_environment(profile).keys().isdisjoint({"TRADER_AGENTS_LLM_API_KEY", "OPENAI_API_KEY"})
