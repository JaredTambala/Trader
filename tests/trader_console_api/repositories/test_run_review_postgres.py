"""Full-domain bounded review against installed producer views in PostgreSQL.

Subject: Console chart reduction and exact fill pagination for retained runs.
Level: PostgreSQL integration adapter contract.
Collaborators: Guarded disposable database, real producer views and persisted
stock-study snapshot/runtime evidence; a synchronous Psycopg connection is
adapted to the repository's asynchronous transaction protocol.
Guarantees: Bounded charts retain full/range endpoints and exact extrema without
bridging missing values; all fills remain reachable in stable producer order.
Non-goals: Strategy economics, browser interaction, IAM and real research quality.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
import json
from typing import Any

from psycopg.types.json import Jsonb
import pytest

from trader.event_store import PostgresEventStore
from trader_console_api.repositories.resources import ConsoleResourceRepository
from trader_console_api.repositories.run_review import read_run_chart
from tests.trader.event_store.test_console_read_contract_postgres import (
    installed_console_read_contract as installed_console_read_contract,
)

pytestmark = pytest.mark.postgres

SERIES = (
    "strategy_equity", "benchmark_equity", "strategy_normalized",
    "benchmark_normalized", "strategy_drawdown", "benchmark_drawdown",
)
START = datetime(2026, 8, 1, tzinfo=UTC)


class _AsyncCursor:
    def __init__(self, cursor: Any) -> None:
        self._cursor = cursor
        self.description = cursor.description

    async def fetchall(self) -> list[tuple[Any, ...]]:
        return self._cursor.fetchall()


class _AsyncConnection:
    def __init__(self, connection: Any) -> None:
        self._connection = connection

    async def execute(self, query: str, parameters: Any = None) -> _AsyncCursor:
        return _AsyncCursor(self._connection.execute(query, parameters))


class _Database:
    def __init__(self, connection: Any) -> None:
        self._connection = connection
        self.snapshots: list[bool] = []

    @asynccontextmanager
    async def transaction(self, *, repeatable_read: bool = False) -> AsyncIterator[_AsyncConnection]:
        self.snapshots.append(repeatable_read)
        with self._connection.transaction():
            self._connection.execute(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
                if repeatable_read else "SET TRANSACTION READ ONLY"
            )
            yield _AsyncConnection(self._connection)


def _snapshot(connection: Any, run_id: str, strategy: list[Any], benchmark: Any, trades: list[Any] | None = None) -> None:
    connection.execute(
        "INSERT INTO runs (run_id,run_type,started_at,finished_at,status,config_snapshot,"
        "mode,symbols,timeframe,start_ts,end_ts) VALUES "
        "(%s,'backtest',%s,%s,'success',%s,'backtest',ARRAY['SPY'],'1Min',%s,%s)",
        [run_id, START, START + timedelta(days=30), Jsonb({
            "backtest": {"asset_class": "stock", "timeframe": "1Min", "initial_cash": 10000},
        }), START, START + timedelta(days=30)],
    )
    connection.execute(
        "INSERT INTO experiment_runs (experiment_run_id,experiment_id,run_id,status,created_at,"
        "symbols,asset_class,timeframe) VALUES (%s,'equity-study:review-fixture',%s,'success',"
        "%s,ARRAY['SPY'],'stock','1Min')",
        ["child:" + run_id, run_id, START],
    )
    connection.execute(
        "INSERT INTO metrics_snapshots (run_id,session_id,ts,payload) VALUES (%s,%s,%s,%s)",
        [run_id, run_id, START + timedelta(days=30), json.dumps({
            "review_scope": {"scope_fingerprint": "scope:equity-review"},
            "equity_curve": strategy, "benchmark_curve": benchmark, "trades": trades or [],
        })],
    )


def _chart(repository: ConsoleResourceRepository, run_id: str, *, start: datetime | None = None, end: datetime | None = None, maximum: int = 1000) -> dict[str, Any] | None:
    return asyncio.run(repository.get_run_chart(
        run_id=run_id, start=start, end=end, max_points=maximum,
    ))


def _canonical(connection: Any, run_id: str) -> list[dict[str, Any]]:
    cursor = connection.execute(
        "SELECT run_id,point_index,ts,strategy_equity,benchmark_equity "
        "FROM console_read.backtest_equity_curve WHERE run_id=%s ORDER BY point_index", [run_id],
    )
    names = [column.name for column in cursor.description]
    equity = [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
    cursor = connection.execute(
        "SELECT point_index,strategy_normalized,benchmark_normalized,"
        "strategy_drawdown,benchmark_drawdown FROM console_read.backtest_comparison_curves "
        "WHERE run_id=%s ORDER BY point_index", [run_id],
    )
    names = [column.name for column in cursor.description]
    comparison = {row[0]: dict(zip(names, row, strict=True)) for row in cursor.fetchall()}
    for point in equity:
        compared = comparison.get(point["point_index"], {})
        point.update({key: compared.get(key) for key in SERIES[2:]})
    return equity


def _assert_selected_values(points: list[dict[str, Any]], source: list[dict[str, Any]]) -> None:
    by_index = {row["point_index"]: row for row in source}
    for point in points:
        original = by_index[point["point_index"]]
        assert point["run_id"] == original["run_id"]
        timestamp = point["ts"]
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp)
        assert timestamp == original["ts"]
        assert {key: point[key] for key in SERIES} == {key: original[key] for key in SERIES}


def _assert_extrema(result: dict[str, Any], source: list[dict[str, Any]]) -> None:
    for key in SERIES:
        values = [row[key] for row in source if row[key] is not None]
        expected = {"min": min(values) if values else None, "max": max(values) if values else None}
        assert result["coverage"]["series_extrema"][key] == expected
        returned = [row[key] for row in result["points"] if row[key] is not None]
        returned_extrema = (min(returned), max(returned)) if returned else (None, None)
        assert returned_extrema == (expected["min"], expected["max"])


@pytest.mark.parametrize("low_memory", [False, True])
def test_large_equity_study_chart_retains_full_domain_extrema_and_missing_segments(
    installed_console_read_contract: PostgresEventStore,
    low_memory: bool,
) -> None:
    """Reduce 41,004 stock-child observations without losing terminal values or extrema."""
    connection = installed_console_read_contract.connection()
    count = 41004
    strategy = [
        {"ts": (START + timedelta(minutes=i // 2)).isoformat(), "equity": 10000 + i % 401}
        for i in range(count)
    ]
    strategy[615]["equity"] = 2000
    strategy[7001]["equity"] = 42000
    benchmark = [{"equity": 8000 + i % 307} for i in range(count - 3)]
    benchmark[210] = None
    benchmark[14000]["equity"] = 1000
    benchmark[37000]["equity"] = 36000
    _snapshot(connection, "equity-large-review", strategy, benchmark)
    connection.execute("SET statement_timeout = '10s'")
    if low_memory:
        connection.execute("SET work_mem = '64kB'")
    database = _Database(connection)
    repository = ConsoleResourceRepository(database)
    original_jit = connection.execute("SHOW jit").fetchone()
    result = _chart(repository, "equity-large-review")
    assert connection.execute("SHOW jit").fetchone() == original_jit
    assert result is not None
    assert result["run_id"] == "equity-large-review"
    coverage = result["coverage"]
    assert coverage["source_total"] == coverage["source_count"] == count
    assert coverage["returned_count"] == len(result["points"]) <= 1000
    assert coverage["max_points"] == 1000
    assert coverage["reduction"] == "bucket_first_last_extrema"
    assert coverage["full_start"]["point_index"] == coverage["range_start"]["point_index"] == 0
    assert coverage["full_end"]["point_index"] == coverage["range_end"]["point_index"] == count - 1
    assert result["points"][0]["point_index"] == 0
    assert result["points"][-1]["point_index"] == count - 1
    assert result["points"][-1]["benchmark_equity"] is None
    assert [point["point_index"] for point in result["points"]] == sorted({point["point_index"] for point in result["points"]})
    source = _canonical(connection, "equity-large-review")
    _assert_selected_values(result["points"], source)
    _assert_extrema(result, source)
    for point in result["points"]:
        index = point["point_index"]
        expected_missing = sum(row["benchmark_equity"] is None for row in source[:index + 1])
        assert point["segments"]["benchmark_equity"] == expected_missing
    assert database.snapshots == [True]
    connection.execute("RESET work_mem")
    connection.execute("RESET statement_timeout")


def test_chart_time_range_preserves_full_run_normalization_and_duplicate_timestamps(
    installed_console_read_contract: PostgresEventStore,
) -> None:
    """Inclusive range reads retain both equal-clock points and the original normalization."""
    connection = installed_console_read_contract.connection()
    strategy = [
        {"ts": (START + timedelta(minutes=i // 2)).isoformat(), "equity": value}
        for i, value in enumerate([100, 200, 50, 150, 0, 300])
    ]
    _snapshot(connection, "equity-range-review", strategy, [{"equity": value} for value in [50, 100, 25, None]])
    repository = ConsoleResourceRepository(_Database(connection))
    result = _chart(repository, "equity-range-review", start=START + timedelta(minutes=1), end=START + timedelta(minutes=1), maximum=100)
    assert result is not None
    assert result["coverage"]["source_total"] == 6
    assert result["coverage"]["source_count"] == 2
    assert [point["point_index"] for point in result["points"]] == [2, 3]
    assert [point["strategy_normalized"] for point in result["points"]] == [0.5, 1.5]
    assert [point["strategy_drawdown"] for point in result["points"]] == [0.75, 0.25]
    source = _canonical(connection, "equity-range-review")[2:4]
    _assert_selected_values(result["points"], source)
    _assert_extrema(result, source)
    empty = _chart(repository, "equity-range-review", start=START + timedelta(days=100))
    assert empty is not None
    assert empty["points"] == []
    assert empty["coverage"]["source_total"] == 6
    assert empty["coverage"]["source_count"] == empty["coverage"]["returned_count"] == 0
    assert empty["coverage"]["range_start"] is empty["coverage"]["range_end"] is None
    _assert_extrema(empty, [])


@pytest.mark.parametrize("benchmark", [None, [], [{"equity": 50}], [None, {"equity": 50}, {"equity": 25}]])
def test_chart_retains_null_and_zero_evidence_with_short_or_absent_benchmarks(
    installed_console_read_contract: PostgresEventStore,
    benchmark: Any,
) -> None:
    """Missing/null series stay unavailable, while actual zero equity remains an observation."""
    connection = installed_console_read_contract.connection()
    strategy = [None, {"ts": START.isoformat(), "equity": 0}, {"ts": START.isoformat(), "equity": 100}]
    _snapshot(connection, "equity-null-review", strategy, benchmark)
    repository = ConsoleResourceRepository(_Database(connection))
    result = _chart(repository, "equity-null-review", maximum=100)
    assert result is not None
    assert result["coverage"]["source_count"] == 3
    assert [row["point_index"] for row in result["points"]] == [0, 1, 2]
    assert [row["strategy_equity"] for row in result["points"]] == [None, 0, 100]
    assert [row["strategy_normalized"] for row in result["points"]] == [None, None, None]
    assert [row["strategy_drawdown"] for row in result["points"]] == [None, None, 0]
    _assert_selected_values(result["points"], _canonical(connection, "equity-null-review"))
    _assert_extrema(result, _canonical(connection, "equity-null-review"))


def test_exact_trade_pages_reach_last_equity_child_fill_without_duplicates(
    installed_console_read_contract: PostgresEventStore,
) -> None:
    """Walk all 1,538 fills with repeated timestamps and preserve the final exact fill."""
    connection = installed_console_read_contract.connection()
    trades = [
        {"client_order_id": f"equity-fill:{index:04}", "cycle_id": f"cycle:{index}",
         "symbol": "SPY", "side": "buy" if index % 2 else "sell",
         "fill_ts": (START + timedelta(minutes=index // 3)).isoformat(), "fill_qty": 1,
         "fill_price": 100 + index / 10, "fee_amount": 0.1}
        for index in range(1538)
    ]
    _snapshot(connection, "equity-trades-review", [], None, trades)
    database = _Database(connection)
    repository = ConsoleResourceRepository(database)
    pages = [asyncio.run(repository.list_run_trades(run_id="equity-trades-review", limit=50, offset=offset)) for offset in range(0, len(trades), 50)]
    assert all(page is not None and page[1] == len(trades) for page in pages)
    rows = [row for page in pages if page is not None for row in page[0]]
    assert [row["trade_index"] for row in rows] == list(range(len(trades)))
    assert [row["client_order_id"] for row in rows] == [trade["client_order_id"] for trade in trades]
    assert rows[-1]["fill_price"] == trades[-1]["fill_price"]
    assert rows[-1]["fill_ts"] == datetime.fromisoformat(trades[-1]["fill_ts"])
    assert asyncio.run(repository.list_run_trades(run_id="equity-trades-review", limit=50, offset=2000)) == ([], len(trades))
    assert all(database.snapshots)


def test_empty_and_unknown_runs_remain_distinct_for_chart_and_trade_pages(
    installed_console_read_contract: PostgresEventStore,
) -> None:
    """A known zero-evidence run has empty coverage while an absent run remains missing."""
    connection = installed_console_read_contract.connection()
    _snapshot(connection, "empty-equity-review", [], None)
    repository = ConsoleResourceRepository(_Database(connection))
    result = _chart(repository, "empty-equity-review")
    assert result is not None
    assert result["points"] == []
    assert result["coverage"]["source_total"] == 0
    assert result["coverage"]["full_start"] is result["coverage"]["full_end"] is None
    assert asyncio.run(repository.list_run_trades(run_id="empty-equity-review", limit=50, offset=0)) == ([], 0)
    assert _chart(repository, "unknown") is None
    assert asyncio.run(repository.list_run_trades(run_id="unknown", limit=50, offset=0)) is None


def test_chart_unplottable_timestamps_break_segments_before_reduction(
    installed_console_read_contract: PostgresEventStore,
) -> None:
    """Omitted non-null values with missing clocks cannot imply continuous evidence."""
    connection = installed_console_read_contract.connection()
    strategy = [
        {"ts": (START + timedelta(minutes=i)).isoformat() if i != 75 else None, "equity": 10000 + i}
        for i in range(150)
    ]
    _snapshot(connection, "equity-missing-clock", strategy, [{"equity": 20000 + i} for i in range(150)])
    result = _chart(ConsoleResourceRepository(_Database(connection)), "equity-missing-clock", maximum=100)
    assert result is not None
    assert result["coverage"]["source_count"] == 150
    assert len(result["points"]) <= 100
    assert result["points"][0]["point_index"] == 0
    assert result["points"][-1]["point_index"] == 149
    for point in result["points"]:
        assert all(segment == int(point["point_index"] >= 75) for segment in point["segments"].values())


def test_chart_jit_setting_is_restored_after_rollback(
    installed_console_read_contract: PostgresEventStore,
) -> None:
    """A failed chart transaction cannot leave JIT disabled on a reused connection."""
    connection = installed_console_read_contract.connection()
    _snapshot(connection, "equity-jit-rollback", [{"ts": START.isoformat(), "equity": 100}], [])
    original_jit = connection.execute("SHOW jit").fetchone()[0]
    connection.execute("SELECT set_config('jit', 'on', false)")
    database = _Database(connection)

    async def failed_read() -> None:
        async with database.transaction(repeatable_read=True) as snapshot:
            await read_run_chart(snapshot, run_id="equity-jit-rollback", start=None, end=None, max_points=100)
            cursor = await snapshot.execute("SHOW jit")
            assert await cursor.fetchall() == [("off",)]
            raise RuntimeError("consumer failed after chart selection")

    try:
        with pytest.raises(RuntimeError, match="consumer failed"):
            asyncio.run(failed_read())
        assert connection.execute("SHOW jit").fetchone() == ("on",)
    finally:
        connection.execute("SELECT set_config('jit', %s, false)", [original_jit])
