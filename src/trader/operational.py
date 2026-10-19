"""Scoped diagnostics for imperative runtime, broker and storage boundaries.

No global handlers are installed. Pure calculations and durable event payloads
remain independent of these diagnostic observations.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from uuid import uuid4
import sys
from typing import TextIO

from trader_logging import (
    LogConfig,
    RuntimeLogger,
    Scalar,
    bind_context,
    capture_context,
    resolve_config,
)

_SINK: ContextVar[RuntimeLogger | None] = ContextVar("operational_sink", default=None)
_FIELDS = frozenset(
    (
        "adopted_broker_open",
        "state_version", "active_orders", "terminal_orders",
        "age_seconds",
        "asset_class",
        "backend",
        "broker",
        "broker_open_in_scope",
        "broker_open_out_of_scope",
        "broker_order_id",
        "broker_responses",
        "broker_type",
        "buy",
        "cadence_seconds",
        "cash",
        "channel",
        "client_order_id",
        "code",
        "control_version",
        "command",
        "command_id",
        "configured_symbols_count",
        "count",
        "cycle_id",
        "drawdown",
        "equity",
        "event_store",
        "gross",
        "have",
        "interval",
        "interval_seconds",
        "iterations",
        "latest_ts",
        "local_clean_start_closed",
        "local_closed_missing",
        "local_open_before",
        "local_updated_from_broker",
        "market_data_source",
        "matched_positions_count",
        "max_age_seconds",
        "min_trigger_interval_ms",
        "mismatched_positions_count",
        "mode",
        "need",
        "net",
        "orders",
        "orders_emitted",
        "orders_rejected_locally",
        "orders_submitted",
        "orders_validated",
        "out_of_scope",
        "pair",
        "positions",
        "qty",
        "return_fraction",
        "risk_manager",
        "run_id",
        "scope",
        "sell",
        "side",
        "signal",
        "stale",
        "status",
        "strategy",
        "strategy_id",
        "strategy_type",
        "symbol",
        "symbols_count",
        "timeframe",
        "ts",
        "updates",
        "window",
        "row_count",
        "latency_ms",
        "phase",
        "reason",
        "event_count",
        "avg_price",
        "manager",
        "suppressed_samples",
        "cash_balance",
        "decision_ts",
        "paired_have",
        "stream_id", "pending_groups", "pending_bytes", "reserved_groups", "reserved_bytes",
        "oldest_age_seconds", "accepted_sequence", "committed_sequence", "writer_state",
        "admission_wait_seconds", "barrier_wait_seconds", "peak_accounted_bytes", "peak_accounted_groups",
        "wait_seconds", "drain_seconds", "retry_count",
    )
)


@lru_cache(maxsize=10)
def _default_logger(config: LogConfig, stream: TextIO) -> RuntimeLogger:
    return RuntimeLogger("trader.operations", config, stream=stream)


def current_logger() -> RuntimeLogger:
    """Return the composed sink, resolving defaults lazily for embedded calls."""
    return _SINK.get() or _default_logger(resolve_config(), sys.stderr)


@contextmanager
def operational_logging(
    logger: RuntimeLogger | None = None, *, identities: Mapping[str, str] | None = None
) -> Iterator[RuntimeLogger]:
    """Bind a sink and public identities, restoring the caller's scope afterward."""
    sink = logger or current_logger()
    token = _SINK.set(sink)
    try:
        with bind_context(
            identities,
            operation_id=(identities or {}).get("operation_id")
            or capture_context().get("operation_id")
            or uuid4().hex,
        ):
            yield sink
    finally:
        _SINK.reset(token)


def operational_event(
    event: str,
    message: str,
    *,
    level: str = "INFO",
    fields: Mapping[str, Scalar] | None = None,
    replay_detail: bool = False,
) -> None:
    """Emit an explicit safe producer projection without altering execution results."""
    from trader.diagnostics import replay_logger

    replay = replay_logger()
    if replay is not None and replay_detail:
        return  # Host replay events already describe these routine outcomes.
    sink = replay or current_logger()
    values = dict(fields or {})
    identities: dict[str, str] = {}
    for source, target in (
        ("run_id", "run_id"),
        ("cycle_id", "cycle_id"),
        ("client_order_id", "order_id"),
    ):
        value = values.get(source)
        if isinstance(value, str):
            identities[target] = value
            del values[source]
    try:
        with bind_context(identities):
            sink.emit(
                event, message, level=level, fields=values, allowed_fields=_FIELDS
            )
    except (TypeError, ValueError):
        sink.emit(
            "logging.invalid_context",
            "Operational diagnostic identity unavailable",
            level="WARNING",
        )
