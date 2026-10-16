"""Persist action-aware statistical returns across process restart.

Subject: Data-owned total returns, action revisions and raw price preservation.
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
from trader_research.data import create_equity_return_series, load_equity_return_series
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.trader.market_data.test_corporate_actions import action_inputs


@pytest.mark.postgres
def test_equity_returns_survive_restart_with_actual_values(postgres_settings):
    """A fresh process reads unchanged raw prices, correct returns and exact action provenance."""
    schema = "equity_returns_" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        artifacts = None
        try:
            connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
            artifacts = PostgresResearchArtifactStore(dsn=dsn)
            retention = PostgresEquitySnapshotStore(connection)
            retention.install_schema()
            snapshot, grid, actions = action_inputs()
            snapshot_id = retention.save(snapshot)
            produced = create_equity_return_series(snapshot_id=snapshot_id, snapshot_store=retention,
                        calendar=grid.calendar, actions=actions, interval_minutes=1, artifact_store=artifacts)
            payload = produced["series"]
            script = '''
import json, sys
from trader_research.data import load_equity_return_series
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
request = json.load(sys.stdin)
store = PostgresResearchArtifactStore(dsn=request["dsn"], ensure_schema=False)
try:
    print(json.dumps(load_equity_return_series(series_id=request["id"], artifact_store=store)))
finally:
    store.close()
'''
            result = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn, "id": payload["series_id"]}),
                                    text=True, capture_output=True, check=True)
            restored = json.loads(result.stdout)
            assert restored == payload
            assert [row["raw_close"] for row in restored["series"]["observations"][:3]] == [100, 50, 49]
            assert [row["total_return_index"] for row in restored["series"]["observations"][:3]] == [100, 100, 100]
            assert restored["series"]["action_evidence_id"] == actions.evidence_id
            connection.execute(
                "UPDATE research_artifacts SET payload=jsonb_set(payload, '{series,observations,1,total_return_index}', '999') "
                "WHERE artifact_id=%s", (payload["series_id"],),
            )
            with pytest.raises(ValueError, match="content"):
                load_equity_return_series(series_id=payload["series_id"], artifact_store=artifacts)
        finally:
            if artifacts is not None:
                artifacts.close()
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
