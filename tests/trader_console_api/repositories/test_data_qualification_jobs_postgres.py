"""Subject: Console durable qualification admission, progress and recovery authority.

Level: Guarded PostgreSQL adapter integration through real HTTP and worker boundaries.
Collaborators: Real command/receipt tables, retained equity source and canonical Data services.
Guarantees: Exact owner/scope idempotency, cheap status, restart recovery, lease fencing,
and atomic publication without duplicate saved scopes or manufactured positive findings.
Non-goals: Large-data throughput, provider loading, browser presentation and scientific suitability.
"""

# ruff: noqa: F811

from contextlib import contextmanager

from fastapi.testclient import TestClient
import psycopg
import pytest

from trader_console_api.data_qualification_worker import DataQualificationWorker
from trader_console_api.repositories.data_qualifications import DataQualificationConflict
from tests.trader_console_api.repositories.test_data_qualifications_postgres import (
    _counts, qualification_app, qualification_database,  # noqa: F401
)

pytestmark = pytest.mark.postgres


@contextmanager
def _client(dsn, scope, **kwargs):
    with TestClient(qualification_app(dsn, scope, **kwargs)) as client:
        yield client


def test_admission_survives_api_restart_and_status_does_not_read_source(qualification_database, monkeypatch):
    """Closing HTTP before execution retains one exact command and permits cheap owner-bound recovery."""
    dsn, scope, request = qualification_database
    before = _counts(dsn, scope)
    with _client(dsn, scope) as client:
        first = client.post("/api/market-data/qualifications", json=request)
        assert first.status_code == 202
        queued = first.json()
        identity = queued["qualification_id"]
        assert queued["status"] == "queued" and queued["result"] is None
        assert _counts(dsn, scope) == before
        repeated = client.post("/api/market-data/qualifications", json=request).json()
        assert repeated == {**queued, "idempotent_replay": True}
        assert client.post("/api/market-data/qualifications", json={**request, "name":"changed"}).status_code == 409
    with _client(dsn, scope) as client:
        async def forbidden(*args):
            raise AssertionError("Status must never fetch source bars")
        with monkeypatch.context() as patch:
            patch.setattr("trader_console_api.repositories.data_qualifications.DataQualificationSession.inputs", forbidden)
            status = client.get(f"/api/market-data/qualifications/{identity}/status")
            assert status.json()["status"] == "queued"
            listed = client.get("/api/market-data/qualifications?limit=1").json()
            assert listed["total"] == 1 and listed["items"][0]["qualification_id"] == identity
        worker = DataQualificationWorker(client.app.state.data_qualification_service, worker_id="after-api-restart")
        assert client.portal.call(worker.run_once)
        completed = client.get(f"/api/market-data/qualifications/{identity}/status").json()
        assert completed["status"] == "completed" and completed["result"]["status"] == "qualified"
        assert not client.portal.call(worker.run_once)
        assert completed["qualification_id"] == identity
    assert _counts(dsn, scope) == (before[0]+2, 1, 1, before[3])
    for owner, other_scope in (("human:another",scope),("human:jared",scope+"other")):
        with _client(dsn, other_scope, owner=owner) as client:
            assert client.get(f"/api/market-data/qualifications/{identity}/status").status_code == 404
            assert client.get("/api/market-data/qualifications").json()["total"] == 0


def test_expired_worker_is_reclaimed_and_obsolete_attempt_cannot_publish(qualification_database):
    """Worker loss before atomic publication safely replays identity and fences the obsolete attempt."""
    dsn, scope, request = qualification_database
    with _client(dsn, scope) as client:
        identity = client.post("/api/market-data/qualifications", json=request).json()["qualification_id"]
        service = client.app.state.data_qualification_service

        async def claim():
            async with service.jobs.session() as session:
                return await session.claim("lost-worker", 60, 3)
        abandoned = client.portal.call(claim)
        with psycopg.connect(dsn) as connection:
            connection.execute("UPDATE console_app.data_qualification_jobs SET lease_expires_at=clock_timestamp()-interval '1 second' "
                               "WHERE scope_id=%s AND qualification_id=%s", [scope,identity])
        worker = DataQualificationWorker(service, worker_id="replacement-worker")
        assert client.portal.call(worker.run_once)
        status = client.get(f"/api/market-data/qualifications/{identity}/status").json()
        assert status["attempt"] == 2 and status["status"] == "completed"

        async def obsolete_fence():
            async with service.jobs.session() as session:
                await session.fence(abandoned)
        with pytest.raises(DataQualificationConflict, match="lease was lost"):
            client.portal.call(obsolete_fence)
        assert _counts(dsn, scope)[1:3] == (1,1)


def test_historical_receipt_projects_truthful_completion_without_inventing_command(qualification_database):
    """Previously retained completion remains recoverable without manufacturing an execution history."""
    dsn, scope, request = qualification_database
    with _client(dsn, scope) as client:
        identity = client.post("/api/market-data/qualifications", json=request).json()["qualification_id"]
        client.portal.call(DataQualificationWorker(client.app.state.data_qualification_service, worker_id="worker").run_once)
        result = client.get(f"/api/market-data/qualifications/{identity}/status").json()["result"]
        from trader_research.foundation import json_payload_hash
        legacy_request = {key:value for key,value in request.items() if key != "accept_extended_hours"}
        with psycopg.connect(dsn) as connection:
            connection.execute("UPDATE console_app.data_qualifications SET request_digest=%s WHERE scope_id=%s",
                               [json_payload_hash(legacy_request), scope])
            connection.execute("DELETE FROM console_app.data_qualification_jobs WHERE scope_id=%s", [scope])
        status = client.get(f"/api/market-data/qualifications/{identity}/status").json()
        assert status["result"] == result and status["status"] == "completed" and status["attempt"] == 0
        assert status["started_at"] is None and status["heartbeat_at"] is None
        repeated = client.post("/api/market-data/qualifications", json=request)
        assert repeated.status_code == 202 and repeated.json()["result"] == result
        assert repeated.json()["idempotent_replay"] is True
        assert client.post("/api/market-data/qualifications", json={**request,"accept_extended_hours":True}).status_code == 409
        assert client.get("/api/market-data/qualifications").json()["total"] == 0


def test_retry_exhaustion_and_corrupt_source_have_explicit_failure(qualification_database):
    """Expired attempt exhaustion is terminal and never permits a source artifact or saved-scope claim."""
    dsn, scope, request = qualification_database
    with _client(dsn, scope) as client:
        identity = client.post("/api/market-data/qualifications", json=request).json()["qualification_id"]
        with psycopg.connect(dsn) as connection:
            connection.execute("UPDATE console_app.data_qualification_jobs SET status='running',attempt=3,worker_id='dead',"
                               "lease_expires_at=clock_timestamp()-interval '1 second' WHERE scope_id=%s", [scope])
        worker = DataQualificationWorker(client.app.state.data_qualification_service, worker_id="replacement")
        assert not client.portal.call(worker.run_once)
        status = client.get(f"/api/market-data/qualifications/{identity}/status").json()
        assert status["status"] == "failed" and status["error"]["code"] == "qualification_attempts_exhausted"
        assert status["result"] is None and _counts(dsn,scope)[1:3] == (0,0)


def test_long_cpu_computation_renews_lease_independently(qualification_database, monkeypatch):
    """A CPU adapter taking longer than one lease still commits once because heartbeat is independent."""
    import time
    from trader_console_api.services import data_qualifications as module
    dsn, scope, request = qualification_database
    original = module.create_data_research_snapshot

    def slow_compute(**kwargs):
        time.sleep(1.5)
        return original(**kwargs)

    monkeypatch.setattr(module, "create_data_research_snapshot", slow_compute)
    with _client(dsn, scope) as client:
        identity = client.post("/api/market-data/qualifications", json=request).json()["qualification_id"]
        worker = DataQualificationWorker(client.app.state.data_qualification_service, worker_id="slow-worker", lease_seconds=1)
        assert client.portal.call(worker.run_once)
        status = client.get(f"/api/market-data/qualifications/{identity}/status").json()
        assert status["status"] == "completed" and status["attempt"] == 1


def test_normal_worker_entrypoint_recovers_admitted_command_in_fresh_process(qualification_database, tmp_path):
    """The supported CLI consumes persisted work after API exit without an in-process background task."""
    import json
    import os
    import subprocess
    import sys
    dsn, scope, request = qualification_database
    with _client(dsn, scope) as client:
        service = client.app.state.data_qualification_service
        calendar = service.repository.calendar
        identity = client.post("/api/market-data/qualifications", json=request).json()["qualification_id"]
    calendar_path = tmp_path / "calendar.json"
    calendar_path.write_text(json.dumps(calendar.to_dict()))
    completed = subprocess.run([sys.executable, "-m", "trader_console_api.data_qualification_worker_entrypoint", "--once"],
        capture_output=True, text=True, timeout=30, env={**os.environ,
            "TRADER_CONSOLE_DATABASE_URL":dsn, "TRADER_CONSOLE_SCOPE_ID":scope,
            "TRADER_CONSOLE_SCOPE_ENVIRONMENT":"backtest", "TRADER_CONSOLE_EQUITY_CALENDAR_PATH":str(calendar_path)})
    assert completed.returncode == 0, completed.stderr
    with _client(dsn, scope) as client:
        status = client.get(f"/api/market-data/qualifications/{identity}/status").json()
        assert status["status"] == "completed" and status["result"]["status"] == "qualified"


def test_corrupt_foreign_completion_payload_is_unavailable(qualification_database):
    """A stored result naming another owner cannot escape through the cheap status projection."""
    dsn, scope, request = qualification_database
    with _client(dsn, scope) as client:
        identity = client.post("/api/market-data/qualifications", json=request).json()["qualification_id"]
        client.portal.call(DataQualificationWorker(client.app.state.data_qualification_service, worker_id="worker").run_once)
        with psycopg.connect(dsn) as connection:
            connection.execute("UPDATE console_app.data_qualification_jobs SET result=jsonb_set(result,'{owner}',%s::jsonb) "
                               "WHERE scope_id=%s AND qualification_id=%s", ['"human:another"', scope, identity])
        response = client.get(f"/api/market-data/qualifications/{identity}/status")
        assert response.status_code == 503
        assert response.json()["code"] == "data_qualification_unavailable"
