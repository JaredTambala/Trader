"""Alpaca normalization parity across polling, backfill and streaming.

Subject: Required fields, aliases, UTC and event provenance.
Level: Deterministic adapter integration.
Collaborators: Actual three event builders; object/mapping payload fixtures.
Guarantees: Identical economic fields and explicit malformed/missing outcomes.
Non-goals: Network clients, retries, feed availability or database persistence.
"""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from trader.event_store import NoOpEventStore
from trader.market_data.ingestion.alpaca_payloads import build_alpaca_bar_event
from trader.market_data.ingestion.backfill_payloads import _build_bar_event as backfill_event
from trader.market_data.ingestion.stream import StreamContext, _build_bar_event as stream_event


def _events(bar, asset_class):
    context = StreamContext(NoOpEventStore(), asset_class, 'source-label', '1Min')
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return (
        build_alpaca_bar_event(asset_class=asset_class, symbol='X', bar=bar, ingested_at=now,
                               source='source-label', timeframe='1Min'),
        backfill_event(asset_class, 'X', bar, now, 'source-label', '1Min'),
        stream_event(context, bar),
    )


@pytest.mark.parametrize('asset_class', ['stocks', 'stock'])
@pytest.mark.parametrize('objects', [False, True])
@pytest.mark.parametrize('stamp', ['2026-01-01T02:00:00+02:00', '2026-01-01T00:00:00Z', datetime(2026, 1, 1)])
def test_acquisition_modes_preserve_normalized_bar_fields(asset_class, objects, stamp):
    """All modes agree on price, zero activity, optional fields, UTC and provenance."""
    payload = dict(symbol='X', timestamp=stamp, open=10, high=11, low=9, close=10.5, volume=0)
    bar = SimpleNamespace(**payload) if objects else payload
    events = _events(bar, asset_class)
    for event in events:
        assert event.ts == datetime(2026, 1, 1, tzinfo=timezone.utc)
        assert (event.symbol, event.open, event.high, event.low, event.close, event.volume) == ('X', 10, 11, 9, 10.5, 0)
        assert (event.trade_count, event.vwap, event.source, event.timeframe) == (None, None, 'source-label', '1Min')
    assert len({type(event) for event in events}) == 1


@pytest.mark.parametrize('stamp', ['broken', 123])
def test_malformed_timestamps_fail_in_each_mode(stamp):
    """No acquisition path silently invents or accepts an invalid timestamp."""
    bar = dict(S='X', t=stamp, o=1, h=1, l=1, c=1, v=1)
    for builder in [
        lambda: build_alpaca_bar_event(asset_class='stocks', symbol='X', bar=bar,
            ingested_at=datetime.now(timezone.utc), timeframe='1Min'),
        lambda: backfill_event('stocks', 'X', bar, datetime.now(timezone.utc), 'source', '1Min'),
        lambda: stream_event(StreamContext(NoOpEventStore(), 'stocks', 'source', '1Min'), bar),
    ]:
        with pytest.raises(ValueError):
            builder()


def test_missing_required_fields_remain_incomplete():
    """Keep incomplete OHLCV rejection common while stream alone requires message symbol."""
    assert _events({'symbol': 'X', 't': '2026-01-01T00:00:00Z'}, 'stocks') == (None, None, None)
    bar = dict(t='2026-01-01T00:00:00Z', o=1, h=1, l=1, c=1, v=0, n=0, vw=1)
    polling, backfill, streaming = _events(bar, 'stocks')
    assert polling.trade_count == backfill.trade_count == 0
    assert polling.vwap == backfill.vwap == 1
    assert streaming is None
    with pytest.raises(ValueError, match='timeframe is required'):
        backfill_event('stocks', 'X', bar, datetime.now(timezone.utc), 'source')


def test_polling_request_rejects_crypto_before_provider_access():
    """Only equity polling may build a latest bar request."""
    from trader.market_data.ingestion.alpaca_payloads import _default_request_spec

    with pytest.raises(ValueError, match="equities only"):
        _default_request_spec("crypto")
    assert _default_request_spec("stock").method == "latest_bar"
