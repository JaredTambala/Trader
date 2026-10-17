"""Buffered event-store wrapper."""

from __future__ import annotations

from trader.operational import operational_logging, operational_event, current_logger

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from typing import Any, Iterator, Mapping, Sequence

from .base import EventStore
from .buffered_events import (
    CYCLE_FINISH_EVENT,
    CYCLE_START_EVENT,
    RUN_SESSION_FINISH_EVENT,
    RUN_SESSION_START_EVENT,
    build_cycle_finish_payload,
    build_cycle_start_payload,
    build_run_session_finish_payload,
    build_run_session_start_payload,
    plan_buffered_event_write,
    write_buffered_event,
)


@dataclass(frozen=True)
class BufferedEventStoreSettings:
    """Runtime limits that control asynchronous event-store flushing.

    Attributes:
        flush_interval_ms: Worker wake-up interval for draining queued events.
        max_batch_size: Maximum number of events written in one transaction.
        max_queue_size: Maximum pending events retained in memory.
        block_on_full: Whether producers wait when the queue is full or fail
            immediately with `RuntimeError`.
    """

    flush_interval_ms: int
    max_batch_size: int
    max_queue_size: int
    block_on_full: bool


class BufferedEventStore(EventStore):
    """Asynchronous write-through wrapper for event-store append operations.

    Ordinary runtime events are queued in memory and flushed by a background
    worker in bounded batches. Operations that must be visible immediately for
    research metadata or reads call `flush()` first and then write synchronously
    against the configured write store.
    """

    _RUN_SESSION_START_EVENT = RUN_SESSION_START_EVENT
    _RUN_SESSION_FINISH_EVENT = RUN_SESSION_FINISH_EVENT
    _CYCLE_START_EVENT = CYCLE_START_EVENT
    _CYCLE_FINISH_EVENT = CYCLE_FINISH_EVENT

    def __init__(
        self,
        inner: EventStore,
        *,
        write_store: EventStore | None = None,
        flush_interval_ms: int = 250,
        max_batch_size: int = 500,
        max_queue_size: int = 10000,
        block_on_full: bool = True,
    ) -> None:
        """Start a background flusher around an existing event store.

        Args:
            inner: Store used for reads and default writes.
            write_store: Optional separate store/connection used by the worker
                to avoid sharing a connection with readers.
            flush_interval_ms: Worker wake-up interval.
            max_batch_size: Maximum queued events written per transaction.
            max_queue_size: Maximum number of pending in-memory events.
            block_on_full: Whether producers block or fail when the queue is
                full.

        Raises:
            ValueError: If any positive queue or timing limit is invalid.
        """
        if flush_interval_ms <= 0:
            raise ValueError("flush_interval_ms must be positive")
        if max_batch_size <= 0:
            raise ValueError("max_batch_size must be positive")
        if max_queue_size <= 0:
            raise ValueError("max_queue_size must be positive")
        self._inner = inner
        self._write_store = write_store or inner
        self._settings = BufferedEventStoreSettings(
            flush_interval_ms=flush_interval_ms,
            max_batch_size=max_batch_size,
            max_queue_size=max_queue_size,
            block_on_full=block_on_full,
        )
        self._queue: Queue[tuple[str, Mapping[str, object]]] = Queue(maxsize=max_queue_size)
        self._stop = Event()
        self._write_lock = Lock()
        self._diagnostic_logger = current_logger()
        self._worker = Thread(target=self._run, name="event-store-flush", daemon=True)
        self._worker.start()

    def record_event(self, event_type: str, payload: Mapping[str, object]) -> None:
        """Queue one event for asynchronous persistence.

        Payloads are copied before enqueueing so caller-owned mappings can be
        mutated after the call without changing the queued write.

        Raises:
            RuntimeError: If `block_on_full` is false and the queue has reached
                `max_queue_size`.
        """
        try:
            if self._settings.block_on_full:
                self._queue.put((event_type, dict(payload)))
            else:
                self._queue.put_nowait((event_type, dict(payload)))
        except Full as exc:
            raise RuntimeError("Buffered event queue is full") from exc

    def record_run_session_start(
        self,
        run_id: str,
        run_type: str,
        started_at: object,
        *,
        status: str = "started",
        strategy_id: str | None = None,
        config_snapshot: object | None = None,
        mode: str | None = None,
        symbols: Sequence[str] | None = None,
        timeframe: str | None = None,
        start_ts: object | None = None,
        end_ts: object | None = None,
    ) -> None:
        """Queue a run-session start record using a reserved internal event type.

        The reserved type lets the flusher call the concrete store's lifecycle
        method later instead of flattening the operation into backend-specific
        table writes in this wrapper.
        """
        self.record_event(
            self._RUN_SESSION_START_EVENT,
            build_run_session_start_payload(
                run_id=run_id,
                run_type=run_type,
                started_at=started_at,
                status=status,
                strategy_id=strategy_id,
                config_snapshot=config_snapshot,
                mode=mode,
                symbols=symbols,
                timeframe=timeframe,
                start_ts=start_ts,
                end_ts=end_ts,
            ),
        )

    def record_run_session_finish(
        self,
        run_id: str,
        run_type: str,
        started_at: object,
        finished_at: object,
        status: str,
        error_message: str | None,
        *,
        strategy_id: str | None = None,
        config_snapshot: object | None = None,
        mode: str | None = None,
        symbols: Sequence[str] | None = None,
        timeframe: str | None = None,
        start_ts: object | None = None,
        end_ts: object | None = None,
    ) -> None:
        """Queue run-session completion for the background writer.

        The payload preserves lifecycle fields exactly as the synchronous store
        expects, but durability occurs later through the worker or an explicit
        `flush()`. This keeps producer latency low while maintaining one writer
        transaction boundary for batched lifecycle events.
        """
        self.record_event(
            self._RUN_SESSION_FINISH_EVENT,
            build_run_session_finish_payload(
                run_id=run_id,
                run_type=run_type,
                started_at=started_at,
                finished_at=finished_at,
                status=status,
                error_message=error_message,
                strategy_id=strategy_id,
                config_snapshot=config_snapshot,
                mode=mode,
                symbols=symbols,
                timeframe=timeframe,
                start_ts=start_ts,
                end_ts=end_ts,
            ),
        )

    def record_cycle_start(
        self,
        run_id: str,
        cycle_id: str,
        strategy_id: str,
        mode: str,
        decision_ts: object,
        started_at: object,
    ) -> None:
        """Queue a cycle-start event without blocking on the write store.

        The method keeps the normal lifecycle API available to callers while the
        buffered store serializes the actual write on its worker thread.
        """
        self.record_event(
            self._CYCLE_START_EVENT,
            build_cycle_start_payload(
                run_id=run_id,
                cycle_id=cycle_id,
                strategy_id=strategy_id,
                mode=mode,
                decision_ts=decision_ts,
                started_at=started_at,
            ),
        )

    def record_cycle_finish(
        self,
        run_id: str,
        cycle_id: str,
        strategy_id: str,
        mode: str,
        decision_ts: object,
        started_at: object,
        finished_at: object,
        status: str,
        error_message: str | None,
    ) -> None:
        """Queue a cycle-finish event with terminal status and error context.

        Finish records are enqueued in the same shape as synchronous stores use,
        then flushed later under the writer lock so start and finish batches do not
        interleave with synchronous research writes.
        """
        self.record_event(
            self._CYCLE_FINISH_EVENT,
            build_cycle_finish_payload(
                run_id=run_id,
                cycle_id=cycle_id,
                strategy_id=strategy_id,
                mode=mode,
                decision_ts=decision_ts,
                started_at=started_at,
                finished_at=finished_at,
                status=status,
                error_message=error_message,
            ),
        )

    def flush(self) -> None:
        """Drain the pending queue and write all events before returning.

        The method takes the same write lock as the worker so explicit flushes,
        synchronous research writes, and background batches cannot interleave in
        the middle of a transaction.
        """
        batch: list[tuple[str, Mapping[str, object]]] = []
        while True:
            try:
                batch.append(self._queue.get_nowait())
            except Empty:
                break
        if batch:
            self._write_batch(batch)

    def close(self) -> None:
        """Stop the worker, persist pending events, and close owned stores.

        Closing sets the stop flag, waits briefly for the worker, drains any
        remaining queue items through `flush()`, then closes the read and write
        stores without double-closing when both references point to the same store.
        """
        self._stop.set()
        self._worker.join(timeout=5.0)
        self.flush()
        self._inner.close()
        if self._write_store is not self._inner:
            self._write_store.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Provide a no-op transaction scope for buffered producers.

        Callers may group enqueue calls syntactically, but durability still
        occurs later in the worker or explicit `flush()`.
        """
        yield

    def connection(self) -> Any:
        """Return the wrapped read-side connection without forcing a write flush.

        Read-heavy query helpers use this connection for local inspection. The
        method delegates to the inner store when present and returns `None` for
        stores that do not expose raw connections.
        """
        return getattr(self._inner, "connection", lambda: None)()

    def upsert_experiment(
        self,
        *,
        experiment_id: str,
        name: str,
        description: str | None = None,
        tags: Sequence[str] | None = None,
        created_at: object | None = None,
        updated_at: object | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> None:
        """Flush queued lifecycle events before synchronously writing experiment metadata.

        Research metadata must be visible immediately to subsequent comparison
        queries, so this method drains asynchronous events and writes under the
        same lock used by the worker.
        """
        self._write_synchronously(
            lambda store: store.upsert_experiment(
                experiment_id=experiment_id,
                name=name,
                description=description,
                tags=tags,
                created_at=created_at,
                updated_at=updated_at,
                metadata=metadata,
            )
        )

    def record_experiment_run_start(
        self,
        *,
        experiment_run_id: str,
        experiment_id: str,
        run_id: str,
        created_at: object,
        status: str = "started",
        strategy_id: str | None = None,
        strategy_name: str | None = None,
        strategy_version: str | None = None,
        symbols: Sequence[str] | None = None,
        asset_class: str | None = None,
        timeframe: str | None = None,
        start_ts: object | None = None,
        end_ts: object | None = None,
        parameters: Mapping[str, object] | None = None,
        assumptions: Mapping[str, object] | None = None,
        provenance: Mapping[str, object] | None = None,
        data_quality: Mapping[str, object] | None = None,
        artifact_dir: str | None = None,
    ) -> None:
        """Flush queued lifecycle events before synchronously recording run start.

        Experiment-run rows participate in later comparison queries, so the write
        bypasses background buffering after pending events have been drained.
        """
        self._write_synchronously(
            lambda store: store.record_experiment_run_start(
                experiment_run_id=experiment_run_id,
                experiment_id=experiment_id,
                run_id=run_id,
                created_at=created_at,
                status=status,
                strategy_id=strategy_id,
                strategy_name=strategy_name,
                strategy_version=strategy_version,
                symbols=symbols,
                asset_class=asset_class,
                timeframe=timeframe,
                start_ts=start_ts,
                end_ts=end_ts,
                parameters=parameters,
                assumptions=assumptions,
                provenance=provenance,
                data_quality=data_quality,
                artifact_dir=artifact_dir,
            )
        )

    def record_experiment_run_finish(
        self,
        *,
        experiment_run_id: str,
        experiment_id: str,
        run_id: str,
        status: str,
        finished_at: object,
        result_summary: Mapping[str, object] | None = None,
        provenance: Mapping[str, object] | None = None,
        data_quality: Mapping[str, object] | None = None,
        artifact_dir: str | None = None,
        error_message: str | None = None,
    ) -> None:
        """Flush queued lifecycle events before synchronously recording run completion.

        Completion metadata includes result summaries and artifact paths needed by
        recommendation tools, so the write is serialized under the worker lock
        rather than being delayed in the background queue.
        """
        self._write_synchronously(
            lambda store: store.record_experiment_run_finish(
                experiment_run_id=experiment_run_id,
                experiment_id=experiment_id,
                run_id=run_id,
                status=status,
                finished_at=finished_at,
                result_summary=result_summary,
                provenance=provenance,
                data_quality=data_quality,
                artifact_dir=artifact_dir,
                error_message=error_message,
            )
        )

    def list_experiment_runs(
        self,
        experiment_id: str,
        *,
        limit: int | None = None,
    ) -> list[Mapping[str, object]]:
        """Flush queued writes, then read experiment runs from the inner store."""
        self.flush()
        return self._inner.list_experiment_runs(experiment_id, limit=limit)

    def _run(self) -> None:
        """Background worker loop that periodically drains queued events."""
        interval = self._settings.flush_interval_ms / 1000.0
        while not self._stop.is_set():
            try:
                self._flush_batch()
            except Exception:
                # Preserve stop-on-failure behavior without Python's raw thread traceback.
                with operational_logging(self._diagnostic_logger):
                    operational_event('storage.worker.failed', 'Buffered writer stopped after failure', level='ERROR')
                return
            self._stop.wait(interval)

    def _flush_batch(self) -> None:
        """Write at most one configured batch of queued events."""
        batch: list[tuple[str, Mapping[str, object]]] = []
        while len(batch) < self._settings.max_batch_size:
            try:
                batch.append(self._queue.get_nowait())
            except Empty:
                break
        if not batch:
            return
        self._write_batch(batch)

    def _write_batch(self, batch: list[tuple[str, Mapping[str, object]]]) -> None:
        """Observe one write scope; background batches may contain multiple runs."""
        with operational_logging(self._diagnostic_logger):
            try:
                with self._write_lock:
                    with self._write_store.transaction():
                        for event_type, payload in batch:
                            self._flush_event(event_type, payload)
            except Exception:
                operational_event('storage.batch.failed', 'Buffered event batch failed', level='ERROR',
                                  fields={'event_count': len(batch)})
                raise
            operational_event('storage.batch.completed', 'Buffered event batch write scope completed', level='DEBUG',
                              fields={'event_count': len(batch)})

    def _write_synchronously(self, write: Callable[[EventStore], None]) -> None:
        """Flush pending events, then serialize one immediate write-store call.

        Research metadata writes bypass background buffering because later reads
        expect them to be durable immediately. The explicit flush keeps their
        ordering relative to queued lifecycle events intact.
        """
        self.flush()
        with self._write_lock:
            write(self._write_store)

    def _flush_event(self, event_type: str, payload: Mapping[str, object]) -> None:
        """Dispatch a queued event to the matching concrete store method.

        Reserved lifecycle event types are expanded back into high-level store
        calls. All other event types are written through as ordinary append-only
        events.
        """
        write = plan_buffered_event_write(event_type, payload)
        write_buffered_event(self._write_store, write)
