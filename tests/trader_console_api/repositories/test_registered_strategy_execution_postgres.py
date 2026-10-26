"""Registered Python selection through the existing ordinary Console execution path.

Subject: Repository-authored source -> real managed admission -> Console definition -> named producer.
Level: Guarded PostgreSQL, actual Linux isolation, API and worker integration.
Collaborators: Existing editable example, canonical registration/validation, maintained risk and core accounting.
Guarantees: Source-free exact choices, configured parameters, named review/restart, immutable source revisions,
    and rejection of forged keys/source pins before producer execution.
Non-goals: Browser authoring, scientific approval, server import authority or an alternative runner.
"""

import asyncio
import json
import os
import subprocess
import sys

from fastapi.testclient import TestClient
import psycopg
import pytest

from examples.python_research_journey import ORDER, submit_revision
from trader_console_api.contracts import BacktestPreflightRequest
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.trader.event_store.test_console_read_contract_postgres import installed_console_read_contract as installed_console_read_contract
from tests.trader_console_api.repositories.test_named_experiment_publication_postgres import (
    publication as publication, _app, _post, _experiment, _submit, _worker,
)

pytestmark = pytest.mark.postgres


def test_repository_python_registration_configuration_execution_and_exact_reopening(publication):
    """A real registered version runs with selected quantity in its named experiment and reopens unchanged."""
    dsn, scope, config, maintained = publication
    store = PostgresResearchArtifactStore(dsn=dsn, ensure_schema=False)
    try:
        registration = subprocess.run(
            [sys.executable, "-m", "examples.register_console_strategy", "--threshold", "1000"],
            env={**os.environ, "TRADER_CONSOLE_DATABASE_URL": dsn}, capture_output=True, text=True, timeout=60,
        )
        assert registration.returncode == 0, registration.stderr
        registered = json.loads(registration.stdout)
        assert registered["status"] == "passed"
        identity = registered["implementation_version_id"]
        with TestClient(_app(dsn, scope), headers={"Authorization": "fixture-human"}) as client:
            discovery = client.get("/api/strategy-candidates/implementations", params={"kind": "strategy", "limit": 50})
            assert discovery.status_code == 200, discovery.text
            assert "source_code" not in discovery.text and "python_bundle" not in discovery.text
            selected = next(item for item in discovery.json()["items"] if item["implementation_version_id"] == identity)
            assert selected["status"] == "admitted" and selected["execution_profile"] == "linux_bwrap"
            assert selected["parameter_schema"]["properties"]["qty"]["default"] == 4
            draft = {key: value for key, value in maintained["definition"].items() if key in BacktestPreflightRequest.model_fields}
            draft.update(display_name="Registered repository idea", strategy_profile_id=selected["lineage"]["profile_id"],
                strategy_catalogue_version="registered-python-1", strategy_parameters={"qty": 2},
                strategy_implementation_lineage=selected["lineage"])
            preflight = _post(client, "/api/backtests/preflight", draft, 200)
            assert preflight["valid"], preflight
            assert any("per_symbol" in issue["message"] and "lookback 1" in issue["message"] for issue in preflight["issues"])
            saved = _post(client, "/api/backtests/definitions", draft)
            experiment = _experiment(client, "registered")
            command = _submit(client, saved["definition_id"], experiment, "registered-run")
            assert asyncio.run(_worker(dsn, scope, config).run_once())
            receipt = client.get("/api/backtests/executions/" + command["execution_id"]).json()
            assert receipt["status"] == "completed", receipt
            detail = client.get("/api/runs/" + receipt["run_id"])
            assert detail.status_code == 200 and detail.json()["run"]["experiment_id"] == experiment, detail.text
            trades = client.get("/api/runs/" + receipt["run_id"] + "/trades").json()
            assert trades["page"]["total"] == 1 and trades["items"][0]["fill_qty"] == 2
            assert detail.json()["scope"]["saved_scope_id"] == maintained["definition"]["data_scope"]["saved_scope_id"]
            bad_hash = {**draft, "strategy_implementation_lineage": {
                **selected["lineage"], "source_hash": "f" * 64,
                "validation_report": {**selected["lineage"]["validation_report"], "source_hash": "f" * 64},
            }}
            assert not _post(client, "/api/backtests/preflight", bad_hash, 200)["valid"]
            changed = submit_revision(store, "strategy", 106, (ORDER,), previous=identity)
            assert changed.ok, changed.errors
            changed_identity = changed.data["implementation_version"]["implementation_version_id"]
            assert changed_identity != identity
            forged_key = {**draft, "strategy_profile_id": "registered:" + changed_identity}
            assert not _post(client, "/api/backtests/preflight", forged_key, 200)["valid"]
        with TestClient(_app(dsn, scope), headers={"Authorization": "fixture-human"}) as restarted:
            assert restarted.get("/api/backtests/definitions/" + saved["definition_id"]).json() == saved
            assert restarted.get("/api/runs/" + receipt["run_id"]).json() == detail.json()
        with psycopg.connect(dsn) as connection:
            assert connection.execute("SELECT count(*) FROM public.runs WHERE run_id=%s", [receipt["run_id"]]).fetchone() == (1,)
            assert connection.execute("SELECT count(*) FROM research_artifacts WHERE artifact_type='backtest_run'").fetchone() == (0,)
    finally:
        store.close()
