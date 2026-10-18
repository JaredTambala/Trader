"""Immutable evidence values crossing the producer/writer boundary."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
import json
from typing import Mapping
from uuid import UUID


def _encode(value):
    if value is None or isinstance(value, (str, bool, int, float)):
        return ["scalar", value]
    if isinstance(value, datetime):
        return ["datetime", value.isoformat()]
    if isinstance(value, date):
        return ["date", value.isoformat()]
    if isinstance(value, (Decimal, UUID)):
        return [type(value).__name__, str(value)]
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise TypeError("Evidence mapping keys must be strings")
        return ["mapping", [[key, _encode(value[key])] for key in sorted(value)]]
    if isinstance(value, (tuple, list)):
        return ["tuple" if isinstance(value, tuple) else "list", [_encode(item) for item in value]]
    raise TypeError(f"Unsupported evidence value type: {type(value).__name__}")


def _decode(value):
    tag, item = value
    if tag == "scalar":
        return item
    if tag == "mapping":
        return {key: _decode(val) for key, val in item}
    if tag in {"list", "tuple"}:
        result = [_decode(val) for val in item]
        return tuple(result) if tag == "tuple" else result
    return {"datetime": datetime.fromisoformat, "date": date.fromisoformat,
            "Decimal": Decimal, "UUID": UUID}[tag](item)


@dataclass(frozen=True)
class FrozenWrite:
    """Detached event operation; encoded bytes preserve nested values and Python scalar types.

    Attributes:
        event_type: Ordinary table or reserved lifecycle operation.
        payload: Canonical tagged JSON bytes, never caller-owned mutable state.
    """

    event_type: str
    payload: bytes

    def __post_init__(self):
        if not isinstance(self.event_type, str) or not self.event_type:
            raise ValueError("Evidence event type must be nonempty text")
        if type(self.payload) is not bytes:
            raise TypeError("Frozen evidence payload must be immutable bytes")

    @classmethod
    def freeze(cls, event_type: str, payload: Mapping[str, object]) -> "FrozenWrite":
        """Validate and freeze an operation before it can enter a producer group."""
        if not isinstance(event_type, str) or not event_type:
            raise ValueError("Evidence event type must be nonempty text")
        if not isinstance(payload, Mapping):
            raise TypeError("Evidence payload must be a mapping")
        return cls(event_type, json.dumps(_encode(payload), separators=(",", ":"), allow_nan=False).encode())

    def thaw(self) -> dict[str, object]:
        """Decode a fresh writer-owned mapping; mutation cannot affect a retry."""
        return _decode(json.loads(self.payload))


@dataclass(frozen=True)
class EvidenceGroup:
    """Indivisible ordered operations with a stable stream/sequence identity.

    Attributes:
        stream_id: Unique lifetime identity of the owning writer.
        sequence: Contiguous positive admission sequence within that stream.
        writes: Nonempty immutable operations in producer order.
    """

    stream_id: str
    sequence: int
    writes: tuple[FrozenWrite, ...]

    def __post_init__(self):
        if not isinstance(self.stream_id, str) or not self.stream_id:
            raise ValueError("Evidence stream identity is required")
        if type(self.sequence) is not int or self.sequence < 1:
            raise ValueError("Evidence sequence must be a positive integer")
        if not isinstance(self.writes, tuple) or not self.writes:
            raise ValueError("Evidence group requires an immutable nonempty write tuple")
        if any(not isinstance(write, FrozenWrite) or type(write.payload) is not bytes for write in self.writes):
            raise TypeError("Evidence group requires frozen writes")

    @property
    def digest(self) -> str:
        """Bind schema version, operation order, names and payloads to the identity."""
        content = [1, [[write.event_type, write.payload.decode()] for write in self.writes]]
        return sha256(json.dumps(content, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class GroupTicket:
    """Admission identity only; it does not establish durable commitment."""

    stream_id: str
    sequence: int


@dataclass(frozen=True)
class CommitReceipt:
    """Confirmation that all admitted groups through sequence committed."""

    stream_id: str
    sequence: int
