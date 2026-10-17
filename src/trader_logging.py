"""Dependency-free structured backend diagnostics; configured only by applications.

Use ``RuntimeLogger`` with static descriptions and producer-allowlisted scalar
fields. Context snapshots carry public identities across thread/process seams.
No handlers, environment reads or output are installed at import time.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import math
import os
import re
import sys
from threading import RLock
from typing import TextIO


_LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50}
_IDENTITIES = frozenset(
    f"{name}_id" for name in (
        "operation", "attempt", "run", "study", "trial", "request", "job", "cycle",
        "decision", "order", "basket", "artifact", "session", "branch", "delegation",
        "call", "process",
    )
)
_NAME = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*\Z")
_SENSITIVE = re.compile(
    r"password|secret|credential|token|api_?key|private_?key|dsn|prompt|completion|"
    r"source_?code|raw_?payload|authorization|connection_?string", re.IGNORECASE
)
_CONTEXT: ContextVar[tuple[tuple[str, str], ...]] = ContextVar("trader_log_context", default=())
Scalar = str | int | float | bool | None


@dataclass(frozen=True)
class LogConfig:
    """Validated output settings; invalid settings fail before execution.

    Attributes:
        level: Uppercase standard severity threshold.
        format: ``human`` or ``json`` representation of the same envelope.
    """

    level: str = "INFO"
    format: str = "human"

    def __post_init__(self) -> None:
        if self.level not in _LEVELS or self.format not in {"human", "json"}:
            raise ValueError("logging requires a standard uppercase level and human/json format")


def resolve_config(*, level: str | None = None, format: str | None = None,
                   environ: Mapping[str, str] | None = None) -> LogConfig:
    """Resolve explicit settings, then TRADER_LOG_* environment, then defaults.

    Args:
        level: Explicit application/CLI level, overriding the environment.
        format: Explicit application/CLI format, overriding the environment.
        environ: Injectable environment; None reads the current process.

    Returns:
        Validated settings with normalized case and surrounding whitespace.

    Raises:
        ValueError: When a selected setting is invalid.
    """
    values = os.environ if environ is None else environ
    selected_level = level if level is not None else values.get("TRADER_LOG_LEVEL", "INFO")
    selected_format = format if format is not None else values.get("TRADER_LOG_FORMAT", "human")
    return LogConfig(selected_level.strip().upper(), selected_format.strip().lower())


def _text(value: object, limit: int) -> str:
    if not isinstance(value, str) or not value or len(value) > limit:
        raise ValueError("invalid diagnostic text length or type")
    # Encoding here rejects lone surrogates before touching an output stream.
    value.encode("utf-8")
    return value


def _identities(values: Mapping[str, str]) -> dict[str, str]:
    if not isinstance(values, Mapping) or set(values) - _IDENTITIES:
        raise ValueError("unknown diagnostic identity")
    return {key: _text(value, 128) for key, value in values.items()}


def capture_context() -> dict[str, str]:
    """Return a detached JSON-compatible snapshot of current public identities."""
    return dict(_CONTEXT.get())


@contextmanager
def bind_context(snapshot: Mapping[str, str] | None = None, *, replace: bool = False,
                 **identities: str) -> Iterator[None]:
    """Bind identities for this scope and restore them even after exceptions.

    Args:
        snapshot: Explicit captured context for a thread or process boundary.
        replace: Clear inherited identities first; use True on process receipt.
        **identities: Scoped public IDs overriding the snapshot.

    Raises:
        ValueError: For unknown IDs or oversized/non-text values, before binding.
    """
    context = {} if replace else capture_context()
    context.update(_identities(snapshot if snapshot is not None else {}))
    context.update(_identities(identities))
    token = _CONTEXT.set(tuple(sorted(context.items())))
    try:
        yield
    finally:
        _CONTEXT.reset(token)


def _fields(values: Mapping[str, Scalar], allowed: frozenset[str]) -> dict[str, Scalar]:
    if len(values) > 32 or set(values) - allowed:
        raise ValueError("diagnostic fields exceed producer allowlist or count")
    result: dict[str, Scalar] = {}
    for key, value in values.items():
        if not isinstance(key, str) or len(key) > 64 or not _NAME.fullmatch(key) or _SENSITIVE.search(key):
            raise ValueError("unsafe diagnostic field name")
        if value is None or type(value) is bool:
            pass
        elif type(value) is int:
            if abs(value) > 2**63 - 1:
                raise ValueError("diagnostic integer exceeds signed 64-bit range")
        elif type(value) is float:
            if not math.isfinite(value):
                raise ValueError("diagnostic number must be finite")
        elif type(value) is str:
            _text(value, 512)
        else:
            raise ValueError("diagnostic field must be a scalar")
        result[key] = value
    return result


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":"))


@dataclass
class RuntimeLogger:
    """Application-owned safe emitter with serialized writes and bounded fallback.

    Attributes:
        component: Stable module or service name, independent of the message.
        config: Explicit threshold/format; construction never installs handlers.
        stream: Primary destination; defaults to stderr at construction time.
        fallback: Secondary destination for one fixed diagnostic-loss warning.
        failure_count: Number of invalid events or failed deliveries, inspectable
            even when both streams are unavailable.

    Instantiate once at an application boundary and share with its producers.
    Messages and allowlisted text fields must be producer-owned safe projections;
    this emitter cannot recognize a secret disguised as an ordinary string.
    """

    component: str
    config: LogConfig = field(default_factory=LogConfig)
    stream: TextIO = field(default_factory=lambda: sys.stderr)
    fallback: TextIO = field(default_factory=lambda: sys.stderr)
    failure_count: int = field(default=0, init=False)
    _lock: RLock = field(default_factory=RLock, init=False, repr=False)
    _warned: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        if not _NAME.fullmatch(_text(self.component, 128)):
            raise ValueError("invalid diagnostic component name")
        if not isinstance(self.config, LogConfig):
            raise ValueError("logging configuration must be LogConfig")

    def emit(self, event: str, message: str, *, level: str = "INFO",
             fields: Mapping[str, Scalar] | None = None,
             allowed_fields: frozenset[str] = frozenset(),
             timestamp: datetime | None = None) -> bool:
        """Emit one safe event, returning False on validation or delivery failure.

        Args:
            event: Stable dotted event name owned by the producing domain.
            message: Static safe description; never exception or worker text.
            level: Uppercase severity; below-threshold events return True silently.
            fields: Bounded variable data projected by the producer.
            allowed_fields: Explicit producer allowlist, checked before rendering.
            timestamp: Optional aware wall-clock value for deterministic callers.
                Historical timestamps belong in fields instead.

        Returns:
            True for successful or filtered emission; False after a bounded safe
            fallback on ordinary failures. No payload is included in fallback.
        """
        try:
            if level not in _LEVELS:
                raise ValueError("unknown diagnostic severity")
            if _LEVELS[level] < _LEVELS[self.config.level]:
                return True
            if not _NAME.fullmatch(_text(event, 128)):
                raise ValueError("invalid diagnostic event name")
            wall_time = timestamp if timestamp is not None else datetime.now(timezone.utc)
            if wall_time.tzinfo is None or wall_time.utcoffset() is None:
                raise ValueError("diagnostic timestamp must have a timezone")
            payload = {
                "schema_version": 1,
                "timestamp": wall_time.astimezone(timezone.utc).isoformat(),
                "level": level, "event": event, "message": _text(message, 256),
                "component": self.component, "correlation": capture_context(),
                "fields": _fields(fields if fields is not None else {}, allowed_fields),
            }
            encoded = _json(payload)
            if len(encoded.encode("utf-8")) > 16384:
                raise ValueError("diagnostic event exceeds byte budget")
            line = encoded if self.config.format == "json" else (
                f'{payload["timestamp"]} {level} {self.component} {event} '
                f'message={_json(payload["message"])} schema_version=1 '
                f'correlation={_json(payload["correlation"])} fields={_json(payload["fields"])}'
            )
            with self._lock:
                self.stream.write(line + "\n")
                self.stream.flush()
            return True
        except Exception:
            self._delivery_failed()
            return False

    def _delivery_failed(self) -> None:
        with self._lock:
            self.failure_count += 1
            if self._warned:
                return
            self._warned = True
            try:
                self.fallback.write('WARNING logging.delivery_failed diagnostic output unavailable\n')
                self.fallback.flush()
            except Exception:
                # Both sinks may be broken; the counter remains observable.
                pass
