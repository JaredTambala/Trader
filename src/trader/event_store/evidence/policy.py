"""Validated resource budgets and observable evidence-writer health."""

from dataclasses import dataclass, fields
from typing import Mapping
from math import isfinite


@dataclass(frozen=True)
class WriterLimits:
    """Payload and wall-clock bounds, including builders and in-flight writes.

    Attributes:
        max_bytes: Total encoded payload capacity, including builder reservations.
        max_group_bytes: Reserved before a builder starts; oversized groups fail whole.
        max_batch_bytes: Maximum bytes in one unsplit worker batch.
        batch_delay_seconds: Optional oldest-group coalescing window; barriers bypass it.
        max_age_seconds: Oldest uncommitted age that stops further admission.
        admission_timeout_seconds: Maximum continuous capacity wait.
        stall_timeout_seconds: Hard age for startup, a builder or uncommitted evidence.
        drain_timeout_seconds: Maximum barrier/close wait including writer teardown.
    """

    max_bytes: int = 64 * 1024 * 1024
    max_group_bytes: int = 8 * 1024 * 1024
    max_batch_bytes: int = 8 * 1024 * 1024
    batch_delay_seconds: float = 0.0
    max_age_seconds: float = 5.0
    admission_timeout_seconds: float = 30.0
    stall_timeout_seconds: float = 30.0
    drain_timeout_seconds: float = 30.0

    @classmethod
    def from_mapping(cls, values: Mapping[str, object]) -> "WriterLimits":
        """Normalize numeric YAML/environment fields without accepting booleans or fractional byte counts."""
        defaults = cls()
        normalized = {}
        for item in fields(cls):
            value = values.get(item.name, getattr(defaults, item.name))
            if isinstance(value, bool):
                raise ValueError(f"{item.name} must be numeric, not boolean")
            if item.name.endswith("bytes"):
                if isinstance(value, str):
                    try:
                        value = int(value)
                    except ValueError as exc:
                        raise ValueError(f"{item.name} must be an integer") from exc
            elif isinstance(value, str):
                try:
                    value = float(value)
                except ValueError as exc:
                    raise ValueError(f"{item.name} must be numeric") from exc
            normalized[item.name] = value
        return cls(**normalized)

    def __post_init__(self):
        for name in ("max_bytes", "max_group_bytes", "max_batch_bytes"):
            if type(getattr(self, name)) is not int or getattr(self, name) <= 0:
                raise ValueError(f"{name} must be a positive integer")
        for name in ("max_age_seconds", "admission_timeout_seconds", "stall_timeout_seconds", "drain_timeout_seconds"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive")
        if not self.max_group_bytes <= self.max_batch_bytes <= self.max_bytes:
            raise ValueError("Require max_group_bytes <= max_batch_bytes <= max_bytes")
        delay = self.batch_delay_seconds
        if isinstance(delay, bool) or not isinstance(delay, (int, float)) or not isfinite(delay) or delay < 0:
            raise ValueError("batch_delay_seconds must be finite and nonnegative")
        if delay >= self.max_age_seconds:
            raise ValueError("batch_delay_seconds must be shorter than max_age_seconds")
        if self.max_age_seconds >= self.stall_timeout_seconds:
            raise ValueError("max_age_seconds must be shorter than stall_timeout_seconds")


class PersistenceFailure(RuntimeError):
    """Sticky writer failure; an unacknowledged external commit may remain uncertain."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(f"Evidence writer failed: {reason}; commitment is incomplete or unknown")


@dataclass(frozen=True)
class WriterHealth:
    """Detached budget/receipt facts, never a successful-run assertion.

    Attributes:
        stream_id: Identity of this writer lifetime.
        pending_groups: Accepted groups not yet acknowledged, including in-flight work.
        pending_bytes: Actual encoded bytes retained by those groups.
        reserved_groups: Producer scopes still building a group.
        reserved_bytes: Maximum group capacity held by those scopes.
        oldest_age_seconds: Monotonic age of the oldest accepted uncommitted group.
        accepted_sequence: Last admitted group identity.
        committed_sequence: Last confirmed contiguous group identity.
        writer_state: Starting, ready, draining, closed or failed.
        reason: Latched failure reason, if any.
        admission_wait_seconds: Cumulative time producers spent waiting for capacity/age.
        barrier_wait_seconds: Cumulative time callers spent obtaining receipts.
        peak_accounted_bytes: Maximum pending plus reserved byte capacity observed.
        peak_accounted_groups: Maximum pending plus reserved group count observed.
    """

    stream_id: str
    pending_groups: int
    pending_bytes: int
    reserved_groups: int
    reserved_bytes: int
    oldest_age_seconds: float
    accepted_sequence: int
    committed_sequence: int
    writer_state: str
    reason: str | None
    admission_wait_seconds: float
    barrier_wait_seconds: float
    peak_accounted_bytes: int
    peak_accounted_groups: int
