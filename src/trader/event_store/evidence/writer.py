"""Bounded single-owner writer with contiguous receipts and independent stall detection."""

from collections import deque
from contextvars import copy_context
from dataclasses import asdict, dataclass
from threading import Condition, Event, Thread
from time import monotonic
from typing import Callable, Protocol
from uuid import uuid4

from trader.operational import operational_event
from .models import CommitReceipt, EvidenceGroup, FrozenWrite, GroupTicket
from .policy import PersistenceFailure, WriterHealth, WriterLimits


class GroupSink(Protocol):
    """Worker-owned durable adapter; returning from commit confirms all groups."""

    def commit(self, groups: tuple[EvidenceGroup, ...]) -> None:
        """Commit atomically in order or raise on failure/uncertainty."""
        ...

    def close(self) -> None:
        """Release resources only on the owning worker thread."""
        ...


@dataclass(frozen=True)
class _Pending:
    group: EvidenceGroup
    size: int
    admitted_at: float


class OrderedWriter:
    """Bound builders, queued and in-flight groups; latch failure independently of producers.

    Python cannot forcibly stop a blocked thread. Deadline failure wakes callers
    while the owning worker retains its connection until it can close safely.
    A late commit may resolve evidence, but cannot clear the failed attempt.
    """

    def __init__(self, factory: Callable[[str, str], GroupSink], *, max_pending: int,
                 max_batch: int, block_on_full: bool, flush_interval_ms: int,
                 limits: WriterLimits):
        """Start one writer and one lightweight watchdog with inherited logging context."""
        self.stream_id, self._owner_id = uuid4().hex, uuid4().hex
        self.limits = limits
        self._factory = factory
        self._capacity, self._batch_size, self._block = max_pending, max_batch, block_on_full
        self._interval = min(flush_interval_ms / 1000.0, .1, limits.max_age_seconds / 2,
                             limits.stall_timeout_seconds / 4)
        self._condition = Condition()
        self._pending: deque[_Pending] = deque()
        self._inflight: tuple[_Pending, ...] = ()
        self._reservations: dict[int, float] = {}
        self._reservation_id = self._accepted = self._committed = self._bytes = 0
        self._peak_bytes = self._peak_groups = 0
        self._drain_through = 0
        self._admission_wait = self._barrier_wait = 0.0
        self._sealed = self._ready = False
        self._error: PersistenceFailure | None = None
        self._started = monotonic()
        self._stopped = Event()
        self._thread = Thread(target=copy_context().run, args=(self._run,), name="event-store-flush", daemon=True)
        self._watchdog = Thread(target=copy_context().run, args=(self._watch,), name="event-store-health", daemon=True)
        self._thread.start()
        self._watchdog.start()

    def _check(self):
        if self._error is not None:
            # Do not retain a producer traceback (and its payloads) on the writer.
            raise PersistenceFailure(self._error.reason)

    def _oldest(self, now):
        item = self._inflight[0] if self._inflight else (self._pending[0] if self._pending else None)
        return now - item.admitted_at if item is not None else 0.0

    def _accounted_bytes(self):
        return self._bytes + len(self._reservations) * self.limits.max_group_bytes

    def _accounted_groups(self):
        return self._accepted - self._committed + len(self._reservations)

    def health(self) -> WriterHealth:
        """Return bounded queue/age facts even after failure or an unsuccessful close."""
        with self._condition:
            return WriterHealth(self.stream_id, self._accepted - self._committed, self._bytes,
                                len(self._reservations), len(self._reservations) * self.limits.max_group_bytes,
                                self._oldest(monotonic()), self._accepted, self._committed,
                                "failed" if self._error else ("closed" if self._stopped.is_set() else
                                "draining" if self._sealed else "ready" if self._ready else "starting"),
                                self._error.reason if self._error else None, self._admission_wait,
                                self._barrier_wait, self._peak_bytes, self._peak_groups)

    def _observe(self, event, message, *, level="DEBUG", **fields):
        facts = asdict(self.health())
        operational_event(event, message, level=level, fields={**facts, **fields})

    def reserve(self) -> int:
        """Reserve one maximum-sized builder before encoding; block or reject without dropping."""
        started = monotonic()
        waited = False
        with self._condition:
            while True:
                self._check()
                if self._sealed:
                    raise RuntimeError("Evidence writer is closed to admission")
                now = monotonic()
                if (self._accounted_groups() < self._capacity
                        and self._accounted_bytes() + self.limits.max_group_bytes <= self.limits.max_bytes
                        and self._oldest(now) < self.limits.max_age_seconds):
                    break
                if not self._block:
                    raise RuntimeError("Buffered event queue is full or exceeds its age budget")
                waited = True
                if now - started >= self.limits.admission_timeout_seconds:
                    self._fail("admission_timeout")
                    self._check()
                waiting_at = monotonic()
                try:
                    self._condition.wait(min(self._interval, self.limits.admission_timeout_seconds - (now - started)))
                finally:
                    self._admission_wait += monotonic() - waiting_at
            self._reservation_id += 1
            reservation = self._reservation_id
            self._reservations[reservation] = monotonic()
            self._peak_bytes = max(self._peak_bytes, self._accounted_bytes())
            self._peak_groups = max(self._peak_groups, self._accounted_groups())
            if waited:
                elapsed = monotonic() - started
                self._observe("storage.queue.wait", "Evidence admission resumed after backpressure", wait_seconds=elapsed)
            return reservation

    def release(self, reservation: int) -> None:
        """Release an empty, failed or already-admitted builder idempotently."""
        with self._condition:
            self._reservations.pop(reservation, None)
            self._condition.notify_all()

    def submit(self, writes: tuple[FrozenWrite, ...], reservation: int) -> GroupTicket:
        """Convert a builder reservation to actual retained bytes and assign a sequence."""
        with self._condition:
            self._check()
            if self._sealed:
                raise RuntimeError("Evidence writer is closed to admission")
            if reservation not in self._reservations:
                raise ValueError("Evidence admission requires an active builder reservation")
            size = sum(write.size_bytes for write in writes)
            if size > self.limits.max_group_bytes:
                raise ValueError("Atomic evidence group exceeds max_group_bytes")
            # An already-reserved builder is admitted even if age gating began while
            # it was encoding. New builders are blocked; the hard watchdog still applies.
            group = EvidenceGroup(self.stream_id, self._accepted + 1, writes)
            self._pending.append(_Pending(group, size, monotonic()))
            self._bytes += size
            self._accepted = group.sequence
            del self._reservations[reservation]
            self._condition.notify_all()
            return GroupTicket(self.stream_id, group.sequence)

    def capture(self) -> GroupTicket:
        """Capture admitted progress; future builders/admission are outside this barrier."""
        with self._condition:
            self._check()
            return GroupTicket(self.stream_id, self._accepted)

    def wait(self, ticket: GroupTicket, *, cancel: Event | None = None) -> CommitReceipt:
        """Confirm the prefix or fail on cancellation, deadline or terminal writer error."""
        started = monotonic()
        with self._condition:
            if (ticket.stream_id != self.stream_id or type(ticket.sequence) is not int
                    or not 0 <= ticket.sequence <= self._accepted):
                raise ValueError("Commit barrier requires a ticket from this writer")
            self._drain_through = max(self._drain_through, ticket.sequence)
            self._condition.notify_all()
            try:
                while True:
                    self._check()
                    if cancel is not None and cancel.is_set():
                        self._fail("drain_cancelled")
                        self._check()
                    if self._ready and self._committed >= ticket.sequence:
                        return CommitReceipt(self.stream_id, ticket.sequence)
                    remaining = self.limits.drain_timeout_seconds - (monotonic() - started)
                    if remaining <= 0:
                        self._fail("drain_timeout")
                        self._check()
                    self._condition.wait(min(self._interval, remaining))
            finally:
                self._barrier_wait += monotonic() - started

    def close(self, *, cancel: Event | None = None) -> None:
        """Seal and join within one deadline; cancellation/timeout never closes a live writer's connection."""
        started = monotonic()
        with self._condition:
            self._sealed = True
            self._condition.notify_all()
        while not self._stopped.is_set():
            with self._condition:
                self._check()
                if cancel is not None and cancel.is_set():
                    self._fail("drain_cancelled")
                    self._check()
                remaining = self.limits.drain_timeout_seconds - (monotonic() - started)
                if remaining <= 0:
                    self._fail("drain_timeout")
                    self._check()
            self._stopped.wait(min(self._interval, remaining))
        self._thread.join()
        with self._condition:
            self._check()
        self._observe("storage.drain.completed", "Evidence writer drained and closed", level="INFO",
                      drain_seconds=monotonic() - started)

    def _take_batch(self):
        batch, size = [], 0
        while self._pending and len(batch) < self._batch_size:
            item = self._pending[0]
            if batch and size + item.size > self.limits.max_batch_bytes:
                break
            batch.append(self._pending.popleft())
            size += item.size
        return tuple(batch)

    def _coalescing_wait(self) -> float:
        """Bound optional batching by oldest admission; full budgets/barriers never wait."""
        if (not self.limits.batch_delay_seconds or self._sealed or self._drain_through > self._committed
                or self._accounted_groups() >= self._capacity
                or self._accounted_bytes() + self.limits.max_group_bytes > self.limits.max_bytes):
            return 0.0
        remaining = self._pending[0].admitted_at + self.limits.batch_delay_seconds - monotonic()
        if remaining <= 0:
            return 0.0
        size = 0
        for count, item in enumerate(self._pending, 1):
            size += item.size
            if count >= self._batch_size or size >= self.limits.max_batch_bytes:
                return 0.0
        return min(remaining, self._interval)

    def _run(self):
        sink = None
        try:
            sink = self._factory(self.stream_id, self._owner_id)
            with self._condition:
                self._ready = True
                self._condition.notify_all()
            while True:
                with self._condition:
                    self._condition.wait_for(lambda: self._pending or self._sealed, timeout=self._interval)
                    if self._error:
                        return
                    if not self._pending:
                        if self._sealed:
                            return
                        continue
                    while not self._error and (delay := self._coalescing_wait()) > 0:
                        self._condition.wait(delay)
                    if self._error:
                        return
                    batch = self._inflight = self._take_batch()
                try:
                    sink.commit(tuple(item.group for item in batch))
                except BaseException as exc:
                    code = getattr(exc, "sqlstate", None)
                    if not isinstance(code, str) or len(code) != 5 or not code.isascii() or not code.isalnum():
                        code = None
                    self._observe("storage.batch.failed", "Buffered event batch failed", level="ERROR",
                                  event_count=sum(len(item.group.writes) for item in batch), code=code)
                    raise
                with self._condition:
                    self._committed = batch[-1].group.sequence
                    self._bytes -= sum(item.size for item in batch)
                    self._inflight = ()
                    self._condition.notify_all()
                self._observe("storage.batch.completed", "Buffered event batch write scope completed",
                              event_count=sum(len(item.group.writes) for item in batch))
                del batch  # Do not retain an acknowledged payload during an idle wait.
        except BaseException:
            self._fail("writer_error")
        finally:
            if sink is not None:
                try:
                    sink.close()
                except BaseException:
                    self._fail("writer_close_error")
            self._stopped.set()
            with self._condition:
                self._condition.notify_all()

    def _watch(self):
        next_observation = monotonic() + 5.0
        while not self._stopped.wait(self._interval):
            with self._condition:
                if self._error:
                    return
                now = monotonic()
                builder_age = now - min(self._reservations.values()) if self._reservations else 0
                if ((not self._ready and now - self._started >= self.limits.stall_timeout_seconds)
                        or max(self._oldest(now), builder_age) >= self.limits.stall_timeout_seconds):
                    self._fail("writer_stalled")
                    return
                if now >= next_observation:
                    if self._pending or self._inflight or self._reservations:
                        self._observe("storage.queue.health", "Evidence writer backlog observation", level="INFO")
                    next_observation = now + 5.0

    def _fail(self, reason):
        with self._condition:
            if self._error is not None:
                return
            self._error = PersistenceFailure(reason)
            self._sealed = True
            self._condition.notify_all()
        self._observe("storage.worker.failed", "Buffered writer failed; admission stopped", level="ERROR")
