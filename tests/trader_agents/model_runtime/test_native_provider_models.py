"""Exercise native chat providers through the admitted model boundary.

Subject: Provider composition, tool messages, final responses and usage attribution.
Level: In-process LangChain and provider SDK integration.
Collaborators: Real framework, adapters and SDKs with synthetic HTTP wire fixtures.
Guarantees: Explicit profile settings, bounded model identity, no retries, and
    validated physical-call metadata survive final parsing failures.
Non-goals: Credentials, external connections, live billing and model judgment.
"""

from __future__ import annotations

import asyncio
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
import json
from typing import Any

import httpx
from langchain_core.messages import HumanMessage
from langchain.agents import create_agent
from langchain.agents.middleware import wrap_model_call
from langchain.agents.structured_output import StructuredOutputError
from langchain_core.language_models import BaseChatModel
from langsmith import tracing_context
from openai import APIConnectionError, OpenAIError
from openrouter.errors import OpenRouterError
from pydantic import BaseModel, ConfigDict
import pytest

from trader_agents.contracts.domain import AgentRole
from trader_agents.model_runtime.programs import first_slice_programs
from trader_agents.model_runtime.profiles import (
    DEVELOPMENT_MODEL_PROFILE_ID,
    HY4_FLASH_EVALUATION_MODEL_PROFILE_ID,
    NEMOTRON_ULTRA_MODEL_PROFILE_ID,
    OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID,
    OPENROUTER_GPT55_MODEL_PROFILE_ID,
    OPENAI_MODEL_PROFILE_ID,
    ModelProfile,
    OllamaRuntimeOptions,
    development_model_profiles,
)
from trader_agents.model_runtime.providers import (
    ModelProviderError,
    ProviderResponse,
    capture_model_response,
    open_chat_model,
    response_format_for,
)


_ENVIRONMENT = {"TRADER_AGENTS_LLM_API_KEY": "fixture-credential"}


@pytest.mark.parametrize("tool_choice", ["required", "any"])
def test_nemotron_framework_forcing_uses_auto_and_preserves_source(tool_choice):
    """Framework-forced tools use auto on the wire and retain multiline source verbatim."""
    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    source = 'def value():\n    """Preserve quotes and indentation."""\n\n    return "a\\\\b"\n'
    requests = []
    tool = {"type": "function", "function": {
        "name": "write_source", "description": "Return the complete source file.",
        "parameters": {"type": "object", "properties": {"content": {"type": "string"}},
                       "required": ["content"], "additionalProperties": False},
    }}

    def reply(request):
        payload = json.loads(request.content)
        requests.append(payload)
        assert payload["tool_choice"] == "auto"
        assert payload["provider"] == {"only": ["nvidia"], "allow_fallbacks": False, "require_parameters": True}
        assert payload["stream"] is False
        return httpx.Response(200, json=_hosted_response(
            profile.model, content=None, tool_name="write_source", arguments={"content": source}, upstream="Nvidia",
        ))

    async def invoke():
        async with open_chat_model(profile, environment=_ENVIRONMENT, transport=httpx.MockTransport(reply)) as model:
            result = await model.bind_tools([tool], tool_choice=tool_choice).ainvoke([HumanMessage("Write the source.")])
        assert len(result.tool_calls) == 1
        assert result.tool_calls[0]["args"]["content"] == source

    asyncio.run(invoke())
    assert len(requests) == 1


class ReviewResult(BaseModel):
    """Bounded final contract for the synthetic provider loop."""

    model_config = ConfigDict(extra="forbid", strict=True)
    message: str


async def read_fixture_evidence() -> str:
    """Read the bounded evidence fixture."""
    return "The fixture evidence is available."


def _hosted_response(
    model: str, *, content: str | None = "Final", tool_name: str | None = None,
    arguments: dict[str, Any] | None = None, upstream: str = "Tencent",
) -> dict[str, Any]:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_name:
        message["tool_calls"] = [{
            "id": "tool-" + tool_name,
            "type": "function",
            "function": {"name": tool_name, "arguments": json.dumps(arguments or {})},
        }]
    return {
        "id": "response-fixture",
        "object": "chat.completion",
        "created": 1,
        "model": model,
        "provider": upstream,
        "system_fingerprint": "fixture-fingerprint",
        "choices": [{
            "index": 0, "message": message, "finish_reason": "tool_calls" if tool_name else "stop",
        }],
        "usage": {
            "prompt_tokens": 8, "completion_tokens": 3, "total_tokens": 11,
            "completion_tokens_details": {"reasoning_tokens": 2}, "cost": 0.000001,
        },
    }


def _ollama_response(model: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return {
        "model": model, "done": True, "done_reason": "stop", "prompt_eval_count": 8,
        "eval_count": 3, "message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": tool_name, "arguments": arguments}},
        ]},
    }


@pytest.mark.parametrize("profile_id", [
    OPENAI_MODEL_PROFILE_ID,
    HY4_FLASH_EVALUATION_MODEL_PROFILE_ID,
    NEMOTRON_ULTRA_MODEL_PROFILE_ID,
    OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID,
    OPENROUTER_GPT55_MODEL_PROFILE_ID,
    DEVELOPMENT_MODEL_PROFILE_ID,
])
@pytest.mark.parametrize("role", list(AgentRole))
def test_native_provider_agent_invokes_a_tool_and_returns_a_structured_final(profile_id, role, monkeypatch):
    """Every role's canonical vocabulary reaches each real SDK request exactly once."""
    profile = development_model_profiles().get(profile_id)
    hosted_reasoning_models = {
        NEMOTRON_ULTRA_MODEL_PROFILE_ID: ("nvidia/nemotron-3-ultra-550b-a55b:free", "nvidia/nemotron-3-ultra-550b-a55b-20260604"),
        OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID: ("openai/gpt-5.4-mini", "openai/gpt-5.4-mini-20260317"),
        OPENROUTER_GPT55_MODEL_PROFILE_ID: ("openai/gpt-5.5", "openai/gpt-5.5-20260423"),
    }
    program = first_slice_programs(model_profile_id=profile_id).for_role(role)
    monkeypatch.setenv("OLLAMA_API_KEY", "ambient-fixture")
    if profile.provider == "ollama":
        profile = replace(profile, ollama_options=OllamaRuntimeOptions(num_gpu=0, keep_alive_seconds=0))
    generations: list[dict[str, Any]] = []
    paths: list[str] = []
    observations: list[ProviderResponse | None] = []

    def reply(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        assert str(request.url).startswith(profile.base_url)
        if request.method == "GET":
            assert request.url.path == "/api/tags"
            assert "Authorization" not in request.headers
            return httpx.Response(200, json={
                "models": [{"name": profile.model, "digest": profile.model_revision}],
            })
        payload = json.loads(request.content)
        generations.append(payload)
        system = [message["content"] for message in payload["messages"] if message["role"] == "system"]
        assert system == [program.system_instruction]
        assert system[0].count("Trader is a platform for researching signals") == 1
        assert payload["model"] == profile.model
        assert payload["stream"] is False
        tools = {item["function"]["name"] for item in payload["tools"]}
        assert "read_fixture_evidence" in tools
        assert "ReviewResult" in tools
        if profile.provider == "openrouter":
            assert tools == {"read_fixture_evidence", "ReviewResult"}
            assert "response_format" not in payload
            provider = payload["provider"]
            assert provider["allow_fallbacks"] is False
            assert provider["require_parameters"] is True
            if profile_id in hosted_reasoning_models:
                model, revision = hosted_reasoning_models[profile_id]
                assert payload["tool_choice"] == ("auto" if profile_id == NEMOTRON_ULTRA_MODEL_PROFILE_ID else "required")
                assert payload["model"] == model
                assert profile.model_revision == revision
                assert provider["only"] == [profile.openrouter_route.endpoint]
                assert payload["reasoning"] == {"effort": "medium"}
                assert payload["max_tokens"] == 8192
                assert "temperature" not in payload
            else:
                assert payload["tool_choice"] == "auto"
                assert provider["only"] == ["tencent/fp8"]
                assert payload["reasoning"] == {"effort": "none"}
                assert payload["max_tokens"] == profile.max_output_tokens
        if profile.provider == "openai":
            assert payload["tool_choice"] == "required"
            assert payload["max_completion_tokens"] == profile.max_output_tokens
            assert payload["reasoning_effort"] == "medium"
            assert payload["store"] is False
            assert "temperature" not in payload
        if profile.provider == "ollama":
            assert "Authorization" not in request.headers
            assert payload["options"] == {
                "num_ctx": profile.context_window_tokens, "num_predict": profile.max_output_tokens,
                "num_gpu": 0, "temperature": profile.temperature,
            }
            assert payload["keep_alive"] == 0
            assert payload["think"] is False
        else:
            assert request.headers["Authorization"] == "Bearer fixture-credential"
        if len(generations) == 1:
            tool_name, arguments = "read_fixture_evidence", {}
        else:
            assert any(
                msg["role"] == "tool" and msg["content"] == "The fixture evidence is available."
                for msg in payload["messages"]
            )
            tool_name, arguments = "ReviewResult", {"message": "Evidence reviewed."}
        if profile.provider == "ollama":
            return httpx.Response(200, json=_ollama_response(profile.model, tool_name, arguments))
        model = profile.model_revision if profile.provider == "openrouter" and len(generations) == 2 else profile.model
        return httpx.Response(200, json=_hosted_response(
            model, content=None, tool_name=tool_name, arguments=arguments,
            upstream=profile.openrouter_route.upstream if profile.provider == "openrouter" else "OpenAI",
        ))

    @wrap_model_call
    async def observe(request, handler):
        if profile.provider == "ollama":
            request = request.override(model_settings={**request.model_settings, "stream": False})
        with capture_model_response() as capture:
            response = await handler(request)
        assert capture.submitted
        observations.append(capture.response)
        return response

    async def invoke():
        environment = {
            **_ENVIRONMENT,
            "TRADER_AGENTS_LLM_PROVIDER": "unadmitted",
            "TRADER_AGENTS_LLM_MODEL": "unadmitted",
            "TRADER_AGENTS_LLM_BASE_URL": "https://unadmitted.invalid",
        }
        async with open_chat_model(profile, environment=environment, transport=httpx.MockTransport(reply)) as model:
            assert isinstance(model, BaseChatModel)
            agent = create_agent(
                model, tools=[read_fixture_evidence],
                system_prompt=program.system_instruction,
                response_format=response_format_for(profile, ReviewResult), middleware=[observe],
            )
            with tracing_context(enabled=False):
                return await agent.ainvoke({"messages": [{"role": "user", "content": "Review evidence."}]})

    result = asyncio.run(invoke())
    assert result["structured_response"] == ReviewResult(message="Evidence reviewed.")
    assert len(generations) == len(observations) == 2
    assert [(item.input_tokens, item.output_tokens) for item in observations if item] == [(8, 3), (8, 3)]
    if profile.provider == "ollama":
        assert paths == ["/api/tags", "/api/chat", "/api/tags", "/api/chat"]
    else:
        assert all(item.reasoning_tokens == 2 for item in observations if item)
        assert all(item.cost_usd == Decimal("0.000001") for item in observations if item)


@pytest.mark.parametrize("profile_id", [
    OPENAI_MODEL_PROFILE_ID, HY4_FLASH_EVALUATION_MODEL_PROFILE_ID,
    OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID, OPENROUTER_GPT55_MODEL_PROFILE_ID,
])
@pytest.mark.parametrize(("change", "known_usage"), [
    ("refusal", True), ("length", True), ("filtered", True), ("identity", False),
    ("missing_usage", False), ("invalid_usage", False), ("overspent_context", True), ("overspent_output", True),
    ("missing_finish", True), ("missing_model", False), ("invalid_json", False),
])
def test_hosted_provider_rejects_unusable_http_success(profile_id, change, known_usage):
    """Protocol failures cannot become usable text and only verified usage is captured."""
    profile = development_model_profiles().get(profile_id)
    payload = _hosted_response(
        profile.model, upstream=profile.openrouter_route.upstream if profile.provider == "openrouter" else "OpenAI",
    )
    if change == "refusal":
        payload["choices"][0]["message"]["refusal"] = "unpublished refusal text"
    elif change in {"length", "filtered"}:
        payload["choices"][0]["finish_reason"] = "length" if change == "length" else "content_filter"
    elif change == "identity":
        identity_field = "provider" if profile.provider == "openrouter" else "model"
        payload[identity_field] = "unadmitted-identity"
    elif change == "missing_finish":
        del payload["choices"][0]["finish_reason"]
    elif change == "missing_model":
        del payload["model"]
    elif change == "missing_usage":
        del payload["usage"]
    elif change == "overspent_context":
        payload["usage"]["prompt_tokens"] = profile.context_window_tokens
    elif change == "overspent_output":
        payload["usage"]["completion_tokens"] = profile.max_output_tokens + 1
    elif change == "invalid_usage":
        payload["usage"]["completion_tokens"] = True

    def reply(_request):
        if change == "invalid_json":
            return httpx.Response(200, content=b"not-json")
        return httpx.Response(200, json=deepcopy(payload))

    async def invoke():
        transport = httpx.MockTransport(reply)
        exception = APIConnectionError if profile.provider == "openai" else ModelProviderError
        async with open_chat_model(profile, environment=_ENVIRONMENT, transport=transport) as model:
            with capture_model_response() as capture, pytest.raises(exception) as error:
                await model.ainvoke("Review evidence.")
        observed_error = error.value.__cause__ if profile.provider == "openai" else error.value
        assert isinstance(observed_error, ModelProviderError)
        assert "unpublished refusal text" not in str(observed_error)
        assert capture.submitted
        assert (capture.response is not None) is known_usage

    asyncio.run(invoke())


def test_ollama_revision_mismatch_prevents_generation():
    """The only exchange is the inventory probe when the local bytes changed."""
    profile = development_model_profiles().get(DEVELOPMENT_MODEL_PROFILE_ID)
    methods: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        return httpx.Response(200, json={"models": [{"model": profile.model, "digest": "0" * 64}]})

    async def invoke():
        async with open_chat_model(profile, environment={}, transport=httpx.MockTransport(reply)) as model:
            with capture_model_response() as capture, pytest.raises(ModelProviderError, match="digest differs"):
                await model.ainvoke("Review evidence.", stream=False)
        assert not capture.submitted
        assert capture.response is None

    asyncio.run(invoke())
    assert methods == ["GET"]


def test_framework_final_validation_failure_retains_provider_cost_and_usage():
    """Provider accounting is available even when the native final contract fails."""
    profile = development_model_profiles().get(HY4_FLASH_EVALUATION_MODEL_PROFILE_ID)
    observed = []

    @wrap_model_call
    async def observe(request, handler):
        with capture_model_response() as capture:
            try:
                return await handler(request)
            finally:
                observed.append(capture.response)

    async def invoke():
        payload = _hosted_response(profile.model, content=None, tool_name="ReviewResult", arguments={"message": 17})
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
        async with open_chat_model(profile, environment=_ENVIRONMENT, transport=transport) as model:
            agent = create_agent(
                model, tools=[read_fixture_evidence],
                response_format=response_format_for(profile, ReviewResult), middleware=[observe],
            )
            with tracing_context(enabled=False), pytest.raises(StructuredOutputError):
                await agent.ainvoke({"messages": [{"role": "user", "content": "Review evidence."}]})

    asyncio.run(invoke())
    assert observed == [ProviderResponse(
        provider="openrouter", model=profile.model, input_tokens=8, output_tokens=3,
        finish_reason="tool_calls", cost_usd=Decimal("0.000001"), reasoning_tokens=2,
    )]


def test_concurrent_model_calls_keep_separate_usage_captures():
    """Roles sharing a native model cannot settle one another's provider usage."""
    profile = development_model_profiles().get(HY4_FLASH_EVALUATION_MODEL_PROFILE_ID)

    async def invoke():
        first_arrived = asyncio.Event()
        second_arrived = asyncio.Event()

        async def reply(request: httpx.Request) -> httpx.Response:
            content = json.loads(request.content)["messages"][0]["content"]
            if content == "first":
                first_arrived.set()
                await second_arrived.wait()
            else:
                await first_arrived.wait()
                second_arrived.set()
            payload = _hosted_response(profile.model)
            input_tokens = 8 if content == "first" else 12
            payload["usage"].update(prompt_tokens=input_tokens, total_tokens=input_tokens + 3)
            return httpx.Response(200, json=payload)

        async def call(model, content):
            with capture_model_response() as capture:
                await model.ainvoke(content)
            assert capture.submitted
            assert capture.response is not None
            return capture.response.input_tokens

        async with open_chat_model(profile, environment=_ENVIRONMENT, transport=httpx.MockTransport(reply)) as model:
            async with asyncio.timeout(1):
                return await asyncio.gather(call(model, "first"), call(model, "second"))

    assert asyncio.run(invoke()) == [8, 12]


@pytest.mark.parametrize("profile_id", [
    OPENAI_MODEL_PROFILE_ID, HY4_FLASH_EVALUATION_MODEL_PROFILE_ID,
    OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID, OPENROUTER_GPT55_MODEL_PROFILE_ID,
])
def test_hosted_server_failure_performs_one_physical_request(profile_id):
    """Neither the adapter nor the underlying SDK retries a server failure."""
    profile = development_model_profiles().get(profile_id)
    requests: list[httpx.Request] = []

    def fail(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(503, json={"error": {"message": "unpublished diagnostic text"}})

    async def invoke():
        async with open_chat_model(profile, environment=_ENVIRONMENT, transport=httpx.MockTransport(fail)) as model:
            async with asyncio.timeout(1):
                # Bypass the separate per-call request guard so the SDK's own policy is tested.
                with pytest.raises((OpenAIError, OpenRouterError)):
                    await model.ainvoke("Review evidence.")
            assert model.max_retries == 0

    asyncio.run(invoke())
    assert len(requests) == 1


@pytest.mark.parametrize("profile_id", [OPENAI_MODEL_PROFILE_ID, DEVELOPMENT_MODEL_PROFILE_ID])
def test_call_deadline_cancels_provider_wait_without_another_request(profile_id):
    """The graph's local call deadline cancels the native SDK await and leaves unknown usage."""
    profile = development_model_profiles().get(profile_id)
    requests: list[str] = []
    cancelled = False

    async def wait(request: httpx.Request) -> httpx.Response:
        nonlocal cancelled
        requests.append(request.method)
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled = True
            raise
        raise AssertionError("The fixture wait must be cancelled")

    async def invoke():
        async with open_chat_model(profile, environment=_ENVIRONMENT, transport=httpx.MockTransport(wait)) as model:
            with capture_model_response() as capture, pytest.raises(TimeoutError):
                async with asyncio.timeout(0.1):
                    await model.ainvoke("Review evidence.", stream=False)
        assert capture.submitted is (profile.provider == "openai")
        assert capture.response is None

    asyncio.run(invoke())
    assert requests == (["GET"] if profile.provider == "ollama" else ["POST"])
    assert cancelled


@pytest.mark.parametrize("profile_id", [
    OPENAI_MODEL_PROFILE_ID, HY4_FLASH_EVALUATION_MODEL_PROFILE_ID, DEVELOPMENT_MODEL_PROFILE_ID,
])
def test_provider_scope_closes_its_async_transport_on_exit(profile_id):
    """The owning factory releases transport resources even when its caller fails."""
    profile = development_model_profiles().get(profile_id)

    class ClosingTransport(httpx.MockTransport):
        closed = False

        async def aclose(self) -> None:
            self.closed = True

    def unexpected_request(request: httpx.Request) -> httpx.Response:
        pytest.fail("Opening a registered model must not call its provider")

    async def invoke():
        transport = ClosingTransport(unexpected_request)
        with pytest.raises(RuntimeError, match="caller failed"):
            async with open_chat_model(profile, environment=_ENVIRONMENT, transport=transport):
                assert not transport.closed
                raise RuntimeError("caller failed")
        assert transport.closed

    asyncio.run(invoke())


def test_hosted_credential_is_explicit_and_excluded_from_profile(monkeypatch):
    """Ambient SDK credentials cannot activate a hosted model and the manifest stays credential-free."""
    monkeypatch.setenv("OPENAI_API_KEY", "ambient-fixture")
    monkeypatch.setenv("OPENROUTER_API_KEY", "ambient-fixture")
    profile = development_model_profiles().get(HY4_FLASH_EVALUATION_MODEL_PROFILE_ID)

    async def open_with_missing_credential():
        async with open_chat_model(profile, environment={}):
            pytest.fail("The host did not admit a credential")

    with pytest.raises(ModelProviderError, match="TRADER_AGENTS_LLM_API_KEY"):
        asyncio.run(open_with_missing_credential())
    assert "fixture-credential" not in json.dumps(profile.to_dict())
    assert "ambient-fixture" not in json.dumps(profile.to_dict())


def test_profile_digest_pins_response_strategy_and_openrouter_route():
    """Changing protocol or eligible upstream changes the profile's immutable identity."""
    profile = development_model_profiles().get(HY4_FLASH_EVALUATION_MODEL_PROFILE_ID)
    route = profile.openrouter_route
    assert route is not None
    assert replace(profile, response_strategy="tool_strategy").profile_digest != profile.profile_digest
    assert replace(profile, openrouter_route=replace(route, endpoint="another")).profile_digest != profile.profile_digest
    with pytest.raises(ValueError, match="typed upstream route"):
        replace(profile, openrouter_route=None)
    with pytest.raises(ValueError, match="requires https"):
        replace(profile, base_url="https://unadmitted.invalid")
    local = development_model_profiles().get(DEVELOPMENT_MODEL_PROFILE_ID)
    with pytest.raises(ValueError, match="credential-free"):
        replace(local, base_url="http://username:secret@localhost:11434")
    with pytest.raises(ValueError, match="requires OpenRouter"):
        replace(local, response_strategy="tool_strategy_auto")
    with pytest.raises(KeyError):
        development_model_profiles().get("openrouter-hy4-flash-native-eval-v1")
    assert isinstance(profile, ModelProfile)



def test_openai_reasoning_settings_are_closed_and_digest_bound():
    """Only compatible native OpenAI reasoning settings can become a profile."""
    profile = development_model_profiles().get(OPENAI_MODEL_PROFILE_ID)
    assert replace(profile, reasoning_effort="low").profile_digest != profile.profile_digest
    for changes in ({"reasoning_effort": "auto"}, {"temperature": 0}, {"provider": "ollama"},
                    {"thinking": True}, {"model_revision": "different-model"},
                    {"base_url": "https://unadmitted.invalid/v1"}):
        with pytest.raises(ValueError):
            replace(profile, **changes)
    assert profile.model == profile.model_revision == "gpt-6.1-sol"
