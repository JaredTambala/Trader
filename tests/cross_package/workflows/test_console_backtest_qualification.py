"""Maintained Console backtest journey and explicit outcome-projection matrix.

Subject: Browser-authored maintained Bollinger definition → actual worker → review.
Level: Cross-package PostgreSQL/API/worker/production Next.js/Chromium qualification.
Collaborators: Real Data snapshots, maintained catalogue and core runner. Typed
lineage comes from actual maintained discovery, registration and validation.
Broker rejection uses the actual internal
broker configured to reject; partial/failed use known adapter outcomes.
Guarantees: Exact SQL identity and no duplicate cycles/decisions, explicit risk and
broker distinctions, honest missing-run evidence, and restart-safe observation.
Non-goals: Selectable custom risk profiles, live BTC evidence,
provider access, scientific efficacy, or the newer candidate/research workflow.
Cohesion: One retained run matrix joins browser, worker and SQL assertions.
"""

from copy import deepcopy
from datetime import timedelta
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlparse
from uuid import uuid4

import httpx
import psycopg
import pytest

from trader.event_store.console_read_contract import install_console_read_contract
from trader.event_store.postgres import PostgresEventStore
from trader_research.data import DataInventoryRequest, DataQualityRequest, create_data_research_snapshot
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from trader_console_api.repositories.backtest_definitions_schema import install_backtest_definition_schema
from trader_console_api.repositories.backtest_executions_schema import install_backtest_execution_schema
from trader_console_api.repositories.saved_data_scopes_schema import install_saved_data_scope_schema
from trader_console_api.worker import deterministic_execution_run_id
from tests.cross_package.qualification.support.postgres_verification import assert_verification_database, load_test_settings
from tests.cross_package.workflows.console_stack import REPO_ROOT, free_port, server
from tests.cross_package.workflows.test_console_execution_to_review import BASE_TS
from trader_console_api.repositories.implementation_admissions_schema import install_implementation_admission_schema

pytestmark = pytest.mark.postgres
PROCESS = "tests.cross_package.workflows.console_backtest_qualification_process"


def _ingredients(dsn, symbol):
    events = PostgresEventStore(dsn=dsn)
    artifacts = PostgresResearchArtifactStore(dsn=dsn)
    try:
        with psycopg.connect(dsn) as connection:
            prices = [100.0] * 21 + [80.0, 90.0, 100.0, 102.0, 101.0, 99.0, 104.0, 103.0]
            for index, price in enumerate(prices):
                ts = BASE_TS + timedelta(minutes=index - 21)
                connection.execute("INSERT INTO crypto_bar_events (symbol,timeframe,ts,ingested_at,open,high,low,close,volume,source) "
                    "VALUES (%s,'1Min',%s,%s,%s,%s,%s,%s,1000,'fixture')", [symbol, ts, ts, price, price + 1, price - 1, price])
            install_console_read_contract(connection)
            for install in (install_saved_data_scope_schema, install_backtest_definition_schema, install_backtest_execution_schema, install_implementation_admission_schema):
                install(connection)
        scope = dict(symbols=(symbol,), asset_class="crypto", timeframe="1Min", start=BASE_TS,
                     end=BASE_TS + timedelta(minutes=7), source="fixture")
        snapshot = create_data_research_snapshot(event_store=events, inventory_request=DataInventoryRequest(**scope),
            quality_request=DataQualityRequest(**scope), requested_by="backtest-qualification", actor="Data Agent", artifact_store=artifacts)
        assert snapshot.ok, snapshot.errors
        return {"name": symbol, "asset_class": "crypto", "symbols": [symbol], "timeframe": "1Min", "interval": "1Min",
            "start": scope["start"].isoformat(), "end": scope["end"].isoformat(),
            "source_policy": {"provider": "fixture", "source": "fixture", "allow_fallback": False},
            "research_role": "backtest_authoring", "manifest_artifact_id": snapshot.artifacts["dataset_manifest"]["metadata"]["id"],
            "quality_artifact_id": snapshot.artifacts["data_quality_report"]["metadata"]["id"],
            "evidence_status": "active", "created_by": "human:backtest-qualification", "idempotency_key": symbol}
    finally:
        events.close()
        artifacts.close()


def _admit_profiles(client, choices):
    """Actually register and validate exact server-maintained identities over HTTP."""
    discovered = client.get("/api/backtests/maintained-implementations")
    assert discovered.status_code == 200, discovered.text
    profiles = {(item["implementation_kind"], item["profile_id"]): item for item in discovered.json()["items"]}
    lineages = {}
    for kind, profile_id in choices:
        profile = profiles[(kind, profile_id)]
        response = client.post(f"/api/backtests/maintained-implementations/{kind}/{profile_id}/admissions", json={
            "idempotency_key": f"qualification:{kind}:{profile_id}",
            "catalogue_version": profile["catalogue_version"],
            "expected_implementation_version_id": profile["implementation_version_id"],
            "expected_source_hash": profile["source_hash"],
        })
        assert response.status_code in {200, 201}, response.text
        receipt = response.json()
        assert receipt["status"] == "admitted", receipt
        assert receipt["profile"]["validation_report"]["status"] == "passed"
        reopened = client.get(f"/api/backtests/implementation-admissions/{receipt['admission_id']}")
        assert reopened.status_code == 200 and reopened.json()["profile"] == receipt["profile"]
        lineages[(kind, profile_id)] = receipt["profile"]["lineage"]
    return lineages


def _canonical_definition(scope, lineages):
    """Build authoring intent exclusively from exact saved scope and real admissions."""
    handoff = {key: scope[key] for key in (
        "saved_scope_id", "fingerprint", "asset_class", "symbols", "universe", "timeframe", "interval",
        "start", "end", "source_policy", "manifest_artifact_id", "quality_artifact_id", "evidence_status", "evidence_reason",
    )}
    return {
        "display_name": "Canonical maintained qualification", "strategy_profile_id": "bollinger_band",
        "strategy_catalogue_version": "standard-1", "strategy_parameters": {
            "period": 3, "stddev_multiplier": 1, "target_qty_when_long": 1},
        "strategy_implementation_lineage": lineages[("strategy", "bollinger_band")],
        "risk_profile_id": "max_orders_per_run", "risk_catalogue_version": "standard-1",
        "risk_parameters": {"limit": 10},
        "risk_implementation_lineage": lineages[("risk_manager", "max_orders_per_run")],
        "asset_class": scope["asset_class"], "symbols": scope["symbols"], "timeframe": scope["timeframe"],
        "start": scope["start"], "end": scope["end"], "initial_cash": 100_000,
        "data_scope": handoff, "resource_limits": {"max_cycles": 100, "max_bars": 1000, "timeout_seconds": 120},
    }


def _worker(environment, case):
    result = subprocess.run([sys.executable, "-m", PROCESS, case], cwd=REPO_ROOT,
        env=environment, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr


def _browser(environment, phase):
    subprocess.run(["npm", "run", "test:e2e", "--", "tests/e2e/maintained-backtest.spec.ts"],
        cwd=REPO_ROOT / "apps/trader-console", env={**environment, "BACKTEST_QUALIFICATION_PHASE": phase},
        check=True, timeout=180)


def _reconcile(dsn, execution):
    with psycopg.connect(dsn) as connection:
        run_id = execution["run_id"]
        bound = connection.execute("SELECT d.fingerprint,e.definition_fingerprint,e.run_id FROM console_app.backtest_definitions d "
            "JOIN console_app.backtest_executions e ON e.scope_id=d.scope_id AND e.definition_id=d.definition_id "
            "AND e.definition_revision=d.revision WHERE e.execution_id=%s", [execution["execution_id"]]).fetchone()
        assert bound == (execution["definition_fingerprint"], execution["definition_fingerprint"], run_id)
        assert run_id == deterministic_execution_run_id(execution["execution_id"], execution["definition_fingerprint"])
        runs = connection.execute("SELECT count(*) FROM runs WHERE run_id=%s", [run_id]).fetchone()[0]
        cycles = connection.execute("SELECT count(*),count(DISTINCT cycle_id),count(DISTINCT decision_ts) FROM run_events WHERE run_id=%s", [run_id]).fetchone()
        decisions = connection.execute("SELECT count(*),count(DISTINCT risk_decision_id) FROM risk_decisions WHERE run_id=%s", [run_id]).fetchone()
        duplicates = connection.execute("SELECT cycle_id,client_order_id,manager_position,count(*) FROM risk_decisions WHERE run_id=%s GROUP BY 1,2,3 HAVING count(*)>1", [run_id]).fetchall()
        assert cycles[0] == cycles[1] == cycles[2]
        assert decisions[0] == decisions[1] and not duplicates
        assert runs == (0 if execution["status"] in {"partial", "failed"} else 1)
        if runs:
            assert cycles[0] == 8
        return {"run_rows": runs, "cycles": list(cycles), "risk_decisions": list(decisions)}


def test_maintained_backtest_browser_and_outcome_matrix(tmp_path):
    """Join browser authoring, real worker risk outcomes, explicit failures and fresh-process recovery."""
    if os.environ.get("BACKTEST_QUALIFICATION_REQUIRED") != "1":
        pytest.skip("Set BACKTEST_QUALIFICATION_REQUIRED=1 with guarded PostgreSQL and Chromium")
    postgres = load_test_settings()
    assert postgres is not None, "Required qualification needs PG_TEST_*"
    assert_verification_database(postgres)
    scope_request = _ingredients(postgres.conninfo(), f"QUAL-{uuid4().hex[:8].upper()}/USD")
    app = REPO_ROOT / "apps/trader-console"
    api_port, web_port = free_port(), free_port()
    if os.environ.get("BACKTEST_QUALIFICATION_REUSE_BUILD") == "1":
        manifest = json.loads((app / ".next/routes-manifest.json").read_text())
        rewrites = [rule for rules in manifest["rewrites"].values() for rule in rules]
        api_port = urlparse(next(rule["destination"] for rule in rewrites if rule["source"] == "/api/context")).port
    api_origin, web_origin = f"http://127.0.0.1:{api_port}", f"http://127.0.0.1:{web_port}"
    inputs_path, receipt_path = tmp_path / "inputs.json", tmp_path / "receipt.json"
    environment = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src"), "BACKTEST_QUALIFICATION_SCOPE": f"qualification-{uuid4().hex}",
        "BACKTEST_QUALIFICATION_API_PORT": str(api_port), "BACKTEST_QUALIFICATION_INPUTS": str(inputs_path),
        "BACKTEST_QUALIFICATION_RECEIPT": str(receipt_path), "CONSOLE_TEST_WEB_ORIGIN": web_origin,
        "TRADER_CONSOLE_API_ORIGIN": api_origin, "NEXT_TELEMETRY_DISABLED": "1"}
    if os.environ.get("BACKTEST_QUALIFICATION_REUSE_BUILD") != "1":
        subprocess.run(["npm", "run", "build"], cwd=app, env=environment, check=True, timeout=240)
    api_command = [sys.executable, "-m", PROCESS, "api"]
    matrix = {}
    with server(["npm", "run", "start", "--", "--port", str(web_port)], web_origin, cwd=app, environment=environment):
        with server(api_command, f"{api_origin}/health/ready", environment=environment):
            with httpx.Client(base_url=api_origin, timeout=20) as client:
                saved = client.post("/api/data-scopes", json=scope_request)
                assert saved.status_code == 201, saved.text
                scope = saved.json()
                lineages = _admit_profiles(client, (("strategy", "bollinger_band"),
                                                   ("risk_manager", "max_orders_per_run")))
                definition = _canonical_definition(scope, lineages)
                inputs_path.write_text(json.dumps({"scope": scope, "definition": definition}))
                _browser(environment, "author")
                receipt = json.loads(receipt_path.read_text())
                _worker(environment, "maintained")
                for case in ("maintained", "no_trade", "risk_block", "broker_reject", "partial", "failed"):
                    if case == "maintained":
                        queued = receipt["execution"]
                    else:
                        payload = deepcopy(definition)
                        payload["display_name"] = case
                        if case == "no_trade":
                            payload["strategy_parameters"] = {"period": 3, "stddev_multiplier": 10, "target_qty_when_long": 1}
                        if case == "risk_block":
                            payload.update(risk_profile_id="max_orders_per_run", risk_parameters={"limit": 0},
                                risk_implementation_lineage=lineages[("risk_manager", "max_orders_per_run")])
                        created = client.post("/api/backtests/definitions", json=payload)
                        assert created.status_code == 201, created.text
                        queued_response = client.post("/api/backtests/executions", json={"definition_id": created.json()["definition_id"], "idempotency_key": case})
                        assert queued_response.status_code == 202, queued_response.text
                        queued = queued_response.json()
                        _worker(environment, case)
                    terminal = client.get(f"/api/backtests/executions/{queued['execution_id']}").json()
                    assert terminal["status"] == (case if case in {"partial", "failed"} else "completed"), terminal
                    detail_response = client.get(f"/api/runs/{terminal['run_id']}")
                    detail = detail_response.json() if detail_response.status_code == 200 else None
                    if case in {"partial", "failed"}:
                        assert detail_response.status_code == 404
                    else:
                        assert detail_response.status_code == 200, detail_response.text
                        if case == "maintained":
                            assert detail["fills"]
                        if case in {"no_trade", "risk_block", "broker_reject"}:
                            assert not detail["fills"]
                        outcomes = {item["outcome"] for item in detail["risk_decisions"]}
                        if case == "risk_block":
                            assert "rejected" in outcomes, detail["risk_decisions"]
                        if case == "broker_reject":
                            assert "approved" in outcomes and detail["orders"], detail
                            assert any(order.get("status") == "rejected" for order in detail["orders"]), detail["orders"]
                    matrix[case] = {"execution": terminal, "detail": detail, "sql": _reconcile(postgres.conninfo(), terminal)}
                # Invalid catalogue and changed Data scope never persist a definition.
                for key, value in (("strategy_profile_id", "unknown"), ("symbols", ["OTHER/USD"])):
                    invalid = {**definition, key: value}
                    rejected = client.post("/api/backtests/definitions", json=invalid)
                    assert rejected.status_code == 422, rejected.text
                replay = client.post("/api/backtests/executions", json={"definition_id": receipt["definition"]["definition_id"],
                    "idempotency_key": receipt["execution"]["idempotency_key"]})
                assert replay.json()["execution_id"] == receipt["execution"]["execution_id"]
                _worker(environment, "maintained")
                receipt_path.write_text(json.dumps({**receipt, "matrix": matrix}))
                _browser(environment, "review")
        with server(api_command, f"{api_origin}/health/ready", environment=environment):
            _browser(environment, "review")
            for case, retained in matrix.items():
                assert _reconcile(postgres.conninfo(), retained["execution"]) == retained["sql"], case
    report = {"matrix": matrix, "api_worker_browser_restart": True, "limitations": [
        "Synthetic bars; no live BTC comparability or profitability claim",
        "Maintained implementation admissions run actual canonical registration and validation",
        "Transformation/early-block remain explicit deterministic core unit tests in tests/trader/cycle/test_risk.py",
        "Broker rejection uses the actual internal broker configured to reject through a declared construction seam",
        "Partial/failed are known adapter outcomes with no fabricated producer run"]}
    Path(os.environ.get("BACKTEST_QUALIFICATION_EVIDENCE_PATH", str(tmp_path / "verifier.json"))).write_text(json.dumps(report, sort_keys=True))


def test_canonical_admission_worker_executes_and_reopens_run(postgres_settings):
    """Real admitted maintained code executes once and reopens with exact retained lineage."""
    postgres = load_test_settings()
    assert postgres is not None
    assert_verification_database(postgres)
    scope_request = _ingredients(postgres.conninfo(), f"ADMIT-{uuid4().hex[:8].upper()}/USD")
    api_port = free_port()
    origin = f"http://127.0.0.1:{api_port}"
    environment = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src"),
        "BACKTEST_QUALIFICATION_SCOPE": f"admission-worker-{uuid4().hex}",
        "BACKTEST_QUALIFICATION_API_PORT": str(api_port)}
    with server([sys.executable, "-m", PROCESS, "api"], f"{origin}/health/ready", environment=environment):
        with httpx.Client(base_url=origin, timeout=40) as client:
            lineages = _admit_profiles(client, (("strategy", "bollinger_band"), ("risk_manager", "max_orders_per_run")))
            saved = client.post("/api/data-scopes", json=scope_request)
            assert saved.status_code == 201, saved.text
            payload = _canonical_definition(saved.json(), lineages)
            preflight = client.post("/api/backtests/preflight", json=payload)
            assert preflight.status_code == 200 and preflight.json()["valid"], preflight.text
            created = client.post("/api/backtests/definitions", json=payload)
            assert created.status_code == 201, created.text
            command = {"definition_id": created.json()["definition_id"], "idempotency_key": "canonical-worker"}
            queued = client.post("/api/backtests/executions", json=command)
            assert queued.status_code == 202, queued.text
            _worker(environment, "maintained")
            terminal = client.get(f"/api/backtests/executions/{queued.json()['execution_id']}").json()
            assert terminal["status"] == "completed", terminal
            detail = client.get(f"/api/runs/{terminal['run_id']}")
            assert detail.status_code == 200 and detail.json()["fills"], detail.text
            replay = client.post("/api/backtests/executions", json=command)
            assert replay.json()["execution_id"] == queued.json()["execution_id"]
            _worker(environment, "maintained")
            assert _reconcile(postgres.conninfo(), terminal)["run_rows"] == 1
            frozen = client.get(f"/api/backtests/definitions/{command['definition_id']}").json()["definition"]
            assert frozen["strategy_implementation_lineage"] == lineages[("strategy", "bollinger_band")]
            assert frozen["risk_implementation_lineage"] == lineages[("risk_manager", "max_orders_per_run")]
