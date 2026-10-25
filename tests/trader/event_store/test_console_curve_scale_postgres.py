"""Bounded-cost, exact Console curve projection against real PostgreSQL.

Subject: Direct runtime and serialized-result equity/comparison projections.
Level: PostgreSQL integration contract.
Collaborators: Guarded database, installed producer views and real source rows.
Guarantees: Large curves fit the normal statement budget; positional benchmark
alignment, missing values and scope eligibility remain unchanged.
Non-goals: Browser navigation, simulation correctness or deployment IAM.
"""

from datetime import UTC, datetime, timedelta
import json
from time import perf_counter

import pytest
from psycopg.types.json import Jsonb

from trader.event_store import PostgresEventStore
from tests.trader.event_store.test_console_read_contract_postgres import (
    installed_console_read_contract as installed_console_read_contract,
)

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("direct", [False, True])
def test_large_curve_remains_readable_with_large_result_document(
    installed_console_read_contract: PostgresEventStore,
    direct: bool,
) -> None:
    """Both curve producers return all 41,004 points within the API SQL budget."""
    connection = installed_console_read_contract.connection()
    count = 41004
    start = datetime(2026, 8, 1, tzinfo=UTC)
    end = start + timedelta(minutes=count - 1)
    run = "large_direct" if direct else "large_snapshot"
    curve = [
        {"ts": (start + timedelta(minutes=i)).isoformat(), "equity": 10000 + i}
        for i in range(count)
    ]
    snapshot = {
        "backtest": {
            "asset_class": "stock",
            "timeframe": "1Min",
            "initial_cash": 10000,
        },
        "market_data": {"asset_class": "stock"},
    }
    result = {
        "equity_curve": curve,
        "benchmark_curve": curve,
        "review_scope": {"scope_fingerprint": "scope:large"},
    }
    connection.execute(
        "INSERT INTO runs (run_id,run_type,started_at,finished_at,status,config_snapshot,"
        "mode,symbols,timeframe,start_ts,end_ts) VALUES "
        "(%s,'backtest',%s,%s,'success',%s,'backtest',%s,'1Min',%s,%s)",
        [run, start, end, Jsonb(snapshot), ["SCALE"], start, end],
    )
    connection.execute(
        "INSERT INTO metrics_snapshots (run_id,session_id,ts,payload) VALUES (%s,%s,%s,%s)",
        [run, run, end, json.dumps(result)],
    )
    if direct:
        connection.execute(
            "INSERT INTO stock_bar_events (symbol,timeframe,ts,open,high,low,close,volume,source) "
            "SELECT 'SCALE','1Min',ts,100,100,100,100,1,'fixture' "
            "FROM generate_series(%s::timestamptz,%s::timestamptz,interval '1 minute') ts",
            [start, end],
        )
    connection.execute("SET statement_timeout = '10s'")
    started = perf_counter()
    rows = connection.execute(
        "SELECT point_index,ts,strategy_equity,benchmark_equity "
        "FROM console_read.backtest_equity_curve WHERE run_id=%s ORDER BY point_index",
        [run],
    ).fetchall()
    print(
        f"curve source={'direct' if direct else 'snapshot'} points={len(rows)} seconds={perf_counter() - started:.4f}"
    )
    assert len(rows) == count
    assert rows == [
        (
            i,
            start + timedelta(minutes=i),
            10000 if direct else 10000 + i,
            None if direct else 10000 + i,
        )
        for i in range(count)
    ]
    assert rows[-1] == (
        count - 1,
        end,
        10000 if direct else 10000 + count - 1,
        None if direct else 10000 + count - 1,
    )
    started = perf_counter()
    compared = connection.execute(
        "SELECT count(*),max(point_index) FROM console_read.backtest_comparison_curves "
        "WHERE run_id=%s",
        [run],
    ).fetchone()
    print(
        f"comparison source={'direct' if direct else 'snapshot'} seconds={perf_counter() - started:.4f}"
    )
    assert compared == (count, count - 1)
    connection.execute("RESET statement_timeout")


@pytest.mark.parametrize(
    "benchmark", [None, [], [{"equity": 50}], [{"equity": 50}, None, {"equity": 99}]]
)
def test_snapshot_benchmark_padding_preserves_strategy_points(
    installed_console_read_contract: PostgresEventStore,
    benchmark: object,
) -> None:
    """Missing, short, null and longer benchmarks cannot invent strategy points."""
    connection = installed_console_read_contract.connection()
    start = datetime(2026, 8, 1, tzinfo=UTC)
    result = {
        "equity_curve": [
            {"ts": start.isoformat(), "equity": 100},
            {"ts": start.isoformat(), "equity": 101},
        ],
        "benchmark_curve": benchmark,
    }
    connection.execute(
        "INSERT INTO runs (run_id,run_type,started_at,status,config_snapshot,symbols) "
        "VALUES ('padding','backtest',%s,'success',%s,%s)",
        [start, Jsonb({}), []],
    )
    connection.execute(
        "INSERT INTO metrics_snapshots (run_id,session_id,ts,payload) "
        "VALUES ('padding','padding',%s,%s)",
        [start, json.dumps(result)],
    )
    rows = connection.execute(
        "SELECT point_index,strategy_equity,benchmark_equity "
        "FROM console_read.backtest_equity_curve WHERE run_id='padding' ORDER BY point_index",
    ).fetchall()
    assert rows == [(0, 100, 50 if benchmark else None), (1, 101, None)]
    assert connection.execute(
        "SELECT count(*) FROM console_read.backtest_comparison_curves WHERE run_id='padding'",
    ).fetchone() == (0,)


@pytest.mark.parametrize(
    "strategy", [[], None, [None, {"equity": 101}], [{"equity": 100}]]
)
def test_null_strategy_elements_preserve_ordinality_without_benchmark_only_rows(
    installed_console_read_contract: PostgresEventStore,
    strategy: object,
) -> None:
    """JSON null strategy entries remain evidence; SQL padding creates no extra rows."""
    connection = installed_console_read_contract.connection()
    start = datetime(2026, 8, 1, tzinfo=UTC)
    result = {
        "equity_curve": strategy,
        "benchmark_curve": [{"equity": 50}, {"equity": 51}, {"equity": 52}],
    }
    connection.execute(
        "INSERT INTO runs (run_id,run_type,started_at,status,config_snapshot,symbols) "
        "VALUES ('null_strategy','backtest',%s,'success',%s,%s)",
        [start, Jsonb({}), []],
    )
    connection.execute(
        "INSERT INTO metrics_snapshots (run_id,session_id,ts,payload) "
        "VALUES ('null_strategy','null_strategy',%s,%s)",
        [start, json.dumps(result)],
    )
    rows = connection.execute(
        "SELECT point_index,strategy_equity,benchmark_equity FROM console_read.backtest_equity_curve "
        "WHERE run_id='null_strategy' ORDER BY point_index"
    ).fetchall()
    expected = [
        (i, point.get("equity") if point else None, 50 + i)
        for i, point in enumerate(strategy or [])
    ]
    assert rows == expected
