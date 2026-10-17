"""Safe Console diagnostics independent of execution and persistence packages."""
from collections.abc import Callable, Coroutine, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
import logging
from time import monotonic
from uuid import uuid4
from typing import Any

from trader_logging import RuntimeLogger, Scalar, bind_context, capture_context, resolve_config

_SINK: ContextVar[RuntimeLogger | None] = ContextVar('console_runtime_logger', default=None)
_FIELDS = frozenset('method route status_code elapsed_seconds status kind attempt processed_cycles '
                    'total_cycles historical_ts reason lease_seconds warning_count reused'.split())
_STATUSES = frozenset(('queued', 'running', 'completed', 'succeeded', 'partial', 'failed',
                      'cancelled', 'ambiguous', 'reconciliation_required', 'rejected'))


@contextmanager
def console_logging(logger: RuntimeLogger | None = None) -> Iterator[RuntimeLogger]:
    """Bind an application sink and operation identity without global handler changes."""
    sink = logger or _SINK.get() or RuntimeLogger('trader_console_api', resolve_config())
    token = _SINK.set(sink)
    try:
        with bind_context(operation_id=capture_context().get('operation_id') or uuid4().hex):
            yield sink
    finally:
        _SINK.reset(token)


def current_logger() -> RuntimeLogger | None:
    """Return the scoped application sink for explicit worker-to-producer propagation."""
    return _SINK.get()


def emit(event: str, message: str, *, level: str = 'INFO', **fields: Scalar) -> None:
    """Publish only explicit host facts; never inspect exception or request payloads."""
    sink = _SINK.get()
    if sink is not None:
        sink.emit(event, message, level=level, fields=fields, allowed_fields=_FIELDS)


@contextmanager
def correlate(identities: Mapping[str, str]) -> Iterator[None]:
    """Bind bounded public IDs without letting invalid diagnostics alter job execution."""
    with ExitStack() as stack:
        try:
            stack.enter_context(bind_context(identities))
        except (TypeError, ValueError):
            emit('logging.invalid_context', 'Console diagnostic identity unavailable', level='WARNING')
        yield


def job_event(event: str, message: str, *, job_id: str, attempt: int | None = None,
              run_id: str | None = None, status: str | None = None, level: str = 'INFO', **fields: Scalar) -> None:
    """Link public persisted job identity to the current request or worker attempt."""
    identities = {'job_id': job_id}
    if run_id:
        identities['run_id'] = run_id
    if attempt is not None:
        identities['attempt_id'] = str(attempt)
    try:
        with bind_context(identities):
            emit(event, message, level=level, status=status if status in _STATUSES else None, **fields)
    except (TypeError, ValueError):
        emit('logging.invalid_context', 'Console diagnostic identity unavailable', level='WARNING')


class WorkerProgress:
    """Budget INFO observations independently of authoritative heartbeat writes."""

    def __init__(self) -> None:
        """Start one per-claim monotonic reporting budget."""
        self.last = monotonic()

    def renewed(self, *, processed: int | None = None, total: int | None = None,
                historical_ts: str | None = None) -> None:
        """Observe a successful renewal after commit, at most once per five seconds at INFO."""
        now = monotonic()
        level = 'INFO' if now-self.last >= 5 else 'DEBUG'
        if level == 'INFO':
            self.last = now
        emit('console.job.heartbeat', 'Job lease renewed; persisted progress remains authoritative',
             level=level, processed_cycles=processed, total_cycles=total, historical_ts=historical_ts)


class SafeServerHandler(logging.Handler):
    """Project residual server failures without rendering framework messages or tracebacks.

    Console owns request and application lifecycle events. Uvicorn access output
    is disabled by the application entrypoint; its remaining server errors are
    static projections rather than a second request renderer.
    """

    def __init__(self, level_name: str | None = None, format_name: str | None = None) -> None:
        """Use the entrypoint's explicit settings for residual server failures."""
        super().__init__()
        self.sink = RuntimeLogger('trader_console_api.server', resolve_config(level=level_name, format=format_name))

    def emit(self, record: logging.LogRecord) -> None:
        """Exclude raw server arguments and already-owned application exceptions."""
        if isinstance(record.msg, str) and record.msg in {
            'Exception in ASGI application\n', "Exception in 'lifespan' protocol\n",
            'Application startup failed. Exiting.', 'Application shutdown failed. Exiting.',
        }:
            return
        self.sink.emit('console.server.failed', 'HTTP server reported a failure', level='ERROR')


def run_worker_command(operation: Callable[[], Coroutine[Any, Any, None]], *, level: str | None = None, format: str | None = None) -> None:
    """Run a composed asynchronous worker with safe startup and terminal diagnostics.

    The callable creates the coroutine inside the scope so context reaches all
    child tasks and producer threads. Cancellation does not assert producer stop.
    """
    import asyncio
    logger = RuntimeLogger('trader_console_api.worker', resolve_config(level=level, format=format))
    with console_logging(logger):
        emit('console.worker.starting', 'Console worker process starting')
        try:
            asyncio.run(operation())
        except (KeyboardInterrupt, asyncio.CancelledError):
            emit('console.worker.interrupted', 'Worker interrupted; inspect durable lease and producer evidence', level='WARNING')
            raise SystemExit(130) from None
        except Exception:
            emit('console.worker.failed', 'Worker process failed; inspect configuration, storage and job evidence', level='ERROR')
            raise SystemExit(1) from None
        else:
            emit('console.worker.stopped', 'Worker process returned')
