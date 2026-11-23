"""Public projection for specialist observations retained by native agents."""

from collections.abc import Mapping, Sequence
from typing import Any

from trader_agents.contracts.domain import ToolObservation


_SENSITIVE_EXACT_KEYS = frozenset(
    {
        "content",
        "excerpt",
        "hidden_reasoning",
        "prompt",
        "public_rationale",
        "raw_message",
        "raw_tool_payload",
        "source_code",
        "stderr",
        "stdout",
        "tool_transcript",
    }
)
_SENSITIVE_KEY_PARTS = (
    "api_key",
    "credential",
    "password",
    "scratchpad",
    "secret",
)


def checkpoint_safe_observation(
    observation: ToolObservation,
) -> ToolObservation:
    """Return a persistence-safe projection of one model-visible observation.

    Complete source, repository excerpts, candidate file content, and command
    output are deliberately removed. Their hashes, identities, errors, and
    canonical evidence refs remain available for recovery and audit.
    """
    return observation.model_copy(
        update={"summary": _redact_sensitive_values(observation.summary)}
    )


def _redact_sensitive_values(value: object) -> Any:
    """Recursively remove sensitive payload fields without hiding structure."""
    if isinstance(value, Mapping):
        projected: dict[str, Any] = {}
        for raw_key, item in value.items():
            key = str(raw_key)
            normalized = key.casefold()
            if normalized in _SENSITIVE_EXACT_KEYS or any(
                part in normalized for part in _SENSITIVE_KEY_PARTS
            ):
                continue
            projected[key] = _redact_sensitive_values(item)
        return projected
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return [_redact_sensitive_values(item) for item in value]
    return value
