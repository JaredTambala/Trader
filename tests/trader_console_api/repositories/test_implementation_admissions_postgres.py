"""Subject: explicit human maintained implementation admission over PostgreSQL.

Level: Guarded integration with actual Research registration/validation and SQL.
Collaborators: Real pool, schema, projection writers and maintained factories;
injected authenticated human, no prepared passed reports or browser import paths.
Guarantees: Read-only discovery, bounded exact source commands, owner/scope receipts,
retry identity, fresh composition reopen, atomic rollback and drift rejection.
Non-goals: Broker access, scientific strategy acceptance or browser layout.
Cohesion: One isolated schema and finite catalogue support all command contracts.
"""

from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg_pool import AsyncConnectionPool
import pytest

from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from trader_console_api.repositories.database import ConsoleDatabase
from trader_console_api.repositories.implementation_admissions import ImplementationAdmissionRepository
from trader_console_api.repositories.implementation_admissions_schema import install_implementation_admission_schema
from trader_console_api.routers.implementation_admissions import router
from trader_console_api.services.implementation_admissions import ImplementationAdmissionService
from trader_research.infrastructure.postgres.artifact_store import RESEARCH_ARTIFACT_SCHEMA_STATEMENTS

pytestmark = pytest.mark.postgres


def admission_app(dsn, scope, owner="human:jared"):
    """Compose actual command SQL and authentication without unrelated API resources."""
    settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": dsn,
        "TRADER_CONSOLE_SCOPE_ID": scope, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
    @asynccontextmanager
    async def lifespan(app):
        async with AsyncConnectionPool(dsn, min_size=1, max_size=2, open=False) as pool:
            app.state.implementation_admission_service = ImplementationAdmissionService(
                ImplementationAdmissionRepository(ConsoleDatabase(pool, settings), scope))
            yield
    class Authentication:
        async def authenticate(self, request):
            return TraderPrincipal(principal_id=owner)
    app = FastAPI(lifespan=lifespan)
    if owner:
        app.state.authentication_provider = Authentication()
    app.include_router(router)
    return app


@pytest.fixture
def admission_database(postgres_settings):
    """Install only test-owned Research evidence and unique-scope Console receipts."""
    schema, scope = "admission_" + uuid4().hex, "admission-" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
        with psycopg.connect(dsn) as connection:
            for statement in RESEARCH_ARTIFACT_SCHEMA_STATEMENTS:
                if any(f"CREATE TABLE IF NOT EXISTS {name} (" in statement for name in (
                    "research_artifacts", "research_implementation_versions", "research_implementation_validations")):
                    connection.execute(statement)
            install_implementation_admission_schema(connection)
        try:
            yield dsn, scope
        finally:
            with psycopg.connect(dsn) as connection:
                connection.execute("DELETE FROM console_app.implementation_admissions WHERE scope_id=%s", [scope])
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def _selection(client, index=0):
    result = client.get("/api/backtests/maintained-implementations")
    assert result.status_code == 200, result.text
    item = result.json()["items"][index]
    body = {"idempotency_key": "explicit-human-admission", "catalogue_version": item["catalogue_version"],
            "expected_implementation_version_id": item["implementation_version_id"], "expected_source_hash": item["source_hash"]}
    return f"/api/backtests/maintained-implementations/{item['implementation_kind']}/{item['profile_id']}/admissions", body


def _count(dsn, scope):
    with psycopg.connect(dsn) as connection:
        return (connection.execute("SELECT count(*) FROM research_artifacts").fetchone()[0],
                connection.execute("SELECT count(*) FROM console_app.implementation_admissions WHERE scope_id=%s", [scope]).fetchone()[0])


def test_actual_admission_retry_restart_and_owner_scope_denial(admission_database):
    """Real maintained strategy/risk reports persist once and reopen with exact ownership."""
    dsn, scope = admission_database
    with TestClient(admission_app(dsn, scope)) as client:
        path, body = _selection(client)
        assert _count(dsn, scope) == (0, 0)
        admitted = client.post(path, json=body)
        assert admitted.status_code == 201, admitted.text
        result = admitted.json()
        assert result["status"] == "admitted"
        assert result["requested_by"] == "human:jared"
        assert result["profile"]["validation_report"]["fixture"] == {"status": "passed", "orders_emitted": 0}
        assert result["profile"]["lineage"]["specification_id"] is None
        assert "source_code" not in result["profile"]
        replay = client.post(path, json=body)
        assert replay.status_code == 200, replay.text
        assert replay.json() == {**result, "idempotent_replay": True}
        risk_path, risk_body = _selection(client, 2)
        risk_body["idempotency_key"] = "explicit-risk"
        risk = client.post(risk_path, json=risk_body)
        assert risk.status_code == 201, risk.text
        assert risk.json()["profile"]["validation_report"]["fixture"]["decision_count"] == 1
        assert _count(dsn, scope) == (4, 2)
        changed = {**body, "catalogue_version": "changed"}
        assert client.post(path, json=changed).status_code == 409
        with psycopg.connect(dsn) as connection:
            row = connection.execute("SELECT requested_by,actor FROM research_artifacts LIMIT 1").fetchone()
            assert row == ("human:jared", "human:jared")
    receipt = "/api/backtests/implementation-admissions/" + result["admission_id"]
    with TestClient(admission_app(dsn, scope)) as restarted:
        assert restarted.get(receipt).json() == result
    for other_scope, owner, expected in ((scope, "human:other", 404), (scope + "other", "human:jared", 404),
                                          (scope, "agent:data", 403), (scope, "", 401)):
        with TestClient(admission_app(dsn, other_scope, owner)) as other:
            assert other.get(receipt).status_code == expected


def test_exact_source_and_payload_drift_reject_without_repair(admission_database):
    """A changed implementation/report cannot become a fresh selectable or repaired admission."""
    dsn, scope = admission_database
    with TestClient(admission_app(dsn, scope)) as client:
        path, body = _selection(client)
        invented = {**body, "expected_source_hash": "a" * 64}
        assert client.post(path, json=invented).status_code == 409
        assert _count(dsn, scope) == (0, 0)
        assert client.post(path, json={**body, "source_code": "print('browser')"}).status_code == 422
        result = client.post(path, json=body).json()
        report_id = result["profile"]["lineage"]["implementation_validation_id"]
        with psycopg.connect(dsn) as connection:
            connection.execute("UPDATE research_artifacts SET payload=jsonb_set(payload,'{fixture,orders_emitted}','999') WHERE artifact_id=%s", [report_id])
        assert client.get("/api/backtests/implementation-admissions/" + result["admission_id"]).status_code == 409
        assert client.get("/api/backtests/maintained-implementations").status_code == 409
        assert client.post(path, json={**body, "idempotency_key": "no-silent-repair"}).status_code == 409
        assert _count(dsn, scope) == (2, 1)


def test_receipt_failure_rolls_back_actual_artifacts_and_projections(admission_database, monkeypatch):
    """No partial canonical admission survives an application receipt failure."""
    dsn, scope = admission_database
    async def fail(*args):
        raise ValueError("Injected receipt persistence failure")
    monkeypatch.setattr("trader_console_api.repositories.implementation_admissions.ImplementationAdmissionSession.retain", fail)
    with TestClient(admission_app(dsn, scope)) as client:
        path, body = _selection(client)
        assert client.post(path, json=body).status_code == 422
        assert _count(dsn, scope) == (0, 0)
    with psycopg.connect(dsn) as connection:
        assert connection.execute("SELECT count(*) FROM research_implementation_versions").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM research_implementation_validations").fetchone()[0] == 0
