"""Read-only control adapters and the paper service's independent refresh worker."""

from contextvars import copy_context
from math import isfinite
from threading import Event, Lock, Thread
from time import monotonic
from typing import Callable

from trader.operational import operational_event
from .state import ControlState


HALT_QUERY = "SELECT value FROM config_kv WHERE key = 'halt' LIMIT 1"


def read_halt(connection) -> bool:
    """Read authority strictly; an absent key is the existing default, an error is not."""
    if connection is None:
        raise RuntimeError("Control authority connection is unavailable")
    row = connection.execute(HALT_QUERY).fetchone()
    if row is None:
        return False
    value = str(row[0]).strip().lower()
    if value not in {"1", "true", "yes", "y", "on", "0", "false", "no", "n", "off"}:
        raise ValueError("Control authority contains an invalid halt value")
    return value in {"1", "true", "yes", "y", "on"}


class PostgresControlReader:
    """Own a separate read-only SQL connection in the event store's existing scope.

    No schema installation or commands are performed here. Parameters remain
    private and are never logged. Each failed connection is discarded for retry.
    """

    def __init__(self, connection) -> None:
        self._parameters = None
        if connection is not None and hasattr(connection, "info"):
            self._parameters = connection.info.get_parameters()
            self._parameters["password"] = connection.info.password
        self._connection = None

    def __call__(self) -> bool:
        """Read using bounded network/query waits, retaining one dedicated connection."""
        import psycopg

        if self._parameters is None:
            raise RuntimeError("Paper control refresh requires a PostgreSQL connection")
        try:
            if self._connection is None:
                self._connection = psycopg.connect(**{**self._parameters, "connect_timeout": 2}, autocommit=True)
                self._connection.execute("SET default_transaction_read_only = on")
                self._connection.execute("SET statement_timeout = '1000ms'")
            return read_halt(self._connection)
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        """Release only the dedicated control connection."""
        if self._connection is not None:
            self._connection.close()
            self._connection = None


class ControlRefresher:
    """Refresh independently of blocking strategy work; failed reads never authorize.

    Notifications are optional wakeup hints. Periodic reads provide correctness
    when notifications are absent or missed. Reads are serialized outside the
    execution connection and never run from a risk or order loop.
    """

    def __init__(self, state: ControlState, reader: Callable[[], bool], *, interval_seconds: float = 1.0,
                 clock: Callable[[], float] = monotonic) -> None:
        if state.replay or not isfinite(interval_seconds) or not 0 < interval_seconds < state.max_age_seconds:
            raise ValueError("Control refresh interval must be positive and shorter than maximum age")
        self.state, self._reader = state, reader
        self._interval, self._clock = interval_seconds, clock
        self._stop, self._wake = Event(), Event()
        self._read_lock = Lock()
        self._thread: Thread | None = None

    def refresh(self) -> None:
        """Publish authority using query-start time, or record explicit unavailable state."""
        with self._read_lock:
            if self._stop.is_set():
                return
            started = self._clock()
            before = self.state.snapshot()
            try:
                halted = self._reader()
                if not self._stop.is_set():
                    self.state.observe(halted, observed_at=started)
            except Exception:
                self.state.unavailable()
                operational_event('trader.cycle.state.risk_context_halt_query_failed',
                    'Control authority read failed; admission blocked', level='WARNING',
                    fields={'code': 'control_unavailable', 'control_version': self.state.snapshot().version})
            after = self.state.snapshot()
            if (before.reason, before.halted) != (after.reason, after.halted):
                operational_event('runtime.control.changed', 'Control authority changed',
                    fields={'code': after.reason or 'control_ready', 'control_version': after.version,
                            'scope': after.scope, 'age_seconds': after.age_seconds})

    def start(self) -> None:
        """Load at startup, then maintain freshness independently of cycle execution."""
        if self._thread is not None:
            raise RuntimeError("Control refresher is already started")
        self.refresh()
        context = copy_context()
        self._thread = Thread(target=lambda: context.run(self._run), name='trader-control', daemon=True)
        self._thread.start()

    def request_refresh(self) -> None:
        """Wake for an optional notification without treating it as new authority."""
        self._wake.set()

    def stop(self) -> None:
        """Block admission immediately and request bounded worker shutdown."""
        self._stop.set()
        self.state.retire()
        self._wake.set()

    def close(self) -> None:
        """Join outside the hot path; a stuck worker leaves control unavailable."""
        self.stop()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            if self._thread.is_alive():
                operational_event('runtime.control.shutdown_pending', 'Control reader shutdown pending', level='WARNING')
        else:
            self._close_reader()

    def _close_reader(self) -> None:
        close = getattr(self._reader, 'close', None)
        if close:
            close()

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                self._wake.wait(self._interval)
                self._wake.clear()
                if not self._stop.is_set():
                    self.refresh()
        finally:
            self._close_reader()
