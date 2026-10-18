"""Maintained signal evidence through the actual Console database projection.

Subject: Typed indicator values and display metadata consumed by human review.
Level: Guarded PostgreSQL cross-package integration.
Collaborators: Standard producers, core event writer and installed Console views.
Guarantees: New typed evidence and historical metadata-free rows remain readable.
Non-goals: Browser rendering, strategy performance or schema migration.
"""
from datetime import datetime, timedelta, timezone

import pytest

from trader.signals import Bar
from trader_standard.bar_signals import record_indicator_events
from trader_standard.indicators import SmaIndicator
from trader_standard.signals import SmaStretchSignal
from trader.event_store.console_read_contract import install_console_read_contract, rollback_console_read_contract

pytestmark = pytest.mark.postgres


@pytest.fixture
def indicator_store(postgres_event_store):
    """Use existing review views or install and remove only this test's own contract."""
    connection = postgres_event_store.connection()
    created = connection.execute("SELECT to_regnamespace('console_read')").fetchone() == (None,)
    if created:
        install_console_read_contract(connection)
    try:
        yield postgres_event_store
    finally:
        if created:
            rollback_console_read_contract(connection)


def test_typed_and_historical_indicator_values_project_without_name_inference(indicator_store):
    """Actual review projections retain price/ratio meaning and unknown historical metadata."""
    store = indicator_store
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    bars = [Bar(start+timedelta(minutes=i), 10+i, 10+i, 10+i, 10+i, 0, None, None)
            for i in reversed(range(5))]
    signal = SmaStretchSignal(SmaIndicator(5))
    record_indicator_events(store, run_id='indicator-review', cycle_id='cycle', symbol='X',
                            signal=signal, observations=signal.evaluate(bars).observations)
    store.record_event('indicator_events', dict(run_id='indicator-review', session_id='indicator-review',
        cycle_id='old-cycle', symbol='X', indicator_name='sma_historical', value=12, bar_ts=start, payload='{}'))
    rows = store.connection().execute(
        "SELECT series_id,pane,unit,value FROM console_read.indicator_series "
        "WHERE run_id=%s ORDER BY series_id", ['indicator-review']).fetchall()
    assert rows[0] == ('sma_historical', 'unknown', 'unknown', 12)
    assert rows[1] == ('sma_mean_5', 'price', 'price', 12)
    assert rows[2][:3] == ('sma_stretch_pct_5', 'secondary', 'ratio')
    assert rows[2][3] == pytest.approx(2/12)
