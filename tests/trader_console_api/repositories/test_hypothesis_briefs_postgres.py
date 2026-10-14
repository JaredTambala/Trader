"""Canonical human brief persistence and owner isolation on real PostgreSQL.

Subject: Console brief repository transaction, immutable history and downstream handoff.
Level: PostgreSQL adapter integration and HTTP service workflow.
Collaborators: Real Psycopg pool, canonical Research store/services, FastAPI routes; fixed trusted authentication.
Guarantees: Exact retries and revisions survive fresh-process reads; ownership, changed retries and tampering fail closed.
Non-goals: Browser interaction, deployed IAM, Data quality, candidate creation or experiment execution.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import os
import subprocess
import sys
from uuid import uuid4

from fastapi import FastAPI
import httpx
import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool
import pytest

from tests.trader_console_api.services.test_hypothesis_briefs import FixedAuthentication, brief_request
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from trader_console_api.hypothesis_brief_contracts import HypothesisBriefRequest
from trader_console_api.repositories.database import ConsoleDatabase
from trader_console_api.repositories.hypothesis_briefs import (
    HypothesisBriefConflict, HypothesisBriefEvidenceInvalid, HypothesisBriefNotFound,
    HypothesisBriefRepository,
)
from trader_console_api.repositories.hypothesis_briefs_schema import install_hypothesis_briefs_schema
from trader_console_api.routers.hypothesis_briefs import router
from trader_console_api.services.hypothesis_briefs import HypothesisBriefService
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore

pytestmark = pytest.mark.postgres
OWNER = TraderPrincipal(principal_id="operator:jared")


@pytest.fixture
def brief_database(postgres_settings):
    """Install explicit schemas without truncating data and clean only this fixture's IDs."""
    dsn = make_conninfo(**postgres_settings)
    store = PostgresResearchArtifactStore(dsn=dsn)
    store.close()
    with psycopg.connect(dsn) as connection:
        install_hypothesis_briefs_schema(connection)
    prefix = f"brief_test_{uuid4().hex}"
    try:
        yield dsn, prefix
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute(
                "DELETE FROM public.research_artifacts WHERE artifact_type = 'hypothesis_card' "
                "AND payload->>'brief_id' LIKE %s", [prefix + "%"],
            )
            connection.execute("DELETE FROM console_app.hypothesis_brief_revisions WHERE brief_id LIKE %s", [prefix + "%"])


@asynccontextmanager
async def brief_service(dsn, scope="research-test"):
    """Compose the real adapter with a fresh bounded pool for each caller."""
    settings = ConsoleApiSettings.from_environment({
        "TRADER_CONSOLE_DATABASE_URL": dsn, "TRADER_CONSOLE_SCOPE_ID": scope,
        "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest",
    })
    async with AsyncConnectionPool(dsn, min_size=1, max_size=3, open=False) as pool:
        yield HypothesisBriefService(HypothesisBriefRepository(ConsoleDatabase(pool, settings), scope))


def test_http_revision_and_handoff_reopen_in_fresh_process(brief_database):
    """A human can author then accept immutable intent, and downstream roles reopen the exact accepted revision."""
    dsn, brief_id = brief_database

    async def exercise():
        async with brief_service(dsn) as service:
            app = FastAPI()
            app.include_router(router)
            app.state.authentication_provider = FixedAuthentication(OWNER.principal_id)
            app.state.hypothesis_brief_service = service
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                request = brief_request(brief_id)
                first = await client.post("/api/hypothesis-briefs", json=request)
                assert first.status_code == 201, first.text
                replay = await client.post("/api/hypothesis-briefs", json=request)
                assert replay.status_code == 201 and replay.json()["idempotent_replay"]
                accepted_request = {**request, "revision": 2, "status": "accepted",
                                    "supersedes_id": first.json()["hypothesis_brief"]["artifact_id"]}
                accepted = await client.post("/api/hypothesis-briefs", json=accepted_request)
                assert accepted.status_code == 201, accepted.text
                previous = await client.get(f"/api/hypothesis-briefs/{brief_id}", params={"revision": 1})
                assert previous.json()["hypothesis_brief"]["status"] == "proposed"
                latest = await client.get(f"/api/hypothesis-briefs/{brief_id}")
                assert latest.json()["hypothesis_brief"]["status"] == "accepted"
                listed = await client.get("/api/hypothesis-briefs", params={"limit": 1})
                assert listed.json()["items"][0]["hypothesis_brief"]["revision"] == 2
                return accepted.json()
    accepted = asyncio.run(exercise())
    script = '''import json, os
from trader_research.governance import resolve_hypothesis_brief_handoff
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
store = PostgresResearchArtifactStore(dsn=os.environ["BRIEF_TEST_DSN"], ensure_schema=False)
try:
    handoff = json.loads(os.environ["BRIEF_TEST_HANDOFF"])
    outcomes = [resolve_hypothesis_brief_handoff(handoff=handoff, recipient=role, artifact_store=store) for role in handoff["target_roles"]]
    assert all(outcome.ok for outcome in outcomes), [outcome.errors for outcome in outcomes]
    print(json.dumps(outcomes[0].data["hypothesis_brief"]))
finally:
    store.close()
'''
    completed = subprocess.run([sys.executable, "-c", script], check=True, capture_output=True, text=True,
                               env={**os.environ, "PYTHONPATH": "src", "BRIEF_TEST_DSN": dsn,
                                    "BRIEF_TEST_HANDOFF": json.dumps(accepted["downstream_handoff"])})
    canonical = json.loads(completed.stdout)
    assert canonical["artifact_id"] == accepted["hypothesis_brief"]["artifact_id"]
    assert canonical["status"] == "accepted"
    assert canonical["decision_rules"] == accepted["hypothesis_brief"]["decision_rules"]
    async def reopen():
        async with brief_service(dsn) as service:
            result = await service.get(brief_id, OWNER, 2)
            assert result.hypothesis_brief.artifact_id == canonical["artifact_id"]
    asyncio.run(reopen())


def test_owner_scope_and_conflicting_revision_requests_cannot_change_history(brief_database):
    """Other owners/scopes and changed or skipped revisions cannot mutate an existing intent stream."""
    dsn, brief_id = brief_database
    async def exercise():
        request = HypothesisBriefRequest.model_validate(brief_request(brief_id))
        async with brief_service(dsn) as service:
            first = await service.create(request, OWNER)
            with pytest.raises(HypothesisBriefConflict):
                await service.create(request.model_copy(update={"question": "Changed question"}), OWNER)
            with pytest.raises(HypothesisBriefConflict):
                await service.create(request.model_copy(update={"revision": 3, "supersedes_id": first.hypothesis_brief.artifact_id}), OWNER)
            other = TraderPrincipal(principal_id="operator:other")
            with pytest.raises(HypothesisBriefNotFound):
                await service.get(brief_id, other)
            with pytest.raises(HypothesisBriefConflict):
                await service.create(request, other)
            assert (await service.list(other, limit=10, offset=0)).items == ()
            second = await service.create(request.model_copy(update={"revision": 2, "status": "accepted",
                                                                   "supersedes_id": first.hypothesis_brief.artifact_id}), OWNER)
            with pytest.raises(HypothesisBriefConflict):
                await service.create(request.model_copy(update={"revision": 2, "status": "draft",
                                                               "supersedes_id": first.hypothesis_brief.artifact_id}), OWNER)
            assert (await service.get(brief_id, OWNER, 1)).hypothesis_brief.question == request.question
            assert (await service.get(brief_id, OWNER)).hypothesis_brief == second.hypothesis_brief
            assert (await service.list(OWNER, limit=10, offset=10000)).items == ()
        async with brief_service(dsn, "other-scope") as service:
            with pytest.raises(HypothesisBriefNotFound):
                await service.get(brief_id, OWNER)
            with pytest.raises(HypothesisBriefConflict):
                await service.create(request, OWNER)
    asyncio.run(exercise())


@pytest.mark.parametrize("mutation", ["payload", "source_hash", "actor", "metadata", "missing"])
def test_canonical_drift_blocks_read_retry_and_append(brief_database, mutation):
    """A canonical record that no longer matches its pinned owner/digest cannot be reopened or extended."""
    dsn, brief_id = brief_database
    request = HypothesisBriefRequest.model_validate(brief_request(brief_id))
    async def create():
        async with brief_service(dsn) as service:
            return await service.create(request, OWNER)
    first = asyncio.run(create())
    with psycopg.connect(dsn) as connection:
        artifact_id = first.hypothesis_brief.artifact_id
        if mutation == "payload":
            connection.execute("UPDATE research_artifacts SET payload=jsonb_set(payload, '{question}', %s) WHERE artifact_id=%s",
                               [Jsonb("Tampered question"), artifact_id])
        elif mutation == "source_hash":
            connection.execute("UPDATE research_artifacts SET source_hash=%s WHERE artifact_id=%s", ["0" * 64, artifact_id])
        elif mutation == "actor":
            connection.execute("UPDATE research_artifacts SET actor=%s WHERE artifact_id=%s", ["operator:other", artifact_id])
        elif mutation == "metadata":
            connection.execute("UPDATE research_artifacts SET metadata='{}'::jsonb WHERE artifact_id=%s", [artifact_id])
        else:
            connection.execute("DELETE FROM research_artifacts WHERE artifact_id=%s", [artifact_id])
    async def verify():
        async with brief_service(dsn) as service:
            with pytest.raises(HypothesisBriefEvidenceInvalid):
                await service.get(brief_id, OWNER)
            with pytest.raises(HypothesisBriefEvidenceInvalid):
                await service.create(request, OWNER)
            with pytest.raises(HypothesisBriefEvidenceInvalid):
                await service.create(request.model_copy(update={"revision": 2, "supersedes_id": artifact_id}), OWNER)
    asyncio.run(verify())


def test_concurrent_identical_append_keeps_one_canonical_revision(brief_database):
    """Racing writers retain one immutable revision, with conflict retries resolving the same receipt."""
    dsn, brief_id = brief_database
    request = HypothesisBriefRequest.model_validate(brief_request(brief_id))
    async def exercise():
        async with brief_service(dsn) as service:
            first = await service.create(request, OWNER)
            successor = request.model_copy(update={"revision": 2, "status": "accepted",
                                                   "supersedes_id": first.hypothesis_brief.artifact_id})
            outcomes = await asyncio.gather(*(service.create(successor, OWNER) for _ in range(3)), return_exceptions=True)
            assert any(not isinstance(item, Exception) for item in outcomes)
            assert all(not isinstance(item, Exception) or isinstance(item, HypothesisBriefConflict) for item in outcomes)
            assert (await service.create(successor, OWNER)).idempotent_replay
    asyncio.run(exercise())
    with psycopg.connect(dsn) as connection:
        assert connection.execute("SELECT count(*) FROM research_artifacts WHERE payload->>'brief_id'=%s", [brief_id]).fetchone()[0] == 2
        assert connection.execute("SELECT count(*) FROM console_app.hypothesis_brief_revisions WHERE brief_id=%s", [brief_id]).fetchone()[0] == 2


def test_failed_binding_insert_rolls_back_canonical_artifact(brief_database):
    """An ownership-binding constraint failure cannot leave an unowned canonical brief behind."""
    dsn, brief_id = brief_database
    from trader_research.governance import HypothesisBrief
    payload = {**brief_request(brief_id), "artifact_type": "hypothesis_card",
               "actor": OWNER.principal_id, "requested_by": OWNER.principal_id}
    canonical = HypothesisBrief.from_dict(payload)
    with psycopg.connect(dsn) as connection:
        connection.execute(
            "INSERT INTO console_app.hypothesis_brief_revisions "
            "(brief_id, revision, scope_id, owner, artifact_id, payload_sha256) VALUES (%s, 1, %s, %s, %s, %s)",
            [brief_id + "_occupied", "research-test", OWNER.principal_id, canonical.artifact_id, "0" * 64],
        )
    async def exercise():
        async with brief_service(dsn) as service:
            with pytest.raises(HypothesisBriefConflict):
                await service.create(HypothesisBriefRequest.model_validate(brief_request(brief_id)), OWNER)
    asyncio.run(exercise())
    with psycopg.connect(dsn) as connection:
        assert connection.execute("SELECT count(*) FROM research_artifacts WHERE artifact_id=%s", [canonical.artifact_id]).fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM console_app.hypothesis_brief_revisions WHERE brief_id=%s", [brief_id]).fetchone()[0] == 0
