"""Compute cleanup gates for persisted terminal lifecycle evidence.

Subject: Coordinator teardown failures at standalone, service and replay boundaries.
Level: In-process integration.
Collaborators: Actual lifecycle owners and DuckDB; injected final cleanup failure.
Guarantees: Cleanup failures cannot leave successful terminal session/cycle evidence.
Non-goals: External broker cancellation, PostgreSQL durability or performance.
"""

from dataclasses import replace

import pytest
from tests.support.duckdb_store import DuckDBEventStore

from trader.cycle import CycleCoordinator
from trader.event_store import NoOpEventStore
from trader.runtime.service import TraderService
from trader_standard.risk import NoOpRiskManager
from trader_standard.strategies.noop import NoOpStrategy
from tests.trader.cycle.test_gathered_admission import execute, order
from tests.trader.runtime.test_trader_service import _config


class FailedClose(CycleCoordinator):
    """Close real resources, then surface a failed cleanup acknowledgement."""

    def close(self):
        super().close()
        raise RuntimeError('cleanup failed')


def test_standalone_cleanup_failure_records_failed_cycle(store, monkeypatch):
    """Owned coordinator close must succeed before standalone cycle completion is recorded."""
    monkeypatch.setattr('trader.cycle.core.CycleCoordinator', FailedClose)
    with pytest.raises(RuntimeError, match='cleanup failed'):
        execute(store, [order('first')])
    assert store.connection().execute("SELECT status FROM run_events WHERE status != 'started'").fetchall() == [('failed',)]


def test_service_cleanup_failure_records_failed_session(monkeypatch):
    """Service finalization marks failure even when all scheduled cycles returned normally."""
    class Store(NoOpEventStore):
        finishes = []
        def record_run_session_finish(self, **kwargs):
            self.finishes.append(kwargs['status'])
    monkeypatch.setattr('trader.runtime.service.CycleCoordinator', FailedClose)
    monkeypatch.setattr('trader.runtime.service.run_cycle', lambda **kwargs: None)
    events = Store()
    service = TraderService(replace(_config(), mode='once'), event_store=events,
                            strategy=NoOpStrategy(), risk_manager=NoOpRiskManager())
    with pytest.raises(RuntimeError, match='cleanup failed'):
        service.run()
    assert events.finishes == ['failed']


def test_replay_cleanup_failure_cannot_publish_success(store, monkeypatch):
    """Replay closes compute before committed completion and canonical run success."""
    from examples.funded_admission import run_funded_example
    from tests.trader.backtest.test_recorded_open_execution import open_capture
    monkeypatch.setattr('trader.backtest.core.CycleCoordinator', FailedClose)
    with pytest.raises(RuntimeError, match='cleanup failed'):
        run_funded_example(store, open_capture())
    assert store.connection().execute("SELECT status FROM runs").fetchall() == [('failed',)]


@pytest.fixture
def store(tmp_path):
    """Own a disposable SQL evidence store for one cleanup contract."""
    value = DuckDBEventStore(str(tmp_path / "coordinator.duckdb"))
    yield value
    value.close()
