"""Human candidate-to-proposal command through actual Research and PostgreSQL.

Subject: Exact accepted intent/candidate/Data to prospective human-authored protocol.
Level: HTTP/PostgreSQL and canonical governance integration.
Collaborators: Actual comparison/candidate APIs, canonical proposal builder, SQL stores;
deterministic admitted implementation and qualified-Data-shaped fixtures.
Guarantees: Human attribution, explicit unapproved scope, immutable replay/restart,
actionable authority/evidence failures and atomic artifact/ledger persistence.
Non-goals: Market-data qualification, browser authoring, models, worker execution or scientific inference.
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
from psycopg_pool import AsyncConnectionPool
import pytest

from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from trader_console_api.repositories.database import ConsoleDatabase
from trader_console_api.repositories.candidate_authoring import CandidateAuthoringRepository
from trader_console_api.repositories.protocol_proposals import HumanProtocolProposalRepository
from trader_console_api.repositories.protocol_proposals_schema import install_protocol_proposals_schema
from trader_console_api.repositories.protocol_reviews import ProtocolReviewRepository
from trader_console_api.repositories.protocol_reviews_schema import install_protocol_review_schema
from trader_console_api.routers.protocol_proposals import router
from trader_console_api.routers.protocol_reviews import router as review_router
from trader_console_api.services.protocol_proposals import HumanProtocolProposalService
from trader_console_api.services.protocol_reviews import ProtocolReviewService
from tests.trader_console_api.repositories.test_candidate_authoring_postgres import authoring_inputs, _compare, _create_request  # noqa: F401
from tests.trader_console_api.repositories.test_strategy_candidates_postgres import candidate_app

pytestmark = pytest.mark.postgres
unfiltered = pytest.mark.parametrize("authoring_inputs", [{"source": None}], indirect=True)
SCOPE = "00000000-0000-0000-0000-000000000368"


def proposal_app(dsn: str, principal: str | None = "operator:jared") -> FastAPI:
    """Compose actual proposal and review services over the candidate fixture scope."""
    settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": dsn,
        "TRADER_CONSOLE_SCOPE_ID": SCOPE, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
    @asynccontextmanager
    async def lifespan(app):
        async with AsyncConnectionPool(dsn, min_size=1, max_size=2, open=False) as pool:
            database = ConsoleDatabase(pool, settings)
            app.state.human_protocol_proposal_service = HumanProtocolProposalService(HumanProtocolProposalRepository(CandidateAuthoringRepository(database, SCOPE)))
            app.state.protocol_review_service = ProtocolReviewService(ProtocolReviewRepository(database, SCOPE))
            yield
    class Authentication:
        async def authenticate(self, _request):
            return TraderPrincipal(principal_id=principal)
    app = FastAPI(lifespan=lifespan)
    if principal is not None:
        app.state.authentication_provider = Authentication()
    app.include_router(router)
    app.include_router(review_router)
    return app


def prepare_proposal_input(dsn, comparison_inputs):
    """Create a candidate through actual APIs, retaining explicit fixture Data producer provenance."""
    with psycopg.connect(dsn) as connection:
        install_protocol_proposals_schema(connection)
        install_protocol_review_schema(connection)
        for kind, identity in (("dataset_manifest", comparison_inputs["data_scope"]["manifest_artifact_id"]),
                               ("data_quality_report", comparison_inputs["data_scope"]["quality_artifact_id"])):
            connection.execute("UPDATE research_artifacts SET producer_tool='data_create_research_snapshot' WHERE artifact_type=%s AND artifact_id=%s", [kind, identity])
    with TestClient(candidate_app(dsn)) as client:
        comparison = _compare(client, comparison_inputs)
        created = client.post("/api/strategy-candidates", json=_create_request(comparison))
        assert created.status_code == 201, created.text
        candidate = created.json()["candidate"]
    request = {"idempotency_key": str(uuid4()), "candidate_payload_sha256": candidate["candidate"]["payload_sha256"],
        "brief_payload_sha256": candidate["brief"]["payload_sha256"], "data_scope": comparison_inputs["data_scope"],
        "initial_cash": 100_000, "currency": "USD", "commission_per_order": 0.25, "slippage_bps": 1,
        "max_bars": 1000, "deterministic_seed": 7, "max_runs": 1, "claim_scope": "exploratory_single_backtest"}
    return candidate, request


@unfiltered
def test_human_proposal_is_unapproved_and_reopens_after_process_restart(authoring_inputs):  # noqa: F811
    """Actual human attribution and exact candidate/brief refs survive immutable proposal replay."""
    dsn, inputs = authoring_inputs
    candidate, request = prepare_proposal_input(dsn, inputs)
    path = f"/api/strategy-candidates/{candidate['candidate_id']}/protocol-proposals"
    with TestClient(proposal_app(dsn)) as client:
        response = client.post(path, json=request)
        assert response.status_code == 201, response.text
        result = response.json()
        assert result["proposed_by"] == "operator:jared"
        assert result["status"] == "proposed" and not result["idempotent_replay"]
        review = client.get(f"/api/protocol-proposals/{result['proposal_id']}")
        assert review.status_code == 200, review.text
        assert review.json()["decision"] is None
        assert review.json()["design"]["max_runs"] == 1
        assert review.json()["design"]["evaluation_questions"] == [candidate["brief"]["payload"]["question"]]
    script = '''import json, os
from fastapi.testclient import TestClient
from tests.trader_console_api.repositories.test_protocol_proposals_postgres import proposal_app
with TestClient(proposal_app(os.environ['PROPOSAL_TEST_DSN'])) as client:
 response=client.post(os.environ['PROPOSAL_TEST_PATH'],json=json.loads(os.environ['PROPOSAL_TEST_REQUEST']))
 assert response.status_code==201,response.text
 print(json.dumps(response.json()))
'''
    process = subprocess.run([sys.executable, "-c", script], env={**os.environ, "PROPOSAL_TEST_DSN": dsn,
        "PROPOSAL_TEST_PATH": path, "PROPOSAL_TEST_REQUEST": json.dumps(request)}, check=True, capture_output=True, text=True)
    assert json.loads(process.stdout) == {**result, "idempotent_replay": True}
    with psycopg.connect(dsn) as connection:
        proposal, actor = connection.execute("SELECT payload, actor FROM research_artifacts WHERE artifact_type='experiment_protocol_proposal' AND artifact_id=%s", [result["proposal_id"]]).fetchone()
        objective = connection.execute("SELECT payload FROM research_artifacts WHERE artifact_type='research_objective' AND artifact_id=%s", [result["objective_id"]]).fetchone()[0]
        assert actor == "operator:jared" == proposal["proposed_by"]
        assert all(approval["status"] == "requested" for approval in proposal["protocol"]["approvals"])
        assert {ref["artifact_id"] for ref in objective["supplied_artifact_refs"]} >= {candidate["candidate_id"], candidate["brief"]["artifact_id"]}
        assert connection.execute("SELECT count(*) FROM research_artifacts WHERE artifact_type='experiment_protocol' AND artifact_id=%s", [proposal["protocol"]["protocol_id"]]).fetchone()[0] == 0


@pytest.mark.parametrize("principal,status", [(None, 401), ("agent:data", 403), ("operator:other", 403)])
@unfiltered
def test_human_proposal_requires_actual_brief_owner(authoring_inputs, principal, status):  # noqa: F811
    """A candidate cannot become another human's or an agent's proposal through this endpoint."""
    dsn, inputs = authoring_inputs
    candidate, request = prepare_proposal_input(dsn, inputs)
    with TestClient(proposal_app(dsn, principal)) as client:
        response = client.post(f"/api/strategy-candidates/{candidate['candidate_id']}/protocol-proposals", json=request)
        assert response.status_code == status, response.text


@pytest.mark.parametrize("change", ["candidate_hash", "brief_hash", "data_scope", "unsupported_claim", "replay"])
@unfiltered
def test_human_proposal_rejects_changed_evidence_or_scope(authoring_inputs, change):  # noqa: F811
    """Changed candidate/intent/Data or a stronger claim cannot inherit the reviewed request."""
    dsn, inputs = authoring_inputs
    candidate, request = prepare_proposal_input(dsn, inputs)
    path = f"/api/strategy-candidates/{candidate['candidate_id']}/protocol-proposals"
    with TestClient(proposal_app(dsn)) as client:
        if change == "replay":
            created = client.post(path, json=request)
            assert created.status_code == 201, created.text
            request["initial_cash"] += 1
        elif change == "candidate_hash":
            request["candidate_payload_sha256"] = "0" * 64
        elif change == "brief_hash":
            request["brief_payload_sha256"] = "0" * 64
        elif change == "data_scope":
            request["data_scope"]["scope_fingerprint"] = "0" * 64
        else:
            request["claim_scope"] = "independent_confirmation"
        response = client.post(path, json=request)
        assert response.status_code in (409, 422), response.text


@unfiltered
def test_human_proposal_and_objective_roll_back_with_failed_binding(authoring_inputs):  # noqa: F811
    """A failed request binding cannot leave a partial objective or untracked proposal."""
    dsn, inputs = authoring_inputs
    candidate, request = prepare_proposal_input(dsn, inputs)
    with psycopg.connect(dsn) as connection:
        before = connection.execute("SELECT artifact_type,artifact_id,payload FROM research_artifacts ORDER BY 1,2").fetchall()
        connection.execute("ALTER TABLE console_app.protocol_proposals ADD CONSTRAINT reject_proposal_test_write CHECK (false) NOT VALID")
    try:
        with TestClient(proposal_app(dsn)) as client:
            response = client.post(f"/api/strategy-candidates/{candidate['candidate_id']}/protocol-proposals", json=request)
            assert response.status_code == 503, response.text
        with psycopg.connect(dsn) as connection:
            assert connection.execute("SELECT artifact_type,artifact_id,payload FROM research_artifacts ORDER BY 1,2").fetchall() == before
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute("ALTER TABLE console_app.protocol_proposals DROP CONSTRAINT reject_proposal_test_write")


@unfiltered
def test_changed_canonical_data_blocks_the_pinned_candidate_proposal(authoring_inputs):  # noqa: F811
    """Stale producer evidence cannot authorize new prospective protocol artifacts."""
    dsn, inputs = authoring_inputs
    candidate, request = prepare_proposal_input(dsn, inputs)
    with psycopg.connect(dsn) as connection:
        connection.execute("UPDATE research_artifacts SET payload=jsonb_set(payload,'{complete}','false') WHERE artifact_type='dataset_manifest' AND artifact_id=%s", [inputs["data_scope"]["manifest_artifact_id"]])
        before = connection.execute("SELECT count(*) FROM research_artifacts WHERE artifact_type='experiment_protocol_proposal'").fetchone()[0]
    with TestClient(proposal_app(dsn)) as client:
        response = client.post(f"/api/strategy-candidates/{candidate['candidate_id']}/protocol-proposals", json=request)
        assert response.status_code in (409, 422), response.text
    with psycopg.connect(dsn) as connection:
        assert connection.execute("SELECT count(*) FROM research_artifacts WHERE artifact_type='experiment_protocol_proposal'").fetchone()[0] == before


@unfiltered
def test_exact_replay_detects_changed_canonical_objective(authoring_inputs):  # noqa: F811
    """A durable retry never blesses a changed objective behind the retained proposal digest."""
    dsn, inputs = authoring_inputs
    candidate, request = prepare_proposal_input(dsn, inputs)
    path = f"/api/strategy-candidates/{candidate['candidate_id']}/protocol-proposals"
    with TestClient(proposal_app(dsn)) as client:
        created = client.post(path, json=request)
        assert created.status_code == 201, created.text
        with psycopg.connect(dsn) as connection:
            connection.execute("UPDATE research_artifacts SET payload=jsonb_set(payload,'{statement}','\"Different question\"') WHERE artifact_type='research_objective' AND artifact_id=%s", [created.json()["objective_id"]])
        replay = client.post(path, json=request)
        assert replay.status_code == 409, replay.text
        review = client.get(f"/api/protocol-proposals/{created.json()['proposal_id']}")
        assert review.status_code == 409, review.text


@unfiltered
def test_human_proposal_approval_binds_exact_candidate_and_accepted_intent(authoring_inputs):  # noqa: F811
    """Human approval records the actual owner and rejects a later mutation of pinned intent."""
    dsn, inputs = authoring_inputs
    candidate, request = prepare_proposal_input(dsn, inputs)
    with TestClient(proposal_app(dsn)) as client:
        created = client.post(f"/api/strategy-candidates/{candidate['candidate_id']}/protocol-proposals", json=request)
        assert created.status_code == 201, created.text
        path = f"/api/protocol-proposals/{created.json()['proposal_id']}"
        review = client.get(path)
        assert review.status_code == 200, review.text
        decision = {**review.json()["pins"], "idempotency_key": str(uuid4()),
                    "decision": "approve", "rationale": "Accept this exact exploratory baseline and its limitations"}
        approved = client.post(path + "/decisions", json=decision)
        assert approved.status_code == 201, approved.text
        assert approved.json()["operator_id"] == "operator:jared"
        with psycopg.connect(dsn) as connection:
            connection.execute("UPDATE research_artifacts SET payload=jsonb_set(payload,'{question}','\"Changed accepted question\"') WHERE artifact_type='hypothesis_card' AND artifact_id=%s", [candidate["brief"]["artifact_id"]])
        reopened = client.get(path)
        assert reopened.status_code == 409, reopened.text
        replay = client.post(path + "/decisions", json=decision)
        assert replay.status_code == 409, replay.text


def test_filtered_source_is_blocked_before_proposal_or_objective_creation(authoring_inputs):  # noqa: F811
    """Unsupported filtered Data gets an explicit blocker without silently widening its scope."""
    dsn, inputs = authoring_inputs
    candidate, request = prepare_proposal_input(dsn, inputs)
    with psycopg.connect(dsn) as connection:
        before = connection.execute("SELECT artifact_type,artifact_id,payload FROM research_artifacts ORDER BY 1,2").fetchall()
    with TestClient(proposal_app(dsn)) as client:
        response = client.post(f"/api/strategy-candidates/{candidate['candidate_id']}/protocol-proposals", json=request)
        assert response.status_code == 422, response.text
        assert "Source-filtered Data is not supported" in response.text
    with psycopg.connect(dsn) as connection:
        assert connection.execute("SELECT artifact_type,artifact_id,payload FROM research_artifacts ORDER BY 1,2").fetchall() == before
