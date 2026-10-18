"""Single-owner ordered writer with admission tickets and contiguous commit barriers."""

from collections import deque
from contextvars import copy_context
from threading import Condition, Thread
from typing import Callable, Protocol
from uuid import uuid4

from trader.operational import operational_event
from .models import CommitReceipt, EvidenceGroup, FrozenWrite, GroupTicket


class GroupSink(Protocol):
    """Worker-owned durable group adapter; returning from commit confirms all groups."""

    def commit(self, groups: tuple[EvidenceGroup, ...]) -> None:
        """Commit atomically, preserving group and event order; raise on uncertainty."""
        ...

    def close(self) -> None:
        """Release resources on the owning worker thread."""
        ...


class OrderedWriter:
    """Serialize immutable groups and propagate terminal failures to producers/barriers.

    Count capacity includes in-flight groups. Advanced byte/age budgets and bounded
    shutdown qualification belong to the subsequent failure-policy tranche.
    """

    def __init__(self, factory: Callable[[str, str], GroupSink], *, max_pending: int,
                 max_batch: int, block_on_full: bool, flush_interval_ms: int):
        """Start one worker; its factory creates and its finally block closes the sink."""
        self.stream_id = uuid4().hex
        self._owner_id = uuid4().hex
        self._factory = factory
        self._capacity, self._batch_size, self._block = max_pending, max_batch, block_on_full
        self._interval = flush_interval_ms / 1000.0
        self._condition = Condition()
        self._pending: deque[EvidenceGroup] = deque()
        self._accepted = self._committed = 0
        self._sealed = False
        self._error: BaseException | None = None
        self._thread = Thread(target=copy_context().run, args=(self._run,), name="event-store-flush", daemon=True)
        self._thread.start()

    def _check(self):
        if self._error is not None:
            raise RuntimeError("Evidence writer failed; commitment is incomplete or unknown") from self._error

    def submit(self, writes: tuple[FrozenWrite, ...]) -> GroupTicket:
        """Admit a whole group; unsuccessful admission consumes no sequence number."""
        with self._condition:
            while True:
                self._check()
                if self._sealed:
                    raise RuntimeError("Evidence writer is closed to admission")
                if self._accepted - self._committed < self._capacity:
                    break
                if not self._block:
                    raise RuntimeError("Buffered event queue is full")
                self._condition.wait()
            sequence = self._accepted + 1
            group = EvidenceGroup(self.stream_id, sequence, writes)
            self._pending.append(group)
            self._accepted = sequence
            self._condition.notify_all()
            return GroupTicket(self.stream_id, sequence)

    def capture(self) -> GroupTicket:
        """Capture admitted progress atomically; future admission is outside this barrier."""
        with self._condition:
            self._check()
            return GroupTicket(self.stream_id, self._accepted)

    def wait(self, ticket: GroupTicket) -> CommitReceipt:
        """Wait for the contiguous prefix, including dequeued/in-flight groups."""
        with self._condition:
            if (ticket.stream_id != self.stream_id or type(ticket.sequence) is not int
                    or not 0 <= ticket.sequence <= self._accepted):
                raise ValueError("Commit barrier requires a ticket from this writer")
            while True:
                self._check()
                if self._committed >= ticket.sequence:
                    return CommitReceipt(self.stream_id, ticket.sequence)
                self._condition.wait()

    def close(self) -> None:
        """Seal admission and join the owning worker; never race connection teardown."""
        with self._condition:
            self._sealed = True
            self._condition.notify_all()
        self._thread.join()
        with self._condition:
            self._check()

    def _run(self):
        sink = None
        try:
            sink = self._factory(self.stream_id, self._owner_id)
            while True:
                with self._condition:
                    self._condition.wait_for(lambda: self._pending or self._sealed, timeout=self._interval)
                    if not self._pending:
                        if self._sealed:
                            return
                        continue
                    batch = tuple(self._pending.popleft() for _ in range(min(len(self._pending), self._batch_size)))
                try:
                    sink.commit(batch)
                except BaseException:
                    operational_event("storage.batch.failed", "Buffered event batch failed", level="ERROR",
                                      fields={"event_count": sum(len(group.writes) for group in batch)})
                    raise
                operational_event("storage.batch.completed", "Buffered event batch write scope completed", level="DEBUG",
                                  fields={"event_count": sum(len(group.writes) for group in batch)})
                with self._condition:
                    self._committed = batch[-1].sequence
                    self._condition.notify_all()
        except BaseException as exc:
            self._fail(exc)
        finally:
            if sink is not None:
                try:
                    sink.close()
                except BaseException as exc:
                    self._fail(exc)

    def _fail(self, error):
        with self._condition:
            self._error = self._error or error
            self._sealed = True
            self._condition.notify_all()
        operational_event("storage.worker.failed", "Buffered writer stopped after failure", level="ERROR")
