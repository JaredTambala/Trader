"""Frozen study enforcement through actual managed canonical execution.

Subject: Prospective choices, producer fills and durable study/run linkage.
Level: PostgreSQL integration and fresh-process restart.
Collaborators: Real admitted custom Python, retained snapshots, artifact/event stores.
Guarantees: Changed costs block; permitted fills and immutable study IDs survive restart.
Non-goals: Statistical efficacy, full-cohort quality or final-use ledger.
"""

import json
import os
from pathlib import Path
import subprocess
import sys

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader_research.experiments import load_study_protocol
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore


@pytest.mark.postgres
def test_frozen_study_executes_and_reopens(postgres_settings, tmp_path):
    """The frozen declaration is pinned in an actual two-share delayed fill and survives restart."""
    dsn = make_conninfo(**postgres_settings)
    process = subprocess.run([sys.executable, "-m", "examples.frozen_study", "--log-format", "json"],
        env={**os.environ, "TRADER_RESEARCH_DSN": dsn}, capture_output=True, text=True,
        timeout=180, check=True, cwd=Path(__file__).resolve().parents[3])
    receipt = json.loads(process.stdout)
    schema = receipt["schema"]
    scoped = make_conninfo(dsn, options=f"-c search_path={schema}")
    try:
        logs = [json.loads(line) for line in process.stderr.splitlines()]
        names = [row["event"] for row in logs]
        assert "research.expected_rejection" in names
        assert names.count("research.run_persisted") == 1
        assert "research.execution.failed" not in names
        protocol, run = receipt["protocol"], receipt["run"]
        trade = run["bundle"]["result"]["trades"][0]
        assert trade["fill_qty"] == 2
        assert trade["fill_ts"] == "2026-01-05T15:01:00+00:00"
        assert trade["fill_price"] == pytest.approx(102*1.001)
        assert trade["fee_amount"] == 1
        spec = run["bundle"]["provenance"]["backtest_specification"]
        assert spec["assumptions"]["study"]["protocol_id"] == protocol["protocol_id"]
        assert spec["dataset"]["payload"]["equity_snapshot_id"]
        assert "frozen design" in receipt["rejected_cost_change"][0]["message"]
        script = '''
import json,os
from trader_research.experiments import load_study_protocol
from trader_research.experiments import get_backtest_results
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
store=PostgresResearchArtifactStore(dsn=os.environ["STUDY_TEST_DSN"],ensure_schema=False)
try:
 p=load_study_protocol(protocol_id=os.environ["STUDY_TEST_ID"],artifact_store=store)
 r=get_backtest_results(run_id=os.environ["STUDY_TEST_RUN"],artifact_store=store)
 assert r.ok
 print(json.dumps({"protocol":p,"run":r.data["backtest_run"]}))
finally:
 store.close()
'''
        result = subprocess.run([sys.executable, "-c", script], text=True, capture_output=True, timeout=60, check=True,
            env={**os.environ, "STUDY_TEST_DSN": scoped, "STUDY_TEST_ID": protocol["protocol_id"], "STUDY_TEST_RUN": run["run_id"]},
            cwd=Path(__file__).resolve().parents[3])
        reopened = json.loads(result.stdout)
        assert reopened == {"protocol": protocol, "run": run}
        (tmp_path/"study-protocol-receipt.json").write_text(json.dumps(receipt, indent=2))
        with psycopg.connect(scoped, autocommit=True) as connection:
            connection.execute("UPDATE research_artifacts SET payload=jsonb_set(payload,'{design,null_hypothesis}','\"changed\"') WHERE artifact_id=%s", (protocol["protocol_id"],))
        store = PostgresResearchArtifactStore(dsn=scoped, ensure_schema=False)
        try:
            with pytest.raises(ValueError, match="content"):
                load_study_protocol(protocol_id=protocol["protocol_id"], artifact_store=store)
        finally:
            store.close()
    finally:
        with psycopg.connect(dsn, autocommit=True) as connection:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
