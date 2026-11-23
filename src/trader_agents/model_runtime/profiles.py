"""Versioned model and agent-program profiles for the first agentic slice."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import re
from typing import Any, Literal
from urllib.parse import urlsplit

from trader_research.foundation import json_payload_hash

from trader_agents.contracts.domain import AgentRole


DEVELOPMENT_MODEL_PROFILE_ID = "ollama-lfm25-8b-native-v1"
"""Pinned local model profile selected for bounded agentic evaluation."""

OPENAI_MODEL_PROFILE_ID = "openai-gpt61-sol-medium-native-v1"
NEMOTRON_ULTRA_MODEL_PROFILE_ID = "openrouter-nemotron3-ultra-free-medium-native-v3"
OPENAI_TERRA_PROFILE_ID = "openai-gpt56-terra-none-native-v1"
OPENAI_MINI_MODEL_PROFILE_ID = "openai-gpt54-mini-none-native-v2"
"""Explicit hosted candidate usable by runtime and qualification, not promoted."""

HY4_FLASH_EVALUATION_MODEL_PROFILE_ID = "openrouter-hy4-flash-native-eval-v2"
"""Explicit HY4 Flash candidate for the bounded native-tool evaluation."""

OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID = "openrouter-gpt54-mini-medium-native-v1"
"""Explicit GPT-5.4 mini candidate for native authoring qualification."""

OPENROUTER_GPT55_MODEL_PROFILE_ID = "openrouter-gpt55-medium-native-v1"
"""Explicit GPT-5.5 candidate for native authoring qualification."""

ReasoningEffort = Literal["none", "low", "medium", "high", "xhigh", "max"]
ResponseStrategy = Literal["tool_strategy", "tool_strategy_auto", "provider_strategy"]

OLLAMA_LFM25_8B_DIGEST = (
    "9cf756159fc2f3b9128c6a3f544ec90c5e9b8afdbb4179a57b8aea9de589cfb2"
)
"""Exact Ollama content digest selected for bounded agentic evaluation."""

REJECTED_QWEN35_9B_MODEL_PROFILE_ID = "ollama-qwen35-9b-json-v5"
"""Historical profile identity rejected by bounded model-choice tests."""

OLLAMA_QWEN35_9B_DIGEST = (
    "6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7"
)
"""Historical Ollama content digest retained with the rejected profile."""

QWEN27_EVALUATION_MODEL_PROFILE_ID = "ollama-qwen35-27b-gpu22-keep60-native-eval-v1"
"""Explicit local candidate for evaluation only; it is not the default or qualified."""

OLLAMA_QWEN35_27B_DIGEST = (
    "7653528ba5cba4dd8e19da24aaddc7f4d0b5ecd93571c0825dfd4137958ec06e"
)
"""Exact bytes used by the bounded Qwen 27B candidate diagnostics."""

_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class OllamaRuntimeOptions:
    """Closed local execution settings, retained in the model profile identity.

    Attributes:
        num_gpu: GPU-offloaded layer count from zero to 1024; None leaves the
            actual daemon setting unspecified.
        keep_alive_seconds: Residency after a request from zero to 3600 seconds;
            zero unloads the model, while None leaves daemon policy unspecified.
    """

    num_gpu: int | None = None
    keep_alive_seconds: int | None = None

    def __post_init__(self) -> None:
        """Reject coercion and unbounded resource settings."""
        for name, value, maximum in (
            ("num_gpu", self.num_gpu, 1024),
            ("keep_alive_seconds", self.keep_alive_seconds, 3600),
        ):
            if value is not None and (type(value) is not int or not 0 <= value <= maximum):
                raise ValueError(f"{name} must be None or an integer between 0 and {maximum}")

    def to_dict(self) -> dict[str, int | None]:
        """Return the complete typed settings without arbitrary provider options."""
        return {"num_gpu": self.num_gpu, "keep_alive_seconds": self.keep_alive_seconds}


@dataclass(frozen=True)
class OpenRouterRoute:
    """One allowed upstream endpoint and its expected response identity.

    Attributes:
        endpoint: Provider routing slug passed in OpenRouter's only filter.
        upstream: Exact OpenRouter provider name expected in returned metadata.
    """

    endpoint: str
    upstream: str

    def __post_init__(self) -> None:
        """Require a bounded provider slug and a public upstream name."""
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}(?:/[a-z0-9][a-z0-9_-]{0,63})?", self.endpoint):
            raise ValueError("OpenRouter endpoint must be an explicit provider routing slug")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}", self.upstream):
            raise ValueError("OpenRouter upstream must be an explicit public provider name")


@dataclass(frozen=True)
class ModelProfile:
    """Provider-neutral configuration for one admitted model identity.

    Attributes:
        profile_id: Stable identity stored in sessions and traces.
        provider: Supported provider adapter name.
        model: Provider model identifier.
        model_revision: Exact local digest or hosted provider model identifier.
        base_url: Provider endpoint without credentials.
        temperature: Sampling temperature, or None for reasoning-only sampling.
        context_window_tokens: Maximum input-plus-output context admitted for
            one provider call.
        max_output_tokens: Maximum generated tokens per call.
        timeout_seconds: Provider request timeout.
        thinking: Whether provider-specific internal thinking is enabled.
        ollama_options: Closed local execution settings, or None when unspecified.
        reasoning_effort: Explicit OpenAI reasoning level, or None for other adapters.
        response_strategy: Framework mechanism used for the final response.
        openrouter_route: Required exact upstream route for OpenRouter.
    """

    profile_id: str
    provider: str
    model: str
    model_revision: str
    base_url: str
    response_strategy: ResponseStrategy
    temperature: float | None = 0.0
    context_window_tokens: int = 8_192
    max_output_tokens: int = 2_048
    timeout_seconds: float = 120.0
    thinking: bool = False
    ollama_options: OllamaRuntimeOptions | None = None
    reasoning_effort: ReasoningEffort | None = None
    openrouter_route: OpenRouterRoute | None = None

    def __post_init__(self) -> None:
        """Validate stable identity and bounded call settings."""
        for value, label in (
            (self.profile_id, "profile_id"),
            (self.provider, "provider"),
            (self.model, "model"),
            (self.model_revision, "model_revision"),
            (self.base_url, "base_url"),
        ):
            if not str(value).strip():
                raise ValueError(f"{label} is required")
        if self.provider not in {"openai", "openrouter", "ollama"}:
            raise ValueError("model profile must choose openai, openrouter or ollama")
        if self.response_strategy not in {"tool_strategy", "tool_strategy_auto", "provider_strategy"}:
            raise ValueError("model profile must choose an explicit response strategy")
        if self.response_strategy == "tool_strategy_auto" and self.provider != "openrouter":
            raise ValueError("automatic tool response strategy requires OpenRouter")
        try:
            endpoint = urlsplit(self.base_url)
            _ = endpoint.port
        except ValueError:
            raise ValueError("model profile requires a valid provider endpoint") from None
        if (
            endpoint.scheme not in {"http", "https"}
            or not endpoint.hostname
            or endpoint.username is not None
            or endpoint.query
            or endpoint.fragment
        ):
            raise ValueError("model profile requires a credential-free provider endpoint")
        if self.provider == "ollama" and not _SHA256_PATTERN.fullmatch(
            self.model_revision
        ):
            raise ValueError("Ollama model_revision must be a lowercase SHA-256 digest")
        if self.temperature is not None and not 0.0 <= self.temperature <= 2.0:
            raise ValueError("temperature must be between 0 and 2")
        if self.reasoning_effort is not None:
            if self.reasoning_effort not in {"none", "low", "medium", "high", "xhigh", "max"}:
                raise ValueError("reasoning_effort must be none, low, medium, high, xhigh or max")
            if self.provider not in {"openai", "openrouter"} or self.temperature is not None:
                raise ValueError("reasoning_effort requires a hosted provider and temperature=None")
        elif self.temperature is None:
            raise ValueError("temperature=None requires explicit reasoning_effort")
        if self.provider == "openai":
            if self.model_revision != self.model:
                raise ValueError("OpenAI model_revision must match the requested provider model identifier")
            if self.base_url != "https://api.openai.com/v1":
                raise ValueError("Direct OpenAI requires https://api.openai.com/v1")
            if self.thinking:
                raise ValueError("OpenAI uses reasoning_effort, not the Ollama thinking flag")
        if self.provider == "openrouter":
            if self.base_url != "https://openrouter.ai/api/v1":
                raise ValueError("OpenRouter requires https://openrouter.ai/api/v1")
            if not isinstance(self.openrouter_route, OpenRouterRoute):
                raise ValueError("OpenRouter requires one typed upstream route")
        elif self.openrouter_route is not None:
            raise ValueError("openrouter_route requires the openrouter provider")
        if not 4_096 <= self.context_window_tokens <= 131_072:
            raise ValueError("context_window_tokens must be between 4096 and 131072")
        if not 1 <= self.max_output_tokens <= 8_192:
            raise ValueError("max_output_tokens must be between 1 and 8192")
        if self.max_output_tokens >= self.context_window_tokens:
            raise ValueError(
                "max_output_tokens must be smaller than the context window"
            )
        if not 1.0 <= self.timeout_seconds <= 600.0:
            raise ValueError("timeout_seconds must be between 1 and 600")
        if self.ollama_options is not None:
            if not isinstance(self.ollama_options, OllamaRuntimeOptions):
                raise ValueError("ollama_options must be typed OllamaRuntimeOptions")
            if self.provider != "ollama":
                raise ValueError("ollama_options require the ollama provider")

    @property
    def profile_digest(self) -> str:
        """Return the content identity of every model and execution setting."""
        return json_payload_hash(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        """Return the credential-free public profile."""
        return {
            "profile_id": self.profile_id,
            "provider": self.provider,
            "model": self.model,
            "model_revision": self.model_revision,
            "base_url": self.base_url,
            "temperature": self.temperature,
            "context_window_tokens": self.context_window_tokens,
            "max_output_tokens": self.max_output_tokens,
            "timeout_seconds": self.timeout_seconds,
            "thinking": self.thinking,
            "ollama_options": self.ollama_options.to_dict() if self.ollama_options is not None else None,
            "reasoning_effort": self.reasoning_effort,
            "response_strategy": self.response_strategy,
            "openrouter_route": (
                {"endpoint": self.openrouter_route.endpoint, "upstream": self.openrouter_route.upstream}
                if self.openrouter_route is not None else None
            ),
        }


@dataclass(frozen=True)
class AgentProgram:
    """Immutable public identity for one versioned agent model program.

    Attributes:
        program_id: Stable human-readable program identity.
        role: Exclusive agent role implemented by the program.
        version: Semantic program version.
        model_profile_id: Default admitted model profile.
        system_instruction: Role instruction treated as trusted program text.
        output_contracts: Strict public model names emitted by the program.
        tool_policy_version: Version of deterministic role/tool policy.
        max_schema_repairs: Maximum structural corrections in one admitted agent invocation.
        operation_instructions: Trusted operation-specific instructions included
            in this program's immutable identity.
        operation_system_instructions: Complete role instructions for operations
            with a narrower vocabulary, included in the same immutable identity.
    """

    program_id: str
    role: AgentRole
    version: str
    model_profile_id: str
    system_instruction: str
    output_contracts: tuple[str, ...]
    tool_policy_version: str
    max_schema_repairs: int = 1
    operation_instructions: tuple[tuple[str, str], ...] = ()
    operation_system_instructions: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        """Validate versioned identity and repair policy."""
        for value, label in (
            (self.program_id, "program_id"),
            (self.version, "version"),
            (self.model_profile_id, "model_profile_id"),
            (self.system_instruction, "system_instruction"),
            (self.tool_policy_version, "tool_policy_version"),
        ):
            if not str(value).strip():
                raise ValueError(f"{label} is required")
        if not self.output_contracts:
            raise ValueError("output_contracts are required")
        if not 0 <= self.max_schema_repairs <= 1:
            raise ValueError("max_schema_repairs must be zero or one")
        names = [name for name, instruction in self.operation_instructions if name.strip() and instruction.strip()]
        if len(names) != len(self.operation_instructions) or len(names) != len(set(names)):
            raise ValueError("operation instructions require unique nonempty names and text")
        systems = [name for name, text in self.operation_system_instructions if name.strip() and text.strip()]
        if (len(systems) != len(self.operation_system_instructions) or len(systems) != len(set(systems))
                or not set(systems) <= set(names)):
            raise ValueError("operation system instructions require unique admitted operations and nonempty text")

    def instruction_for(self, operation: str) -> str:
        """Resolve one trusted operation without a default or purpose inference."""
        for name, instruction in self.operation_instructions:
            if name == operation:
                return instruction
        raise ValueError(f"program {self.program_id} does not admit operation {operation}")

    def system_instruction_for(self, operation: str) -> str:
        """Resolve the complete trusted role instruction for one admitted operation."""
        self.instruction_for(operation)
        return dict(self.operation_system_instructions).get(operation, self.system_instruction)

    @property
    def program_digest(self) -> str:
        """Return the content digest used to detect program drift."""
        return json_payload_hash(self.to_dict(include_digest=False))

    def to_dict(self, *, include_digest: bool = True) -> dict[str, Any]:
        """Return a stable public program manifest.

        Args:
            include_digest: Whether to include the derived content digest.

        Returns:
            JSON-native program manifest without credentials or prompts from a
            user session.
        """
        payload = {
            "program_id": self.program_id,
            "role": self.role.value,
            "version": self.version,
            "model_profile_id": self.model_profile_id,
            "system_instruction": self.system_instruction,
            "output_contracts": list(self.output_contracts),
            "tool_policy_version": self.tool_policy_version,
            "max_schema_repairs": self.max_schema_repairs,
            "operation_instructions": dict(self.operation_instructions),
        }
        if self.operation_system_instructions:
            payload["operation_system_instructions"] = dict(self.operation_system_instructions)
        if include_digest:
            payload["program_digest"] = self.program_digest
        return payload


class ModelProfileRegistry:
    """Immutable lookup of admitted model profiles."""

    def __init__(self, profiles: Iterable[ModelProfile]) -> None:
        """Create a unique profile registry.

        Args:
            profiles: Admitted model profiles.
        """
        values = tuple(profiles)
        indexed = {profile.profile_id: profile for profile in values}
        if not indexed:
            raise ValueError("at least one model profile is required")
        if len(indexed) != len(values):
            raise ValueError("model profile IDs must be unique")
        self._profiles = indexed

    def get(self, profile_id: str) -> ModelProfile:
        """Resolve one exact admitted model profile."""
        try:
            return self._profiles[profile_id]
        except KeyError as exc:
            raise KeyError(f"unknown model profile: {profile_id}") from exc

    def public_manifest(self) -> dict[str, Any]:
        """Return sorted credential-free profiles and registry identity."""
        profiles = [self._profiles[key].to_dict() for key in sorted(self._profiles)]
        return {
            "registry_id": json_payload_hash({"profiles": profiles}),
            "profiles": profiles,
        }


class AgentProgramRegistry:
    """Immutable role and identity lookup for admitted agent programs."""

    def __init__(self, programs: Iterable[AgentProgram]) -> None:
        """Create a registry with one program per first-slice role."""
        values = tuple(programs)
        by_id = {program.program_id: program for program in values}
        by_role = {program.role: program for program in values}
        if len(by_id) != len(values):
            raise ValueError("agent program IDs must be unique")
        if len(by_role) != len(values):
            raise ValueError("only one program per role is allowed")
        missing = set(AgentRole) - set(by_role)
        if missing:
            raise ValueError(
                "agent programs are missing roles: "
                + ", ".join(sorted(item.value for item in missing))
            )
        self._by_id = by_id
        self._by_role = by_role

    def get(self, program_id: str) -> AgentProgram:
        """Resolve one exact admitted program identity."""
        try:
            return self._by_id[program_id]
        except KeyError as exc:
            raise KeyError(f"unknown agent program: {program_id}") from exc

    def for_role(self, role: AgentRole) -> AgentProgram:
        """Resolve the admitted program for one role."""
        return self._by_role[role]

    def public_manifest(self) -> dict[str, Any]:
        """Return sorted program manifests and their catalogue identity."""
        programs = [self._by_id[key].to_dict() for key in sorted(self._by_id)]
        return {
            "registry_id": json_payload_hash({"programs": programs}),
            "programs": programs,
        }


def development_model_profiles() -> ModelProfileRegistry:
    """Return the active model profile registry for bounded evaluation."""
    return ModelProfileRegistry(
        (
            ModelProfile(
                profile_id=OPENROUTER_GPT55_MODEL_PROFILE_ID,
                provider="openrouter",
                model="openai/gpt-5.5",
                model_revision="openai/gpt-5.5-20260423",
                base_url="https://openrouter.ai/api/v1",
                response_strategy="tool_strategy",
                temperature=None,
                reasoning_effort="medium",
                context_window_tokens=32_768,
                max_output_tokens=8_192,
                timeout_seconds=120.0,
                openrouter_route=OpenRouterRoute(endpoint="openai", upstream="OpenAI"),
            ),
            ModelProfile(
                profile_id=OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID,
                provider="openrouter",
                model="openai/gpt-5.4-mini",
                model_revision="openai/gpt-5.4-mini-20260317",
                base_url="https://openrouter.ai/api/v1",
                response_strategy="tool_strategy",
                temperature=None,
                reasoning_effort="medium",
                context_window_tokens=32_768,
                max_output_tokens=8_192,
                timeout_seconds=120.0,
                openrouter_route=OpenRouterRoute(endpoint="openai", upstream="OpenAI"),
            ),
            ModelProfile(
                profile_id=HY4_FLASH_EVALUATION_MODEL_PROFILE_ID,
                provider="openrouter",
                model="tencent/hy4-flash",
                model_revision="tencent/hy4-flash-20261116",
                base_url="https://openrouter.ai/api/v1",
                context_window_tokens=32_768,
                max_output_tokens=8_192,
                response_strategy="tool_strategy_auto",
                openrouter_route=OpenRouterRoute(endpoint="tencent/fp8", upstream="Tencent"),
            ),
            ModelProfile(
                profile_id=NEMOTRON_ULTRA_MODEL_PROFILE_ID,
                provider="openrouter",
                model="nvidia/nemotron-3-ultra-550b-a55b:free",
                model_revision="nvidia/nemotron-3-ultra-550b-a55b-20260604",
                base_url="https://openrouter.ai/api/v1",
                response_strategy="tool_strategy_auto",
                temperature=None,
                reasoning_effort="medium",
                context_window_tokens=65_536,
                max_output_tokens=8_192,
                timeout_seconds=90.0,
                openrouter_route=OpenRouterRoute(endpoint="nvidia", upstream="Nvidia"),
            ),
            ModelProfile(
                profile_id=OPENAI_TERRA_PROFILE_ID,
                provider="openai",
                model="gpt-5.6-terra",
                model_revision="gpt-5.6-terra",
                base_url="https://api.openai.com/v1",
                response_strategy="tool_strategy",
                temperature=None,
                context_window_tokens=65_536,
                max_output_tokens=8_192,
                timeout_seconds=90.0,
                reasoning_effort="none",
            ),
            ModelProfile(
                profile_id=OPENAI_MINI_MODEL_PROFILE_ID,
                provider="openai",
                model="gpt-5.4-mini-2026-03-17",
                model_revision="gpt-5.4-mini-2026-03-17",
                base_url="https://api.openai.com/v1",
                response_strategy="tool_strategy",
                temperature=None,
                context_window_tokens=32_768,
                max_output_tokens=8_192,
                timeout_seconds=90.0,
                reasoning_effort="none",
            ),
            ModelProfile(
                profile_id=OPENAI_MODEL_PROFILE_ID,
                provider="openai",
                model="gpt-6.1-sol",
                model_revision="gpt-6.1-sol",
                base_url="https://api.openai.com/v1",
                response_strategy="tool_strategy",
                temperature=None,
                context_window_tokens=32_768,
                max_output_tokens=8_192,
                timeout_seconds=120.0,
                reasoning_effort="medium",
            ),
            ModelProfile(
                profile_id=DEVELOPMENT_MODEL_PROFILE_ID,
                provider="ollama",
                model="lfm2.5:8b",
                model_revision=OLLAMA_LFM25_8B_DIGEST,
                base_url="http://127.0.0.1:11434",
                response_strategy="tool_strategy",
                temperature=0.0,
                context_window_tokens=8_192,
                max_output_tokens=2_048,
                timeout_seconds=120.0,
                thinking=False,
            ),
            ModelProfile(
                profile_id=QWEN27_EVALUATION_MODEL_PROFILE_ID,
                provider="ollama",
                model="qwen3.5:27b",
                model_revision=OLLAMA_QWEN35_27B_DIGEST,
                base_url="http://127.0.0.1:11434",
                response_strategy="tool_strategy",
                temperature=0.0,
                context_window_tokens=8_192,
                max_output_tokens=2_048,
                timeout_seconds=300.0,
                thinking=False,
                ollama_options=OllamaRuntimeOptions(num_gpu=22, keep_alive_seconds=60),
            ),
        )
    )
