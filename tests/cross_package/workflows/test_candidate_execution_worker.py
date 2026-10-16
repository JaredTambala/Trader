"""Human admission to real durable worker and BacktestRunner execution.

Subject: Canonical candidate approval/job request controls isolated runtime execution.
Level: Cross-package API, Research worker and actual PostgreSQL integration.
Collaborators: Real public APIs, canonical artifact stores, worker and BacktestRunner;
local deterministic bars and admitted no-order strategy exercise runtime plumbing.
Guarantees: Exact run identity survives restart/retry; stale source/runtime blocks before execution.
Non-goals: Scientific evidence, market feed qualification, strategy profitability or browser UI.
"""

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import psycopg
from psycopg.types.json import Jsonb
import pytest

from trader.event_store import PostgresEventStore
from trader_console_api.data_scope_contracts import BacktestDataScopeHandoff
from trader_research.data import DataInventoryRequest, DataQualityRequest, create_data_research_snapshot
from tests.trader_console_api.repositories.test_strategy_candidates_postgres import candidate_app
from trader_console_api.worker import deterministic_research_run_id
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.trader_console_api.repositories.test_candidate_authoring_postgres import authoring_inputs  # noqa: F401
from tests.trader_console_api.repositories.test_candidate_executions_postgres import approved_execution_inputs, execution_app, CODE, ENVIRONMENT

pytestmark = pytest.mark.postgres


@pytest.fixture(autouse=True)
def clean_jobs(postgres_settings):
    """Keep this dedicated worker campaign independent of unrelated queued fixture requests."""
    with psycopg.connect(**postgres_settings) as connection:
        existing = connection.execute("SELECT job_id FROM research_jobs").fetchall() if connection.execute("SELECT to_regclass('research_jobs')").fetchone()[0] else []
        if existing:
            pytest.fail("Worker qualification requires an empty job queue in its dedicated guarded database")
    yield
    with psycopg.connect(**postgres_settings) as connection:
        connection.execute("DELETE FROM research_job_transitions")
        connection.execute("DELETE FROM research_jobs")
        connection.execute("DELETE FROM console_app.candidate_executions")


def _run_worker(dsn, *, code=CODE):
    """Use the maintained operational entrypoint in a fresh interpreter."""
    subprocess.run([sys.executable, "-m", "trader_console_api.research_worker_entrypoint", "--once"],
        env={**os.environ, "TRADER_CONSOLE_DATABASE_URL": dsn,
             "TRADER_CONSOLE_SCOPE_ID": "00000000-0000-0000-0000-000000000368",
             "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest", "TRADER_CONSOLE_RESEARCH_CODE_IDENTITY": code,
             "TRADER_CONSOLE_RESEARCH_ENVIRONMENT_IDENTITY": ENVIRONMENT},
        capture_output=True, text=True, check=True, timeout=60)


def _verify_publication_replay(dsn, job_id, run_reference, outcome_reference):
    """Re-publication preserves timestamps and rejects a partial or tampered receipt."""
    from dataclasses import replace
    from psycopg.rows import dict_row
    from trader_research.experiments.job_handoff import ExperimentJobRequest
    from trader_research.experiments.manual_outcomes import publish_manual_experiment_outcome
    from trader_research.foundation import json_payload_hash, parse_research_artifact_uri
    from trader_research.governance import ArtifactReportRef, ExperimentProtocol, ResearchIssue, ResearchJobStatus
    from trader_research.infrastructure.postgres import PostgresResearchJobStore
    store = PostgresResearchArtifactStore(dsn=dsn)
    with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as connection:
        job = PostgresResearchJobStore(connection).load(job_id)
        kind, identity = parse_research_artifact_uri(job.request_ref)
        request = ExperimentJobRequest.from_dict(store.load_artifact(kind, identity))
        protocol = ExperimentProtocol.from_dict(store.load_artifact("experiment_protocol", request.approved_protocol_ref.artifact_id))
        before = connection.execute("SELECT artifact_id,payload,updated_at FROM research_artifacts WHERE artifact_type IN ('workflow_plan','workflow_outcome') ORDER BY 1").fetchall()
        for status in (ResearchJobStatus.PARTIAL, ResearchJobStatus.FAILED):
            with pytest.raises(ValueError, match="job/request"):
                publish_manual_experiment_outcome(job=replace(job, status=status, blockers=(ResearchIssue("execution_incomplete", "Execution was not completed"),)), request=request, protocol=protocol,
                    run_ref=ArtifactReportRef.from_dict(run_reference), artifact_store=store)
        repeated = publish_manual_experiment_outcome(job=job, request=request, protocol=protocol,
            run_ref=ArtifactReportRef.from_dict(run_reference), artifact_store=store)
        assert repeated.to_dict() == outcome_reference
        assert connection.execute("SELECT artifact_id,payload,updated_at FROM research_artifacts WHERE artifact_type IN ('workflow_plan','workflow_outcome') ORDER BY 1").fetchall() == before
        run = store.load_artifact("backtest_run", run_reference["artifact_id"])
        partial = {**run, "status": "partial"}
        connection.execute("UPDATE research_artifacts SET payload=%s WHERE artifact_type='backtest_run' AND artifact_id=%s", [Jsonb(partial), run_reference["artifact_id"]])
        try:
            reference = {**run_reference, "metadata": {"payload_sha256": json_payload_hash(partial)}}
            with pytest.raises(ValueError, match="completed run"):
                publish_manual_experiment_outcome(job=job, request=request, protocol=protocol,
                    run_ref=ArtifactReportRef.from_dict(reference), artifact_store=store)
        finally:
            connection.execute("UPDATE research_artifacts SET payload=%s WHERE artifact_type='backtest_run' AND artifact_id=%s", [Jsonb(run), run_reference["artifact_id"]])
        assert connection.execute("SELECT artifact_id,payload,updated_at FROM research_artifacts WHERE artifact_type IN ('workflow_plan','workflow_outcome') ORDER BY 1").fetchall() == before
    store.close()


@pytest.mark.parametrize("drift", [None, "source", "worker", "adapted", "capped"])
def test_worker_executes_exact_candidate_or_blocks_drift(authoring_inputs, drift):  # noqa: F811
    """Actual runner writes one exact receipt; changed source/build never invokes the producer."""
    dsn, inputs = authoring_inputs
    events = PostgresEventStore(dsn=dsn)
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    for index in range(32):
        ts = start + timedelta(days=index)
        events.record_event("stock_bar_events", {"symbol": "AAA", "timeframe": "1Day", "ts": ts, "ingested_at": ts,
            "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 1000.0, "source": "fixture"})
    artifacts = PostgresResearchArtifactStore(dsn=dsn)
    if drift == "adapted":
        from trader_research.experiments import register_strategy_implementation, validate_strategy_implementation
        original = artifacts.load_artifact("implementation_version", inputs["strategy"]["implementation_version_id"])
        adapted = register_strategy_implementation(name="bounded-worker-adaptation", version="2",
            source_code=original["source_code"].replace("candidate:1", "candidate:bounded:2"), factory_name="build_strategy",
            parameter_schema=original["parameter_schema"], capabilities=["bounded"], authoring_origin="bounded_adaptation",
            metadata={"portfolio_mode": "single_asset", "parent_implementation_version_id": original["implementation_version_id"]}, artifact_store=artifacts)
        assert adapted.ok, adapted.errors
        identity = adapted.data["implementation_version"]["implementation_version_id"]
        admitted = validate_strategy_implementation(implementation_version_id=identity, artifact_store=artifacts)
        assert admitted.ok, admitted.errors
        with TestClient(candidate_app(dsn)) as client:
            selections = client.get("/api/strategy-candidates/implementations", params={"kind": "strategy"}).json()["items"]
            inputs["strategy"] = next(item["selection"] for item in selections if item["selection"]["implementation_version_id"] == identity)
    data = create_data_research_snapshot(event_store=events,
        inventory_request=DataInventoryRequest(symbols=("AAA",), asset_class="stock", timeframe="1Day", start=start, end=start + timedelta(days=31)),
        quality_request=DataQualityRequest(symbols=("AAA",), asset_class="stock", timeframe="1Day", start=start, end=start + timedelta(days=31)),
        requested_by="worker-qualification", actor="Data Agent", artifact_store=artifacts)
    assert data.ok, data.errors
    manifest_id = data.artifacts["dataset_manifest"]["metadata"]["id"]
    quality_id = data.artifacts["data_quality_report"]["metadata"]["id"]
    brief = dict(artifacts.load_artifact("hypothesis_card", inputs["brief_handoff"]["brief_ref"]["artifact_id"]))
    for key in ("artifact_type", "artifact_id", "requested_by", "actor"):
        brief.pop(key, None)
    brief.update(revision=2, supersedes_id=inputs["brief_handoff"]["brief_ref"]["artifact_id"])
    brief["scope"].update(source_policy=None, timeframe="1Day")
    brief["data_requirements"][0]["timeframe"] = "1Day"
    brief["data_requirements"][0]["source"] = None
    with TestClient(candidate_app(dsn)) as client:
        accepted = client.post("/api/hypothesis-briefs", json=brief)
        assert accepted.status_code == 201, accepted.text
        inputs["brief_handoff"] = accepted.json()["downstream_handoff"]
        scope = {key: value for key, value in inputs["data_scope"].items() if key not in ("saved_scope_id", "fingerprint")}
        scope.update(name=brief["brief_id"] + "_unfiltered", research_role="execution_qualification",
            created_by="operator:jared", idempotency_key=brief["brief_id"] + "_unfiltered",
            source_policy={"provider": "alpaca", "source": None, "allow_fallback": False}, timeframe="1Day", interval="1Day",
            manifest_artifact_id=manifest_id, quality_artifact_id=quality_id)
        saved = client.post("/api/data-scopes", json=scope)
        assert saved.status_code == 201, saved.text
        inputs["data_scope"] = {key: saved.json()[key] for key in BacktestDataScopeHandoff.model_fields}
    artifacts.close()
    events.close()
    candidate, request = approved_execution_inputs(dsn, inputs, adapted=drift == "adapted", max_bars=5 if drift == "capped" else 1000)
    path = f"/api/strategy-candidates/{candidate['candidate_id']}/executions"
    with TestClient(execution_app(dsn)) as client:
        queued = client.post(path, json=request)
        assert queued.status_code == 201, queued.text
        job = queued.json()
    if drift == "source":
        with psycopg.connect(dsn) as connection:
            connection.execute("UPDATE research_artifacts SET payload=payload || %s WHERE artifact_type='implementation_version' AND artifact_id=%s",
                [Jsonb({"source_code": "raise RuntimeError('must not execute changed source')"}), inputs["strategy"]["implementation_version_id"]])
    _run_worker(dsn, code="different-build" if drift == "worker" else CODE)
    with TestClient(execution_app(dsn)) as client:
        response = client.get(path + "/" + job["job_id"])
        assert response.status_code == 200, response.text
        terminal = response.json()
        assert terminal["attempt"] == 1
        if drift in {"source", "worker"}:
            assert terminal["status"] == "failed", terminal
            assert terminal["blockers"] and not terminal["produced_artifact_refs"]
            with psycopg.connect(dsn) as connection:
                assert connection.execute("SELECT count(*) FROM research_artifacts WHERE artifact_type='workflow_outcome' AND payload->>'workflow_id'=%s", [job["job_id"]]).fetchone()[0] == 0
        else:
            assert terminal["status"] == "succeeded", str(terminal["blockers"])
            run_id = deterministic_research_run_id(job["job_id"], job["request_digest"])
            assert terminal["produced_artifact_refs"][0]["artifact_id"] == run_id
            replay = client.post(path, json=request)
            assert replay.status_code == 200 and replay.json()["status"] == "succeeded", replay.text
            with psycopg.connect(dsn) as connection:
                assert connection.execute("SELECT count(*) FROM runs WHERE run_id=%s", [run_id]).fetchone()[0] == 1
                payload = connection.execute("SELECT payload FROM research_artifacts WHERE artifact_type='backtest_run' AND artifact_id=%s", [run_id]).fetchone()[0]
                assert payload["status"] == "passed", payload
                # The final interval-start daily bar completes after the inclusive window end.
                assert payload["bundle"]["result"]["total_runs"] == (5 if drift == "capped" else 31)
                outcome_ref = next(ref for ref in terminal["produced_artifact_refs"] if ref["artifact_type"] == "workflow_outcome")
                outcome = connection.execute("SELECT payload FROM research_artifacts WHERE artifact_type='workflow_outcome' AND artifact_id=%s", [outcome_ref["artifact_id"]]).fetchone()[0]
                assert outcome["status"] == "blocked" and outcome["review_verdict_refs"] == []
                assert {issue["code"] for issue in outcome["blockers"]} == {"evaluation_review_not_assessed", "adversarial_review_not_assessed"}
                assert all(issue["details"]["job_request_sha256"] == job["request_digest"] for issue in outcome["blockers"])
            _verify_publication_replay(dsn, job["job_id"], terminal["produced_artifact_refs"][0], outcome_ref)
            basis = client.get(f"/api/runs/{run_id}/decision-basis")
            assert basis.status_code == 200 and basis.json()["status"] == "available", basis.text
            assert basis.json()["permitted_outcomes"] == ["reject", "refine"]
            assert basis.json()["evidence"]["blocked_evidence"]["scientific_review_status"] == "not_assessed"
            decision_request = {**basis.json()["evidence"], "decision_id": "manual-decision-" + job["job_id"], "revision": 1,
                "outcome": "reject", "rationale": "Reject this exploratory result while reviews remain unavailable",
                "limitations": ["Scientific reviews remain not_assessed"]}
            decision = client.post(f"/api/runs/{run_id}/next-decisions", json=decision_request)
            assert decision.status_code == 201, decision.text
            script = """import json,os
from fastapi.testclient import TestClient
from tests.trader_console_api.repositories.test_candidate_executions_postgres import execution_app
with TestClient(execution_app(os.environ['MANUAL_DSN'])) as client:
 response=client.get('/api/runs/'+os.environ['MANUAL_RUN']+'/decision-basis')
 assert response.status_code==200,response.text
 print(json.dumps(response.json()))
"""
            reopened = subprocess.run([sys.executable, "-c", script], env={**os.environ, "MANUAL_DSN": dsn, "MANUAL_RUN": run_id},
                capture_output=True, text=True, check=True, timeout=45)
            assert json.loads(reopened.stdout) == basis.json()
            _run_worker(dsn)
            assert client.get(path + "/" + job["job_id"]).json() == terminal
