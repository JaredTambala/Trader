"""Immutable evidence values crossing the producer/writer boundary."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
import json
from typing import Mapping
from uuid import UUID


from .encoding import freeze_payload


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
    def freeze(cls, event_type: str, payload: Mapping[str, object], *, max_bytes: int | None = None) -> "FrozenWrite":
        """Validate and freeze an operation before it can enter a producer group."""
        if not isinstance(event_type, str) or not event_type:
            raise ValueError("Evidence event type must be nonempty text")
        if not isinstance(payload, Mapping):
            raise TypeError("Evidence payload must be a mapping")
        # Reject huge names before allocating their UTF-8 representation.
        if max_bytes is not None and len(event_type) > max_bytes:
            raise ValueError("Atomic evidence group exceeds max_group_bytes")
        # Event names also consume the encoded group budget.
        name_bytes = len(event_type.encode("utf-8"))
        remaining = None if max_bytes is None else max_bytes - name_bytes
        if remaining is not None and remaining < 0:
            raise ValueError("Atomic evidence group exceeds max_group_bytes")
        return cls(event_type, freeze_payload(payload, max_bytes=remaining))

    @property
    def size_bytes(self) -> int:
        """Encoded payload plus event-name bytes retained in the group budget."""
        return len(self.payload) + len(self.event_type.encode("utf-8"))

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
