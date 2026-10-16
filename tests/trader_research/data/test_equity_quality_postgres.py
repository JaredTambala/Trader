"""Persist actual equity defects and eligibility findings across process restart.

Subject: Data-owned observation defects and auditable eligibility findings.
Level: PostgreSQL integration with a fresh child process.
Collaborators: Real core retention, research artifacts and explicit session fixtures.
Guarantees: Computed values, provenance and exclusions survive restart; tampering fails closed.
Non-goals: Provider acquisition, model fitting, execution timing or profitability.
"""

from dataclasses import replace
import json
import subprocess
import sys
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader.market_data.equity.quality import EquityQualityPolicy
from trader_research.data import create_equity_observation_quality, load_equity_observation_quality
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.trader.market_data.test_equity_quality import quality_inputs


@pytest.mark.postgres
def test_equity_quality_survives_restart_with_actual_findings(postgres_settings):
    """A fresh process reads actual zero-volume exclusions and declared decision eligibility."""
    schema = "equity_quality_" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        artifacts = None
        try:
            connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
            artifacts = PostgresResearchArtifactStore(dsn=dsn)
            snapshot, calendar = quality_inputs()
            rows = list(snapshot.bars)
            rows[110] = replace(rows[110], volume=0)
            produced = create_equity_observation_quality(rows=rows, source=snapshot.source, calendar=calendar,
                        policy=EquityQualityPolicy(), artifact_store=artifacts)
            payload = produced["report"]
            script = '''
import json, sys
from trader_research.data import load_equity_observation_quality
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
request = json.load(sys.stdin)
store = PostgresResearchArtifactStore(dsn=request["dsn"], ensure_schema=False)
try:
    print(json.dumps(load_equity_observation_quality(report_id=request["id"], artifact_store=store)))
finally:
    store.close()
'''
            result = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn, "id": payload["report_id"]}),
                                    text=True, capture_output=True, check=True)
            restored = json.loads(result.stdout)
            assert restored == payload
            session = restored["assessment"]["sessions"][0]
            assert session["counts"]["zero_volume"] == 1
            assert session["decision"]["exclusions"] == ["zero_volume"]
            assert not session["decision"]["new_trade_data_eligible"]
            connection.execute(
                "UPDATE research_artifacts SET payload=jsonb_set(payload, '{assessment,sessions,0,decision,new_trade_data_eligible}', 'true') "
                "WHERE artifact_id=%s", (payload["report_id"],),
            )
            with pytest.raises(ValueError, match="content"):
                load_equity_observation_quality(report_id=payload["report_id"], artifact_store=artifacts)
        finally:
            if artifacts is not None:
                artifacts.close()
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
