"""Control authority at real cycle entry and final broker admission boundaries.

Subject: Halt/stale/unavailable gating despite queued or already-validated work.
Level: Real-cycle integration with deterministic clocks and temporary DuckDB.
Collaborators: Actual strategy pipeline, no-op risk, recording broker and SQL store.
Guarantees: Current control gates broker calls independently of risk-manager behavior.
Non-goals: External venue atomicity, background refresh and distributed halt latency.
"""

from datetime import datetime, timedelta, timezone

import pytest

from tests.support.duckdb_store import DuckDBEventStore
from trader.broker import Broker
from trader.config import build_config
from trader.control import ControlState
from trader.cycle import run_cycle
from trader.market_data import StaticMarketDataSource, StockBarEvent
from trader.portfolio import Portfolio
from tests.support.runtime_harness import ExecutionHarness
from trader_standard.risk import NoOpRiskManager


class Proposals(ExecutionHarness):
    strategy_id = 'control-probe'

    def __init__(self, during_strategy=lambda: None):
        self.during_strategy = during_strategy
        self.calls = 0

    def generate_orders(self, **kwargs):
        self.calls += 1
        self.during_strategy()
        return [{'symbol': 'A', 'side': 'buy', 'qty': 1, 'order_type': 'market'} for _ in range(2)]


class RecordingBroker(Broker):
    def __init__(self, after_first=lambda: None):
        self.orders = []
        self.after_first = after_first

    def submit_orders(self, orders):
        self.orders.extend(orders)
        self.after_first()
        return []


def run_case(store, control, strategy, broker, *, run_type='trading'):
    """Execute completed bars through the real cycle with explicit host authority."""
    now = datetime.now(timezone.utc)
    bars = StaticMarketDataSource([StockBarEvent('A', '1Min', now - timedelta(minutes=1), now,
                                                100, 100, 100, 100, 10, None, None, 'fixture')])
    config = build_config({'market_data': {'symbols': ['A'], 'asset_class': 'stocks'}})
    return run_cycle(config=config, event_store=store, strategy=strategy, risk_manager=NoOpRiskManager(),
                     broker=broker, control=control, market_data_source=bars, ingest_market_data=False,
                     portfolio=Portfolio.empty(cash_balance=1000), decision_ts=now, run_type=run_type)


@pytest.mark.parametrize('change', ['halt', 'stale', 'unavailable'])
def test_control_changes_during_strategy_block_every_submission(tmp_path, change):
    """Even a risk manager that approves everything cannot bypass changed host control."""
    now = [0.0]
    state = ControlState(clock=lambda: now[0])
    state.observe(False, observed_at=0)
    def change_control():
        if change == 'halt':
            state.observe(True, observed_at=0)
        elif change == 'stale':
            now[0] = 5
        else:
            state.unavailable()
    store = DuckDBEventStore(str(tmp_path / 'control.duckdb'))
    broker = RecordingBroker()
    try:
        run_case(store, state, Proposals(change_control), broker)
        assert not broker.orders
        assert store.connection().execute("SELECT COUNT(*) FROM order_events WHERE status='rejected'").fetchone()[0] == 2
    finally:
        store.close()


def test_halt_between_submissions_stops_remaining_validated_order(tmp_path):
    """A completed first submission does not authorize the rest of a validated queue."""
    state = ControlState(clock=lambda: 0.0)
    state.observe(False, observed_at=0)
    broker = RecordingBroker(lambda: state.observe(True, observed_at=0))
    store = DuckDBEventStore(str(tmp_path / 'queue.duckdb'))
    try:
        run_case(store, state, Proposals(), broker)
        assert len(broker.orders) == 1
    finally:
        store.close()


def test_intent_persistence_delay_cannot_bypass_the_last_control_check(tmp_path, monkeypatch):
    """Recheck authority after recording intent, immediately before calling the broker."""
    from trader.cycle import stream_pipeline
    state = ControlState(clock=lambda: 0.0)
    state.observe(False, observed_at=0)
    original = stream_pipeline._record_order_events
    def delayed(store, orders, *, status):
        result = original(store, orders, status=status)
        if status == "submitted":
            state.observe(True, observed_at=0)
        return result
    monkeypatch.setattr(stream_pipeline, "_record_order_events", delayed)
    store = DuckDBEventStore(str(tmp_path / 'delay.duckdb'))
    broker = RecordingBroker()
    try:
        run_case(store, state, Proposals(), broker)
        assert not broker.orders
    finally:
        store.close()


def test_unavailable_startup_blocks_strategy_and_scope_mismatch_is_rejected(tmp_path):
    """Unloaded authority stops cycle entry, and replay authority cannot authorize paper."""
    store = DuckDBEventStore(str(tmp_path / 'startup.duckdb'))
    strategy, broker = Proposals(), RecordingBroker()
    try:
        assert run_case(store, ControlState(), strategy, broker).status == 'halted'
        assert strategy.calls == 0 and not broker.orders
        with pytest.raises(ValueError, match='scopes differ'):
            run_case(store, ControlState(replay=True), strategy, broker)
    finally:
        store.close()
