"""Public Python authoring through retained canonical backtests.

Subject: Researcher edit/admit/execute/reopen journey.
Level: PostgreSQL, real managed-worker and fresh-process integration.
Collaborators: Public runnable example, real snapshot/event/artifact stores and
canonical strategy/risk/backtest specification services; controlled test prices.
Guarantees: Entry and risk edits affect actual fills and account arithmetic;
trial state resets; source/input/result identities survive process restart.
Non-goals: Scientific E1 efficacy, provider data suitability or browser authoring.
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

from examples.python_research_journey import run_journey
from trader_research.experiments import get_backtest_results, create_backtest_specification
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore


@pytest.mark.postgres
def test_python_authoring_executes_and_reopens(postgres_settings, tmp_path):
    """Actual fills match independent price/fee arithmetic across edits and fresh trials."""
    dsn = make_conninfo(**postgres_settings)
    receipt = run_journey(dsn)
    try:
        results = {label: row["result"] for label, row in receipt["runs"].items()}
        for label, qty in (("base", 2), ("repeat", 2), ("risk_edit", 1)):
            result = results[label]
            assert len(result["trades"]) == 1
            trade = result["trades"][0]
            assert trade["side"] == "buy"
            assert trade["fill_ts"] == "2026-01-05T15:01:00+00:00"
            assert trade["fill_qty"] == qty
            assert trade["raw_fill_price"] == 102
            assert trade["fill_price"] == pytest.approx(102 * 1.001)
            assert trade["fee_amount"] == 1
            assert result["net_qty"] == qty
            assert result["total_fees"] == 1
            expected_cash = 1000 - qty * 102 * 1.001 - 1
            assert result["equity_curve"][-1]["equity"] == pytest.approx(expected_cash + qty * 102)
        assert results["entry_edit"]["trades"] == []
        assert results["entry_edit"]["net_qty"] == 0
        assert results["entry_edit"]["equity_curve"][-1]["equity"] == 1000
        assert len({r["run_id"] for r in receipt["runs"].values()}) == 4
        store = PostgresResearchArtifactStore(dsn=make_conninfo(dsn, options=f"-c search_path={receipt['schema']}"), ensure_schema=False)
        try:
            run = get_backtest_results(run_id=receipt["runs"]["base"]["run_id"], artifact_store=store).data["backtest_run"]
            spec = run["bundle"]["provenance"]["backtest_specification"]
            manifest = dict(spec["dataset"]["payload"])
            manifest.pop("equity_snapshot_id")
            rejected = create_backtest_specification(
                strategy_specification_validation_ref=spec["strategy_specification_validation_id"],
                dataset_manifest=manifest, data_quality_report=spec["data_quality"]["payload"],
                assumptions=spec["assumptions"], artifact_store=store)
            assert not rejected.ok
            assert "retained timed equity snapshot" in rejected.errors[0]["message"]
        finally:
            store.close()
        path = tmp_path / "receipt.json"
        path.write_text(json.dumps(receipt))
        process = subprocess.run([sys.executable, "examples/python_research_journey.py", "--reopen", str(path)],
            env={**os.environ, "TRADER_RESEARCH_DSN": dsn}, capture_output=True, text=True,
            timeout=60, check=True, cwd=Path(__file__).resolve().parents[3])
        reopened = json.loads(process.stdout)
        assert reopened["status"] == "reopened"
        assert set(reopened["run_ids"]) == {r["run_id"] for r in receipt["runs"].values()}
        with psycopg.connect(make_conninfo(dsn, options=f"-c search_path={receipt['schema']}")) as connection:
            for label, expected in (("base", 1), ("repeat", 1), ("risk_edit", 1), ("entry_edit", 0)):
                count = connection.execute("SELECT count(*) FROM fill_events WHERE run_id=%s",
                    (receipt["runs"][label]["run_id"],)).fetchone()[0]
                assert count == expected
    finally:
        with psycopg.connect(dsn, autocommit=True) as connection:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(receipt["schema"])))
