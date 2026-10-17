"""Scoped operational diagnostics for research application services.

Composition may inject a shared sink; otherwise each public operation resolves
common stderr settings. No source, request payload, or exception prose is logged.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from time import monotonic
from typing import Callable, Iterator, ParamSpec
from uuid import uuid4

from trader_logging import RuntimeLogger, Scalar, bind_context, capture_context, resolve_config
from trader_research.foundation import ApplicationResult

_P = ParamSpec('_P')
_SINK: ContextVar[RuntimeLogger | None] = ContextVar('research_runtime_logger', default=None)
_FIELDS = frozenset(('phase', 'elapsed_seconds', 'status', 'error_code', 'specification_id',
    'snapshot_id', 'implementation_id', 'validation_id', 'artifact_uri', 'behavior_case_count',
    'symbol_count', 'row_count', 'expected_rejection'))


@contextmanager
def research_logging(logger: RuntimeLogger | None = None) -> Iterator[RuntimeLogger]:
    """Bind a sink and operation identity, restoring the caller's scope on exit.

    Args:
        logger: Application-owned logger; omitted uses common environment settings.
    """
    sink = logger if logger is not None else _SINK.get()
    if sink is None:
        sink = RuntimeLogger('trader_research.experiments', resolve_config())
    token = _SINK.set(sink)
    try:
        with bind_context(operation_id=capture_context().get('operation_id') or uuid4().hex):
            yield sink
    finally:
        _SINK.reset(token)


def current_logger() -> RuntimeLogger | None:
    """Return the scoped sink for explicit propagation into core execution."""
    return _SINK.get()


def emit(event: str, message: str, *, level: str = 'INFO', run_id: str | None = None, **fields: Scalar) -> None:
    """Publish a bounded host projection; diagnostics cannot change service results."""
    sink = _SINK.get()
    if sink is not None:
        try:
            with bind_context({'run_id': run_id} if run_id else {}):
                sink.emit(event, message, level=level, fields=fields, allowed_fields=_FIELDS)
        except (ValueError, TypeError):
            sink.emit('logging.invalid_context', 'Research diagnostic identity unavailable', level='WARNING')


@contextmanager
def phase(name: str, *, run_id: str | None = None) -> Iterator[None]:
    """Describe an actual service phase and elapsed wall time, including failure."""
    start = monotonic()
    emit('research.phase_started', 'Research phase started', phase=name, run_id=run_id)
    try:
        yield
    except BaseException:
        emit('research.phase_failed', 'Research phase failed', level='ERROR', phase=name,
             elapsed_seconds=monotonic()-start, error_code='phase_failed', run_id=run_id)
        raise
    else:
        emit('research.phase_completed', 'Research phase completed', phase=name,
             elapsed_seconds=monotonic()-start, run_id=run_id)


def observed(event: str) -> Callable[[Callable[_P, ApplicationResult]], Callable[_P, ApplicationResult]]:
    """Wrap an application operation with truthful terminal status and safe evidence IDs.

    Admission rejection is an expected validation outcome, not a failed replay.
    Returned error messages and user-supplied error codes are never interpolated.
    """
    def decorate(function: Callable[_P, ApplicationResult]) -> Callable[_P, ApplicationResult]:
        @wraps(function)
        def call(*args: _P.args, **kwargs: _P.kwargs) -> ApplicationResult:
            with research_logging():
                start = monotonic()
                emit(event + '.started', 'Research operation started')
                try:
                    result = function(*args, **kwargs)
                except BaseException:
                    emit(event + '.failed', 'Research operation raised', level='ERROR',
                         elapsed_seconds=monotonic()-start, error_code='operation_failed')
                    raise
                outcome = 'completed' if result.ok else ('rejected' if event == 'research.admission' else 'failed')
                run = result.data.get('backtest_run')
                run_id = run.get('run_id') if isinstance(run, dict) else None
                emit(event + '.' + outcome, 'Research operation outcome',
                     level='INFO' if result.ok else ('WARNING' if outcome == 'rejected' else 'ERROR'),
                     status='passed' if result.ok else 'blocked', elapsed_seconds=monotonic()-start,
                     run_id=run_id if isinstance(run_id, str) else None)
                # These are canonical public artifact references, never whole result payloads.
                for artifact in result.artifacts.values():
                    uri = artifact.get('uri') if isinstance(artifact, dict) else None
                    if isinstance(uri, str) and uri.startswith('research://'):
                        emit('research.artifact_available', 'Canonical research evidence available', artifact_uri=uri)
                return result
        return call
    return decorate
