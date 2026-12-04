"""Compose native research chat models and observe bounded provider metadata."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Mapping, Sequence
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal
import json
from typing import Any, TypeVar

import httpx
from langchain.agents.structured_output import ProviderStrategy, ToolStrategy
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI
from langchain_openrouter import ChatOpenRouter
from ollama import ResponseError as OllamaResponseError
from openrouter import OpenRouter
from pydantic import BaseModel, SecretStr, ValidationError

from .profiles import ModelProfile
from .request_budget import validate_wire_allowance


class ModelProviderError(RuntimeError):
    """A model provider configuration or protocol failure safe for public handling."""


@dataclass(frozen=True)
class ProviderResponse:
    """Trusted, bounded accounting data from one admitted provider response.

    Attributes:
        provider: Trader's provider identifier.
        model: Exact returned model associated with the admitted profile.
        input_tokens: Input tokens reported by the provider.
        output_tokens: Output tokens, including any reported reasoning tokens.
        finish_reason: A known public finish code, or 'unknown'.
        cost_usd: Provider-reported cost when available.
        reasoning_tokens: Reported subset of output tokens, when available.
    """

    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    finish_reason: str
    cost_usd: Decimal | None = None
    reasoning_tokens: int | None = None


@dataclass
class ModelResponseCapture:
    """Observation of one physical generation within a framework model call.

    Attributes:
        submitted: The admitted HTTP generation reached the request hook.
        response: Validated metadata observed before framework output parsing.
    """

    submitted: bool = False
    response: ProviderResponse | None = None


_active_capture: ContextVar[ModelResponseCapture | None] = ContextVar(
    "trader_model_response_capture", default=None,
)
_FinalT = TypeVar("_FinalT", bound=BaseModel)
_PUBLIC_FINISH_REASONS = {"stop", "tool_calls", "length", "content_filter", "error"}


@contextmanager
def capture_model_response() -> Iterator[ModelResponseCapture]:
    """Capture one async call's metadata even when structured parsing subsequently fails.

    Concurrent framework calls have separate observations. Callers should wrap
    one native model invocation and settle its accounting from the yielded object.
    """
    capture = ModelResponseCapture()
    token = _active_capture.set(capture)
    try:
        yield capture
    finally:
        _active_capture.reset(token)


def response_format_for(
    profile: ModelProfile, final_type: type[_FinalT],
) -> ProviderStrategy[_FinalT] | ToolStrategy[_FinalT]:
    """Bind the final contract using the strategy admitted by this profile.

    Framework routing and parsing stay native. An invalid structured output
    terminates the attempt, and role-specific acceptance follows validation.
    """
    if profile.response_strategy == "provider_strategy":
        return ProviderStrategy(final_type)
    return ToolStrategy(final_type, handle_errors=False)


@asynccontextmanager
async def open_chat_model(
    profile: ModelProfile,
    *,
    environment: Mapping[str, str],
    transport: httpx.AsyncBaseTransport | None = None,
) -> AsyncIterator[BaseChatModel]:
    """Yield the native model for an exact profile with owned clients.

    Args:
        profile: The credential-free model profile selected by the host.
        environment: Trusted process settings. Hosted calls use only the explicit
            Trader model credential from this mapping.
        transport: Optional async HTTP transport for controlled fixture injection.

    Yields:
        A model for async framework invocation. The factory closes its clients
        when the scope exits.

    Raises:
        ModelProviderError: If the endpoint or required credential is invalid.
    """
    endpoint = httpx.URL(profile.base_url)
    if (
        not endpoint.host
        or endpoint.scheme not in {"http", "https"}
        or endpoint.userinfo
        or endpoint.query
        or endpoint.fragment
    ):
        raise ModelProviderError("The admitted model endpoint is invalid.")

    async def observe_response(response: httpx.Response) -> None:
        if response.request.method != "POST" or not response.is_success:
            return
        payload = await _response_mapping(response)
        if profile.provider == "ollama":
            _observe_ollama(profile, payload)
        else:
            _observe_hosted(profile, payload)

    if profile.provider == "ollama":
        async with _open_ollama(profile, endpoint, transport, observe_response) as model:
            yield model
        return

    credential = environment.get("TRADER_AGENTS_LLM_API_KEY", "").strip()
    if not credential:
        raise ModelProviderError("TRADER_AGENTS_LLM_API_KEY is required for the selected hosted provider.")

    async def admit_request(request: httpx.Request) -> None:
        _require_generation_request(request, profile, endpoint, "chat/completions")
        _mark_submitted()

    async with AsyncExitStack() as stack:
        sync_client = stack.enter_context(httpx.Client(
            trust_env=False, event_hooks={"request": [_reject_sync_call]},
        ))
        async_client = await stack.enter_async_context(httpx.AsyncClient(
            transport=transport,
            trust_env=False,
            event_hooks={"request": [admit_request], "response": [observe_response]},
        ))
        if profile.provider == "openai":
            yield ChatOpenAI(
                model=profile.model,
                base_url=profile.base_url,
                api_key=SecretStr(credential),
                timeout=profile.timeout_seconds,
                temperature=profile.temperature,
                reasoning_effort=profile.reasoning_effort,
                max_completion_tokens=profile.max_output_tokens,
                max_retries=0,
                store=False,
                use_responses_api=False,
                cache=False,
                http_client=sync_client,
                http_async_client=async_client,
            )
        else:
            yield _openrouter_model(profile, credential, sync_client, async_client)


class _AutomaticToolChoiceOpenRouter(ChatOpenRouter):
    """Bind native tools on routes requiring automatic choice for reliable output."""

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type[BaseModel] | Callable[..., Any] | BaseTool],
        *,
        tool_choice: dict | str | bool | None = None,
        strict: bool | None = None,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        """Use the profile's admitted automatic mode for framework-forced choice."""
        if isinstance(tool_choice, str) and tool_choice in {"any", "required"}:
            tool_choice = "auto"
        return super().bind_tools(tools, tool_choice=tool_choice, strict=strict, **kwargs)


def _openrouter_model(
    profile: ModelProfile, credential: str, sync_client: httpx.Client, async_client: httpx.AsyncClient,
) -> ChatOpenRouter:
    route = profile.openrouter_route
    assert route is not None  # ModelProfile requires a route for OpenRouter.
    timeout_ms = round(profile.timeout_seconds * 1_000)
    model_type = _AutomaticToolChoiceOpenRouter if profile.response_strategy == "tool_strategy_auto" else ChatOpenRouter
    reasoning = {"effort": profile.reasoning_effort} if profile.reasoning_effort else (
        None if profile.thinking else {"effort": "none"}
    )
    return model_type(
        model=profile.model,
        base_url=profile.base_url,
        api_key=SecretStr(credential),
        timeout=timeout_ms,
        temperature=profile.temperature,
        max_tokens=profile.max_output_tokens,
        max_retries=0,
        cache=False,
        reasoning=reasoning,
        openrouter_provider={
            "only": [route.endpoint],
            "allow_fallbacks": False,
            "require_parameters": True,
        },
        # Zero adapter retries alone leaves the SDK's default retries enabled.
        client=OpenRouter(
            api_key=credential,
            server_url=profile.base_url,
            client=sync_client,
            async_client=async_client,
            timeout_ms=timeout_ms,
            retry_config=None,
        ),
    )


@asynccontextmanager
async def _open_ollama(
    profile: ModelProfile,
    endpoint: httpx.URL,
    transport: httpx.AsyncBaseTransport | None,
    observe_response: Callable[[httpx.Response], Awaitable[None]],
) -> AsyncIterator[ChatOllama]:
    inventory_url = httpx.URL(f"{str(endpoint).rstrip('/')}/api/tags")

    async def admit_request(request: httpx.Request) -> None:
        # The Ollama SDK otherwise attaches an ambient OLLAMA_API_KEY.
        request.headers.pop("Authorization", None)
        if request.method == "GET" and request.url == inventory_url:
            return
        _require_generation_request(request, profile, endpoint, "api/chat")
        try:
            await model._async_client.list()
        except (httpx.HTTPError, OllamaResponseError, ValidationError, ValueError):
            raise ModelProviderError("Ollama model identity could not be verified.") from None
        _mark_submitted()

    async def observe_ollama_response(response: httpx.Response) -> None:
        if response.request.url == inventory_url and response.is_success:
            _verify_ollama_identity(await _response_mapping(response), profile)
        else:
            await observe_response(response)

    options = profile.ollama_options
    model = ChatOllama(
        model=profile.model,
        base_url=profile.base_url,
        temperature=profile.temperature,
        num_ctx=profile.context_window_tokens,
        num_predict=profile.max_output_tokens,
        reasoning=profile.thinking,
        num_gpu=options.num_gpu if options else None,
        keep_alive=options.keep_alive_seconds if options else None,
        cache=False,
        client_kwargs={
            "timeout": profile.timeout_seconds,
            "trust_env": False,
            "follow_redirects": False,
        },
        sync_client_kwargs={"event_hooks": {"request": [_reject_sync_call]}},
        async_client_kwargs={
            "transport": transport,
            "event_hooks": {"request": [admit_request], "response": [observe_ollama_response]},
        },
    )
    try:
        yield model
    finally:
        # LangChain's pinned Ollama integration owns these two SDK clients but
        # does not expose a public close method on the model.
        try:
            await model._async_client.close()
        finally:
            model._client.close()


def _reject_sync_call(request: httpx.Request) -> None:
    raise ModelProviderError("Research model calls require asynchronous invocation.")


def _require_generation_request(
    request: httpx.Request, profile: ModelProfile, endpoint: httpx.URL, path: str,
) -> None:
    expected_url = httpx.URL(f"{str(endpoint).rstrip('/')}/{path}")
    if request.method != "POST" or request.url != expected_url:
        raise ModelProviderError("The provider request left its admitted endpoint.")
    try:
        body = json.loads(request.content)
    except (ValueError, UnicodeError):
        raise ModelProviderError("The provider generated an invalid model request.") from None
    if not isinstance(body, dict) or body.get("model") != profile.model:
        raise ModelProviderError("The provider request differs from the admitted model.")
    if body.get("stream") is not False:
        raise ModelProviderError("Research model calls require a bounded non-streaming response.")
    output_limit = (body.get("options", {}).get("num_predict") if profile.provider == "ollama"
                    else body.get("max_completion_tokens", body.get("max_tokens")))
    if type(output_limit) is not int or not 0 < output_limit <= profile.max_output_tokens:
        raise ModelProviderError("The physical request lacks its enforced output token limit.")
    validate_wire_allowance(request.content, output_tokens=output_limit)


def _mark_submitted() -> None:
    capture = _active_capture.get()
    if capture is None:
        return
    if capture.submitted:
        raise ModelProviderError("A framework model call attempted a second provider request.")
    capture.submitted = True


def _verify_ollama_identity(payload: Mapping[str, Any], profile: ModelProfile) -> None:
    entries = payload.get("models")
    if not isinstance(entries, list):
        raise ModelProviderError("Ollama did not report a model inventory.")
    matches = [
        entry for entry in entries
        if isinstance(entry, dict) and (profile.model == entry.get("model") or profile.model == entry.get("name"))
    ]
    if len(matches) != 1:
        raise ModelProviderError("Ollama did not report one exact admitted model.")
    digest = matches[0].get("digest")
    if not isinstance(digest, str) or digest.strip().lower() != profile.model_revision:
        raise ModelProviderError("Ollama model digest differs from the admitted revision.")


async def _response_mapping(response: httpx.Response) -> Mapping[str, Any]:
    try:
        await response.aread()
        payload = response.json()
    except (ValueError, UnicodeError):
        raise ModelProviderError("The provider returned an invalid response.") from None
    if not isinstance(payload, dict):
        raise ModelProviderError("The provider returned an invalid response.")
    return payload


def _observe_hosted(profile: ModelProfile, payload: Mapping[str, Any]) -> None:
    model = payload.get("model")
    if not isinstance(model, str) or model not in {profile.model, profile.model_revision}:
        raise ModelProviderError("The hosted provider did not return an admitted model identity.")
    route = profile.openrouter_route
    if route is not None and payload.get("provider") != route.upstream:
        raise ModelProviderError("OpenRouter did not return the admitted upstream provider.")

    usage = payload.get("usage")
    input_tokens, output_tokens = _require_usage(usage, "prompt_tokens", "completion_tokens")
    assert isinstance(usage, dict)
    details = usage.get("completion_tokens_details")
    reasoning_tokens = details.get("reasoning_tokens") if isinstance(details, dict) else None
    choices = payload.get("choices")
    choice = choices[0] if isinstance(choices, list) and len(choices) == 1 else None
    reason = _finish_reason(choice.get("finish_reason") if isinstance(choice, dict) else None)
    _record_response(ProviderResponse(
        provider=profile.provider,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        finish_reason=reason,
        cost_usd=_provider_cost(usage.get("cost")),
        reasoning_tokens=_reasoning_usage(reasoning_tokens, output_tokens),
    ))
    _require_usage_within_profile(profile, input_tokens, output_tokens)
    message = choice.get("message") if isinstance(choice, dict) else None
    if isinstance(message, dict) and message.get("refusal"):
        raise ModelProviderError("The hosted provider refused the model request.")
    if not isinstance(message, dict) or reason not in {"stop", "tool_calls"}:
        raise ModelProviderError("The hosted provider did not complete the model request normally.")
    if (reason == "tool_calls") != bool(message.get("tool_calls")):
        raise ModelProviderError("The hosted provider reported inconsistent tool-call metadata.")


def _observe_ollama(profile: ModelProfile, payload: Mapping[str, Any]) -> None:
    if payload.get("model") != profile.model:
        raise ModelProviderError("Ollama did not return the admitted model identity.")
    input_tokens, output_tokens = _require_usage(payload, "prompt_eval_count", "eval_count")
    reason = _finish_reason(payload.get("done_reason"))
    _record_response(ProviderResponse(
        provider=profile.provider,
        model=profile.model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        finish_reason=reason,
    ))
    _require_usage_within_profile(profile, input_tokens, output_tokens)
    if payload.get("done") is not True or reason != "stop" or not isinstance(payload.get("message"), dict):
        raise ModelProviderError("Ollama did not complete the model request normally.")


def _require_usage(usage: object, input_key: str, output_key: str) -> tuple[int, int]:
    if not isinstance(usage, Mapping):
        raise ModelProviderError("The provider did not report valid token counts.")
    input_tokens, output_tokens = usage.get(input_key), usage.get(output_key)
    if type(input_tokens) is not int or input_tokens < 0 or type(output_tokens) is not int or output_tokens < 0:
        raise ModelProviderError("The provider did not report valid token counts.")
    return input_tokens, output_tokens


def _require_usage_within_profile(profile: ModelProfile, input_tokens: int, output_tokens: int) -> None:
    if output_tokens > profile.max_output_tokens or input_tokens + output_tokens > profile.context_window_tokens:
        raise ModelProviderError("The provider exceeded the admitted output or context ceiling.")


def _reasoning_usage(value: object, output_tokens: int) -> int | None:
    if value is None:
        return None
    if type(value) is not int or not 0 <= value <= output_tokens:
        raise ModelProviderError("The provider reported an invalid reasoning token count.")
    return value


def _provider_cost(value: object) -> Decimal | None:
    if value is None:
        return None
    if type(value) not in {int, float}:
        raise ModelProviderError("The provider reported an invalid cost.")
    cost = Decimal(str(value))
    if not cost.is_finite() or cost < 0:
        raise ModelProviderError("The provider reported an invalid cost.")
    return cost


def _finish_reason(value: object) -> str:
    return value if isinstance(value, str) and value in _PUBLIC_FINISH_REASONS else "unknown"


def _record_response(response: ProviderResponse) -> None:
    capture = _active_capture.get()
    if capture is not None:
        capture.response = response
