"""Scoped replay diagnostics at core imperative-shell boundaries.

Pure strategy/risk/account calculations remain uninvolved. Context flows through
async tasks and asyncio.to_thread without changing process-wide logger levels.
"""
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
import logging
import re
from time import monotonic
from typing import Iterator, Mapping

from trader_logging import RuntimeLogger, Scalar, bind_context


@dataclass
class ReplayDiagnostics:
    """One replay's sink, detail choice and bounded progress counters."""
    logger: RuntimeLogger
    details: bool
    counts: Counter = field(default_factory=Counter)
    last_progress: float = field(default_factory=monotonic)
    started_at: float = field(default_factory=monotonic)


_CURRENT: ContextVar[ReplayDiagnostics | None] = ContextVar("replay_diagnostics", default=None)
_FIELDS = frozenset('''asset_class symbol symbol_count timeframe start end total processed decision_ts fill_ts target_ts
    scope count reason_code status manager_position manager_id before_qty after_qty qty side raw_price fill_price
    fee_amount slippage_amount cash_balance position_count outcome orders_emitted orders_validated orders_rejected
    orders_submitted broker_responses no_trade_cycles suppressed_details elapsed_seconds fill_model latency_ms
    fee_fixed fee_bps fee_min slippage_bps allow_latest_prior_bar allow_price_carry_forward latest_prior_max_age_seconds
    decision_clock performance_clock request_count bars_returned success failed duration_seconds long short net_qty
    gross_qty net_notional gross_notional total_return cagr volatility sharpe sortino max_drawdown tracking_error
    information_ratio alpha beta avg_price last_price last_ts market_value pnl error_code strategy_id diagnostic_name
    diagnostic_value units observation_count diagnostic_count'''.split())


@contextmanager
def replay_diagnostics(logger: RuntimeLogger, *, details: bool, run_id: str) -> Iterator[ReplayDiagnostics]:
    """Bind one run's diagnostic state and restore any surrounding context."""
    state = ReplayDiagnostics(logger, details)
    token = _CURRENT.set(state)
    try:
        with bind_context(run_id=run_id):
            yield state
    finally:
        _CURRENT.reset(token)


def active() -> bool:
    """Return whether a replay owns diagnostics in this context."""
    return _CURRENT.get() is not None


def fact(event: str, message: str, *, level: str = "INFO", detail: bool = False,
         identities: Mapping[str, str] | None = None, values: Mapping[str, Scalar] | None = None,
         **fields: Scalar) -> None:
    """Emit a host-owned safe projection without permitting diagnostic failures to escape."""
    state = _CURRENT.get()
    if state is None:
        return
    if detail:
        level = "DEBUG"
        if not state.details:
            state.counts["suppressed_details"] += 1
            return
    try:
        with bind_context(identities):
            state.logger.emit(event, message, level=level, fields={**(values or {}), **fields}, allowed_fields=_FIELDS)
    except Exception:
        # Invalid correlation must be as non-fatal as invalid fields or a broken sink.
        state.logger.emit("logging.invalid_context", "Diagnostic identity unavailable", level="WARNING")


def public_code(value: object) -> str:
    """Accept bounded public code syntax, never arbitrary rejection/exception prose."""
    return value if isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,95}", value) else "reason_unavailable"


def order_ids(order: Mapping[str, object]) -> dict[str, str]:
    """Project existing execution identities without serializing order payloads."""
    return {target: value for source, target in (("run_id", "run_id"), ("cycle_id", "cycle_id"),
            ("client_order_id", "order_id")) if isinstance(value := order.get(source), str)}


def order_fact(event: str, message: str, order: Mapping[str, object], **fields: Scalar) -> None:
    """Describe one normalized order's quantity and direction with causal identities."""
    values: dict[str, Scalar] = {}
    for name in ("symbol", "side", "qty"):
        value = order.get(name)
        values[name] = value if isinstance(value, (str, int, float, bool)) else None
    fact(event, message, identities=order_ids(order), values={**values, **fields})


def cycle_summary(*, run_id: str, cycle_id: str, emitted: int, validated: int,
                  rejected: int, submitted: int, responses: int) -> None:
    """Count no-order decisions and retain bounded detail without inferring intent."""
    state = _CURRENT.get()
    if state is not None and emitted == 0:
        state.counts["no_trade_cycles"] += 1
    fact("decision.completed", "Strategy decision completed", detail=emitted == 0,
         identities={"run_id": run_id, "cycle_id": cycle_id}, orders_emitted=emitted,
         orders_validated=validated, orders_rejected=rejected, orders_submitted=submitted,
         broker_responses=responses, reason_code="reason_unavailable" if emitted == 0 else "orders_proposed")


def progress(processed: int, total: int, timestamp: datetime, *, final: bool = False) -> None:
    """Emit at most one progress update per five seconds, plus an explicit final update."""
    state = _CURRENT.get()
    if state is None:
        return
    now = monotonic()
    if final or now - state.last_progress >= 5:
        state.last_progress = now
        fact("backtest.progress", "Replay progress", processed=processed, total=total,
             decision_ts=timestamp.isoformat(), elapsed_seconds=now-state.started_at, no_trade_cycles=state.counts["no_trade_cycles"],
             suppressed_details=state.counts["suppressed_details"])


class ReplayAwareLogger:
    """Preserve existing module logs outside replay without global level mutation.

    Migrated replay producers emit structured facts. Their old INFO messages stay
    available to ordinary cycles; incidental replay detail is counted, not emitted
    twice or interpolated into unsafe free-text structured fields. Warnings and
    errors remain on their existing logger until their owning producer migration.
    """
    def __init__(self, name: str) -> None:
        self._logger = logging.getLogger(name)

    def info(self, message, *args, **kwargs) -> None:
        """Keep non-replay INFO output; count replaced replay detail."""
        state = _CURRENT.get()
        if state is None:
            self._logger.info(message, *args, **kwargs)
        else:
            state.counts["suppressed_details"] += 1

    def __getattr__(self, name):
        return getattr(self._logger, name)
