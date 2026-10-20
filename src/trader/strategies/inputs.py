"""Optional immutable inputs supplied to a closed decision strategy."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
from typing import Any, Protocol, TYPE_CHECKING, runtime_checkable
from types import MappingProxyType

if TYPE_CHECKING:
    from .decision import DecisionContext


DECISION_INPUT_MAX_ITEMS = 256
DECISION_INPUT_MAX_BYTES = 100_000


@dataclass(frozen=True)
class DecisionInput:
    """One named, point-in-time value produced outside strategy authority.

    ``value`` may be a scalar, a per-symbol mapping, or a bounded JSON value
    such as a universe ranking or matrix. The provider identity and provenance
    travel with the value so a strategy can explain which calculation it used.
    """

    provider_id: str
    name: str
    decision_scope: str
    decision_ts: datetime
    available_at: datetime
    value: object
    provenance: Mapping[str, object]

    def __post_init__(self) -> None:
        """Normalize clocks and recursively freeze the JSON value."""
        if not self.provider_id.strip() or not self.name.strip():
            raise ValueError("decision input provider_id and name are required")
        if self.decision_scope not in {"per_symbol", "universe_snapshot"}:
            raise ValueError("decision input scope is unsupported")
        decision_ts = _utc(self.decision_ts)
        available_at = _utc(self.available_at)
        if available_at > decision_ts:
            raise ValueError("decision input is not available at its decision clock")
        object.__setattr__(self, "decision_ts", decision_ts)
        object.__setattr__(self, "available_at", available_at)
        object.__setattr__(self, "value", _freeze_json(self.value, "decision input value"))
        object.__setattr__(
            self,
            "provenance",
            MappingProxyType(_freeze_mapping(self.provenance, "decision input provenance")),
        )

    def to_dict(self) -> dict[str, object]:
        """Return the stable JSON representation used by managed workers."""
        return {
            "provider_id": self.provider_id,
            "name": self.name,
            "decision_scope": self.decision_scope,
            "decision_ts": self.decision_ts.isoformat(),
            "available_at": self.available_at.isoformat(),
            "value": _jsonable(self.value),
            "provenance": _jsonable(self.provenance),
        }


@dataclass(frozen=True)
class DecisionInputs:
    """Bounded immutable collection of optional strategy inputs."""

    values: tuple[DecisionInput, ...] = ()

    def __post_init__(self) -> None:
        """Reject duplicates, mixed clocks and oversized provider output."""
        values = tuple(self.values)
        if len(values) > DECISION_INPUT_MAX_ITEMS:
            raise ValueError("decision inputs exceed item limit")
        if any(not isinstance(value, DecisionInput) for value in values):
            raise TypeError("decision inputs must contain DecisionInput values")
        identities = [(value.provider_id, value.name) for value in values]
        if len(identities) != len(set(identities)):
            raise ValueError("decision input identities must be unique")
        clocks = {value.decision_ts for value in values}
        if len(clocks) > 1:
            raise ValueError("decision inputs must share one decision timestamp")
        object.__setattr__(self, "values", values)
        encoded = json.dumps(self.to_dict(), allow_nan=False, sort_keys=True)
        if len(encoded.encode("utf-8")) > DECISION_INPUT_MAX_BYTES:
            raise ValueError("decision inputs exceed byte limit")

    def to_dict(self) -> dict[str, object]:
        """Return the closed transport representation."""
        return {"values": [value.to_dict() for value in self.values]}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DecisionInputs":
        """Reconstruct and revalidate managed-worker input values."""
        if set(payload) != {"values"}:
            raise ValueError("decision input fields differ from the closed contract")
        raw_values = payload["values"]
        if not isinstance(raw_values, Sequence) or isinstance(raw_values, (str, bytes)):
            raise ValueError("decision input values must be a sequence")
        return cls(
            tuple(
                DecisionInput(
                    provider_id=str(item["provider_id"]),
                    name=str(item["name"]),
                    decision_scope=str(item["decision_scope"]),
                    decision_ts=datetime.fromisoformat(item["decision_ts"]),
                    available_at=datetime.fromisoformat(item["available_at"]),
                    value=item["value"],
                    provenance=item["provenance"],
                )
                for item in raw_values
            )
        )


@runtime_checkable
class DecisionInputProvider(Protocol):
    """Build optional values from one already materialized decision context."""

    @property
    def provider_id(self) -> str:
        """Return a stable provider identity."""

    @property
    def decision_scope(self) -> str:
        """Return the scope for which this provider was configured."""

    @property
    def required_lookback(self) -> int:
        """Return the bounded bar warmup required by the provider."""

    def build(self, *, context: "DecisionContext") -> DecisionInputs:
        """Return immutable, causal values without storage or broker access."""


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _freeze_mapping(value: Mapping[str, object], label: str) -> dict[str, object]:
    if not isinstance(value, Mapping) or isinstance(value, (str, bytes)):
        raise TypeError(f"{label} must be a mapping")
    return {str(key): _freeze_json(item, label) for key, item in value.items()}


def _freeze_json(value: object, label: str) -> object:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{label} contains non-finite number")
        return value
    if isinstance(value, Mapping):
        return MappingProxyType(_freeze_mapping(value, label))
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return tuple(_freeze_json(item, label) for item in value)
    raise TypeError(f"{label} contains unsupported value: {type(value).__name__}")


def _jsonable(value: object) -> object:
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_jsonable(item) for item in value]
    return value
