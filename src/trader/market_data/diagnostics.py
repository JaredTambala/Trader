"""Bounded operational observations for data adapters, separate from data evidence."""
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from time import monotonic
from typing import ParamSpec, TypeVar
from uuid import uuid4

from trader_logging import RuntimeLogger, Scalar, bind_context, capture_context, resolve_config

_P = ParamSpec('_P')
_T = TypeVar('_T')
_SINK: ContextVar[RuntimeLogger | None] = ContextVar('market_data_logger', default=None)
_FIELDS = frozenset('asset_class source symbol symbol_count timeframe window_start window_end '
    'limit rows_accepted rows_excluded rows_persisted rows_attempted missing_symbols '
    'notification_count notification_failures count elapsed_seconds reason status '
    'historical_ts close volume missing_gaps expected_gaps max_gap_seconds '
    'previous_ts next_ts delta_seconds threshold_seconds suppressed_count '
    'dataset_id snapshot_id report_id complete stale_count excluded_count eligible_count '
    'session_count warning_count error_count mode dry_run reused partial_intervals cadence_seconds'.split())


@contextmanager
def data_logging(logger: RuntimeLogger | None = None) -> Iterator[RuntimeLogger]:
    """Use an application sink and inherited operation ID, or common stderr defaults.

    Nested data operations share the sink. No global logging handlers are changed.
    """
    sink = logger or _SINK.get() or RuntimeLogger('trader.market_data', resolve_config())
    token = _SINK.set(sink)
    try:
        with bind_context(operation_id=capture_context().get('operation_id') or uuid4().hex):
            yield sink
    finally:
        _SINK.reset(token)


def emit(event: str, message: str, *, level: str = 'INFO', **fields: Scalar) -> None:
    """Emit static prose and explicitly selected scalar facts, never exception text."""
    sink = _SINK.get() or RuntimeLogger('trader.market_data', resolve_config())
    sink.emit(event, message, level=level, fields=fields, allowed_fields=_FIELDS)


def observed(event: str) -> Callable[[Callable[_P, _T]], Callable[_P, _T]]:
    """Report adapter entry, return and failure without altering its return or exception."""
    def decorate(function: Callable[_P, _T]) -> Callable[_P, _T]:
        @wraps(function)
        def call(*args: _P.args, **kwargs: _P.kwargs) -> _T:
            with data_logging():
                started = monotonic()
                emit(event + '.started', 'Data operation started')
                try:
                    result = function(*args, **kwargs)
                except BaseException:
                    emit(event + '.failed', 'Data operation failed', level='ERROR',
                         reason='operation_failed', elapsed_seconds=monotonic()-started)
                    raise
                emit(event + '.completed', 'Data operation returned', elapsed_seconds=monotonic()-started)
                return result
        return call
    return decorate


class Progress:
    """Summarize continuous data delivery at most every five seconds and on close."""

    def __init__(self) -> None:
        """Start counters without configuring a logger or publishing output."""
        self.accepted = 0
        self.excluded = 0
        self.failed = 0
        self.last = monotonic()

    def report(self, *, final: bool = False) -> None:
        """Report cumulative facts; persistence failures are distinct from bad input."""
        now = monotonic()
        if final or now - self.last >= 5:
            emit('data.delivery.summary', 'Data delivery counters',
                 rows_persisted=self.accepted, rows_excluded=self.excluded,
                 error_count=self.failed)
            self.last = now
