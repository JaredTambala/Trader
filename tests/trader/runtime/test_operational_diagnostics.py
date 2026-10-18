"""Operational diagnostics at imperative platform boundaries.

Subject: provider failures, thread correlation, storage outcomes and sink isolation.
Level: unit/in-process integration. Collaborators: real runtime adapters and logger,
recording/failing storage and provider doubles. No network or broker mutation.
Guarantees: useful failures remain visible without raw provider text or changed control results.
Non-goals: live orders, database schema qualification or scientific outcomes.
"""

from contextlib import contextmanager
from io import StringIO
import json
from threading import Event
from dataclasses import replace

import pytest
from trader_logging import LogConfig, RuntimeLogger, capture_context
from trader.operational import operational_logging
from trader.runtime.notifications import notify_market_data
from trader.event_store.postgres import PostgresEventStore
from trader.event_store import NoOpEventStore
from trader.runtime.service import TraderService
from trader.runtime.metrics import MetricsWorker
from trader_standard.risk import NoOpRiskManager
from trader_standard.strategies.noop import NoOpStrategy
from tests.trader.runtime.test_trader_service import _config, CycleRecorder


@pytest.fixture
def diagnostics():
    """Provide one scoped JSON sink with a public operation identity."""
    output = StringIO()
    logger = RuntimeLogger(
        "test.operations", LogConfig(level="DEBUG", format="json"), stream=output
    )
    with operational_logging(logger, identities={"operation_id": "operation-test"}):
        yield output, logger


def test_notification_failure_excludes_provider_prose(diagnostics):
    """A failing Postgres notification keeps its false result without leaking payloads."""

    class Connection:
        notifies = True

        def execute(self, *args):
            raise RuntimeError("private-password-and-provider-response")

    class Store:
        def connection(self):
            return Connection()

    assert (
        notify_market_data(Store(), {"source": "private-notification-payload"}) is False
    )
    output, logger = diagnostics
    assert "market_data_notify_failed" in output.getvalue()
    assert "private-" not in output.getvalue()
    assert logger.failure_count == 0


@pytest.mark.parametrize("failed", [False, True])
def test_transaction_reports_exit_without_claiming_nested_commit(diagnostics, failed):
    """A scope completion follows successful exit; failed commits never report completion."""

    class Connection:
        @contextmanager
        def transaction(self):
            yield
            if failed:
                raise RuntimeError("private-connection-error")

    store = PostgresEventStore.__new__(PostgresEventStore)
    store._connection = Connection()
    if failed:
        with pytest.raises(RuntimeError):
            with store.transaction():
                assert not diagnostics[0].getvalue()
    else:
        with store.transaction():
            assert not diagnostics[0].getvalue()
    rows = [json.loads(line) for line in diagnostics[0].getvalue().splitlines()]
    assert [r["event"] for r in rows] == [
        "storage.transaction.failed" if failed else "storage.transaction.completed"
    ]
    assert "private-connection-error" not in diagnostics[0].getvalue()


def test_service_scope_preserves_dispatch_and_restores_identity(
    diagnostics, monkeypatch
):
    """The actual service keeps its cycle count and correlates lifecycle observations."""
    recorder = CycleRecorder()
    monkeypatch.setattr("trader.runtime.service.run_cycle", recorder)
    monkeypatch.setattr(
        "trader.runtime.service.build_runtime_broker", lambda *a: object()
    )
    service = TraderService(
        replace(_config(), mode="once"),
        event_store=NoOpEventStore(),
        strategy=NoOpStrategy(),
        risk_manager=NoOpRiskManager(),
    )
    service.run()
    assert recorder.calls == 1
    rows = [json.loads(line) for line in diagnostics[0].getvalue().splitlines()]
    assert all(r["correlation"].get("run_id") for r in rows)
    assert capture_context() == {"operation_id": "operation-test"}
    assert diagnostics[1].failure_count == 0


def test_metrics_thread_carries_parent_identity(diagnostics):
    """A real metrics thread observes the parent run without losing shutdown behavior."""
    worker = MetricsWorker(NoOpEventStore(), [], "stocks", run_id="metrics-run")
    worker.stop()
    finished = Event()
    original_run = worker.run

    def run_and_signal():
        try:
            original_run()
        finally:
            finished.set()

    worker.run = run_and_signal
    worker.start()
    assert finished.wait(5)
    rows = [json.loads(line) for line in diagnostics[0].getvalue().splitlines()]
    assert len(rows) == 2
    assert all(r["correlation"]["run_id"] == "metrics-run" for r in rows)
    assert all(r["correlation"]["operation_id"] == "operation-test" for r in rows)


def test_metrics_progress_budget_does_not_reduce_persistence(monkeypatch):
    """A rapid sampler keeps every persisted sample while bounding INFO observations."""
    from datetime import datetime, timezone
    from types import SimpleNamespace

    output = StringIO()
    logger = RuntimeLogger("test.metrics", LogConfig("INFO", "json"), stream=output)
    persisted = []
    with operational_logging(logger):
        worker = MetricsWorker(NoOpEventStore(), [], "stocks", persist_snapshots=True)
        sample = SimpleNamespace(
            ts=datetime.now(timezone.utc),
            equity=10,
            cash=10,
            net_exposure=0,
            gross_exposure=0,
            return_since_start=0,
            drawdown=0,
        )
        calls = 0

        def take_sample():
            nonlocal calls
            calls += 1
            if calls == 100:
                worker.stop()
            return sample

        worker._sample = take_sample
        worker._persist = persisted.append
        monkeypatch.setattr("trader.runtime.metrics.time.sleep", lambda _: None)
        monkeypatch.setattr("trader.runtime.metrics.time.monotonic", lambda: 1.0)
        worker.run()
    rows = [json.loads(line) for line in output.getvalue().splitlines()]
    assert len(persisted) == 100
    assert len(rows) == 2
    assert rows[-1]["fields"]["suppressed_samples"] == 100


def test_common_configuration_replaces_old_environment(monkeypatch):
    """YAML wins over shared environment; the obsolete setting grants no precedence."""
    from trader.config import resolve_log_level

    monkeypatch.setenv("LOG_LEVEL", "ERROR")
    monkeypatch.setenv("TRADER_LOG_LEVEL", "DEBUG")
    assert resolve_log_level({}) == "DEBUG"
    assert resolve_log_level({"logging": {"level": "WARNING"}}) == "WARNING"
    with pytest.raises(ValueError):
        resolve_log_level({"logging": {"level": "invalid"}})


def test_buffered_worker_failure_is_safe_and_still_stops(diagnostics):
    """A real failed writer stops without raw provider prose or false completion."""
    from trader.event_store.buffered import BufferedEventStore

    class FailingSink:
        def commit(self, groups):
            raise RuntimeError("private-buffer-provider-response")

        def close(self):
            pass

    buffered = BufferedEventStore(NoOpEventStore(), writer_factory=lambda stream, owner: FailingSink(),
                                  flush_interval_ms=10)
    buffered.record_event("test", {"payload": "private-buffer-payload"})
    buffered._writer._thread.join(timeout=5)
    assert not buffered._writer._thread.is_alive()
    rows = [json.loads(line) for line in diagnostics[0].getvalue().splitlines()]
    assert [row["event"] for row in rows] == [
        "storage.batch.failed",
        "storage.worker.failed",
    ]
    assert "private-buffer" not in diagnostics[0].getvalue()
    assert diagnostics[1].failure_count == 0
    with pytest.raises(RuntimeError, match="Evidence writer failed"):
        buffered.close()
