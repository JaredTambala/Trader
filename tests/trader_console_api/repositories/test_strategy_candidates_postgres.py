"""PostgreSQL candidate inspection through authenticated HTTP contracts.

Subject: Exact owner-authorized candidate reads and durable recovery.
Level: API integration over actual PostgreSQL with a fresh-process HTTP read.
Collaborators: Canonical research producers, Psycopg pool, FastAPI route/service/repository.
Guarantees: Exact lineage, redaction, authority, missing/stale failures and read-only SQL.
Non-goals: Browser rendering, candidate execution, model qualification or profit claims.
Cohesion: The module shares one exact candidate fixture and changes one dependency
at a time; each failure is asserted at the outward HTTP boundary.
"""

from contextlib import asynccontextmanager
import json
import os
import subprocess
import sys
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool
import pytest

from tests.trader_console_api.candidate_support import candidate_fixture
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from trader_console_api.repositories.database import ConsoleDatabase
from trader_console_api.repositories.candidate_authoring import CandidateAuthoringRepository
from trader_console_api.repositories.hypothesis_briefs import HypothesisBriefRepository
from trader_console_api.repositories.saved_data_scopes import SavedDataScopeRepository
from trader_console_api.repositories.strategy_candidates import StrategyCandidateRepository
from trader_console_api.routers.strategy_candidates import router
from trader_console_api.routers.hypothesis_briefs import router as brief_router
from trader_console_api.routers.saved_data_scopes import router as scope_router
from trader_console_api.services.hypothesis_briefs import HypothesisBriefService
from trader_console_api.services.saved_data_scopes import SavedDataScopeService
from trader_console_api.services.strategy_candidates import StrategyCandidateService
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore

pytestmark = pytest.mark.postgres


def candidate_app(dsn: str, principal: str | None = "operator:jared") -> FastAPI:
    """Compose the actual candidate HTTP boundary over one isolated test database."""
    settings = ConsoleApiSettings.from_environment({
        "TRADER_CONSOLE_DATABASE_URL": dsn,
        "TRADER_CONSOLE_SCOPE_ID": "00000000-0000-0000-0000-000000000368",
        "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest",
    })

    @asynccontextmanager
    async def lifespan(app):
        async with AsyncConnectionPool(dsn, min_size=1, max_size=2, open=False) as pool:
            database = ConsoleDatabase(pool, settings)
            app.state.strategy_candidate_service = StrategyCandidateService(StrategyCandidateRepository(database), CandidateAuthoringRepository(database, str(settings.scope.scope_id)))
            app.state.hypothesis_brief_service = HypothesisBriefService(HypothesisBriefRepository(database, str(settings.scope.scope_id)))
            app.state.saved_data_scope_service = SavedDataScopeService(SavedDataScopeRepository(database, str(settings.scope.scope_id)))
            yield

    class Authentication:
        async def authenticate(self, _request):
            return TraderPrincipal(principal_id=principal)

    app = FastAPI(lifespan=lifespan)
    if principal is not None:
        app.state.authentication_provider = Authentication()
    app.include_router(router)
    app.include_router(brief_router)
    app.include_router(scope_router)
    return app


@pytest.fixture
def candidate_database(postgres_settings):
    """Seed a complete canonical candidate in a uniquely owned test schema."""
    schema = f"candidate_read_{uuid4().hex}"
    with psycopg.connect(**postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    dsn = make_conninfo(**postgres_settings, options=f"-csearch_path={schema}")
    store = PostgresResearchArtifactStore(dsn=dsn)
    memory, identity = candidate_fixture()
    try:
        for record in memory.list_artifacts():
            store.save_artifact(
                artifact_type=record.artifact_type, artifact_id=record.artifact_id, payload=record.payload,
                domain_owner=record.domain_owner, producer_tool=record.producer_tool, requested_by=record.requested_by,
                actor=record.actor, source_hash=record.source_hash, status=record.status, metadata=record.metadata,
            )
        yield dsn, identity
    finally:
        store.close()
        with psycopg.connect(**postgres_settings, autocommit=True) as connection:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def test_candidate_read_retains_exact_lineage_and_reopens_in_fresh_process(candidate_database):
    """The same complete, source-free evidence survives a new API process without writes."""
    dsn, identity = candidate_database
    with psycopg.connect(dsn) as connection:
        before = connection.execute("SELECT artifact_type,artifact_id,payload,updated_at FROM research_artifacts ORDER BY 1,2").fetchall()
    with TestClient(candidate_app(dsn)) as client:
        response = client.get(f"/api/strategy-candidates/{identity}")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["candidate_id"] == identity
    assert result["execution_authorized"] is False
    assert result["brief"]["payload"]["revision"] == 1
    assert len(result["implementations"]) == 2
    assert all(item["payload"]["source_hash"] for item in result["implementations"])
    assert "source_code" not in response.text
    assert response.headers["cache-control"] == "no-store"
    reader = '''import json, os
from fastapi.testclient import TestClient
from tests.trader_console_api.repositories.test_strategy_candidates_postgres import candidate_app
with TestClient(candidate_app(os.environ["CANDIDATE_TEST_DSN"])) as client:
    response = client.get("/api/strategy-candidates/" + os.environ["CANDIDATE_TEST_ID"])
    assert response.status_code == 200, response.text
    print(json.dumps(response.json()))
'''
    completed = subprocess.run([sys.executable, "-c", reader], env={**os.environ, "CANDIDATE_TEST_DSN": dsn, "CANDIDATE_TEST_ID": identity}, capture_output=True, text=True, check=True)
    assert json.loads(completed.stdout) == result
    with psycopg.connect(dsn) as connection:
        after = connection.execute("SELECT artifact_type,artifact_id,payload,updated_at FROM research_artifacts ORDER BY 1,2").fetchall()
    assert after == before


@pytest.mark.parametrize(("principal", "status"), [(None, 401), ("agent:strategy", 403), ("operator:other", 403)])
def test_candidate_read_requires_authenticated_brief_owner(candidate_database, principal, status):
    """Missing authentication, agent identity and another human never expose lineage."""
    dsn, identity = candidate_database
    with TestClient(candidate_app(dsn, principal)) as client:
        response = client.get(f"/api/strategy-candidates/{identity}")
    assert response.status_code == status
    assert "question" not in response.json()


@pytest.mark.parametrize("kind", ["strategy_candidate_handoff", "hypothesis_card", "strategy_specification", "risk_stack_specification", "implementation_version", "implementation_validation_report"])
def test_altered_candidate_dependency_fails_closed(candidate_database, kind):
    """Changing retained content cannot be hidden behind an admitted candidate label."""
    dsn, identity = candidate_database
    changes = {
        "strategy_candidate_handoff": {"next_decision": "changed"},
        "hypothesis_card": {"question": "changed"},
        "strategy_specification": {"parameters": {"changed": 1}},
        "risk_stack_specification": {"execution_assumptions": {"changed": True}},
        "implementation_version": {"source_code": "raise RuntimeError('must never execute')"},
        "implementation_validation_report": {"status": "blocked", "blockers": ["admission withdrawn"]},
    }
    with psycopg.connect(dsn) as connection:
        connection.execute("UPDATE research_artifacts SET payload = payload || %s WHERE artifact_type = %s", [Jsonb(changes[kind]), kind])
    with TestClient(candidate_app(dsn)) as client:
        response = client.get(f"/api/strategy-candidates/{identity}")
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "candidate_evidence_incompatible"


def test_missing_exact_candidate_and_dependency_have_distinct_failures(candidate_database):
    """An unknown ID is not replaced by a recent candidate and absent source fails closed."""
    dsn, identity = candidate_database
    with TestClient(candidate_app(dsn)) as client:
        assert client.get("/api/strategy-candidates/unknown").status_code == 404
        with psycopg.connect(dsn) as connection:
            connection.execute("DELETE FROM research_artifacts WHERE artifact_type = 'implementation_version'")
        response = client.get(f"/api/strategy-candidates/{identity}")
    assert response.status_code == 409


@pytest.mark.parametrize(("column", "value"), [("domain_owner", "data"), ("status", "blocked"), ("source_hash", "altered")])
def test_changed_record_provenance_is_not_hidden_by_valid_payload(candidate_database, column, value):
    """The public response rejects changed owner, admission status or retained source digest."""
    dsn, identity = candidate_database
    with psycopg.connect(dsn) as connection:
        connection.execute(sql.SQL("UPDATE research_artifacts SET {} = %s WHERE artifact_type = 'implementation_version'").format(sql.Identifier(column)), [value])
    with TestClient(candidate_app(dsn)) as client:
        response = client.get(f"/api/strategy-candidates/{identity}")
    assert response.status_code == 409


def test_candidate_alias_cannot_substitute_for_canonical_identity(candidate_database):
    """Duplicating a valid payload under a different row ID is never an exact candidate."""
    dsn, identity = candidate_database
    with psycopg.connect(dsn) as connection:
        connection.execute("UPDATE research_artifacts SET artifact_id = 'candidate-alias' WHERE artifact_id = %s", [identity])
    with TestClient(candidate_app(dsn)) as client:
        response = client.get("/api/strategy-candidates/candidate-alias")
    assert response.status_code == 409


def test_missing_research_storage_is_actionable(candidate_database):
    """Unavailable canonical storage returns 503 without creating replacement tables."""
    dsn, identity = candidate_database
    with psycopg.connect(dsn) as connection:
        connection.execute("ALTER TABLE research_artifacts RENAME TO retained_research_artifacts")
    with TestClient(candidate_app(dsn)) as client:
        response = client.get(f"/api/strategy-candidates/{identity}")
    assert response.status_code == 503
    assert response.json()["code"] == "candidate_storage_unavailable"


def test_altered_implementation_authority_is_not_projected(candidate_database):
    """An unchanged source digest cannot authorize a tampered execution policy."""
    dsn, identity = candidate_database
    with psycopg.connect(dsn) as connection:
        connection.execute("UPDATE research_artifacts SET payload = payload || %s WHERE artifact_type = 'implementation_version'", [Jsonb({"policy": {"live_trading_allowed": True}})])
    with TestClient(candidate_app(dsn)) as client:
        response = client.get(f"/api/strategy-candidates/{identity}")
    assert response.status_code == 409


def test_implementation_discovery_paginates_exact_admitted_choices(candidate_database):
    """Discovery returns exact source-free selections, preserves kind and honors page bounds."""
    dsn, _ = candidate_database
    with TestClient(candidate_app(dsn)) as client:
        response = client.get("/api/strategy-candidates/implementations", params={"kind": "strategy", "limit": 1})
        assert response.status_code == 200, response.text
        page = response.json()
        assert page["page"]["total"] == 1
        assert page["items"][0]["status"] == "admitted"
        assert page["items"][0]["selection"]["source_hash"]
        assert "source_code" not in response.text
        assert client.get("/api/strategy-candidates/implementations", params={"offset": 1}).json()["items"] == []
        risk = client.get("/api/strategy-candidates/implementations", params={"kind": "risk_manager"})
        assert risk.json()["items"][0]["implementation_kind"] == "risk_manager"
        assert client.get("/api/strategy-candidates/implementations", params={"limit": 51}).status_code == 422


@pytest.mark.parametrize("change", ["missing", "stale", "failed"])
def test_implementation_discovery_never_selects_unproven_admission(candidate_database, change):
    """Absent, changed-source and failed admission remain visible without selectable pins."""
    dsn, _ = candidate_database
    with psycopg.connect(dsn) as connection:
        if change == "missing":
            connection.execute("DELETE FROM research_artifacts WHERE artifact_type = 'implementation_validation_report'")
        elif change == "stale":
            connection.execute("UPDATE research_artifacts SET payload = payload || %s WHERE artifact_type = 'implementation_version'", [Jsonb({"source_code": "raise RuntimeError('never execute')"})])
        else:
            connection.execute("UPDATE research_artifacts SET status = 'blocked', payload = payload || %s WHERE artifact_type = 'implementation_validation_report'", [Jsonb({"status": "blocked", "blockers": ["failed admission"]})])
    with TestClient(candidate_app(dsn)) as client:
        response = client.get("/api/strategy-candidates/implementations")
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["status"] == "unavailable" and item["selection"] is None and item["blockers"]
