"""Bounded writer capacity, liveness and cancellation contracts.

Subject: Builder reservations, in-flight bytes/age, sticky deadlines and safe teardown.
Level: In-process threaded integration with real writer/codec/config and controlled sink.
Collaborators: Events, short monotonic deadlines and an allocation-counted draining sink.
Guarantees: No uncounted builder, oversized group, infinite producer wait or late success.
Non-goals: Database rollback/restart, broker authority or full replay performance.
Cohesion rationale: Capacity, liveness and drain cases share one writer lifecycle and
the same controlled sink; parameterized policies protect that single contract.
"""

from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import replace
from threading import Event, get_ident
from time import monotonic, sleep
import tracemalloc

import pytest

from trader.config import build_config
from trader.event_store import BufferedEventStore, NoOpEventStore
from trader.event_store.evidence import FrozenWrite, PersistenceFailure, WriterLimits
from trader.event_store.factory_config import resolve_event_store_factory_config


class _Sink:
    def __init__(self, *, blocked=False):
        self.entered, self.release, self.closed = Event(), Event(), Event()
        self.count = 0
        self.commit_thread = self.close_thread = None
        if not blocked:
            self.release.set()

    def commit(self, groups):
        self.commit_thread = get_ident()
        self.entered.set()
        assert self.release.wait(10)
        self.count += len(groups)

    def close(self):
        self.close_thread = get_ident()
        self.closed.set()


@pytest.fixture
def writer():
    """Release actual worker threads even when a caller deadline already expired."""
    opened = []
    def create(*, blocked=False, **kwargs):
        sink = _Sink(blocked=blocked)
        store = BufferedEventStore(NoOpEventStore(), writer_factory=lambda stream, owner: sink, **kwargs)
        opened.append((store, sink))
        return store, sink
    yield create
    for store, sink in opened:
        sink.release.set()
        try:
            store.close()
        except PersistenceFailure:
            pass
        store._writer._thread.join(3)
        assert not store._writer._thread.is_alive()


def _limits(**changes):
    return replace(WriterLimits(), max_bytes=512, max_group_bytes=128, max_batch_bytes=256, **changes)


def test_builder_reserves_capacity_before_encoding_and_releases_on_failure(writer):
    """Concurrent builders cannot accumulate unaccounted data while the queue is empty."""
    limits = WriterLimits(max_bytes=128, max_group_bytes=128, max_batch_bytes=128)
    store, _ = writer(limits=limits, block_on_full=False)
    with store.group():
        health = store.health()
        assert (health.reserved_groups, health.reserved_bytes, health.pending_bytes) == (1, 128, 0)
        with ThreadPoolExecutor(1) as pool:
            with pytest.raises(RuntimeError, match="full"):
                pool.submit(store.record_event, "other", {}).result(1)
    assert store.health().reserved_bytes == 0
    assert store.flush().sequence == 0


def test_in_flight_bytes_remain_counted_and_block_new_builder(writer):
    """Dequeuing does not free capacity; acknowledgment releases its exact encoded bytes."""
    limits = WriterLimits(max_bytes=200, max_group_bytes=128, max_batch_bytes=128)
    store, sink = writer(blocked=True, limits=limits, block_on_full=False)
    payload = {"value": "x" * 55}
    expected = FrozenWrite.freeze("sample", payload).size_bytes
    store.record_event("sample", payload)
    assert sink.entered.wait(1)
    assert store.health().pending_bytes == expected
    with pytest.raises(RuntimeError, match="full"):
        store.record_event("blocked", {})
    sink.release.set()
    store.flush()
    assert store.health().pending_bytes == 0
    store.record_event("next", {})
    assert store.flush().sequence == 2


def test_oversized_atomic_group_is_wholly_rejected_and_reservation_reusable(writer):
    """A multi-write group cannot evade its byte bound; no sequence or partial group survives."""
    store, sink = writer(limits=_limits())
    with pytest.raises(ValueError, match="max_group_bytes"):
        with store.group():
            store.record_event("a", {"value": "x" * 40})
            store.record_event("b", {"value": "x" * 40})
    assert store.flush().sequence == 0
    assert store.health().reserved_bytes == 0 and sink.count == 0
    store.record_event("ok", {})
    assert store.flush().sequence == 1


def test_oversized_encoding_does_not_copy_an_unbounded_payload():
    """A multi-megabyte caller string is rejected with bounded temporary encoder allocation."""
    payload = {"huge": "x" * 5_000_000}
    tracemalloc.start()
    try:
        with pytest.raises(ValueError, match="max_group_bytes"):
            FrozenWrite.freeze("sample", payload, max_bytes=1024)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 100_000


def test_age_gates_new_admission_then_recovers_without_dropping(writer):
    """A lagging healthy writer pauses admission until its old in-flight group commits."""
    store, sink = writer(blocked=True, limits=_limits(max_age_seconds=.03, stall_timeout_seconds=2),
                         block_on_full=False)
    store.record_event("a", {})
    assert sink.entered.wait(1)
    sleep(.05)
    with pytest.raises(RuntimeError, match="age budget"):
        store.record_event("b", {})
    assert store.health().reason is None
    sink.release.set()
    assert store.flush().sequence == 1
    store.record_event("c", {})
    assert store.flush().sequence == 2


def test_watchdog_detects_stall_without_another_producer_call(writer):
    """Uncommitted age triggers a sticky failure even with no enqueue, barrier or close."""
    store, sink = writer(blocked=True, limits=_limits(max_age_seconds=.02, stall_timeout_seconds=.08))
    store.record_event("a", {})
    assert sink.entered.wait(1)
    store._writer._watchdog.join(1)
    assert store.health().reason == "writer_stalled"
    with pytest.raises(PersistenceFailure, match="writer_stalled"):
        store.record_event("b", {})
    assert not sink.closed.is_set()
    sink.release.set()
    assert sink.closed.wait(1)
    assert store.health().committed_sequence == 1  # A late acknowledgment cannot restore health.
    with pytest.raises(PersistenceFailure):
        store.flush()


def test_admission_deadline_latches_failure_and_wakes_waiters(writer):
    """A full-count wait expires before the larger stall budget and consumes no sequence."""
    store, sink = writer(blocked=True, max_queue_size=1,
                         limits=_limits(max_age_seconds=.1, admission_timeout_seconds=.04, stall_timeout_seconds=2))
    store.record_event("a", {})
    assert sink.entered.wait(1)
    started = monotonic()
    with pytest.raises(PersistenceFailure, match="admission_timeout"):
        store.record_event("b", {})
    assert monotonic() - started < .5
    assert store.health().accepted_sequence == 1
    assert store.health().admission_wait_seconds >= .03


@pytest.mark.parametrize("cancelled", [False, True])
def test_failed_close_never_closes_an_in_flight_connection_from_caller(writer, cancelled):
    """Cancellation/deadline returns promptly; only the worker can later close its connection."""
    store, sink = writer(blocked=True,
                         limits=_limits(max_age_seconds=.1, stall_timeout_seconds=2, drain_timeout_seconds=.04))
    store.record_event("a", {})
    assert sink.entered.wait(1)
    cancel = Event()
    if cancelled:
        cancel.set()
    started = monotonic()
    reason = "drain_cancelled" if cancelled else "drain_timeout"
    with pytest.raises(PersistenceFailure, match=reason):
        store.close(cancel=cancel)
    assert monotonic() - started < .5 and not sink.closed.is_set()
    sink.release.set()
    assert sink.closed.wait(1)
    assert sink.commit_thread == sink.close_thread != get_ident()
    with pytest.raises(PersistenceFailure, match=reason):
        store.close()


def test_barrier_timeout_blocks_later_admission(writer):
    """A timed-out receipt cannot be converted into success by retrying enqueue or close."""
    store, sink = writer(blocked=True,
                         limits=_limits(max_age_seconds=.1, stall_timeout_seconds=2, drain_timeout_seconds=.04))
    store.record_event("a", {})
    assert sink.entered.wait(1)
    with pytest.raises(PersistenceFailure, match="drain_timeout"):
        store.flush()
    with pytest.raises(PersistenceFailure):
        store.record_event("b", {})


def test_stalled_startup_and_teardown_are_bounded():
    """The same deadline protects connection construction and worker resource closure."""
    for stage in ("startup", "close"):
        entered, release = Event(), Event()
        class Sink:
            def commit(self, groups):
                pass
            def close(self):
                if stage == "close":
                    entered.set()
                    assert release.wait(2)
        def factory(stream, owner):
            if stage == "startup":
                entered.set()
                assert release.wait(2)
            return Sink()
        store = BufferedEventStore(NoOpEventStore(), writer_factory=factory,
                                   limits=_limits(max_age_seconds=.02, stall_timeout_seconds=.1,
                                                  drain_timeout_seconds=.05))
        try:
            if stage == "startup":
                assert entered.wait(1)
                with pytest.raises(PersistenceFailure):
                    store.flush()
            else:
                store.flush()
                with pytest.raises(PersistenceFailure, match="drain_timeout"):
                    store.close()
                assert entered.is_set()
        finally:
            release.set()
            store._writer._thread.join(2)
            try:
                store.close()
            except PersistenceFailure:
                pass


@pytest.mark.parametrize("field,value", [("max_bytes", 0), ("max_group_bytes", 1.5),
                                         ("max_batch_bytes", True), ("max_age_seconds", float("nan")),
                                         ("stall_timeout_seconds", float("inf")), ("drain_timeout_seconds", -1),
                                         ("max_group_bytes", 99_000_000), ("max_age_seconds", 31)])
def test_invalid_limits_fail_at_configuration_boundary(field, value):
    """Invalid or inconsistent budgets cannot reach a live writer through YAML configuration."""
    with pytest.raises(ValueError):
        build_config({"database": {"buffering": {field: value}}})


def test_normalized_limits_reach_factory():
    """Environment-style numeric strings become the same validated factory policy."""
    config = build_config({"database": {"buffering": {"max_bytes": "10485760", "max_age_seconds": "2.5"}}})
    policy = resolve_event_store_factory_config(config).buffer.limits
    assert (policy.max_bytes, policy.max_age_seconds) == (10485760, 2.5)


def test_memory_soak_keeps_payloads_bounded_as_total_groups_grow(writer):
    """Ten times more completed groups do not accumulate a lifetime payload or receipt cache."""
    peaks = []
    limits = WriterLimits(max_bytes=65536, max_group_bytes=4096, max_batch_bytes=8192)
    for count in (500, 5000):
        tracemalloc.start()
        try:
            store, sink = writer(limits=limits, max_queue_size=16)
            for index in range(count):
                store.record_event("sample", {"index": index, "data": "x" * 300})
            store.flush()
            health = store.health()
            assert health.peak_accounted_bytes <= limits.max_bytes and health.peak_accounted_groups <= 16
            assert health.pending_bytes == health.reserved_bytes == 0 and sink.count == count
            store.close()
            peaks.append(tracemalloc.get_traced_memory()[1])
        finally:
            tracemalloc.stop()
    assert max(peaks) < 2_000_000
    assert peaks[1] < peaks[0] + 500_000
    import json
    import os
    from pathlib import Path
    output = os.environ.get("TRADER_WRITER_SOAK_OUTPUT")
    if output:
        Path(output).write_text(json.dumps({"groups": [500, 5000], "peak_traced_bytes": peaks,
            "max_bytes": limits.max_bytes, "max_group_bytes": limits.max_group_bytes,
            "max_queue_size": 16, "max_peak_bytes": 2_000_000, "max_growth_bytes": 500_000}, indent=2) + "\n")


def test_cancellation_wakes_an_already_waiting_drain(writer):
    """A shutdown signal during an active receipt wait seals admission and releases its caller."""
    store, sink = writer(blocked=True)
    store.record_event("sample", {})
    assert sink.entered.wait(1)
    cancel = Event()
    with ThreadPoolExecutor(1) as pool:
        waiting = pool.submit(store.flush, cancel=cancel)
        sleep(.02)
        assert not waiting.done()
        cancel.set()
        with pytest.raises(PersistenceFailure, match="drain_cancelled"):
            waiting.result(1)


def test_batch_byte_limit_never_splits_an_atomic_group():
    """A backlog is split between whole groups before its encoded batch budget is exceeded."""
    ready = Event()
    batches = []
    class Sink:
        def commit(self, groups):
            batches.append(groups)
        def close(self):
            pass
    def factory(stream, owner):
        assert ready.wait(2)
        return Sink()
    limits = WriterLimits(max_bytes=2048, max_group_bytes=128, max_batch_bytes=128)
    store = BufferedEventStore(NoOpEventStore(), writer_factory=factory, limits=limits)
    try:
        for index in range(6):
            with store.group():
                store.record_event("sample", {"index": index, "value": "x" * 10})
                store.record_event("second", {})
        ready.set()
        assert store.flush().sequence == 6
        assert len(batches) == 6
        assert all(len(batch[0].writes) == 2 for batch in batches)
        assert all(sum(write.size_bytes for group in batch for write in group.writes) <= 128 for batch in batches)
    finally:
        ready.set()
        store.close()


def test_health_wait_and_drain_logs_preserve_context_without_payloads(writer):
    """INFO backlog samples stay bounded; wait/drain records expose budgets without event contents."""
    from io import StringIO
    import json
    from trader_logging import LogConfig, RuntimeLogger
    from trader.operational import operational_logging

    output = StringIO()
    logger = RuntimeLogger("test.writer.health", LogConfig("DEBUG", "json"), stream=output)
    with operational_logging(logger, identities={"run_id": "observed-run"}):
        store, sink = writer(blocked=True, max_queue_size=1)
        store.record_event("sample", {"secret": "private-payload"})
        assert sink.entered.wait(1)
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(copy_context().run, store.record_event, "next", {})
            sleep(5.2)  # Exercise the real bounded INFO heartbeat, not a mocked clock.
            sink.release.set()
            pending.result(2)
        store.flush()
        store.close()
    rows = [json.loads(line) for line in output.getvalue().splitlines()]
    health = [row for row in rows if row["event"] == "storage.queue.health"]
    assert len(health) == 1 and health[0]["correlation"]["run_id"] == "observed-run"
    assert health[0]["fields"]["pending_groups"] == 1
    assert health[0]["fields"]["pending_bytes"] > 0
    assert health[0]["fields"]["oldest_age_seconds"] >= 5
    assert any(row["event"] == "storage.queue.wait" for row in rows)
    assert any(row["event"] == "storage.drain.completed" for row in rows)
    assert not any(row["level"] == "INFO" and row["event"] == "storage.batch.completed" for row in rows)
    assert "private-payload" not in output.getvalue()
    assert logger.failure_count == 0


def test_synchronous_builder_releases_payload_before_waiting_for_receipt(writer, monkeypatch):
    """A caller delayed after acknowledgment cannot keep committed payloads in its group builder."""
    store, _ = writer()
    acknowledged, release = Event(), Event()
    builders = []
    original = store._writer.wait
    def held_receipt(ticket, **kwargs):
        result = original(ticket, **kwargs)
        acknowledged.set()
        assert release.wait(2)
        return result
    monkeypatch.setattr(store._writer, "wait", held_receipt)
    def producer():
        with store.transaction():
            builders.append(store._local.builder)
            store.record_event("sample", {"data": "x" * 1000})
    try:
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(producer)
            try:
                assert acknowledged.wait(1)
                assert store.health().pending_bytes == 0
                assert builders[0]._writes == []
            finally:
                release.set()
            pending.result(1)
    finally:
        release.set()
