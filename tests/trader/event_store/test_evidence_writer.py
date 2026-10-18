"""Contracts for ordered producer groups and commit barriers.

Subject: Immutable admission, nested scope rollback, concurrency and connection ownership.
Level: In-process threaded integration with real facade/writer/codec.
Collaborators: Controlled transactional sink; no database or broker.
Guarantees: Whole groups, ordered prefixes, in-flight waits and surfaced writer failures.
Non-goals: PostgreSQL isolation/idempotency, byte/age budgets or replay speed qualification.
Cohesion: These scope/concurrency cases share one controlled sink and writer lifecycle; real SQL
transaction and retry guarantees live in the separate PostgreSQL module.
"""

from concurrent.futures import ThreadPoolExecutor, TimeoutError
from datetime import date, datetime, timezone
from decimal import Decimal
from threading import Event, get_ident
from uuid import uuid4

import pytest

from trader.event_store import BufferedEventStore, NoOpEventStore
from trader.event_store.evidence import FrozenWrite, GroupTicket


class _Sink:
    def __init__(self, *, blocked=False, fail=False):
        self.entered = Event()
        self.release = Event()
        if not blocked:
            self.release.set()
        self.groups = []
        self.fail = fail
        self.threads = []

    def commit(self, groups):
        self.threads.append(get_ident())
        self.entered.set()
        assert self.release.wait(5), "test did not release writer"
        if self.fail:
            raise ValueError("injected write failure")
        self.groups.extend(groups)

    def close(self):
        self.threads.append(get_ident())


@pytest.fixture
def buffered():
    """Always release and join owned workers even when an assertion fails."""
    opened = []

    def create(**kwargs):
        sink = _Sink(blocked=kwargs.pop("blocked", False), fail=kwargs.pop("fail", False))
        def factory(stream, owner):
            sink.threads.append(get_ident())
            return sink
        store = BufferedEventStore(NoOpEventStore(), writer_factory=factory, **kwargs)
        opened.append((store, sink))
        return store, sink
    yield create
    for store, sink in opened:
        sink.release.set()
        try:
            store.close()
        except RuntimeError:
            pass


def test_nested_values_detach_at_record_time_and_round_trip():
    """Typed dates, decimals, UUIDs and tuples survive without mutable caller references."""
    payload = {"nested": [{"x": 1}], "ts": datetime.now(timezone.utc), "day": date(2026, 1, 1),
               "decimal": Decimal("1.20"), "id": uuid4(), "tuple": (1, 2)}
    frozen = FrozenWrite.freeze("sample", payload)
    expected = frozen.thaw()
    payload["nested"][0]["x"] = 99
    assert frozen.thaw() == expected
    expected["nested"][0]["x"] = 100
    assert frozen.thaw()["nested"][0]["x"] == 1


@pytest.mark.parametrize("payload", [{1: "bad"}, {"x": object()}, {"x": float("nan")}])
def test_unstable_payload_is_rejected_before_admission(payload):
    """Unknown object representations and noncanonical values never enter evidence identity."""
    with pytest.raises((TypeError, ValueError)):
        FrozenWrite.freeze("sample", payload)


def test_nested_group_commits_in_order_once(buffered):
    """Nested producer scopes create one group with frozen call-time payloads."""
    store, sink = buffered()
    payload = {"nested": [1]}
    with store.group() as outer:
        store.record_event("first", payload)
        payload["nested"].append(2)
        with store.group() as inner:
            store.record_event("second", payload)
        assert inner.ticket is None
    receipt = store.wait(outer.ticket)
    assert receipt.sequence == 1
    assert len(sink.groups) == 1
    assert [write.thaw() for write in sink.groups[0].writes] == [{"nested": [1]}, {"nested": [1, 2]}]


def test_caught_nested_failure_poison_discards_outer_group(buffered):
    """Catching a nested exception cannot publish a partial outer transition."""
    store, sink = buffered()
    with pytest.raises(RuntimeError, match="discarded"):
        with store.group():
            store.record_event("first", {})
            try:
                with store.group():
                    store.record_event("second", {})
                    raise ValueError("bad leg")
            except ValueError:
                pass
    assert store.flush().sequence == 0 and not sink.groups


def test_transaction_waits_for_commit_and_rolls_back_on_body_error(buffered):
    """The former no-op transaction is synchronous and discards all failed-body writes."""
    store, sink = buffered()
    with store.transaction():
        store.record_event("first", {})
        with store.transaction():
            store.record_event("second", {})
    assert len(sink.groups) == 1 and store.flush().sequence == 1
    with pytest.raises(ValueError):
        with store.transaction():
            store.record_event("discard", {})
            raise ValueError("rollback")
    assert store.flush().sequence == 1


def test_empty_queue_in_flight_flush_and_close_wait(buffered):
    """Flush and close cannot return while the only admitted group is in flight."""
    store, sink = buffered(blocked=True)
    store.record_event("first", {})
    assert sink.entered.wait(2)
    with ThreadPoolExecutor(2) as pool:
        flush = pool.submit(store.flush)
        close = pool.submit(store.close)
        try:
            with pytest.raises(TimeoutError):
                flush.result(.05)
            with pytest.raises(TimeoutError):
                close.result(.05)
        finally:
            sink.release.set()
        assert flush.result(2).sequence == 1
        close.result(2)
    assert len(set(sink.threads)) == 1 and sink.threads[0] != get_ident()


def test_captured_barrier_does_not_require_later_admissions(buffered):
    """A receipt proves its captured prefix even when producers have admitted more work."""
    store, sink = buffered(blocked=True, max_batch_size=1)
    with store.group() as first:
        store.record_event("first", {})
    assert sink.entered.wait(2)
    with store.group():
        store.record_event("second", {})
    sink.release.set()
    assert store.wait(first.ticket).sequence == 1
    assert store.flush().sequence == 2
    assert [g.sequence for g in sink.groups] == [1, 2]


def test_concurrent_producers_and_flush_preserve_contiguous_prefix(buffered):
    """Concurrent admission assigns each group exactly one contiguous ordered identity."""
    store, sink = buffered()
    def produce(index):
        with store.group() as builder:
            store.record_event("first", {"index": index})
            store.record_event("second", {"index": index})
        return store.wait(builder.ticket).sequence
    with ThreadPoolExecutor(8) as pool:
        sequences = list(pool.map(produce, range(64)))
    assert sorted(sequences) == list(range(1, 65))
    assert [g.sequence for g in sink.groups] == list(range(1, 65))
    assert all(len(g.writes) == 2 for g in sink.groups)


def test_in_flight_group_counts_towards_capacity_without_sequence_gap(buffered):
    """A full writer rejects a whole group without consuming the next identity."""
    store, sink = buffered(blocked=True, max_queue_size=1, block_on_full=False)
    store.record_event("first", {})
    assert sink.entered.wait(2)
    with pytest.raises(RuntimeError, match="full"):
        store.record_event("blocked", {})
    sink.release.set()
    assert store.flush().sequence == 1
    store.record_event("second", {})
    assert store.flush().sequence == 2


def test_writer_failure_reaches_barriers_admission_and_close(buffered):
    """A terminal sink failure cannot become silent success or strand a blocked producer."""
    store, sink = buffered(blocked=True, fail=True, max_queue_size=1)
    store.record_event("first", {})
    assert sink.entered.wait(2)
    with ThreadPoolExecutor(1) as pool:
        producer = pool.submit(store.record_event, "second", {})
        sink.release.set()
        with pytest.raises(RuntimeError, match="writer failed"):
            producer.result(2)
    for operation in (store.flush, store.close):
        with pytest.raises(RuntimeError, match="writer failed"):
            operation()


def test_illegal_barriers_and_sync_inside_deferred_group_fail_early(buffered):
    """Cross-writer tickets and unadmitted scopes cannot falsely establish commitment."""
    store, _ = buffered()
    with pytest.raises(ValueError, match="ticket"):
        store.wait(GroupTicket("other", 0))
    with store.group():
        with pytest.raises(RuntimeError, match="unadmitted"):
            store.flush()
        with pytest.raises(RuntimeError, match="cannot nest"):
            with store.transaction():
                pass
    assert store.flush().sequence == 0


def test_caught_payload_error_discards_whole_group(buffered):
    """Invalid nested evidence cannot be silently omitted from an otherwise accepted group."""
    store, sink = buffered()
    with pytest.raises(RuntimeError, match="discarded"):
        with store.group():
            store.record_event("valid", {})
            with pytest.raises(TypeError):
                store.record_event("invalid", {"x": object()})
    assert store.flush().sequence == 0 and sink.groups == []


def test_flush_linearizes_before_a_later_blocked_group(monkeypatch):
    """Flush waits exactly for its captured prefix, not later concurrent admissions."""
    first_entered, first_release = Event(), Event()
    second_entered, second_release = Event(), Event()
    captured = Event()

    class SequencedSink:
        def commit(self, groups):
            entered, release = ((first_entered, first_release) if groups[0].sequence == 1
                                else (second_entered, second_release))
            entered.set()
            assert release.wait(5)

        def close(self):
            pass

    store = BufferedEventStore(NoOpEventStore(), writer_factory=lambda stream, owner: SequencedSink(),
                               max_batch_size=1)
    original_capture = store._writer.capture
    def capture():
        ticket = original_capture()
        captured.set()
        return ticket
    monkeypatch.setattr(store._writer, "capture", capture)
    try:
        store.record_event("first", {})
        assert first_entered.wait(2)
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(store.flush)
            try:
                assert captured.wait(2)
                store.record_event("second", {})
                first_release.set()
                assert second_entered.wait(2)
                assert future.result(2).sequence == 1
            finally:
                first_release.set()
                second_release.set()
    finally:
        first_release.set()
        second_release.set()
        store.close()


def test_factory_failure_prevents_even_an_empty_barrier():
    """A failed worker connection cannot establish persistence with a zero-work flush."""
    failed = Event()
    def factory(stream, owner):
        failed.set()
        raise ValueError("connection construction failed")
    store = BufferedEventStore(NoOpEventStore(), writer_factory=factory)
    assert failed.wait(2)
    # Join establishes that startup failure has been published, not merely started.
    store._writer._thread.join(2)
    with pytest.raises(RuntimeError, match="writer failed"):
        store.flush()
    with pytest.raises(RuntimeError, match="writer failed"):
        store.close()
