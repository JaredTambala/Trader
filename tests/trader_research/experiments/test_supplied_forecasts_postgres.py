"""Supplied forecast policy comparisons after a real PostgreSQL process restart.

Subject: Exact retained inputs for two deterministic policy consumers.
Level: PostgreSQL persistence and fresh-process service integration.
Collaborators: Canonical artifact store, core prediction batches and simple target rules.
Guarantees: Identical source values and independent targets survive recovery; tampering fails.
Non-goals: Estimator qualification, broker execution or scientific performance.
"""

import json
import subprocess
import sys
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader_research.experiments import retain_forecast_sequence, load_forecast_sequence
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.trader_research.experiments.test_supplied_forecasts import forecast_fixture, two_policies


@pytest.mark.postgres
def test_two_policy_consumers_recover_the_exact_forecast_stream(postgres_settings):
    """Fresh consumers produce the same batches and distinct targets from actual retained forecasts."""
    schema = "forecast_replay_"+uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        artifacts = None
        try:
            connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
            artifacts = PostgresResearchArtifactStore(dsn=dsn)
            sequence = forecast_fixture()
            retain_forecast_sequence(sequence=sequence, artifact_store=artifacts)
            expected = two_policies(sequence)
            script = '''
import json, sys
from trader_research.experiments import load_forecast_sequence
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.trader_research.experiments.test_supplied_forecasts import two_policies
request = json.load(sys.stdin)
store = PostgresResearchArtifactStore(dsn=request["dsn"], ensure_schema=False)
try:
    sequence = load_forecast_sequence(sequence_id=request["id"], artifact_store=store)
    print(json.dumps(two_policies(sequence)))
finally:
    store.close()
'''
            result = subprocess.run([sys.executable, "-c", script],
                input=json.dumps({"dsn": dsn, "id": sequence.sequence_id}), text=True, capture_output=True, check=True)
            assert json.loads(result.stdout) == expected
            assert expected["proportional"][1]["A"] == 2 and expected["capped"][1]["A"] == 1
            connection.execute("UPDATE research_artifacts SET payload=jsonb_set(payload, "
                               "'{sequence,forecasts,0,value}', '999') WHERE artifact_id=%s", (sequence.sequence_id,))
            with pytest.raises(ValueError, match="content"):
                load_forecast_sequence(sequence_id=sequence.sequence_id, artifact_store=artifacts)
        finally:
            if artifacts is not None:
                artifacts.close()
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
