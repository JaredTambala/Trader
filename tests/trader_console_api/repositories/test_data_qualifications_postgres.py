"""Subject: existing-data qualification HTTP commands over real PostgreSQL.

Level: Guarded integration; actual Data services, canonical artifacts and pooled transactions.
Collaborators: Real frozen snapshot store and a source fixture; injected authenticated human.
Guarantees: No seeded positive report, atomic retention, owner/scope denial, bounded reads,
exact retry/restart identity and explicit stale or failed evidence.
Non-goals: Provider requests, browser layout, full programme scientific eligibility or trading authority.
Cohesion: One small retained source supports each persistence failure and authority contract.
"""

from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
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
from psycopg_pool import AsyncConnectionPool
import pytest

from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from trader_console_api.data_qualification_contracts import DataQualificationRequest
from trader_console_api.data_qualification_worker import DataQualificationWorker
from trader_console_api.repositories.data_qualifications import DataQualificationRepository
from trader_console_api.repositories.data_qualifications_schema import install_data_qualification_schema
from trader_console_api.repositories.database import ConsoleDatabase
from trader_console_api.repositories.saved_data_scopes_schema import install_saved_data_scope_schema
from trader_console_api.repositories.saved_data_scopes import SavedDataScopeRepository
from trader_console_api.services.saved_data_scopes import SavedDataScopeService
from trader_console_api.routers.saved_data_scopes import router as scope_router
from trader_console_api.routers.data_qualifications import router
from trader_console_api.services.data_qualifications import DataQualificationService
from trader_research.infrastructure.postgres.artifact_store import RESEARCH_ARTIFACT_SCHEMA_STATEMENTS
from tests.trader_console_api.services.test_equity_snapshot_replay import _inputs
from trader.market_data.equity.sessions import ExchangeCalendar, ExchangeSession

pytestmark = pytest.mark.postgres


def qualification_app(dsn, scope="qualification-test", owner="human:jared", fail_retention=False):
    """Compose the real boundary without unrelated application readiness requirements."""
    from datetime import datetime, UTC, date
    settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": dsn,
        "TRADER_CONSOLE_SCOPE_ID": scope, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
    calendar = ExchangeCalendar("test-exchange", datetime(2025, 1, 1, tzinfo=UTC), date(2025, 1, 2), date(2025, 1, 2),
        (ExchangeSession(date(2025, 1, 2), datetime(2025, 1, 2, 14, 30, tzinfo=UTC), datetime(2025, 1, 2, 21, tzinfo=UTC)),))

    @asynccontextmanager
    async def lifespan(app):
        async with AsyncConnectionPool(dsn, min_size=1, max_size=2, open=False) as pool:
            repository = DataQualificationRepository(ConsoleDatabase(pool, settings), scope, calendar)
            app.state.data_qualification_service = DataQualificationService(repository)
            app.state.saved_data_scope_service = SavedDataScopeService(
                SavedDataScopeRepository(repository.database, scope),
                qualification_validator=app.state.data_qualification_service,
            )
            if fail_retention:
                async def fail(*args):
                    raise ValueError("Injected receipt failure")
                from unittest.mock import patch
                with patch("trader_console_api.repositories.data_qualifications.DataQualificationSession.retain", fail):
                    yield
            else:
                yield

    class Authentication:
        async def authenticate(self, request):
            return TraderPrincipal(principal_id=owner)

    app = FastAPI(lifespan=lifespan)
    if owner:
        app.state.authentication_provider = Authentication()
    app.include_router(router)
    app.include_router(scope_router)
    return app


@pytest.fixture
def qualification_database(postgres_settings):
    """Install only test-owned source storage and unique-scope Console receipts."""
    schema, scope = "qualification_" + uuid4().hex, "qualification-" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
        with psycopg.connect(dsn) as connection:
            connection.execute(RESEARCH_ARTIFACT_SCHEMA_STATEMENTS[1])
            store = PostgresEquitySnapshotStore(connection)
            store.install_schema()
            _, original = _inputs()
            start = datetime(2025, 1, 2, 14, 30, tzinfo=UTC)
            snapshot = replace(original, source=replace(original.source, provider="alpaca", timestamp_convention="interval_start"),
                start=start, end=start+timedelta(minutes=2),
                bars=tuple(replace(row, source="alpaca", ts=start+timedelta(minutes=i)) for i,row in enumerate(original.bars)))
            store.save(snapshot)
            install_saved_data_scope_schema(connection)
            install_data_qualification_schema(connection)
        request = DataQualificationRequest(name="Actual selected stored bars", asset_class="stock", symbols=("AAPL",),
            timeframe="1Min", start=snapshot.start, end=snapshot.end, provider=snapshot.source.provider,
            source=snapshot.source.provider, equity_snapshot_id=snapshot.snapshot_id, idempotency_key="same-human-selection")
        try:
            yield dsn, scope, request.model_dump(mode="json")
        finally:
            with psycopg.connect(dsn) as connection:
                connection.execute("DELETE FROM console_app.data_qualification_jobs WHERE scope_id=%s", [scope])
                connection.execute("DELETE FROM console_app.data_qualifications WHERE scope_id=%s", [scope])
                connection.execute("DELETE FROM console_app.saved_data_scopes WHERE scope_id=%s", [scope])
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def _counts(dsn, scope):
    with psycopg.connect(dsn) as connection:
        return tuple(connection.execute(query, params).fetchone()[0] for query, params in (
            ("SELECT count(*) FROM research_artifacts", []),
            ("SELECT count(*) FROM console_app.saved_data_scopes WHERE scope_id=%s", [scope]),
            ("SELECT count(*) FROM console_app.data_qualifications WHERE scope_id=%s", [scope]),
            ("SELECT count(*) FROM equity_snapshot_bars", [])))


def complete_qualification(client, request):
    """Run the real separate-worker seam after HTTP admission, returning its retained result."""
    response = client.post("/api/market-data/qualifications", json=request)
    assert response.status_code == 202, response.text
    worker = DataQualificationWorker(client.app.state.data_qualification_service, worker_id="test-worker")
    client.portal.call(worker.run_once)
    status = client.get("/api/market-data/qualifications/" + response.json()["qualification_id"] + "/status")
    assert status.status_code == 200, status.text
    return status.json()


def test_real_data_production_retry_fresh_process_reopen_and_owner_scope_denial(qualification_database):
    """Actual source bars produce artifacts once, reopen after process exit, and remain owner/scope bound."""
    dsn, scope, request = qualification_database
    before = _counts(dsn, scope)
    with TestClient(qualification_app(dsn, scope)) as client:
        job = complete_qualification(client, request)
        assert job["status"] == "completed", job
        result = job["result"]
        assert result["status"] == "qualified", result
        assert result["saved_scope"]["created_by"] == "human:jared"
        assert result["saved_scope"]["qualification_id"] == result["qualification_id"]
        assert result["manifest"]["replay_data_identity"]["row_count"] == 3
        repeated = client.post("/api/market-data/qualifications", json=request)
        assert repeated.status_code == 202, repeated.text
        assert repeated.json()["result"] == result
        assert repeated.json()["idempotent_replay"] is True
        assert client.post("/api/market-data/qualifications", json={**request, "name": "changed"}).status_code == 409
    assert _counts(dsn, scope) == (before[0]+2, 1, 1, before[3])
    script = '''import os,json
from fastapi.testclient import TestClient
from tests.trader_console_api.repositories.test_data_qualifications_postgres import qualification_app
with TestClient(qualification_app(os.environ['QUALIFICATION_DSN'],os.environ['QUALIFICATION_SCOPE'])) as c:
 r=c.get('/api/market-data/qualifications/'+os.environ['QUALIFICATION_ID'])
 assert r.status_code==200,r.text
 print(json.dumps(r.json()))
'''
    completed = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True,
        env={**os.environ, "QUALIFICATION_DSN": dsn, "QUALIFICATION_SCOPE": scope, "QUALIFICATION_ID": result["qualification_id"]})
    assert json.loads(completed.stdout) == result
    for kwargs, expected in (({"owner": None}, 401), ({"owner": "Data"}, 403),
                             ({"owner": "human:another"}, 404), ({"scope": "another"}, 404)):
        with TestClient(qualification_app(dsn, **{"scope": scope, **kwargs})) as client:
            assert client.get("/api/market-data/qualifications/"+result["qualification_id"]).status_code == expected


@pytest.mark.parametrize("damage", ["source", "canonical"])
@pytest.mark.parametrize("policy", [None, {}])
def test_source_or_canonical_content_damage_reopens_stale(qualification_database, damage, policy):
    """Changed OHLCV cannot retain the original qualified status even when artifact IDs are unchanged."""
    dsn, scope, request = qualification_database
    request = {**request, "equity_policy": policy}
    with TestClient(qualification_app(dsn, scope)) as client:
        result = complete_qualification(client, request)["result"]
        with psycopg.connect(dsn) as connection:
            if damage == "source":
                connection.execute("UPDATE equity_snapshot_bars SET payload=jsonb_set(payload,'{close}','101') WHERE ordinal=0")
            else:
                connection.execute("UPDATE research_artifacts SET payload=jsonb_set(payload,'{complete}','false') WHERE artifact_type='data_quality_report'")
        saved = client.get("/api/data-scopes/"+result["saved_scope"]["saved_scope_id"])
        assert saved.status_code == 200 and saved.json()["evidence_status"] == "stale"
        response = client.get("/api/market-data/qualifications/"+result["qualification_id"])
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "stale"
        assert response.json()["saved_scope"]["evidence_status"] == "stale"


def test_final_receipt_failure_rolls_back_both_data_artifacts_and_saved_scope(qualification_database):
    """A post-computation persistence failure cannot leave a fake usable scope or half artifact pair."""
    dsn, scope, request = qualification_database
    before = _counts(dsn, scope)
    with TestClient(qualification_app(dsn, scope, fail_retention=True)) as client:
        job = complete_qualification(client, request)
        assert job["status"] == "failed" and "Injected receipt" in job["error"]["message"]
    assert _counts(dsn, scope) == before


def test_optional_policy_keeps_actual_exclusions_and_snapshot_page_has_no_bars(qualification_database):
    """Generic selected coverage is separate from explicit whole-session/decision eligibility."""
    dsn, scope, request = qualification_database
    with TestClient(qualification_app(dsn, scope)) as client:
        discovery = client.get("/api/market-data/snapshots?limit=1").json()
        assert len(discovery["items"]) == 1 and "bars" not in discovery["items"][0]
        result = complete_qualification(client, {**request, "equity_policy": {}})["result"]
        assert result["status"] == "blocked" and result["policy"]["history_minutes"] == 60
        assert result["equity_quality"]["assessment"]["sessions"][0]["counts"]["missing"] > 0
        assert not result["quality"]["complete"]


@pytest.mark.parametrize("change", ["provider", "over_limit", "actor"])
def test_invalid_authority_source_and_row_budget_cannot_create_evidence(qualification_database, monkeypatch, change):
    """Forged actor/source and over-budget selections fail before any artifact or scope write."""
    dsn, scope, request = qualification_database
    before = _counts(dsn, scope)
    if change == "provider":
        request = {**request, "provider": "another-provider"}
    elif change == "actor":
        request = {**request, "actor": "human:someone-else"}
    else:
        monkeypatch.setattr("trader_console_api.repositories.data_qualifications.MAX_SOURCE_CAPTURE_ROWS", 2)
    with TestClient(qualification_app(dsn, scope)) as client:
        if change == "actor":
            assert client.post("/api/market-data/qualifications", json=request).status_code == 422
        else:
            job = complete_qualification(client, request)
            assert job["status"] == "failed" and job["result"] is None
    assert _counts(dsn, scope) == before


def test_frozen_qualification_reads_every_page_above_ingestion_selection_budget(qualification_database, monkeypatch):
    """A verified frozen selection crosses page and ingestion bounds without losing observations."""
    dsn, scope, request = qualification_database
    before = _counts(dsn, scope)
    monkeypatch.setattr("trader_console_api.repositories.data_qualifications.MAX_QUALIFICATION_ROWS", 2)
    monkeypatch.setattr("trader_console_api.repositories.data_qualifications.SOURCE_CAPTURE_BATCH_ROWS", 2)
    with TestClient(qualification_app(dsn, scope)) as client:
        job = complete_qualification(client, request)
        assert job["status"] == "completed", job
        result = job["result"]
        assert result["status"] == "qualified"
        assert result["manifest"]["replay_data_identity"]["row_count"] == 3
        assert result["quality"]["total_bars"] == 3
        assert result["manifest"]["equity_snapshot_id"] == request["equity_snapshot_id"]
    after = _counts(dsn, scope)
    assert after == (before[0] + 2, 1, 1, before[3])
