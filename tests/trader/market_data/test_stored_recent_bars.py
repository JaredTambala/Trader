"""Stored history contracts shared by maintained strategies and bulk replay.

Subject: Completed-information selection, routing and warmup.
Level: Database adapter integration using real SQL against DuckDB.
Collaborators: Core stored reader, real event store adapter, replay reader.
Guarantees: UTC cutoffs exclude incomplete bars, preserve zero activity and warmup.
Non-goals: PostgreSQL planning, source-aware capture or strategy profitability.
"""
from datetime import datetime, timedelta, timezone

import pytest

from tests.support.duckdb_store import DuckDBEventStore
from trader.backtest import InMemoryRecentBarReader
from trader.event_store import NoOpEventStore
from trader.market_data import RecentBarRequest, StoredRecentBarReader
from trader.market_data.queries.runtime import load_bar_window


@pytest.mark.parametrize(('asset_class', 'table', 'symbol'), [
    ('stocks', 'stock_bar_events', 'AAPL'), ('crypto', 'crypto_bar_events', 'BTC/USD'),
])
def test_completed_stored_history_matches_replay_with_warmup(asset_class, table, symbol):
    """Offset decision times select the same completed history and strict warmup."""
    store = DuckDBEventStore(':memory:')
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    try:
        for index in range(5):
            store.record_event(table, dict(symbol=symbol, timeframe='1Min',
                ts=start + timedelta(minutes=index), open=10+index, high=10+index,
                low=10+index, close=10+index, volume=0, vwap=None, trade_count=0, source='fixture'))
        loaded = load_bar_window(store, asset_class, [symbol], '1Min',
                                 start+timedelta(minutes=2), start+timedelta(minutes=4), lookback_bars=1)
        assert [bar.close for bar in loaded[symbol]] == [11, 12, 13, 14]
        request = RecentBarRequest(symbol.lower(), asset_class, '1Min',
            (start+timedelta(minutes=3)).astimezone(timezone(timedelta(hours=2))), 2)
        stored = StoredRecentBarReader(store).read(request)
        replay = InMemoryRecentBarReader(bars_by_symbol=loaded, asset_class=asset_class, timeframe='1Min')
        assert list(stored) == list(replay.read(request))
        assert [bar.close for bar in stored] == [12, 11]
        assert all(bar.volume == 0 and bar.trade_count == 0 for bar in stored)
        missing = RecentBarRequest('MISSING', asset_class, '1Min', request.as_of_ts, 2)
        assert StoredRecentBarReader(store).read(missing) == []
    finally:
        store.close()


def test_unconnected_store_returns_no_history():
    """Keep explicitly disconnected runtime compositions free of invented bars."""
    request = RecentBarRequest('AAPL', 'stocks', '1Min', datetime(2026, 1, 1), 2)
    assert StoredRecentBarReader(NoOpEventStore()).read(request) == []
