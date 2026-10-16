"""Persist actual derived session grids across process restart.

Subject: Data-owned grid production from retained inputs and durable reread.
Level: PostgreSQL integration with a fresh child process.
Collaborators: Real core retention, research artifacts and explicit session fixtures.
Guarantees: Computed values, provenance and exclusions survive restart; tampering fails closed.
Non-goals: Provider acquisition, model fitting, execution timing or profitability.
"""

import json
import subprocess
import sys
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader_research.data import create_session_observation_grid, load_session_observation_grid
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.trader.market_data.test_sessions import session_inputs


@pytest.mark.postgres
def test_session_grid_survives_restart_with_actual_values(postgres_settings):
    """A fresh process reads persisted computed OHLC and exact calendar provenance."""
    schema = "session_grid_" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        artifacts = None
        try:
            connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
            artifacts = PostgresResearchArtifactStore(dsn=dsn)
            retention = PostgresEquitySnapshotStore(connection)
            retention.install_schema()
            snapshot, calendar = session_inputs([
                {"date": "2023-07-03", "open": "09:30", "close": "13:00"},
                {"date": "2023-07-05", "open": "09:30", "close": "16:00"},
            ])
            snapshot_id = retention.save(snapshot)
            produced = create_session_observation_grid(snapshot_id=snapshot_id, snapshot_store=retention,
                        calendar=calendar, artifact_store=artifacts)
            payload = produced["grid"]
            assert payload["complete_intervals"] == 11
            assert payload["partial_intervals"] == 2
            script = '''
import json, sys
from trader_research.data import load_session_observation_grid
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
request = json.load(sys.stdin)
store = PostgresResearchArtifactStore(dsn=request["dsn"], ensure_schema=False)
try:
    print(json.dumps(load_session_observation_grid(grid_id=request["id"], artifact_store=store)))
finally:
    store.close()
'''
            result = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn, "id": payload["grid_id"]}),
                                    text=True, capture_output=True, check=True)
            restored = json.loads(result.stdout)
            assert restored == payload
            assert restored["grid"]["observations"][0]["close"] == 159.5
            assert restored["grid"]["calendar_id"] == calendar.calendar_id
            connection.execute(
                "UPDATE research_artifacts SET payload=jsonb_set(payload, '{grid,observations,0,close}', '999') "
                "WHERE artifact_id=%s", (payload["grid_id"],),
            )
            with pytest.raises(ValueError, match="digest"):
                load_session_observation_grid(grid_id=payload["grid_id"], artifact_store=artifacts)
        finally:
            if artifacts is not None:
                artifacts.close()
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
