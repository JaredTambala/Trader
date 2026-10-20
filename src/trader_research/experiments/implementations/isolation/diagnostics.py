"""Host-only worker lifecycle projections; worker output never enters this sink."""
from time import monotonic
from uuid import uuid4

from trader_logging import RuntimeLogger, Scalar, bind_context, capture_context, resolve_config
from trader_research.experiments.diagnostics import current_logger

_FIELDS = frozenset(('operation', 'request_index', 'elapsed_seconds', 'reason_code', 'exit_code',
                     'process_running', 'request_timeout_seconds', 'wall_time_seconds',
                     'memory_bytes', 'cpu_seconds', 'max_output_bytes', 'max_diagnostic_bytes'))
_CODES = frozenset(('cancelled', 'wall_time_exceeded', 'request_timeout', 'input_limit', 'output_limit',
                    'protocol_error', 'memory_limit', 'user_exception', 'worker_lost', 'host_closed',
                    'isolation_unavailable', 'launch_failed'))


class WorkerDiagnostics:
    """Retain host correlation for cancellation/watchdog threads and throttle waiting events.

    Lifecycle and failures are INFO/ERROR; per-call events are DEBUG. Waiting
    means the host has not received a reply, not evidence of scientific progress.
    """

    def __init__(self, attempt_id: str) -> None:
        logger = current_logger()
        if logger is None:
            logger = RuntimeLogger('trader_research.worker', resolve_config())
        self.logger: RuntimeLogger = logger
        self.context = capture_context()
        self.context.setdefault('operation_id', uuid4().hex)
        self.context['attempt_id'] = attempt_id
        self.started = monotonic()
        self.call_started = self.started
        self.next_wait = self.started + 5
        self.operation = 'initialize'
        self.request_index = 0
        self.terminal = False

    def emit(self, event: str, message: str, *, level: str = 'INFO', **fields: Scalar) -> None:
        """Emit only host-selected scalar facts under the saved attempt correlation."""
        with bind_context(self.context, replace=True):
            self.logger.emit(event, message, level=level, fields={
                'operation': self.operation, 'request_index': self.request_index, **fields}, allowed_fields=_FIELDS)

    def begin_call(self, operation: str, index: int) -> None:
        """Refresh caller run/cycle context without losing correlation on empty-context threads."""
        self.context = {**self.context, **capture_context(), 'attempt_id': self.context['attempt_id']}
        self.operation = operation if operation in {'initialize', 'evaluate', 'risk'} else 'unknown'
        self.request_index = index
        self.call_started = monotonic()
        self.next_wait = self.call_started + 5
        self.emit('worker.call_started', 'Managed worker call started', level='DEBUG')

    def waiting(self, *, process_running: bool) -> None:
        """Publish at most once per five seconds while the process has no accepted reply."""
        now = monotonic()
        if process_running and now >= self.next_wait:
            self.next_wait = now + 5
            self.emit('worker.awaiting_reply', 'Host awaiting managed worker reply',
                      elapsed_seconds=now-self.call_started, process_running=True)

    def completed_call(self) -> None:
        """Publish accepted protocol completion without inspecting the worker value."""
        self.emit('worker.call_completed', 'Managed worker reply accepted', level='DEBUG',
                  elapsed_seconds=monotonic()-self.call_started)

    def failed(self, code: str, exit_code: int | None = None) -> None:
        """Publish exactly one safe terminal cause, excluding failure prose and captured output."""
        if not self.terminal:
            self.terminal = True
            self.emit('worker.cancelled' if code == 'cancelled' else 'worker.failed',
                      'Managed worker attempt terminated', level='INFO' if code == 'cancelled' else 'ERROR',
                      reason_code=self.code(code), exit_code=exit_code, elapsed_seconds=monotonic()-self.started)

    @staticmethod
    def code(value: str) -> str:
        """Project only known host/validated protocol codes, never caller-supplied prose."""
        return value if value in _CODES else 'unknown'
