"""Actual PostgreSQL persistence for owner-scoped protocol decisions.

Subject: Protocol review API, canonical protocol write and immutable Console ledger.
Level: HTTP and PostgreSQL integration.
Collaborators: Real FastAPI routes, Psycopg pool, canonical Research contracts and PostgreSQL.
Guarantees: Atomic approval/revision, idempotent reopen, authority and missing-store failure.
Non-goals: Browser UI, real model generation, experiment jobs or scientific qualification.
"""

import asyncio
import json
import os
import subprocess
import sys

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import psycopg
from psycopg.conninfo import make_conninfo
import pytest

from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from trader_console_api.repositories.database import ConsoleDatabase, create_connection_pool
from trader_console_api.repositories.protocol_reviews import ProtocolReviewRepository
from trader_console_api.repositories.protocol_reviews_schema import install_protocol_review_schema
from trader_console_api.routers.protocol_reviews import router
from trader_console_api.services.protocol_reviews import ProtocolReviewService
from trader_research.governance import create_experiment_protocol_proposal
from tests.trader_research.governance.test_experiment_protocol_design import _prepared_design

pytestmark = pytest.mark.postgres


class OwnerAuthentication:
    """Supply the test owner's trusted authenticated principal."""

    async def authenticate(self, request):
        """Use the header only in the test authenticator, never production composition."""
        return TraderPrincipal(principal_id=request.headers.get("X-Test-Principal", "operator:jared"))


def _prepare(store, settings):
    memory, objective, design = _prepared_design()
    for summary in memory.list_artifacts():
        record = memory.load_artifact_record(summary.artifact_type, summary.artifact_id)
        payload = dict(record.payload)
        if record.artifact_type == "implementation_version":
            payload.update(name=record.artifact_id, version="1", source_hash="a" * 64, authoring_origin="reuse")
        store.save_artifact(artifact_type=record.artifact_type, artifact_id=record.artifact_id,
            domain_owner=record.domain_owner, producer_tool=record.producer_tool,
            payload=payload, status=record.status, metadata=record.metadata)
    result = create_experiment_protocol_proposal(objective=objective.to_dict(), design_request=design.to_dict(),
        task_id="pg-protocol-review", requested_by="manual-research", actor="Experiment Design Agent", artifact_store=store)
    assert result.ok, result
    dsn = make_conninfo(**settings)
    with psycopg.connect(dsn) as connection:
        install_protocol_review_schema(connection)
        connection.execute("TRUNCATE console_app.protocol_decisions")
    return result.data["experiment_protocol_proposal"]["proposal_id"], dsn


async def _with_client(dsn, operation):
    settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": dsn,
        "TRADER_CONSOLE_SCOPE_ID": "test-protocol", "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
    pool = create_connection_pool(settings)
    await pool.open(wait=True)
    try:
        app = FastAPI()
        app.state.authentication_provider = OwnerAuthentication()
        app.state.protocol_review_service = ProtocolReviewService(ProtocolReviewRepository(ConsoleDatabase(pool, settings), "test-protocol"))
        app.include_router(router)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await operation(client)
    finally:
        await pool.close()


@pytest.mark.parametrize("decision", ["approve", "deny", "revise"])
def test_postgres_protocol_decision_reopens_and_replays_in_new_process(postgres_research_artifact_store, postgres_settings, decision):
    """Each owner decision survives a fresh process without changing protocol or producing jobs."""
    store = postgres_research_artifact_store
    proposal_id, dsn = _prepare(store, postgres_settings)
    async def first(client):
        path = f"/api/protocol-proposals/{proposal_id}"
        for principal in ("agent:data", "operator:other"):
            denied = await client.get(path, headers={"X-Test-Principal": principal})
            assert denied.status_code == 403
        read = await client.get(path)
        assert read.status_code == 200, read.text
        assert read.headers["cache-control"] == "no-store"
        request = {**read.json()["pins"], "decision": decision, "idempotency_key": "pg-decision",
                   "rationale": "Explicit decision on exact bounded assumptions."}
        forged = await client.post(path + "/decisions", json={**request, "session_id": "unrelated"})
        assert forged.status_code == 409
        response = await client.post(path + "/decisions", json=request)
        assert response.status_code == 201, response.text
        replay = await client.post(path + "/decisions", json=request)
        assert replay.json() == response.json()
        conflict = await client.post(path + "/decisions", json={**request, "rationale": "Different"})
        assert conflict.status_code == 409
        return request, response.json()
    request, receipt = asyncio.run(_with_client(dsn, first))
    script = """
import asyncio, json, os
from tests.trader_console_api.repositories.test_protocol_reviews_postgres import _with_client
async def reopen(client):
 path = '/api/protocol-proposals/' + os.environ['PROTOCOL_PROPOSAL_ID']
 review = await client.get(path)
 assert review.status_code == 200, review.text
 replay = await client.post(path + '/decisions', json=json.loads(os.environ['PROTOCOL_REQUEST']))
 assert replay.status_code == 201, replay.text
 assert review.json()['decision'] == replay.json()
 print(json.dumps(replay.json()))
asyncio.run(_with_client(os.environ['PROTOCOL_TEST_DSN'], reopen))
"""
    completed = subprocess.run([sys.executable, "-c", script], check=True, capture_output=True, text=True,
        env={**os.environ, "PROTOCOL_TEST_DSN": dsn, "PROTOCOL_PROPOSAL_ID": proposal_id,
             "PROTOCOL_REQUEST": json.dumps(request)})
    assert json.loads(completed.stdout) == receipt
    protocols = store.list_artifacts(artifact_type="experiment_protocol")
    assert len(protocols) == (0 if decision == "revise" else 1)
    if protocols:
        protocol = store.load_artifact("experiment_protocol", receipt["protocol_id"])
        assert protocol["status"] == ("approved" if decision == "approve" else "blocked")
        assert all(item["decided_by"] == "operator:jared" for item in protocol["approvals"])
    assert not store.list_artifacts(artifact_type="experiment_job_request")


def test_decision_and_protocol_roll_back_together(postgres_research_artifact_store, postgres_settings):
    """A failed ledger insert cannot leave an approved protocol behind."""
    store = postgres_research_artifact_store
    proposal_id, dsn = _prepare(store, postgres_settings)
    with psycopg.connect(dsn) as connection:
        connection.execute("ALTER TABLE console_app.protocol_decisions ADD CONSTRAINT refuse_test_write CHECK (false) NOT VALID")
    async def scenario(client):
        path = f"/api/protocol-proposals/{proposal_id}"
        review = (await client.get(path)).json()
        response = await client.post(path + "/decisions", json={**review["pins"], "idempotency_key": "rollback",
            "decision": "approve", "rationale": "Approve exact proposal."})
        assert response.status_code == 503
    try:
        asyncio.run(_with_client(dsn, scenario))
        assert not store.list_artifacts(artifact_type="experiment_protocol")
        with psycopg.connect(dsn) as connection:
            assert connection.execute("SELECT count(*) FROM console_app.protocol_decisions").fetchone()[0] == 0
            assert connection.execute("SELECT count(*) FROM research_experiment_protocols").fetchone()[0] == 0
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute("ALTER TABLE console_app.protocol_decisions DROP CONSTRAINT refuse_test_write")


def test_session_owner_and_digest_are_reread_before_approval(postgres_research_artifact_store, postgres_settings):
    """An actual session association requires its owner and current immutable digest."""
    from dataclasses import replace
    from trader_research.foundation import json_payload_hash
    from trader_research.governance.handoffs import ArtifactReportRef
    from trader_research.governance.agentic.services import create_agent_session
    from tests.trader_agents.support.coordinator_runtime import lifecycle_session
    store = postgres_research_artifact_store
    _, dsn = _prepare(store, postgres_settings)
    base = lifecycle_session("protocol-session")
    session = replace(base, operator_id="operator:jared")
    created = create_agent_session(session_payload=session.to_dict(), artifact_store=store)
    assert created.ok, created
    reference = ArtifactReportRef(session.session_id, "research_session", "Orchestration",
        f"research://postgres/research_session/{session.session_id}",
        metadata={"payload_sha256": json_payload_hash(session.to_dict()), "session_digest": session.session_digest})
    _, objective, design = _prepared_design()
    result = create_experiment_protocol_proposal(objective=objective.to_dict(), design_request=design.to_dict(),
        task_id="linked-review", requested_by=session.session_id, actor="Experiment Design Agent",
        artifact_store=store, session_ref=reference.to_dict())
    assert result.ok, result
    proposal_id = result.data["experiment_protocol_proposal"]["proposal_id"]
    async def scenario(client):
        path = f"/api/protocol-proposals/{proposal_id}"
        review = await client.get(path)
        assert review.status_code == 200, review.text
        assert review.json()["pins"]["session_id"] == session.session_id
        request = {**review.json()["pins"], "idempotency_key": "linked", "decision": "approve", "rationale": "Approve"}
        wrong = await client.post(path + "/decisions", json={**request, "session_digest": "0" * 64})
        assert wrong.status_code == 409
        response = await client.post(path + "/decisions", json=request)
        assert response.status_code == 201, response.text
        assert response.json()["pins"]["session_digest"] == session.session_digest
    asyncio.run(_with_client(dsn, scenario))


def test_successor_design_requires_new_approval_and_old_decision_cannot_replay(postgres_research_artifact_store, postgres_settings):
    """Changing the proposed design creates a fresh owner decision, never inherited permission."""
    from dataclasses import replace
    store = postgres_research_artifact_store
    original_id, dsn = _prepare(store, postgres_settings)
    _, objective, design = _prepared_design()
    result = create_experiment_protocol_proposal(objective=objective.to_dict(),
        design_request=replace(design, deterministic_seed=8).to_dict(), task_id="revised-design",
        requested_by="manual-research", actor="Experiment Design Agent", artifact_store=store)
    assert result.ok
    revised_id = result.data["experiment_protocol_proposal"]["proposal_id"]
    async def scenario(client):
        path = f"/api/protocol-proposals/{original_id}"
        original = (await client.get(path)).json()
        old_request = {**original["pins"], "idempotency_key": "original", "decision": "revise", "rationale": "Change seed explicitly."}
        assert (await client.post(path + "/decisions", json=old_request)).status_code == 201
        revised_path = f"/api/protocol-proposals/{revised_id}"
        revised = (await client.get(revised_path)).json()
        assert revised["decision"] is None
        assert revised["permitted_decisions"] == ["approve", "deny", "revise"]
        assert revised["pins"] != original["pins"]
        replay = await client.post(revised_path + "/decisions", json=old_request)
        assert replay.status_code == 409
        approved = await client.post(revised_path + "/decisions", json={**revised["pins"],
            "idempotency_key": "revised", "decision": "approve", "rationale": "Approve the revised prospective design."})
        assert approved.status_code == 201, approved.text
        old = (await client.get(path)).json()
        assert old["decision"]["decision"] == "revise"
        assert old["decision"]["protocol_id"] is None
    asyncio.run(_with_client(dsn, scenario))
    assert len(store.list_artifacts(artifact_type="experiment_protocol")) == 1


def test_concurrent_owner_commands_retain_one_decision(postgres_research_artifact_store, postgres_settings):
    """Concurrent exact submissions yield one protocol and one receipt; retry resolves serialization conflicts."""
    store = postgres_research_artifact_store
    proposal_id, dsn = _prepare(store, postgres_settings)
    async def scenario(client):
        path = f"/api/protocol-proposals/{proposal_id}"
        review = (await client.get(path)).json()
        request = {**review["pins"], "idempotency_key": "concurrent", "decision": "approve", "rationale": "Approve exact bounded design."}
        responses = await asyncio.gather(*(client.post(path + "/decisions", json=request) for _ in range(2)))
        assert all(response.status_code in (201, 409) for response in responses)
        assert any(response.status_code == 201 for response in responses)
        replay = await client.post(path + "/decisions", json=request)
        assert replay.status_code == 201
        accepted = [response.json() for response in responses if response.status_code == 201]
        assert all(receipt == replay.json() for receipt in accepted)
    asyncio.run(_with_client(dsn, scenario))
    with psycopg.connect(dsn) as connection:
        assert connection.execute("SELECT count(*) FROM console_app.protocol_decisions").fetchone()[0] == 1
    assert len(store.list_artifacts(artifact_type="experiment_protocol")) == 1


def test_missing_ledger_is_explicitly_unavailable(postgres_research_artifact_store, postgres_settings):
    """An absent explicit installer never gets replaced by silent startup/request DDL."""
    proposal_id, dsn = _prepare(postgres_research_artifact_store, postgres_settings)
    with psycopg.connect(dsn) as connection:
        connection.execute("ALTER TABLE console_app.protocol_decisions RENAME TO protocol_decisions_test_hidden")
    async def scenario(client):
        response = await client.get(f"/api/protocol-proposals/{proposal_id}")
        assert response.status_code == 503
        assert response.json()["code"] == "protocol_review_storage_unavailable"
    try:
        asyncio.run(_with_client(dsn, scenario))
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute("ALTER TABLE console_app.protocol_decisions_test_hidden RENAME TO protocol_decisions")
