"""Deterministic producer fill ordinals against real PostgreSQL.

Subject: Stable backtest trade ordering for exact Console fill pages.
Level: PostgreSQL integration producer contract.
Collaborators: Guarded database, installed views and direct order/fill source rows.
Guarantees: Equal-clock/order fills use source identity and nullable-ID rows use
their published content, independently of heap insertion order.
Non-goals: Broker reconciliation, accounting or Console transport pagination.
"""

from datetime import UTC, datetime
from typing import Any

from psycopg.types.json import Jsonb
import pytest

from trader.event_store import PostgresEventStore
from tests.trader.event_store.test_console_read_contract_postgres import (
    installed_console_read_contract as installed_console_read_contract,
)

pytestmark = pytest.mark.postgres


def test_trade_ordinals_break_equal_timestamp_and_order_ties_by_source_identity(
    installed_console_read_contract: PostgresEventStore,
) -> None:
    """Tied fills retain the same public ordinals after reversed source insertion."""
    connection = installed_console_read_contract.connection()
    start = datetime(2026, 8, 1, tzinfo=UTC)
    connection.execute(
        "INSERT INTO runs (run_id,run_type,started_at,status,config_snapshot,symbols) "
        "VALUES ('tied-trades','backtest',%s,'success',%s,ARRAY['SPY'])",
        [start, Jsonb({"backtest": {"asset_class": "stock", "initial_cash": 10000}})],
    )
    connection.execute(
        "INSERT INTO order_events (order_event_id,client_order_id,run_id,cycle_id,symbol,"
        "side,qty,status,created_at) VALUES ('order-event','order','tied-trades',"
        "'cycle','SPY','buy',20,'filled',%s)", [start],
    )
    source: list[tuple[Any, ...]] = [
        ("fill:z", "order", "tied-trades", "cycle", start, 1, 100, 100, 0.1, 0),
        (None, "order", "tied-trades", "cycle", start, 5, 100, 100, 0.1, 0),
        ("fill:a", "order", "tied-trades", "cycle", start, 3, 100, 100, 0.1, 0),
        (None, "order", "tied-trades", "cycle", start, 4, 100, 100, 0.1, 0),
        ("fill:m", "order", "tied-trades", "cycle", start, 2, 100, 100, 0.1, 0),
    ]
    insert = (
        "INSERT INTO fill_events (fill_event_id,client_order_id,run_id,cycle_id,fill_ts,"
        "fill_qty,fill_price,raw_fill_price,fee_amount,slippage_amount) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
    )
    for rows in (source, list(reversed(source))):
        connection.execute("DELETE FROM fill_events WHERE run_id='tied-trades'")
        with connection.cursor() as cursor:
            cursor.executemany(insert, rows)
        actual = connection.execute(
            "SELECT trade_index,fill_qty,fill_ts,client_order_id FROM console_read.backtest_trades "
            "WHERE run_id='tied-trades' ORDER BY trade_index",
        ).fetchall()
        assert actual == [(index, quantity, start, "order") for index, quantity in enumerate([3, 2, 1, 4, 5])]
