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
import io
import os
import re
from pathlib import Path
import subprocess
import sys

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader_research.experiments import (get_backtest_results, create_backtest_specification,
    run_backtest_specification, research_logging)
from trader_logging import RuntimeLogger, LogConfig
from trader.config import build_config
from trader.event_store import PostgresEventStore
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader_research.foundation.artifacts import ResearchArtifactStoreError
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore


def _rendered_records(text, log_format):
    """Decode either renderer so the same semantic oracle qualifies both."""
    if log_format == "json":
        return [json.loads(line) for line in text.splitlines()]
    rows = []
    for line in text.splitlines():
        match = re.fullmatch(
            r"(\S+) (\S+) (\S+) (\S+) message=(.*?) schema_version=1 correlation=(.*?) fields=(.*)",
            line,
        )
        assert match, line
        timestamp, level, component, event, message, correlation, fields = match.groups()
        rows.append({"timestamp": timestamp, "level": level, "component": component,
                     "event": event, "message": json.loads(message),
                     "correlation": json.loads(correlation), "fields": json.loads(fields)})
    return rows


@pytest.mark.postgres
@pytest.mark.parametrize("log_format", ["human", "json"])
@pytest.mark.parametrize("buffered", [False, True])
def test_python_authoring_executes_and_reopens(postgres_settings, tmp_path, monkeypatch, log_format, buffered):
    """Actual fills match independent price/fee arithmetic across edits and fresh trials."""
    dsn = make_conninfo(**postgres_settings)
    path = tmp_path / "receipt.json"
    process = subprocess.run([sys.executable, "examples/python_research_journey.py", "--output", str(path),
        "--log-format", log_format, *(["--buffered"] if buffered else [])], env={**os.environ, "TRADER_RESEARCH_DSN": dsn},
        capture_output=True, text=True, timeout=240, check=False, cwd=Path(__file__).resolve().parents[3])
    (tmp_path / "journey.stderr").write_text(process.stderr)
    assert process.returncode == 0, "Journey failed; inspect retained journey.stderr"
    receipt = json.loads(path.read_text())
    stdout = json.loads(process.stdout)
    logs = _rendered_records(process.stderr, log_format)
    (tmp_path / "journey.stderr").write_text(process.stderr)
    assert stdout["schema"] == receipt["schema"]
    try:
        names = [row["event"] for row in logs]
        assert "research.admission.rejected" in names
        assert "research.expected_rejection" in names
        assert "research.execution.failed" not in names
        assert names.count("research.run_persisted") == 4
        assert len({row["correlation"]["operation_id"] for row in logs}) == 1
        for run in receipt["runs"].values():
            events = [row for row in logs if row["correlation"].get("run_id") == run["run_id"]]
            events_names = [row["event"] for row in events]
            assert events_names.index("backtest.completed") < events_names.index("research.run_persisted")
            progress = next(row for row in events if row["event"] == "backtest.progress")
            assert progress["fields"]["elapsed_seconds"] >= 0
            assert progress["fields"]["decision_ts"]
            assert progress["fields"]["computed_cycles"] == progress["fields"]["processed"]
            completion = run["result"]["completion"]
            assert completion["run_id"] == run["run_id"]
            assert completion["mode"] == ("ordered" if buffered else "synchronous")
            if buffered:
                assert completion["required_sequence"] > completion["after_sequence"]
                assert progress["fields"]["accepted_sequence"] >= progress["fields"]["committed_sequence"]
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
            stream = io.StringIO()
            sink = RuntimeLogger("test", LogConfig("INFO", "json"), stream)
            scoped = make_conninfo(dsn, options=f"-c search_path={receipt['schema']}")
            events = PostgresEventStore(dsn=scoped)
            try:
                with psycopg.connect(scoped, autocommit=True) as connection, research_logging(sink):
                    arguments = dict(event_store=events, config=build_config({"broker": {"type": "noop"},
                        "market_data": {"source": "noop"}}), artifact_store=store,
                        snapshot_store=PostgresEquitySnapshotStore(connection),
                        backtest_specification_validation_ref=run["backtest_specification_validation_id"])
                    reused = run_backtest_specification(**arguments, run_id=run["run_id"])
                    assert reused.ok and reused.data["backtest_run"] == run
                    original_save = store.save_artifact
                    def fail_result_save(**kwargs):
                        """Fail canonical result persistence after real replay finishes."""
                        if kwargs["artifact_type"] == "backtest_run":
                            raise ResearchArtifactStoreError("secret-persistence-canary")
                        return original_save(**kwargs)
                    with monkeypatch.context() as patch:
                        patch.setattr(store, "save_artifact", fail_result_save)
                        failed = run_backtest_specification(**arguments, run_id=receipt["schema"] + "_save_failure")
                    assert not failed.ok
                    assert failed.errors[0]["code"] == "backtest_run_persistence_failed"
                    retry = run_backtest_specification(**arguments, run_id=receipt["schema"] + "_save_failure")
                    assert not retry.ok
                    assert retry.errors[0]["code"] == "backtest_specification_execution_ambiguous"
                (tmp_path / "reuse-and-persistence-failure.jsonl").write_text(stream.getvalue())
                evidence = [json.loads(line) for line in stream.getvalue().splitlines()]
                names = [row["event"] for row in evidence]
                assert names.count("research.run_reused") == 1
                assert names.count("backtest.started") == 1  # Only the new, unsaved run executed.
                assert "backtest.completed" in names and "research.execution.failed" in names
                assert "research.run_persisted" not in names
                assert "secret-persistence-canary" not in stream.getvalue()
                assert sink.failure_count == 0
            finally:
                events.close()
        finally:
            store.close()
        path = tmp_path / "receipt.json"
        path.write_text(json.dumps(receipt))
        process = subprocess.run([sys.executable, "examples/python_research_journey.py", "--reopen", str(path), "--log-format", log_format],
            env={**os.environ, "TRADER_RESEARCH_DSN": dsn}, capture_output=True, text=True,
            timeout=60, check=True, cwd=Path(__file__).resolve().parents[3])
        reopened = json.loads(process.stdout)
        reopen_logs = _rendered_records(process.stderr, log_format)
        (tmp_path / "reopen.stderr").write_text(process.stderr)
        assert sum(row["event"] == "research.reopen.completed" for row in reopen_logs) == 4
        assert not any(row["event"] == "backtest.started" for row in reopen_logs)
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
