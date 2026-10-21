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
from trader_standard.indicators import SmaIndicator
from trader_standard.signals import SmaStretchSignal
from trader.event_store.console_read_contract import install_console_read_contract, rollback_console_read_contract
from trader.market_data import RecentBarRequest
from trader.portfolio import Portfolio
from trader.strategies import SignalObservation, Strategy, StrategyContext, StrategyHost, StrategyOutput

pytestmark = pytest.mark.postgres


class _Reader:
    """Serve the finite latest-first window used by the host."""

    def __init__(self, bars):
        self.bars = tuple(bars)

    def read(self, request: RecentBarRequest):
        """Return only the requested bounded rows."""
        return self.bars[: request.limit]


class _EvidenceStrategy(Strategy):
    """Return a typed signal; StrategyHost owns the persisted indicator rows."""

    strategy_id = "indicator-review"
    required_lookback = 5

    def evaluate(self, context: StrategyContext):
        """Evaluate the maintained signal against the immutable context window."""
        evaluation = SmaStretchSignal(SmaIndicator(5)).evaluate(context.windows["X"])
        return StrategyOutput(signals=(SignalObservation(
            signal_name="sma_stretch",
            symbol="X",
            evaluation_scope="per_symbol",
            value=evaluation.value,
            indicators=evaluation.observations,
        ),))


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
    host = StrategyHost(_EvidenceStrategy(), symbols=("X",), asset_class="stocks", timeframe="1Min")
    host.generate_orders_with_recent_bar_reader(
        run_id="indicator-review", cycle_id="cycle", decision_ts=bars[0].ts,
        event_store=store, portfolio=Portfolio.empty(), recent_bar_reader=_Reader(bars),
    )
    store.record_event('indicator_events', dict(run_id='indicator-review', session_id='indicator-review',
        cycle_id='old-cycle', symbol='X', indicator_name='sma_historical', value=12, bar_ts=start, payload='{}'))
    rows = store.connection().execute(
        "SELECT series_id,pane,unit,value FROM console_read.indicator_series "
        "WHERE run_id=%s ORDER BY series_id", ['indicator-review']).fetchall()
    assert rows[0] == ('sma_historical', 'unknown', 'unknown', 12)
    assert rows[1] == ('sma_mean_5', 'price', 'price', 12)
    assert rows[2][:3] == ('sma_stretch_pct_5', 'secondary', 'ratio')
    assert rows[2][3] == pytest.approx(2/12)
