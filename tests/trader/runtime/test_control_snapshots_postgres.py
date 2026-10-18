"""Actual PostgreSQL control refresh, outage, sessions and replay query boundaries.

Subject: Independent control authority throughout real cycles and service ownership.
Level: Guarded PostgreSQL integration with background refresh and recording broker.
Collaborators: Real SQL store, separate read-only readers, actual cycle and runner.
Guarantees: Global committed halt reaches all sessions without notifications; failure blocks.
Non-goals: Real Alpaca calls, hard realtime guarantees, distributed atomic submission.
"""

from dataclasses import replace
import time

import psycopg
import pytest

from tests.cross_package.qualification.hot_path_workloads import TimedConnection
from tests.trader.cycle.test_control_admission import Proposals, RecordingBroker, run_case
from tests.trader.backtest.test_risk_history_replay import _AfterFirstFill, _run
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store
from tests.trader.runtime.test_trader_service import _config
from trader.backtest import RecordedOpenPolicy
from trader.control import ControlState, ControlRefresher, PostgresControlReader
from trader.runtime.service import TraderService
from trader.runtime.status import set_halt_state
from trader_standard.risk import NoOpRiskManager
from trader_standard.strategies.noop import NoOpStrategy


pytestmark = pytest.mark.postgres


def wait_until(predicate):
    """Bound real worker scheduling waits without treating elapsed time as success."""
    deadline = time.monotonic() + 3
    while not predicate():
        assert time.monotonic() < deadline, 'control refresh did not converge'
        time.sleep(.01)


class CountHaltQueries(TimedConnection):
    """Observe both connection/cursor SQL without changing result reads."""

    def measure(self, operation, query, *args, **kwargs):
        text = query if isinstance(query, str) else query.as_string(self.raw)
        if 'SELECT' in text.upper() and 'config_kv' in text and 'halt' in text:
            self.counts['halt_queries'] += 1
        return super().measure(operation, query, *args, **kwargs)


@pytest.mark.parametrize('scope', ['per_symbol', 'universe_snapshot'])
@pytest.mark.parametrize('delayed', [False, True])
def test_backtests_ignore_global_halt_and_never_select_control(action_store, scope, delayed):
    """Both scopes and fill policies use local authority despite a halted paper scope."""
    store, _ = action_store
    set_halt_state(store, halted=True, reason='paper maintenance')
    counted = CountHaltQueries(store.connection())
    store._connection = counted
    result = _run(store, _AfterFirstFill(), scope=scope,
                  policy=RecordedOpenPolicy('full_minute_delay') if delayed else None)
    assert result.failed_runs == 0 and result.positions[0].qty == 1
    assert counted.counts['halt_queries'] == 0
    assert counted.counts['risk_history_reads'] == 0


def test_multiple_sessions_refresh_without_notifications_and_recover_after_outage(action_store):
    """Periodic authoritative reads cover missed hints and cannot use a failed connection to clear halt."""
    store, _ = action_store
    states = [ControlState(max_age_seconds=.5) for _ in range(2)]
    readers = [PostgresControlReader(store.connection()) for _ in states]
    refreshers = [ControlRefresher(s, r, interval_seconds=.02) for s, r in zip(states, readers)]
    try:
        for refresher in refreshers:
            refresher.start()
        assert all(s.snapshot().reason is None for s in states)
        assert all(r._connection.execute('SHOW default_transaction_read_only').fetchone()[0] == 'on' for r in readers)
        assert len({r._connection.info.backend_pid for r in readers} | {store.connection().info.backend_pid}) == 3
        set_halt_state(store, halted=True, reason='operator halt')
        wait_until(lambda: all(s.snapshot().reason == 'global_halt' for s in states))
        # Remove authority in the owned test schema; this models a real failed SQL
        # read, not a fake returning false. Periodic recovery needs no notification.
        store.connection().execute('ALTER TABLE config_kv RENAME TO unavailable_control')
        wait_until(lambda: all(s.snapshot().reason == 'control_unavailable' for s in states))
        assert all(s.snapshot().halted for s in states)
        store.connection().execute('ALTER TABLE unavailable_control RENAME TO config_kv')
        wait_until(lambda: all(s.snapshot().reason == 'global_halt' for s in states))
        set_halt_state(store, halted=False, reason='operator cleared after inspection')
        wait_until(lambda: all(s.snapshot().reason is None for s in states))
    finally:
        for refresher in refreshers:
            refresher.close()
    assert all(r._connection is None for r in readers)
    assert all(s.snapshot().reason == 'control_unavailable' for s in states)


def test_halt_committed_during_actual_strategy_prevents_submission(action_store):
    """Independent refresh observes a committed halt while the execution thread is busy."""
    store, dsn = action_store
    state = ControlState(max_age_seconds=1)
    refresher = ControlRefresher(state, PostgresControlReader(store.connection()), interval_seconds=.02)
    def halt_during_strategy():
        with psycopg.connect(dsn, autocommit=True) as operator:
            operator.execute("INSERT INTO config_kv(key,value) VALUES ('halt','true') ON CONFLICT (key) DO UPDATE SET value='true'")
        wait_until(lambda: state.snapshot().reason == 'global_halt')
    broker = RecordingBroker()
    try:
        refresher.start()
        result = run_case(store, state, Proposals(halt_during_strategy), broker)
        assert result.status == 'success' and not broker.orders
        assert store.connection().execute("SELECT COUNT(*) FROM order_events WHERE rejection_reason='global_halt'").fetchone()[0] == 2
    finally:
        refresher.close()


def test_service_owns_one_refresh_lifecycle_and_supplies_control_to_cycles(action_store, monkeypatch):
    """The actual service supplies initialized authority and closes its separate reader on exit."""
    store, _ = action_store
    observed = []
    def cycle(**kwargs):
        observed.append(kwargs['control'].snapshot())
    monkeypatch.setattr('trader.runtime.service.run_cycle', cycle)
    service = TraderService(replace(_config(), mode='once'), event_store=store,
                            strategy=NoOpStrategy(), risk_manager=NoOpRiskManager())
    service.run()
    assert len(observed) == 1 and observed[0].reason is None
    assert service._control.snapshot().reason == 'control_unavailable'
    assert not service._control_refresher._thread.is_alive()


def test_terminated_control_connection_fails_closed_before_reconnect(action_store):
    """A real lost PostgreSQL session cannot turn the last unhalted value into authority."""
    store, _ = action_store
    state = ControlState()
    reader = PostgresControlReader(store.connection())
    refresher = ControlRefresher(state, reader)
    try:
        refresher.refresh()
        assert state.snapshot().reason is None
        pid = reader._connection.info.backend_pid
        store.connection().execute('SELECT pg_terminate_backend(%s)', (pid,))
        refresher.refresh()
        assert state.snapshot().reason == 'control_unavailable'
        assert reader._connection is None
        refresher.refresh()
        assert state.snapshot().reason is None
        assert reader._connection.info.backend_pid != pid
    finally:
        refresher.close()
