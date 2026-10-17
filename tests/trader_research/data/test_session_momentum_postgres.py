"""Persist session momentum labels across process restart.

Subject: Data-owned session momentum labels, timing, exclusions and raw price preservation.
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
from trader_research.data import create_session_momentum_labels, load_session_momentum_labels
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.trader_research.data.test_session_momentum import momentum_inputs


@pytest.mark.postgres
def test_session_momentum_labels_survive_restart_with_actual_values(postgres_settings):
    """A fresh process reads unchanged raw prices, correct returns and exact action provenance."""
    schema = "session_momentum_labels_" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        artifacts = None
        try:
            connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
            artifacts = PostgresResearchArtifactStore(dsn=dsn)
            retention = PostgresEquitySnapshotStore(connection)
            retention.install_schema()
            snapshot, calendar, actions = momentum_inputs()
            snapshot_id = retention.save(snapshot)
            produced = create_session_momentum_labels(snapshot_id=snapshot_id, snapshot_store=retention,
                calendar=calendar, actions=actions, artifact_store=artifacts)
            payload = produced["series"]
            script = '''
import json, sys
from trader_research.data import load_session_momentum_labels
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
request = json.load(sys.stdin)
store = PostgresResearchArtifactStore(dsn=request["dsn"], ensure_schema=False)
try:
    print(json.dumps(load_session_momentum_labels(series_id=request["id"], artifact_store=store)))
finally:
    store.close()
'''
            result = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn, "id": payload["series_id"]}),
                                    text=True, capture_output=True, check=True)
            restored = json.loads(result.stdout)
            assert restored == payload
            row = restored["series"]["observations"][-1]["executable"]
            assert row["gross_return"] == pytest.approx(489/461-1)
            assert row["horizon_seconds"] == 1680
            assert row["available_at"] == "2023-03-13T20:00:00+00:00"
            assert restored["series"]["source_snapshot_id"] == snapshot_id
            connection.execute(
                "UPDATE research_artifacts SET payload=jsonb_set(payload, '{series,observations,1,executable,gross_return}', '999') "
                "WHERE artifact_id=%s", (payload["series_id"],),
            )
            with pytest.raises(ValueError, match="content"):
                load_session_momentum_labels(series_id=payload["series_id"], artifact_store=artifacts)
        finally:
            if artifacts is not None:
                artifacts.close()
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
