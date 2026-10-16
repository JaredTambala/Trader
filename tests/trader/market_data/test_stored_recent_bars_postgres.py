"""Prove shared stored-history reads against PostgreSQL.

Subject: Runtime reader and replay loader over the durable bar schema.
Level: Guarded PostgreSQL integration.
Collaborators: Real event store, uniquely owned schema, core stored queries.
Guarantees: Stock/crypto reads preserve completed cutoffs, raw warmup and zero activity.
Non-goals: Provider ingestion, historical versioning or economic qualification.
"""
from datetime import datetime, timedelta, timezone

import pytest

from trader.market_data import RecentBarRequest, StoredRecentBarReader
from trader.market_data.queries.runtime import load_bar_window
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize(('asset_class', 'table', 'symbol'), [
    ('stocks', 'stock_bar_events', 'AAPL'), ('crypto', 'crypto_bar_events', 'BTC/USD'),
])
def test_stored_history_uses_completed_cutoff_and_strict_warmup(action_store, asset_class, table, symbol):
    """Exclude the active interval while retaining zero-volume warmup without duplication."""
    store, _ = action_store
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for index in range(3):
        store.record_event(table, dict(symbol=symbol, timeframe='1Min',
            ts=start+timedelta(minutes=index), open=10+index, high=10+index,
            low=10+index, close=10+index, volume=0, vwap=None, trade_count=0, source='fixture'))
    request = RecentBarRequest(symbol, asset_class, '1Min', start+timedelta(minutes=2), 2)
    assert [bar.close for bar in StoredRecentBarReader(store).read(request)] == [11, 10]
    loaded = load_bar_window(store, asset_class, [symbol], '1Min',
                             start+timedelta(minutes=1), start+timedelta(minutes=2), lookback_bars=1)
    assert [bar.close for bar in loaded[symbol]] == [10, 11, 12]
    assert all(bar.volume == 0 for bar in loaded[symbol])
