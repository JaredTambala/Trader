"""Contracts for bounded optional evidence batching latency.

Subject: Oldest-admission coalescing deadline, capacity triggers and receipt/shutdown urgency.
Level: Threaded integration with the actual writer and a recording sink.
Collaborators: Real config normalization, monotonic clock and events; no PostgreSQL.
Guarantees: Sparse work finishes without a full batch; explicit barriers and full capacity bypass delay.
Non-goals: Database throughput, SQL rollback or research release qualification.
"""

from dataclasses import replace
from time import monotonic, sleep

import pytest

from trader.config import build_config
from trader.event_store.evidence import WriterLimits
from trader.event_store.factory_config import resolve_event_store_factory_config
from tests.trader.event_store.test_evidence_writer import buffered as buffered


def test_sparse_group_commits_at_oldest_admission_deadline(buffered):
    """One group reaches the sink without another arrival or explicit flush."""
    store, sink = buffered(limits=replace(WriterLimits(), batch_delay_seconds=.08))
    started = monotonic()
    store.record_event("sample", {})
    assert not sink.entered.wait(.02)
    assert sink.entered.wait(.5)
    assert .06 <= monotonic() - started < .55


@pytest.mark.parametrize("operation", ["flush", "close", "transaction"])
def test_explicit_receipt_or_shutdown_bypasses_coalescing(buffered, operation):
    """A user asking for durable completion does not pay the optional three-second batching window."""
    store, sink = buffered(limits=replace(WriterLimits(), batch_delay_seconds=3))
    started = monotonic()
    if operation == "transaction":
        with store.transaction():
            store.record_event("sample", {})
    else:
        store.record_event("sample", {})
        getattr(store, operation)()
    assert sink.entered.is_set()
    assert monotonic() - started < .5


@pytest.mark.parametrize("trigger", ["batch_count", "queue_count", "batch_bytes", "queue_bytes"])
def test_full_capacity_dispatches_without_optional_delay(buffered, trigger):
    """Count or byte pressure dispatches whole groups immediately instead of needlessly blocking a producer."""
    settings = {"limits": replace(WriterLimits(), batch_delay_seconds=3)}
    if trigger == "batch_count":
        settings["max_batch_size"] = 2
    elif trigger == "queue_count":
        settings["max_queue_size"] = 2
    else:
        settings["limits"] = WriterLimits(batch_delay_seconds=3, max_group_bytes=100,
                                           max_batch_bytes=100 if trigger == "batch_bytes" else 200,
                                           max_bytes=200 if trigger == "queue_bytes" else 1024)
    store, sink = buffered(**settings)
    store.record_event("sample", {"data": "x" * 25})
    store.record_event("sample", {"data": "x" * 25})
    assert sink.entered.wait(.5)
    store.flush()
    assert len(sink.groups) == 2


def test_later_arrival_does_not_extend_oldest_group_deadline(buffered):
    """Continuing arrivals cannot keep a sparse backlog waiting for a fresh window forever."""
    store, sink = buffered(limits=replace(WriterLimits(), batch_delay_seconds=.2))
    started = monotonic()
    store.record_event("sample", {})
    sleep(.13)
    store.record_event("sample", {})
    assert sink.entered.wait(.15)
    assert monotonic() - started < .3
    store.flush()
    assert len(sink.groups) == 2


@pytest.mark.parametrize("delay", [-1, float("nan"), float("inf"), True, 5])
def test_invalid_delay_fails_at_config_boundary(delay):
    """A negative/nonfinite delay or window reaching the admission age limit never reaches a worker."""
    with pytest.raises(ValueError):
        build_config({"database": {"buffering": {"batch_delay_seconds": delay}}})


def test_zero_and_numeric_text_delay_reach_the_same_factory_policy():
    """Defaults add no artificial delay; configured text is normalized into the worker's policy."""
    assert WriterLimits().batch_delay_seconds == 0
    config = build_config({"database": {"buffering": {"batch_delay_seconds": "0.002"}}})
    assert resolve_event_store_factory_config(config).buffer.limits.batch_delay_seconds == .002
