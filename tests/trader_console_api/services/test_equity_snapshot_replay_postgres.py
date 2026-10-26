"""Retained Console replay under actual PostgreSQL storage mutation.

Subject: Exact snapshot loading and worker replay/persistence isolation.
Level: Guarded PostgreSQL integration in an independently owned schema.
Collaborators: Real snapshot store, worker adapter, core runner and event store.
Guarantees: Mutated ordinary bars cannot alter retained replay; absent or corrupt
retained inputs fail before creating run lifecycle evidence.
Non-goals: Provider data sufficiency, qualification reports, corporate actions,
strategy admission, remote authorization or scientific study acceptance.
"""

import asyncio
from dataclasses import replace
import json
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader.config import build_config
from trader.event_store import PostgresEventStore
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader_console_api.backtest_executor import BacktestDefinitionExecutor
from trader_console_api.equity_snapshot_replay import PostgresEquitySnapshotReplayReader
from trader_standard.catalogue import maintained_catalogue
from tests.trader_console_api.services.test_equity_snapshot_replay import _inputs

pytestmark = pytest.mark.postgres


@pytest.fixture(autouse=True)
def admitted_implementation_boundary(monkeypatch):
    """Isolate replay/runner contracts from separately tested Research admission."""
    monkeypatch.setattr(
        "trader_console_api.backtest_executor._revalidate_implementation_admission",
        lambda config, definition: None,
    )


@pytest.fixture
def replay_store(postgres_settings):
    """Keep all schema creation and mutations in a uniquely owned guarded schema."""
    bootstrap = PostgresEventStore(**postgres_settings)
    bootstrap.close()
    schema = "console_snapshot_replay_" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
        store = None
        try:
            store = PostgresEventStore(dsn=dsn)
            snapshot_store = PostgresEquitySnapshotStore(store.connection())
            snapshot_store.install_schema()
            definition, snapshot = _inputs()
            snapshot_store.save(snapshot)
            yield store, dsn, definition, snapshot
        finally:
            if store is not None:
                store.close()
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


async def _progress(*args):
    pass


def _executor(dsn):
    config = replace(build_config({"market_data": {"asset_class": "stocks", "symbols": ["AAPL"]}}),
        pg_dsn=dsn, event_store="postgres")
    return BacktestDefinitionExecutor(config, maintained_catalogue())


def test_worker_retains_snapshot_prices_when_ordinary_postgres_bars_change(replay_store):
    """Committed replay prices and snapshot ID survive conflicting ordinary market bars."""
    store, dsn, definition, snapshot = replay_store
    for row in snapshot.bars:
        store.record_event("stock_bar_events", {
            "symbol": row.symbol, "timeframe": row.timeframe, "ts": row.ts,
            "ingested_at": row.ts, "open": 900, "high": 901, "low": 899,
            "close": 900, "volume": 100, "trade_count": None, "vwap": None,
            "source": "fixture",
        })
    payload = definition.model_dump()
    payload["initial_positions"] = [{"symbol": "AAPL", "qty": 1, "avg_price": 100}]
    definition = type(definition).model_validate(payload)
    coverage = asyncio.run(PostgresEquitySnapshotReplayReader(dsn).coverage(
        definition.data_scope, lookback_bars=0))
    assert coverage[0].bar_count == 3
    outcome = asyncio.run(_executor(dsn).execute(definition, run_id="retained-postgres", progress=_progress))
    assert outcome.status == "completed"
    connection = store.connection()
    retained_result = json.loads(connection.execute(
        "SELECT payload FROM metrics_snapshots WHERE run_id=%s ORDER BY ts DESC LIMIT 1",
        ("retained-postgres",),
    ).fetchone()[0])
    assert [point["equity"] for point in retained_result["equity_curve"]] == [100_100, 100_130, 100_160]
    assert retained_result["review_scope"]["data_snapshot_id"] == snapshot.snapshot_id
    assert connection.execute("SELECT count(*) FROM runs WHERE run_id=%s AND status='success'",
        ("retained-postgres",)).fetchone()[0] == 1


@pytest.mark.parametrize("damage", ["missing", "corrupt"])
def test_missing_or_corrupt_retention_cannot_start_postgres_execution(replay_store, damage):
    """A valid-looking handoff cannot bypass core digest checks or create a partial run."""
    store, dsn, definition, snapshot = replay_store
    connection = store.connection()
    if damage == "missing":
        connection.execute("DELETE FROM equity_snapshot_bars WHERE snapshot_id=%s", (snapshot.snapshot_id,))
        connection.execute("DELETE FROM equity_snapshot_manifests WHERE snapshot_id=%s", (snapshot.snapshot_id,))
    else:
        connection.execute("UPDATE equity_snapshot_bars SET payload=jsonb_set(payload,'{close}','101') "
            "WHERE snapshot_id=%s AND ordinal=0", (snapshot.snapshot_id,))
    with pytest.raises(ValueError, match="not found|digest"):
        asyncio.run(_executor(dsn).execute(definition, run_id="rejected-snapshot", progress=_progress))
    assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0
