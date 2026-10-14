"""Human comparison retention and atomic candidate creation on real PostgreSQL.

Subject: Accepted brief → exact Data/admitted versions → compatibility → candidate.
Level: HTTP and PostgreSQL integration with fresh-process comparison recovery.
Collaborators: Actual canonical artifact/admission/specification services, real
producer Data projection SQL, Console APIs and guarded PostgreSQL; Data payloads
are deterministic producer-shaped fixtures.
Guarantees: Owner/digest/scope continuity, honest compatibility blockers, atomic
canonical writes, typed projections and exact retry/reopen identity.
Non-goals: Data collection/quality computation, browser UI, source generation,
execution, scientific acceptance and real model or broker behavior.
Cohesion: Shared candidate input setup supports distinct comparison and creation
contracts and their authority/evidence failure cases.
"""

import json
import os
import subprocess
import sys
from uuid import uuid4

from fastapi.testclient import TestClient
import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb
import pytest

from tests.trader_console_api.candidate_support import candidate_fixture
from tests.trader_console_api.repositories.test_strategy_candidates_postgres import candidate_app
from trader.event_store.console_read_contract import CONSOLE_READ_VIEW_SQL
from trader_console_api.data_scope_contracts import BacktestDataScopeHandoff
from trader_console_api.repositories.candidate_authoring_schema import install_candidate_authoring_schema
from trader_console_api.repositories.hypothesis_briefs_schema import install_hypothesis_briefs_schema
from trader_console_api.repositories.saved_data_scopes_schema import install_saved_data_scope_schema
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore

pytestmark = pytest.mark.postgres


@pytest.fixture
def authoring_inputs(postgres_settings, request):
    """Prepare explicit schemas, actual admitted versions and one owned accepted brief/Data pair."""
    dsn = make_conninfo(**postgres_settings)
    source = getattr(request, "param", {}).get("source", "fixture")
    producer_class = getattr(request, "param", {}).get("producer_asset_class", "stock")
    brief_class = getattr(request, "param", {}).get("brief_asset_class", "stock")
    prefix = f"candidate_authoring_{uuid4().hex}"
    store = PostgresResearchArtifactStore(dsn=dsn)
    original = {(r.artifact_type, r.artifact_id) for r in store.list_artifacts()}
    memory, _ = candidate_fixture()
    for record in memory.list_artifacts():
        if record.artifact_type in {"implementation_version", "implementation_validation_report"}:
            store.save_artifact(artifact_type=record.artifact_type, artifact_id=record.artifact_id,
                                domain_owner=record.domain_owner, producer_tool=record.producer_tool,
                                payload=record.payload, source_hash=record.source_hash, status=record.status)
    scope = {"asset_class": producer_class, "symbols": ["AAA"], "timeframe": "1D",
             "requested_window": {"start": "2025-01-01T00:00:00+00:00", "end": "2025-02-01T00:00:00+00:00"},
             "source_filter": source, "dataset_id": prefix, "complete": True, "warnings": []}
    manifest_id, quality_id = f"{prefix}_manifest", f"{prefix}_quality"
    for kind, identity, extras, metadata in (
        ("dataset_manifest", manifest_id, {"total_rows": 32}, {}),
        ("data_quality_report", quality_id, {"total_bars": 32}, {"dataset_manifest_artifact_id": manifest_id}),
    ):
        store.save_artifact(artifact_type=kind, artifact_id=identity, domain_owner="Data", producer_tool="data_fixture",
                            status="captured", payload={"artifact_type": kind, "status": "captured", **scope, **extras}, metadata=metadata)
    with psycopg.connect(dsn) as connection:
        install_hypothesis_briefs_schema(connection)
        install_saved_data_scope_schema(connection)
        install_candidate_authoring_schema(connection)
        connection.execute("CREATE SCHEMA IF NOT EXISTS console_read")
        connection.execute(CONSOLE_READ_VIEW_SQL["data_scope_evidence"])
    try:
        with TestClient(candidate_app(dsn)) as client:
            brief = dict(memory.list_artifacts(artifact_type="hypothesis_card")[0].payload)
            for key in ("artifact_type", "artifact_id", "requested_by", "actor"):
                brief.pop(key)
            brief.update(brief_id=prefix, status="accepted")
            brief["data_requirements"][0]["asset_class"] = brief_class
            brief["data_requirements"][0]["source"] = source
            response = client.post("/api/hypothesis-briefs", json=brief)
            assert response.status_code == 201, response.text
            brief_handoff = response.json()["downstream_handoff"]
            scope_request = {
                "name": prefix, "asset_class": "stock", "symbols": ["AAA"], "timeframe": "1D", "interval": "1D",
                "start": scope["requested_window"]["start"], "end": scope["requested_window"]["end"],
                "source_policy": {"provider": "fixture", "source": source, "allow_fallback": False},
                "research_role": "candidate_authoring", "manifest_artifact_id": manifest_id, "quality_artifact_id": quality_id,
                "evidence_status": "active", "created_by": "operator:jared", "idempotency_key": prefix,
            }
            response = client.post("/api/data-scopes", json=scope_request)
            assert response.status_code == 201, response.text
            saved = response.json()
            handoff = {key: saved[key] for key in BacktestDataScopeHandoff.model_fields}
            strategy = client.get("/api/strategy-candidates/implementations", params={"kind": "strategy"}).json()["items"][0]["selection"]
            risk = client.get("/api/strategy-candidates/implementations", params={"kind": "risk_manager"}).json()["items"][0]["selection"]
            request = {"brief_handoff": brief_handoff, "data_scope": handoff, "strategy": strategy, "risk_managers": [risk],
                       "requirements": {"portfolio_mode": "single_asset", "required_capabilities": ["bounded"]},
                       "risk_requirements": [{"portfolio_mode": "single_asset", "required_capabilities": ["bounded"]}]}
        yield dsn, request
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute("DELETE FROM console_app.candidate_comparisons WHERE payload #>> '{inputs,brief_handoff,brief_id}' = %s", [prefix])
            connection.execute("DELETE FROM console_app.hypothesis_brief_revisions WHERE brief_id = %s", [prefix])
            connection.execute("DELETE FROM console_app.saved_data_scopes WHERE idempotency_key = %s", [prefix])
            for record in store.list_artifacts():
                if (record.artifact_type, record.artifact_id) not in original:
                    connection.execute("DELETE FROM research_artifacts WHERE artifact_type = %s AND artifact_id = %s", [record.artifact_type, record.artifact_id])
        store.close()


def _artifacts(dsn):
    with psycopg.connect(dsn) as connection:
        return connection.execute("SELECT artifact_type, artifact_id, payload, updated_at FROM research_artifacts ORDER BY 1,2").fetchall()


def _compare(client, request):
    response = client.post("/api/strategy-candidates/comparisons", json=request)
    assert response.status_code == 201, response.text
    return response.json()


def _create_request(comparison):
    return {"comparison_id": comparison["comparison_id"], "comparison_payload_sha256": comparison["payload_sha256"],
            "next_decision": "Review a bounded prospective experiment"}


def test_comparison_retains_exact_inputs_and_reopens_without_creating_candidate(authoring_inputs):
    """A fresh process sees identical compatibility and pins; comparison creates no research artifacts."""
    dsn, request = authoring_inputs
    before = _artifacts(dsn)
    with TestClient(candidate_app(dsn)) as client:
        comparison = _compare(client, request)
        assert comparison["eligible"] and not comparison["blockers"]
        assert _compare(client, request) == comparison
        assert client.get(f"/api/strategy-candidates/comparisons/{comparison['comparison_id']}").json() == comparison
    assert _artifacts(dsn) == before
    script = '''import json, os
from fastapi.testclient import TestClient
from tests.trader_console_api.repositories.test_strategy_candidates_postgres import candidate_app
with TestClient(candidate_app(os.environ["CANDIDATE_TEST_DSN"])) as client:
    response = client.get("/api/strategy-candidates/comparisons/" + os.environ["COMPARISON_ID"])
    assert response.status_code == 200, response.text
    print(json.dumps(response.json()))
'''
    completed = subprocess.run([sys.executable, "-c", script], env={**os.environ, "CANDIDATE_TEST_DSN": dsn, "COMPARISON_ID": comparison["comparison_id"]}, capture_output=True, text=True, check=True)
    assert json.loads(completed.stdout) == comparison


def test_unknown_requirements_remain_blocked_and_cannot_create_candidate(authoring_inputs):
    """Unknown capability/portfolio requirements are retained honestly and confer no candidate authority."""
    dsn, request = authoring_inputs
    request["requirements"] = {"portfolio_mode": None, "required_capabilities": []}
    before = _artifacts(dsn)
    with TestClient(candidate_app(dsn)) as client:
        comparison = _compare(client, request)
        assert not comparison["eligible"] and any("unknown" in item for item in comparison["blockers"])
        response = client.post("/api/strategy-candidates", json=_create_request(comparison))
        assert response.status_code == 409
    assert _artifacts(dsn) == before


def test_candidate_creation_retains_brief_data_source_comparison_and_retries(authoring_inputs):
    """One reviewed comparison produces a complete canonical candidate and identical retries append nothing."""
    dsn, request = authoring_inputs
    with TestClient(candidate_app(dsn)) as client:
        comparison = _compare(client, request)
        response = client.post("/api/strategy-candidates", json=_create_request(comparison))
        assert response.status_code == 201, response.text
        created = response.json()
        assert created["idempotent_replay"] is False
        candidate = created["candidate"]
        assert candidate["candidate"]["payload"]["catalogue_comparison"]["human_review"]["comparison_id"] == comparison["comparison_id"]
        assert len(candidate["data_evidence"]) == 2 and not candidate["execution_authorized"]
        before = _artifacts(dsn)
        repeated = client.post("/api/strategy-candidates", json=_create_request(comparison))
        assert repeated.status_code == 201, repeated.text
        assert repeated.json()["idempotent_replay"] is True
        assert repeated.json()["candidate"] == candidate
        assert _artifacts(dsn) == before
    with TestClient(candidate_app(dsn)) as reopened:
        assert reopened.get(f"/api/strategy-candidates/{candidate['candidate_id']}").json() == candidate
    with psycopg.connect(dsn) as connection:
        assert connection.execute("SELECT payload FROM research_strategy_specifications WHERE strategy_specification_id = %s", [candidate["strategy_specification"]["artifact_id"]]).fetchone()[0] == candidate["strategy_specification"]["payload"]


@pytest.mark.parametrize("change", ["review_digest", "data_scope", "admission"])
def test_candidate_create_rejects_changed_review_or_inputs_without_partial_writes(authoring_inputs, change):
    """Changed displayed digests, Data qualification or admission block before any specification is written."""
    dsn, request = authoring_inputs
    with TestClient(candidate_app(dsn)) as client:
        comparison = _compare(client, request)
        command = _create_request(comparison)
        if change == "review_digest":
            command["comparison_payload_sha256"] = "0" * 64
        else:
            with psycopg.connect(dsn) as connection:
                if change == "data_scope":
                    connection.execute("UPDATE console_app.saved_data_scopes SET evidence_status = 'stale', evidence_reason = 'withdrawn' WHERE saved_scope_id = %s", [request["data_scope"]["saved_scope_id"]])
                else:
                    connection.execute("UPDATE research_artifacts SET payload = payload || %s WHERE artifact_type = 'implementation_validation_report' AND artifact_id = %s", [Jsonb({"valid": False}), request["strategy"]["implementation_validation_id"]])
        before = _artifacts(dsn)
        response = client.post("/api/strategy-candidates", json=command)
        assert response.status_code == 409, response.text
        assert _artifacts(dsn) == before


def test_comparison_owner_and_retained_payload_cannot_be_substituted(authoring_inputs):
    """Another owner cannot reopen or use comparison evidence and payload tampering fails closed."""
    dsn, request = authoring_inputs
    with TestClient(candidate_app(dsn)) as client:
        comparison = _compare(client, request)
    path = f"/api/strategy-candidates/comparisons/{comparison['comparison_id']}"
    with TestClient(candidate_app(dsn, "operator:other")) as client:
        assert client.get(path).status_code == 404
        assert client.post("/api/strategy-candidates", json=_create_request(comparison)).status_code == 404
    with psycopg.connect(dsn) as connection:
        connection.execute("UPDATE console_app.candidate_comparisons SET payload = payload || %s WHERE comparison_id = %s", [Jsonb({"eligible": False}), comparison["comparison_id"]])
    with TestClient(candidate_app(dsn)) as client:
        assert client.get(path).status_code == 409


def test_unaccepted_brief_and_missing_comparison_cannot_create_candidate(authoring_inputs):
    """Proposed intent is insufficient and a candidate command must cite an actual retained comparison."""
    dsn, request = authoring_inputs
    with TestClient(candidate_app(dsn)) as client:
        assert client.post("/api/strategy-candidates", json={"comparison_id": "missing", "comparison_payload_sha256": "0" * 64, "next_decision": "Review"}).status_code == 404
        assert client.post("/api/strategy-candidates", json={"next_decision": "Review"}).status_code == 422
        # A new, explicitly proposed human revision is valid authoring but not candidate authority.
        current = client.get(f"/api/hypothesis-briefs/{request['brief_handoff']['brief_id']}").json()["hypothesis_brief"]
        proposed = {key: value for key, value in current.items() if key not in {"artifact_type", "artifact_id", "requested_by", "actor"}}
        proposed.update(revision=2, supersedes_id=current["artifact_id"], status="proposed")
        response = client.post("/api/hypothesis-briefs", json=proposed)
        assert response.status_code == 201, response.text
        request["brief_handoff"] = response.json()["downstream_handoff"]
        before = _artifacts(dsn)
        assert client.post("/api/strategy-candidates/comparisons", json=request).status_code == 409
        assert _artifacts(dsn) == before
