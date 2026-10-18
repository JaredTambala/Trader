"""Buffered event-store wrapper."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import Event, local
from typing import Any, Iterator, Mapping, Sequence

from .evidence.models import CommitReceipt, FrozenWrite, GroupTicket
from .evidence.writer import GroupSink, OrderedWriter
from .evidence.policy import WriterHealth, WriterLimits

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
)


@dataclass(frozen=True)
class BufferedEventStoreSettings:
    """Runtime limits that control asynchronous event-store flushing.

    Attributes:
        flush_interval_ms: Worker wake-up interval for draining queued events.
        max_batch_size: Maximum number of whole groups written in one transaction.
        max_queue_size: Maximum outstanding groups, including in-flight work.
        block_on_full: Whether producers wait when the queue is full or fail
            immediately with `RuntimeError`.
    """

    flush_interval_ms: int
    max_batch_size: int
    max_queue_size: int
    block_on_full: bool


@dataclass
class EvidenceGroupBuilder:
    """Producer-local group scope; ticket is available only after successful outer exit.

    Attributes:
        ticket: Admission identity, not a commit receipt; absent for empty/failed scopes.
    """

    ticket: GroupTicket | None = None
    _writes: list[FrozenWrite] = field(default_factory=list, repr=False)
    _failed: bool = False
    _synchronous: bool = False
    _reservation: int = 0
    _size: int = 0


class BufferedEventStore(EventStore):
    """Event-store facade over one ordered writer and a separate read-side store.

    Individual operations admit immutable groups. Explicit group scopes defer
    commitment; transaction scopes wait for it. Existing synchronous atomic-event
    capability remains false until replay/account integration is qualified.
    """

    _RUN_SESSION_START_EVENT = RUN_SESSION_START_EVENT
    _RUN_SESSION_FINISH_EVENT = RUN_SESSION_FINISH_EVENT
    _CYCLE_START_EVENT = CYCLE_START_EVENT
    _CYCLE_FINISH_EVENT = CYCLE_FINISH_EVENT

    def __init__(self, inner: EventStore, *,
                 writer_factory: Callable[[str, str], GroupSink],
                 flush_interval_ms: int = 250, max_batch_size: int = 500,
                 max_queue_size: int = 10000, block_on_full: bool = True,
                 limits: WriterLimits | None = None) -> None:
        """Create the writer through a factory executed exclusively on its worker.

        The caller owns no writer connection. Queue capacity counts whole groups,
        including in-flight work. Factory/construction failures surface at barriers.
        """
        for name, value in (("flush_interval_ms", flush_interval_ms), ("max_batch_size", max_batch_size),
                            ("max_queue_size", max_queue_size)):
            if type(value) is not int or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        self._limits = limits or WriterLimits()
        self._inner = inner
        self._local = local()
        self._closed = False
        self._settings = BufferedEventStoreSettings(flush_interval_ms, max_batch_size, max_queue_size, block_on_full)
        self._writer = OrderedWriter(writer_factory, max_pending=max_queue_size, max_batch=max_batch_size,
                                     block_on_full=block_on_full, flush_interval_ms=flush_interval_ms, limits=self._limits)

    @property
    def deferred(self) -> bool:
        """Admission is not a commit receipt."""
        return True

    def supports_admitted_events(self, event_types: Sequence[str]) -> bool:
        """Require the durable backend to retain every requested event atomically."""
        return self._inner.supports_atomic_events(event_types)

    def persistence_fields(self) -> dict[str, object]:
        """Expose admission and confirmed prefix separately; never infer durability."""
        health = self.health()
        return {"persistence_state": "admitted", "stream_id": health.stream_id,
                "accepted_sequence": health.accepted_sequence, "committed_sequence": health.committed_sequence,
                "pending_groups": health.pending_groups, "pending_bytes": health.pending_bytes,
                "oldest_age_seconds": health.oldest_age_seconds, "writer_state": health.writer_state,
                "writer_reason": health.reason, "admission_wait_seconds": health.admission_wait_seconds,
                "barrier_wait_seconds": health.barrier_wait_seconds}

    def record_event(self, event_type: str, payload: Mapping[str, object]) -> None:
        """Freeze one operation now; admit it immediately unless building a group."""
        builder = getattr(self._local, "builder", None)
        if builder is None:
            with self.group():
                self.record_event(event_type, payload)
            return
        try:
            write = FrozenWrite.freeze(event_type, payload, max_bytes=self._limits.max_group_bytes - builder._size)
        except Exception:
            builder._failed = True
            raise
        builder._writes.append(write)
        builder._size += write.size_bytes

    def health(self) -> WriterHealth:
        """Inspect writer budgets and confirmed progress without waiting for persistence."""
        return self._writer.health()

    @contextmanager
    def group(self) -> Iterator[EvidenceGroupBuilder]:
        """Collect one deferred atomic group; nested scopes merge and poison on error.

        This is a synchronous producer-thread scope. Do not suspend it across
        asynchronous task switches or share its builder with another producer.
        """
        with self._group_scope(synchronous=False) as builder:
            yield builder

    @contextmanager
    def _group_scope(self, *, synchronous):
        existing = getattr(self._local, "builder", None)
        if existing is not None:
            if synchronous and not existing._synchronous:
                raise RuntimeError("Synchronous transaction cannot nest inside a deferred evidence group")
            try:
                yield existing
            except BaseException:
                existing._failed = True
                raise
            return
        builder = EvidenceGroupBuilder(_synchronous=synchronous, _reservation=self._writer.reserve())
        self._local.builder = builder
        try:
            yield builder
            if builder._failed:
                raise RuntimeError("Nested evidence group failed; outer group discarded")
            if builder._writes:
                builder.ticket = self._writer.submit(tuple(builder._writes), builder._reservation)
                builder._writes.clear()  # Transfer payload ownership before a synchronous receipt wait.
            if synchronous:
                self._writer.wait(builder.ticket or self._writer.capture())
        finally:
            builder._writes.clear()
            self._writer.release(builder._reservation)
            del self._local.builder

    def wait(self, ticket: GroupTicket, *, cancel: Event | None = None) -> CommitReceipt:
        """Confirm every group through the admitted ticket, including in-flight writes."""
        if getattr(self._local, "builder", None) is not None:
            raise RuntimeError("Cannot wait for persistence inside an unadmitted group")
        return self._writer.wait(ticket, cancel=cancel)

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

        Finish records retain their synchronous-store shape and follow start and
        research metadata operations in the same contiguous writer order.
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

    def flush(self, *, cancel: Event | None = None) -> CommitReceipt:
        """Capture admitted sequence and wait for its contiguous committed prefix."""
        return self.wait(self._writer.capture(), cancel=cancel)

    def close(self, *, cancel: Event | None = None) -> None:
        """Bound writer shutdown, then close reads; a failed drain may leave the writer finishing."""
        if getattr(self._local, "builder", None) is not None:
            raise RuntimeError("Cannot close inside an unadmitted group")
        try:
            self._writer.close(cancel=cancel)
        finally:
            if not self._closed:
                self._inner.close()
                self._closed = True

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Commit the complete outer scope before returning; exceptions admit nothing."""
        with self._group_scope(synchronous=True):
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

        Research metadata must be visible to subsequent comparison queries, so
        this operation joins the same ordered writer and waits for its receipt.
        """
        self._record_metadata("__upsert_experiment__", dict(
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

        Experiment-run rows participate in comparison queries. The write uses
        the same worker and waits for its receipt, including earlier groups.
        """
        self._record_metadata("__experiment_run_start__", dict(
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

        Completion metadata includes result summaries and artifact paths. The
        write uses the same worker and waits for a confirmed prefix receipt.
        """
        self._record_metadata("__experiment_run_finish__", dict(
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

    def _record_metadata(self, event_type: str, payload: Mapping[str, object]) -> None:
        """Use the same ordered writer for metadata; never mutate its connection here."""
        with self.transaction():
            self.record_event(event_type, payload)
