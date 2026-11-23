"""Provider-neutral LLM client boundary for LangGraph policy nodes."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import json
import math
import os
from typing import Any, Protocol

import httpx

from .profiles import OllamaRuntimeOptions, ReasoningEffort


class LlmConfigurationError(RuntimeError):
    """Raised when no usable LLM runtime configuration is available."""


class LlmRequestError(RuntimeError):
    """Raised when an LLM backend request fails or returns unusable data."""


@dataclass(frozen=True)
class LlmMessage:
    """One provider-neutral chat message."""

    role: str
    content: str

    def to_dict(self) -> dict[str, str]:
        """Return a JSON-native chat message."""
        return {"role": self.role, "content": self.content}


@dataclass(frozen=True)
class LlmJsonRequest:
    """A provider-neutral JSON-response LLM request.

    Attributes:
        messages: Ordered system and public-context messages.
        response_schema: JSON Schema the returned object must satisfy.
        model: Optional request-specific model override.
        temperature: Provider-neutral sampling temperature.
        context_window_tokens: Maximum input-plus-output context requested from
            providers that expose a per-request context setting.
        max_tokens: Maximum generated output tokens.
        thinking: Whether a provider may emit an internal thinking phase. The
            default is false for bounded structured control decisions.
        deadline_monotonic: Aggregate local deadline shared by identity lookup,
            generation and structural repair. Never serialized to the provider.
        reasoning_effort: Closed reasoning setting for the direct OpenAI adapter.
    """

    messages: tuple[LlmMessage, ...]
    response_schema: Mapping[str, Any]
    model: str | None = None
    temperature: float | None = 0.0
    context_window_tokens: int = 8_192
    max_tokens: int = 800
    thinking: bool = False
    deadline_monotonic: float | None = None
    ollama_options: OllamaRuntimeOptions | None = None
    reasoning_effort: ReasoningEffort | None = None

    def __post_init__(self) -> None:
        """Require a finite process-local deadline when explicitly supplied."""
        if self.deadline_monotonic is not None and (
            isinstance(self.deadline_monotonic, bool)
            or not math.isfinite(self.deadline_monotonic)
        ):
            raise ValueError("model deadline must be finite")
        if self.ollama_options is not None and not isinstance(self.ollama_options, OllamaRuntimeOptions):
            raise ValueError("ollama_options must use the canonical typed profile options")
        if self.reasoning_effort is not None and self.reasoning_effort not in {
            "low", "medium", "high", "xhigh", "max",
        }:
            raise ValueError("reasoning_effort must be low, medium, high, xhigh or max")
        if self.reasoning_effort is not None and self.temperature is not None:
            raise ValueError("reasoning_effort requires temperature=None")

    def messages_payload(self) -> list[dict[str, str]]:
        """Return provider-neutral message payloads."""
        return [message.to_dict() for message in self.messages]


class LlmClient(Protocol):
    """Minimal async client protocol for structured LLM policy decisions."""

    async def complete_json(self, llm_request: LlmJsonRequest) -> Mapping[str, Any]:
        """Return a JSON-native object emitted by an LLM backend."""


class UsageAwareLlmClient(LlmClient, Protocol):
    """LLM client that also reports provider token/model metadata."""

    async def complete_json_with_usage(
        self,
        llm_request: LlmJsonRequest,
    ) -> "LlmJsonCompletion":
        """Return structured JSON together with public usage metadata."""


@dataclass(frozen=True)
class LlmTokenUsage:
    """Public provider token counts for one model call."""

    input_tokens: int = 0
    output_tokens: int = 0

    def __post_init__(self) -> None:
        """Reject negative provider counters."""
        if self.input_tokens < 0 or self.output_tokens < 0:
            raise ValueError("LLM token counts cannot be negative")


@dataclass(frozen=True)
class LlmJsonCompletion:
    """Structured model payload and bounded provider metadata."""

    payload: Mapping[str, Any]
    usage: LlmTokenUsage
    provider: str
    model: str


class JsonHttpTransport(Protocol):
    """Small async JSON transport used by runtime LLM clients."""

    async def get_json(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        timeout_seconds: float,
    ) -> Mapping[str, Any]:
        """GET a JSON resource and return the decoded JSON object."""

    async def post_json(
        self,
        url: str,
        payload: Mapping[str, Any],
        *,
        headers: Mapping[str, str],
        timeout_seconds: float,
    ) -> Mapping[str, Any]:
        """POST a JSON payload and return the decoded JSON response."""


@dataclass
class StaticJsonLlmClient:
    """Deterministic fake LLM client for graph and policy tests."""

    responses: Sequence[Mapping[str, Any]]
    usages: Sequence[LlmTokenUsage] = ()

    def __post_init__(self) -> None:
        """Copy responses and initialize captured requests."""
        self._responses = [dict(response) for response in self.responses]
        if self.usages and len(self.usages) != len(self._responses):
            raise ValueError("StaticJsonLlmClient usages must match responses")
        self._usages = list(self.usages) or [LlmTokenUsage() for _ in self._responses]
        self.requests: list[LlmJsonRequest] = []

    async def complete_json(self, llm_request: LlmJsonRequest) -> Mapping[str, Any]:
        """Return the next configured response."""
        self.requests.append(llm_request)
        if not self._responses:
            raise LlmRequestError("StaticJsonLlmClient has no remaining responses")
        self._usages.pop(0)
        return self._responses.pop(0)

    async def complete_json_with_usage(
        self,
        llm_request: LlmJsonRequest,
    ) -> LlmJsonCompletion:
        """Return the next fake response and configured public usage."""
        self.requests.append(llm_request)
        if not self._responses:
            raise LlmRequestError("StaticJsonLlmClient has no remaining responses")
        payload = self._responses.pop(0)
        usage = self._usages.pop(0)
        return LlmJsonCompletion(
            payload=payload,
            usage=usage,
            provider="static",
            model=llm_request.model or "static-json",
        )


@dataclass(frozen=True)
class LlmConfiguration:
    """Runtime LLM backend configuration.

    Attributes:
        provider: Normalized provider adapter name.
        model: Provider model name used for requests.
        base_url: Provider API root.
        model_revision: Optional immutable provider revision. The admitted
            Trader runtime always supplies this for Ollama.
        api_key: Optional provider credential retained only in memory.
        timeout_seconds: Positive request deadline.
    """

    provider: str
    model: str
    base_url: str
    model_revision: str = ""
    api_key: str = field(default="", repr=False)
    timeout_seconds: float = 30.0


@dataclass(frozen=True)
class AsyncJsonHttpTransport:
    """Cancellable HTTP transport with an aggregate request deadline.

    The asynchronous socket belongs to the calling task. Timeout or cancellation
    closes it instead of abandoning a blocking worker thread. A disconnected
    server may already have performed work; disconnect is not remote rollback.
    """

    async def get_json(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        timeout_seconds: float,
    ) -> Mapping[str, Any]:
        """GET JSON while retaining cancellation ownership of the socket."""
        return await self._request("GET", url, headers, timeout_seconds)

    async def post_json(
        self,
        url: str,
        payload: Mapping[str, Any],
        *,
        headers: Mapping[str, str],
        timeout_seconds: float,
    ) -> Mapping[str, Any]:
        """POST JSON under one bound including connect, write and response."""
        return await self._request("POST", url, headers, timeout_seconds, payload)

    async def _request(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        timeout_seconds: float,
        payload: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        """Normalize bounded transport failures without retaining provider text."""
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise TimeoutError("model request deadline is exhausted")
        try:
            async with asyncio.timeout(timeout_seconds):
                async with httpx.AsyncClient(timeout=timeout_seconds, trust_env=False) as client:
                    response = await client.request(
                        method, url, headers=dict(headers),
                        json=dict(payload) if payload is not None else None,
                    )
                    response.raise_for_status()
                    decoded = response.json()
        except httpx.TimeoutException as exc:
            raise TimeoutError("model request deadline is exhausted") from exc
        except httpx.HTTPStatusError as exc:
            raise LlmRequestError(f"LLM backend returned HTTP {exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            raise LlmRequestError("LLM backend connection failed") from exc
        except (ValueError, UnicodeError) as exc:
            raise LlmRequestError("LLM backend did not return valid JSON") from exc
        if not isinstance(decoded, Mapping):
            raise LlmRequestError("LLM backend returned a non-object JSON payload")
        return decoded


@dataclass(frozen=True)
class OpenAICompatibleJsonLlmClient:
    """JSON client for OpenAI-compatible chat completion APIs."""

    config: LlmConfiguration
    transport: JsonHttpTransport = AsyncJsonHttpTransport()

    async def complete_json(self, llm_request: LlmJsonRequest) -> Mapping[str, Any]:
        """Call an OpenAI-compatible chat endpoint and parse JSON content."""
        completion = await self.complete_json_with_usage(llm_request)
        return completion.payload

    async def complete_json_with_usage(
        self,
        llm_request: LlmJsonRequest,
    ) -> LlmJsonCompletion:
        """Call an OpenAI-compatible endpoint with public usage metadata."""
        payload: dict[str, Any] = {
            "model": llm_request.model or self.config.model,
            "messages": llm_request.messages_payload(),
            "response_format": {"type": "json_object"},
        }
        if self.config.provider == "openai":
            if llm_request.thinking or llm_request.ollama_options is not None:
                raise LlmConfigurationError("OpenAI requests cannot use Ollama execution settings")
            if self.config.model_revision and payload["model"] != self.config.model_revision:
                raise LlmConfigurationError("OpenAI request differs from the pinned model identifier")
            payload["max_completion_tokens"] = llm_request.max_tokens
            payload["store"] = False
            if llm_request.reasoning_effort is not None:
                payload["reasoning_effort"] = llm_request.reasoning_effort
        else:
            if llm_request.reasoning_effort is not None or llm_request.temperature is None:
                raise LlmConfigurationError("This adapter does not support OpenAI reasoning settings")
            payload["max_tokens"] = llm_request.max_tokens
        if llm_request.temperature is not None:
            payload["temperature"] = llm_request.temperature
        headers = {}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        deadline = _request_deadline(llm_request, self.config)
        async with asyncio.timeout_at(deadline):
            response = await self.transport.post_json(
                _join_url(self.config.base_url, "chat/completions"),
                payload,
                headers=headers,
                timeout_seconds=_remaining_seconds(deadline),
            )
        choices = response.get("choices")
        if not isinstance(choices, Sequence) or not choices:
            raise LlmRequestError("OpenAI-compatible response did not include choices")
        choice = choices[0]
        if not isinstance(choice, Mapping):
            raise LlmRequestError("OpenAI-compatible choice was not an object")
        message = choice.get("message")
        if not isinstance(message, Mapping):
            raise LlmRequestError("OpenAI-compatible choice did not include a message")
        if self.config.provider == "openai":
            _validate_openai_completion(response, choice, message, str(payload["model"]))
        content = message.get("content")
        usage = response.get("usage")
        usage_mapping = usage if isinstance(usage, Mapping) else {}
        return LlmJsonCompletion(
            payload=_decode_json_content(content),
            usage=LlmTokenUsage(
                input_tokens=_non_negative_integer(usage_mapping.get("prompt_tokens")),
                output_tokens=_non_negative_integer(
                    usage_mapping.get("completion_tokens")
                ),
            ),
            provider=self.config.provider,
            model=str(response["model"]) if self.config.provider == "openai" else str(payload["model"]),
        )


def _validate_openai_completion(
    response: Mapping[str, Any], choice: Mapping[str, Any],
    message: Mapping[str, Any], requested_model: str,
) -> None:
    """Reject incomplete, refused, unidentified or unaccounted hosted responses."""
    if response.get("model") != requested_model:
        raise LlmRequestError("OpenAI returned a different or missing model identifier")
    if message.get("refusal"):
        raise LlmRequestError("OpenAI refused the request")
    if choice.get("finish_reason") != "stop":
        raise LlmRequestError("OpenAI completion did not finish normally (possibly output limit or filtering)")
    usage = response.get("usage")
    if not isinstance(usage, Mapping) or any(
        type(usage.get(key)) is not int or usage[key] < 0
        for key in ("prompt_tokens", "completion_tokens")
    ):
        raise LlmRequestError("OpenAI response is missing valid token usage")


@dataclass(frozen=True)
class OllamaJsonLlmClient:
    """JSON client for Ollama chat API backends."""

    config: LlmConfiguration
    transport: JsonHttpTransport = AsyncJsonHttpTransport()

    async def complete_json(self, llm_request: LlmJsonRequest) -> Mapping[str, Any]:
        """Call an Ollama chat endpoint and parse JSON content."""
        completion = await self.complete_json_with_usage(llm_request)
        return completion.payload

    async def complete_json_with_usage(
        self,
        llm_request: LlmJsonRequest,
    ) -> LlmJsonCompletion:
        """Call Ollama and retain public token counters."""
        selected_model = llm_request.model or self.config.model
        deadline = _request_deadline(llm_request, self.config)
        async with asyncio.timeout_at(deadline):
            await self.verify_model_identity(selected_model, deadline_monotonic=deadline)
            return await self._generate(llm_request, selected_model, deadline)

    async def _generate(
        self, llm_request: LlmJsonRequest, selected_model: str, deadline: float,
    ) -> LlmJsonCompletion:
        """Generate only within the identity-checked invocation's remainder."""
        payload = {
            "model": selected_model,
            "messages": llm_request.messages_payload(),
            "stream": False,
            "format": dict(llm_request.response_schema),
            "think": llm_request.thinking,
            "options": {
                "temperature": llm_request.temperature,
                "num_ctx": llm_request.context_window_tokens,
                "num_predict": llm_request.max_tokens,
            },
        }
        options = llm_request.ollama_options
        if options is not None:
            if options.num_gpu is not None:
                payload["options"]["num_gpu"] = options.num_gpu
            if options.keep_alive_seconds is not None:
                payload["keep_alive"] = options.keep_alive_seconds
        response = await self.transport.post_json(
            _join_url(self.config.base_url, "api/chat"),
            payload,
            headers={},
            timeout_seconds=_remaining_seconds(deadline),
        )
        message = response.get("message")
        if not isinstance(message, Mapping):
            raise LlmRequestError("Ollama response did not include a message")
        return LlmJsonCompletion(
            payload=_decode_json_content(message.get("content")),
            usage=LlmTokenUsage(
                input_tokens=_non_negative_integer(response.get("prompt_eval_count")),
                output_tokens=_non_negative_integer(response.get("eval_count")),
            ),
            provider=self.config.provider,
            model=selected_model,
        )

    async def verify_model_identity(
        self, selected_model: str, *, deadline_monotonic: float,
    ) -> None:
        """Require Ollama to serve the exact admitted model bytes.

        Args:
            selected_model: Model name about to receive a request.
            deadline_monotonic: Existing aggregate invocation deadline.

        Raises:
            LlmConfigurationError: If a request override evades the pinned
                profile, the model inventory is malformed, or the served model
                name/digest does not match the admitted configuration.
        """
        expected = self.config.model_revision
        if not expected:
            return
        if selected_model != self.config.model:
            raise LlmConfigurationError(
                "a request model override cannot bypass the admitted model revision"
            )
        response = await self.transport.get_json(
            _join_url(self.config.base_url, "api/tags"),
            headers={},
            timeout_seconds=_remaining_seconds(deadline_monotonic),
        )
        models = response.get("models")
        if not isinstance(models, Sequence) or isinstance(models, (str, bytes)):
            raise LlmConfigurationError(
                "Ollama model inventory did not contain a models list"
            )
        for model in models:
            if not isinstance(model, Mapping):
                continue
            names = {str(model.get("name") or ""), str(model.get("model") or "")}
            if selected_model not in names:
                continue
            actual = str(model.get("digest") or "").strip().lower()
            if actual != expected:
                raise LlmConfigurationError(
                    f"Ollama model digest mismatch for {selected_model!r}"
                )
            return
        raise LlmConfigurationError(
            f"Ollama does not serve admitted model {selected_model!r}"
        )


@dataclass(frozen=True)
class RuntimeConfiguredLlmClient:
    """LLM client that resolves the concrete backend from environment at call time."""

    env: Mapping[str, str] | None = None
    transport: JsonHttpTransport = AsyncJsonHttpTransport()

    async def complete_json(self, llm_request: LlmJsonRequest) -> Mapping[str, Any]:
        """Resolve and call the configured backend."""
        client = build_llm_client_from_env(
            self.env if self.env is not None else os.environ,
            transport=self.transport,
        )
        return await client.complete_json(llm_request)

    async def complete_json_with_usage(
        self,
        llm_request: LlmJsonRequest,
    ) -> LlmJsonCompletion:
        """Resolve and call the configured usage-aware backend."""
        client = build_llm_client_from_env(
            self.env if self.env is not None else os.environ,
            transport=self.transport,
        )
        if not isinstance(
            client,
            (OllamaJsonLlmClient, OpenAICompatibleJsonLlmClient),
        ):
            raise LlmConfigurationError(
                "configured LLM client does not report token usage"
            )
        return await client.complete_json_with_usage(llm_request)


def build_llm_client_from_env(
    env: Mapping[str, str] | None = None,
    *,
    transport: JsonHttpTransport | None = None,
) -> LlmClient:
    """Build an LLM client from `TRADER_AGENTS_LLM_*` environment variables."""
    source = env if env is not None else os.environ
    provider = _normalized_provider(source.get("TRADER_AGENTS_LLM_PROVIDER", ""))
    if not provider:
        raise LlmConfigurationError("TRADER_AGENTS_LLM_PROVIDER is required")
    model = source.get("TRADER_AGENTS_LLM_MODEL", "").strip()
    if not model:
        raise LlmConfigurationError("TRADER_AGENTS_LLM_MODEL is required")
    timeout = _parse_timeout(source.get("TRADER_AGENTS_LLM_TIMEOUT_SECONDS", "30"))
    selected_transport = transport or AsyncJsonHttpTransport()
    model_revision = source.get("TRADER_AGENTS_LLM_MODEL_REVISION", "").strip()

    if provider == "openai":
        api_key = source.get("TRADER_AGENTS_LLM_API_KEY", "").strip()
        if not api_key:
            raise LlmConfigurationError("TRADER_AGENTS_LLM_API_KEY is required for openai")
        base_url = source.get("TRADER_AGENTS_LLM_BASE_URL", "").strip() or "https://api.openai.com/v1"
        if base_url != "https://api.openai.com/v1":
            raise LlmConfigurationError("Direct OpenAI requires https://api.openai.com/v1")
        if model_revision and model_revision != model:
            raise LlmConfigurationError("OpenAI model_revision must match the requested provider model identifier")
        return OpenAICompatibleJsonLlmClient(
            config=LlmConfiguration(provider=provider, model=model, base_url=base_url,
                model_revision=model_revision, api_key=api_key, timeout_seconds=timeout),
            transport=selected_transport,
        )

    if provider == "ollama":
        config = LlmConfiguration(
            provider=provider,
            model=model,
            base_url=source.get(
                "TRADER_AGENTS_LLM_BASE_URL", "http://localhost:11434"
            ).strip(),
            model_revision=model_revision,
            timeout_seconds=timeout,
        )
        return OllamaJsonLlmClient(config=config, transport=selected_transport)

    if provider == "openrouter":
        api_key = source.get("TRADER_AGENTS_LLM_API_KEY", "").strip()
        if not api_key:
            raise LlmConfigurationError(
                "TRADER_AGENTS_LLM_API_KEY is required for openrouter"
            )
        config = LlmConfiguration(
            provider=provider,
            model=model,
            base_url=source.get(
                "TRADER_AGENTS_LLM_BASE_URL", "https://openrouter.ai/api/v1"
            ).strip(),
            api_key=api_key,
            timeout_seconds=timeout,
        )
        return OpenAICompatibleJsonLlmClient(
            config=config, transport=selected_transport
        )

    if provider == "openai_compatible":
        base_url = source.get("TRADER_AGENTS_LLM_BASE_URL", "").strip()
        if not base_url:
            raise LlmConfigurationError(
                "TRADER_AGENTS_LLM_BASE_URL is required for openai_compatible"
            )
        config = LlmConfiguration(
            provider=provider,
            model=model,
            base_url=base_url,
            api_key=source.get("TRADER_AGENTS_LLM_API_KEY", "").strip(),
            timeout_seconds=timeout,
        )
        return OpenAICompatibleJsonLlmClient(
            config=config, transport=selected_transport
        )

    raise LlmConfigurationError(f"Unsupported TRADER_AGENTS_LLM_PROVIDER: {provider}")


def _normalized_provider(value: str) -> str:
    """Normalize provider aliases used in local environment files."""
    provider = value.strip().lower().replace("-", "_")
    if provider in {"openai_compatible", "openai_compat", "compatible"}:
        return "openai_compatible"
    return provider


def _parse_timeout(value: str) -> float:
    """Parse a positive timeout value."""
    try:
        timeout = float(value)
    except ValueError as exc:
        raise LlmConfigurationError(
            "TRADER_AGENTS_LLM_TIMEOUT_SECONDS must be numeric"
        ) from exc
    if not math.isfinite(timeout) or timeout <= 0:
        raise LlmConfigurationError(
            "TRADER_AGENTS_LLM_TIMEOUT_SECONDS must be positive"
        )
    return timeout


def _join_url(base_url: str, path: str) -> str:
    """Join a base URL and relative path without double slashes."""
    return f"{base_url.rstrip('/')}/{path.lstrip('/')}"


def _request_deadline(llm_request: LlmJsonRequest, config: LlmConfiguration) -> float:
    """Bound standalone clients too, without extending a caller's deadline."""
    configured = asyncio.get_running_loop().time() + config.timeout_seconds
    deadline = llm_request.deadline_monotonic
    return min(configured, deadline) if deadline is not None else configured


def _remaining_seconds(deadline: float) -> float:
    """Reject exhausted work before starting its next physical request."""
    remaining = deadline - asyncio.get_running_loop().time()
    if remaining <= 0:
        raise TimeoutError("model invocation deadline is exhausted")
    return remaining


def _decode_json_content(content: object) -> Mapping[str, Any]:
    """Decode provider message content into a JSON object."""
    if isinstance(content, Mapping):
        return dict(content)
    if not isinstance(content, str):
        raise LlmRequestError("LLM message content was not text or an object")
    try:
        decoded = json.loads(content)
    except json.JSONDecodeError as exc:
        raise LlmRequestError("LLM message content was not valid JSON") from exc
    if not isinstance(decoded, Mapping):
        raise LlmRequestError("LLM message content JSON was not an object")
    return decoded


def _non_negative_integer(value: object) -> int:
    """Normalize an optional provider token counter."""
    return value if isinstance(value, int) and value >= 0 else 0
