"""Comparison admission shortcuts agree with the canonical producer relation.

Subject: Console run listing and saved-view candidate availability queries.
Level: PostgreSQL integration adapter contract.
Collaborators: Guarded database, real producer views and synchronous Psycopg
connection exposed through a minimal asynchronous adapter.
Guarantees: Scoped run membership is available even without performance; missing
scope, foreign experiment membership and target incompatibility remain explicit.
Non-goals: Performance reconstruction, browser rendering or database pool policy.
"""

import asyncio
from datetime import UTC, datetime
import json
from typing import Any

from psycopg.types.json import Jsonb
import pytest

from trader.event_store import PostgresEventStore
from trader_console_api.repositories.comparison_views import ComparisonViewSession
from trader_console_api.repositories.resources import _RUNS_SQL, _row_dicts
from tests.trader.event_store.test_console_read_contract_postgres import (
    installed_console_read_contract as installed_console_read_contract,
)

pytestmark = pytest.mark.postgres


class _AsyncCursor:
    def __init__(self, cursor: Any) -> None:
        self._cursor = cursor

    async def fetchall(self) -> list[tuple[Any, ...]]:
        return self._cursor.fetchall()


class _AsyncConnection:
    def __init__(self, connection: Any) -> None:
        self._connection = connection
        self.queries: list[str] = []

    async def execute(self, query: str, parameters: list[Any]) -> _AsyncCursor:
        self.queries.append(query)
        return _AsyncCursor(self._connection.execute(query, parameters))


def test_membership_availability_matches_canonical_comparisons_without_performance(
    installed_console_read_contract: PostgresEventStore,
) -> None:
    """Listing and candidates retain canonical admission and target exclusion precedence."""
    connection = installed_console_read_contract.connection()
    start = datetime(2026, 8, 1, tzinfo=UTC)
    scopes = {
        "availability-normal": "scope:a",
        "availability-no-performance": "scope:a",
        "availability-other-scope": "scope:b",
        "availability-no-scope": None,
        "availability-foreign": "scope:a",
    }
    for run_id, fingerprint in scopes.items():
        experiment_id = "foreign-experiment" if run_id == "availability-foreign" else "availability-experiment"
        connection.execute(
            "INSERT INTO runs (run_id,run_type,started_at,status,config_snapshot,symbols) "
            "VALUES (%s,'backtest',%s,'success',%s,ARRAY[]::text[])",
            [run_id, start, Jsonb({})],
        )
        connection.execute(
            "INSERT INTO experiment_runs "
            "(experiment_run_id,experiment_id,run_id,status,created_at,symbols) "
            "VALUES (%s,%s,%s,'success',%s,ARRAY[]::text[])",
            ["membership:" + run_id, experiment_id, run_id, start],
        )
        result: dict[str, Any] = {"review_scope": {"scope_fingerprint": fingerprint}}
        if run_id == "availability-normal":
            result["strategy_performance"] = {"start_equity": 1000, "end_equity": 1100, "total_return": 0.1}
        connection.execute(
            "INSERT INTO metrics_snapshots (run_id,session_id,ts,payload) VALUES (%s,%s,%s,%s)",
            [run_id, run_id, start, json.dumps(result)],
        )
    assert connection.execute(
        "SELECT strategy_total_return FROM console_read.backtest_performance "
        "WHERE run_id='availability-normal'"
    ).fetchone() == (0.1,)
    assert connection.execute(
        "SELECT run_id FROM console_read.backtest_performance WHERE run_id='availability-no-performance'"
    ).fetchall() == []
    canonical = {
        run_id for (run_id,) in connection.execute(
            "SELECT run_id FROM console_read.backtest_comparison_runs "
            "WHERE experiment_id='availability-experiment'"
        ).fetchall()
    }
    assert canonical == {"availability-normal", "availability-no-performance", "availability-other-scope"}
    for target in (None, "availability-normal", "availability-no-scope", "availability-unknown"):
        cursor = connection.execute(
            _RUNS_SQL.format(visibility="TRUE"),
            [target, target, target, "availability-experiment", 20, 0],
        )
        rows = _row_dicts(cursor, cursor.fetchall())
        assert len(rows) == 4
        assert {row["run_id"] for row in rows} == set(scopes) - {"availability-foreign"}
        for row in rows:
            assert row["comparison_projection_available"] is (row["run_id"] in canonical)
            fingerprint = scopes[row["run_id"]]
            if fingerprint is None:
                exclusion = "missing_scope_fingerprint"
            elif target == "availability-unknown":
                exclusion = "target_run_not_found"
            elif target == "availability-no-scope":
                exclusion = "target_missing_scope_fingerprint"
            elif target == "availability-normal" and fingerprint != scopes[target]:
                exclusion = "scope_mismatch"
            else:
                exclusion = None
            assert row["comparison_exclusion_reason"] == exclusion
            assert row["comparison_eligible"] is (exclusion is None)
    adapter = _AsyncConnection(connection)
    candidates = asyncio.run(
        ComparisonViewSession(adapter, "test-scope", "availability-experiment").candidates(tuple(scopes))
    )
    assert set(candidates) == set(scopes) - {"availability-foreign"}
    assert {
        run_id for run_id, candidate in candidates.items() if candidate.projection_available
    } == canonical
    assert all("console_read.backtest_comparison_runs" not in query for query in adapter.queries)
