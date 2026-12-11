"""Contracts for market-data backfill normalization and idempotent storage.

Subject: Timeframe parsing, bounded-date resolution, provider-bar conversion, and duplicate handling.
Level: Unit contracts, a DuckDB persistence check and a marked PostgreSQL adapter test.
Collaborators: Real backfill helpers, provider-shaped bar fakes, core bar values, DuckDB and a guarded PostgreSQL database.
Guarantees: Accepted windows and bars normalize predictably and duplicate delivery preserves the first committed batch counts.
Non-goals: Network provider access, command-line parsing and rate limits.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from contextlib import closing
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest
from alpaca.data.timeframe import TimeFrameUnit

from trader.market_data.ingestion.backfill_payloads import (
    _build_bar_event,
    _parse_timeframe,
    _resolve_since,
    _subtract_months,
)
from trader.config import build_config
from trader.event_store import PostgresEventStore
from trader.event_store.schema import POSTGRES_SCHEMA_STATEMENTS
from trader.market_data.ingestion import backfill
from trader.market_data.ingestion.backfill_receipts import StockBackfillBatch, read_stock_backfill_receipt
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from trader.market_data import StockBarEvent
from tests.support.duckdb_store import DuckDBEventStore, merge_events


class FakeBar:
    def __init__(self, ts: datetime) -> None:
        self.t = ts
        self.o = 1.0
        self.h = 2.0
        self.l = 0.5
        self.c = 1.5
        self.v = 10.0
        self.n = 5.0
        self.vw = 1.6


def test_parse_timeframe_minutes() -> None:
    """Ensure accepted minute strings produce the matching Alpaca timeframe value."""
    tf = _parse_timeframe("5Min")
    assert tf.amount == 5
    assert tf.unit == TimeFrameUnit.Minute


def test_parse_timeframe_hours() -> None:
    """Ensure accepted hour strings produce the matching Alpaca timeframe value."""
    tf = _parse_timeframe("2Hour")
    assert tf.amount == 2
    assert tf.unit == TimeFrameUnit.Hour


def test_parse_timeframe_ticker_shorthands() -> None:
    """Ensure supported ticker shorthands map to their canonical timeframe units."""
    tf_min = _parse_timeframe("15T")
    assert tf_min.amount == 15
    assert tf_min.unit == TimeFrameUnit.Minute
    tf_day = _parse_timeframe("1D")
    assert tf_day.amount == 1
    assert tf_day.unit == TimeFrameUnit.Day
    tf_week = _parse_timeframe("1W")
    assert tf_week.amount == 1
    assert tf_week.unit == TimeFrameUnit.Week
    tf_month = _parse_timeframe("3M")
    assert tf_month.amount == 3
    assert tf_month.unit == TimeFrameUnit.Month


def test_parse_timeframe_invalid() -> None:
    """Ensure unsupported amounts and units fail instead of changing requested bounds."""
    with pytest.raises(ValueError):
        _parse_timeframe("nonsense")
    with pytest.raises(ValueError):
        _parse_timeframe("60Min")
    with pytest.raises(ValueError):
        _parse_timeframe("24Hour")
    with pytest.raises(ValueError):
        _parse_timeframe("2Day")
    with pytest.raises(ValueError):
        _parse_timeframe("2W")
    with pytest.raises(ValueError):
        _parse_timeframe("5M")


def test_build_bar_event_for_stocks() -> None:
    """Ensure provider-shaped stock bars become canonical stock event values."""
    now = datetime(2026, 1, 20, tzinfo=timezone.utc)
    bar = FakeBar(now)
    event = _build_bar_event(
        "stocks", "AAPL", bar, now, source="alpaca", timeframe="1Min"
    )
    assert isinstance(event, StockBarEvent)
    assert event.symbol == "AAPL"


def test_build_bar_event_refuses_crypto() -> None:
    """A returned crypto bar cannot enter history as an equity event."""
    import pytest

    now = datetime(2026, 1, 20, tzinfo=timezone.utc)
    bar = FakeBar(now)
    with pytest.raises(ValueError, match="equities only"):
        _build_bar_event(
            "crypto", "BTC/USD", bar, now, source="alpaca", timeframe="1Min"
        )


def test_subtract_months_clamps_day() -> None:
    """Ensure month subtraction clamps to the target month length."""
    ts = datetime(2024, 3, 31, 12, 0, tzinfo=timezone.utc)
    adjusted = _subtract_months(ts, 1)
    assert adjusted.year == 2024
    assert adjusted.month == 2
    assert adjusted.day == 29


def test_resolve_since_months() -> None:
    """Ensure month windows preserve the supplied end and clamp their start."""
    now = datetime(2024, 3, 31, 12, 0, tzinfo=timezone.utc)
    start, end = _resolve_since("1mo", now)
    assert end == now
    assert start.month == 2
    assert start.day == 29


def test_resolve_since_days() -> None:
    """Ensure day windows subtract the requested duration from the supplied end."""
    now = datetime(2024, 3, 1, 0, 0, tzinfo=timezone.utc)
    start, end = _resolve_since("10d", now)
    assert end == now
    assert start == now - timedelta(days=10)


def test_merge_events_dedupes(tmp_path) -> None:
    """Ensure repeated bar natural keys leave one persisted DuckDB row."""
    store = DuckDBEventStore(str(tmp_path / "events.duckdb"))
    now = datetime(2026, 1, 20, tzinfo=timezone.utc)
    event = StockBarEvent(
        symbol="AAPL",
        timeframe="1Min",
        ts=now,
        ingested_at=now,
        open=1.0,
        high=2.0,
        low=0.5,
        close=1.5,
        volume=10.0,
        trade_count=None,
        vwap=None,
        source="test",
    )
    connection = store.connection()._connection
    merge_events(connection, "stock_bar_events", [event.to_payload()])
    merge_events(connection, "stock_bar_events", [event.to_payload()])
    count = connection.execute("SELECT COUNT(*) FROM stock_bar_events").fetchone()[0]
    assert count == 1


def test_backfill_only_builds_stock_requests() -> None:
    """Historical backfill selects the stock request class and refuses crypto."""
    import pytest
    from types import SimpleNamespace
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from trader.market_data.ingestion.backfill import _build_request

    spec = SimpleNamespace(timeframe=TimeFrame.Minute, start=None, end=None, limit=1)
    assert isinstance(_build_request("stocks", ["SPY"], spec, "iex"), StockBarsRequest)
    with pytest.raises(ValueError, match="equities only"):
        _build_request("crypto", ["BTC/USD"], spec, "iex")


@pytest.mark.postgres
def test_stock_batch_upgrade_and_repeated_delivery_keep_first_local_effect(development_postgres_settings, monkeypatch):
    """Adding the receipt table preserves prior bars; repeated delivery keeps the original count and fetch log."""
    schema = "backfill_upgrade_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as db:
        assert_selected_development_connection(db)
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            dsn = make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
            # Establish the pre-receipt schema with a populated stock-bar key.
            with psycopg.connect(dsn) as old:
                for statement in POSTGRES_SCHEMA_STATEMENTS:
                    if "CREATE TABLE IF NOT EXISTS stock_backfill_receipts" not in statement:
                        old.execute(statement)
                start = datetime(2026, 1, 20, tzinfo=timezone.utc)
                old.execute(
                    "INSERT INTO stock_bar_events (symbol, ts, ingested_at, timeframe, source, open, high, low, close, volume) "
                    "VALUES ('DEMO', %s, %s, '1Min', 'alpaca', 1, 1, 1, 1, 1)", (start, start),
                )

            config = build_config({"market_data": {"stock_feed": "iex"}})
            spec = backfill.BackfillSpec(start, start, _parse_timeframe("1Min"), None)
            batch = StockBackfillBatch.from_request(
                "same-key", "a" * 64, feed="iex", symbols=["DEMO"], timeframe="1Min", start=start, end=start, limit=None,
            )
            calls = []

            class Provider:
                def get_stock_bars(self, request):
                    calls.append(request.feed.value)
                    return {"DEMO": [FakeBar(start)]}

            monkeypatch.setattr(backfill, "_build_client", lambda *_: Provider())
            for _ in range(2):
                with closing(PostgresEventStore(dsn=dsn)) as events:
                    runner = backfill.MarketDataBackfillRunner(config, spec, ["DEMO"], "stocks", events)
                    with events.transaction(), pytest.raises(ValueError, match="own its commit transaction"):
                        runner.run(batch=batch)
                    assert runner.run(batch=batch) == 1
                    assert runner.run(batch=batch) == 1
                    receipt = read_stock_backfill_receipt(events, batch)
                    assert (receipt.accepted, receipt.inserted) == (1, 0)
                    assert events.connection().execute("SELECT close FROM stock_bar_events").fetchall() == [(1,)]
                    assert events.connection().execute("SELECT count(*) FROM stock_backfill_receipts").fetchone() == (1,)
            assert calls == ["iex"]
        finally:
            assert_selected_development_connection(db)
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
