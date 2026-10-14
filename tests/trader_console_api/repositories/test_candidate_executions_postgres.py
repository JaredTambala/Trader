"""Human candidate admission through actual HTTP, canonical governance and PostgreSQL.

Subject: Exact accepted candidate and human approval become one durable ResearchJob.
Level: API/persistence integration, including fresh-process recovery.
Collaborators: Actual candidate/proposal/approval services and PostgreSQL; admitted
strategy and Data payloads are deterministic fixtures, not scientific evidence.
Guarantees: Exact immutable pins, owner/scope isolation, atomic admission and replay.
Non-goals: Browser operation, actual replay execution or investment performance.
Cohesion: Shared full input chain supports one admission boundary and its failures.
"""

import json
import os
import subprocess
import sys

from fastapi.testclient import TestClient
import psycopg
from psycopg.types.json import Jsonb
import pytest

from trader.event_store.console_read_contract import install_console_read_contract
from trader.event_store.schema import POSTGRES_SCHEMA_STATEMENTS
from trader_console_api.application import create_app
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from trader_console_api.repositories.candidate_executions_schema import install_candidate_executions_schema
from tests.trader_console_api.repositories.test_candidate_authoring_postgres import authoring_inputs  # noqa: F401
from tests.trader_console_api.repositories.test_protocol_proposals_postgres import prepare_proposal_input, proposal_app, SCOPE

pytestmark = [pytest.mark.postgres, pytest.mark.parametrize("authoring_inputs", [{"source": None}], indirect=True)]
CODE = "candidate-execution-code-test"
ENVIRONMENT = "candidate-execution-environment-test"


@pytest.fixture(autouse=True)
def release_created_jobs(postgres_settings):
    """Remove only job identities admitted by this test after its assertions finish."""
    with psycopg.connect(**postgres_settings) as connection:
        present = connection.execute("SELECT to_regclass('research_jobs')").fetchone()[0]
        before = {row[0] for row in connection.execute("SELECT job_id FROM research_jobs")} if present else set()
    yield
    with psycopg.connect(**postgres_settings) as connection:
        present = connection.execute("SELECT to_regclass('research_jobs')").fetchone()[0]
        if not present:
            return
        added = list({row[0] for row in connection.execute("SELECT job_id FROM research_jobs")} - before)
        connection.execute("DELETE FROM research_job_transitions WHERE job_id=ANY(%s)", [added])
        connection.execute("DELETE FROM research_jobs WHERE job_id=ANY(%s)", [added])
        if connection.execute("SELECT to_regclass('console_app.candidate_executions')").fetchone()[0]:
            connection.execute("DELETE FROM console_app.candidate_executions WHERE job_id=ANY(%s)", [added])


def execution_app(dsn, principal="operator:jared", *, scope=SCOPE, code=CODE):
    """Use the production composition root with explicit test authentication and pins."""
    values = {"TRADER_CONSOLE_DATABASE_URL": dsn, "TRADER_CONSOLE_SCOPE_ID": scope,
              "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest", "TRADER_CONSOLE_RESEARCH_ENVIRONMENT_IDENTITY": ENVIRONMENT}
    if code is not None:
        values["TRADER_CONSOLE_RESEARCH_CODE_IDENTITY"] = code
    class Authentication:
        async def authenticate(self, _request):
            return TraderPrincipal(principal_id=principal)
    return create_app(ConsoleApiSettings.from_environment(values), authentication_provider=Authentication() if principal else None)


def approved_execution_inputs(dsn, inputs, *, decision="approve", adapted=False, max_bars=1000):
    """Use actual public commands to create the candidate and explicitly decide its protocol."""
    candidate, request = prepare_proposal_input(dsn, inputs)
    request["max_bars"] = max_bars
    if adapted:
        from trader_research.experiments import create_strategy_candidate_handoff
        from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
        from tests.trader_console_api.repositories.test_strategy_candidates_postgres import candidate_app
        store = PostgresResearchArtifactStore(dsn=dsn)
        payload = candidate["candidate"]["payload"]
        result = create_strategy_candidate_handoff(brief_handoff=payload["brief_ref"], catalogue_comparison=payload["catalogue_comparison"],
            construction_decision="bounded_adaptation", strategy_validation_ref=payload["strategy_validation_ref"],
            risk_validation_ref=payload["risk_validation_ref"], next_decision=payload["next_decision"],
            data_refs=payload["data_refs"], artifact_store=store)
        assert result.ok, result.errors
        with TestClient(candidate_app(dsn)) as reader:
            candidate = reader.get("/api/strategy-candidates/" + result.data["candidate"]["candidate_id"]).json()
        request["candidate_payload_sha256"] = candidate["candidate"]["payload_sha256"]
        store.close()
    with TestClient(proposal_app(dsn)) as client:
        proposed = client.post(f"/api/strategy-candidates/{candidate['candidate_id']}/protocol-proposals", json=request)
        assert proposed.status_code == 201, proposed.text
        proposal = proposed.json()
        path = f"/api/protocol-proposals/{proposal['proposal_id']}"
        review = client.get(path)
        assert review.status_code == 200, review.text
        response = client.post(path + "/decisions", json={**review.json()["pins"], "decision": decision,
            "idempotency_key": request["idempotency_key"], "rationale": "Explicit bounded exploratory review"})
        assert response.status_code == 201, response.text
        receipt = response.json()
    with psycopg.connect(dsn) as connection:
        for statement in POSTGRES_SCHEMA_STATEMENTS:
            connection.execute(statement)
        install_console_read_contract(connection)
        install_candidate_executions_schema(connection)
    return candidate, {"candidate_sha256": candidate["candidate"]["payload_sha256"],
        "proposal_id": proposal["proposal_id"], "proposal_sha256": proposal["proposal_sha256"],
        "approved_protocol_id": receipt["protocol_id"], "approved_protocol_sha256": receipt["protocol_sha256"]}


def test_human_execution_admission_replays_and_reopens_exact_job(authoring_inputs):  # noqa: F811
    """Actual owner attribution and exact candidate/request survive retry and a fresh API process."""
    dsn, inputs = authoring_inputs
    candidate, request = approved_execution_inputs(dsn, inputs)
    path = f"/api/strategy-candidates/{candidate['candidate_id']}/executions"
    with TestClient(execution_app(dsn)) as client:
        response = client.post(path, json=request)
        assert response.status_code == 201, response.text
        job = response.json()
        assert job["actor"] == job["requested_by"] == "operator:jared"
        assert job["status"] == "queued" and job["attempt"] == 0
        assert job["code_identity"] == CODE and job["environment_identity"] == ENVIRONMENT
        replay = client.post(path, json=request)
        assert replay.status_code == 200, replay.text
        assert replay.json() == {**job, "idempotent_replay": True}
        assert client.get(path + "/" + job["job_id"]).json() == job
    script = '''import json, os
from fastapi.testclient import TestClient
from tests.trader_console_api.repositories.test_candidate_executions_postgres import execution_app
with TestClient(execution_app(os.environ['EXECUTION_TEST_DSN'])) as client:
 response=client.get(os.environ['EXECUTION_TEST_PATH'])
 assert response.status_code==200,response.text
 print(json.dumps(response.json()))
'''
    process = subprocess.run([sys.executable, "-c", script], env={**os.environ, "EXECUTION_TEST_DSN": dsn,
        "EXECUTION_TEST_PATH": path + "/" + job["job_id"]}, capture_output=True, text=True, check=True)
    assert json.loads(process.stdout) == job
    with psycopg.connect(dsn) as connection:
        assert connection.execute("SELECT count(*) FROM research_job_transitions WHERE job_id=%s", [job["job_id"]]).fetchone()[0] == 1
        payload = connection.execute("SELECT payload FROM research_artifacts WHERE artifact_type='experiment_job_request' AND artifact_id=%s", [job["request_ref"].rsplit("/", 1)[1]]).fetchone()[0]
        assert payload["candidate_ref"]["artifact_id"] == candidate["candidate_id"]


@pytest.mark.parametrize("principal,status", [(None, 401), ("agent:data", 403), ("operator:other", 403)])
def test_candidate_execution_rejects_nonowner(authoring_inputs, principal, status):  # noqa: F811
    """Only the actual authenticated brief owner can queue this candidate."""
    dsn, inputs = authoring_inputs
    candidate, request = approved_execution_inputs(dsn, inputs)
    with TestClient(execution_app(dsn, principal)) as client:
        response = client.post(f"/api/strategy-candidates/{candidate['candidate_id']}/executions", json=request)
        assert response.status_code == status, response.text


@pytest.mark.parametrize("change", ["candidate_sha256", "proposal_sha256", "approved_protocol_sha256", "owner_field", "code", "scope", "deny", "source"])
def test_execution_rejects_changed_evidence_authority_or_missing_pins(authoring_inputs, change):  # noqa: F811
    """No job or partial request persists after tampering, denial, foreign scope or missing trusted pins."""
    dsn, inputs = authoring_inputs
    candidate, request = approved_execution_inputs(dsn, inputs, decision="deny" if change == "deny" else "approve")
    options = {}
    if change.endswith("sha256"):
        request[change] = "0" * 64
    elif change == "owner_field":
        request["actor"] = "workflow_executor"
    elif change == "code":
        options["code"] = None
    elif change == "scope":
        options["scope"] = "foreign-scope"
    elif change == "source":
        with psycopg.connect(dsn) as connection:
            identity = inputs["strategy"]["implementation_version_id"]
            connection.execute("UPDATE research_artifacts SET payload=payload || %s WHERE artifact_type='implementation_version' AND artifact_id=%s",
                               [Jsonb({"source_code": "raise RuntimeError('do not execute')"}), identity])
    with psycopg.connect(dsn) as connection:
        before = connection.execute("SELECT count(*) FROM research_jobs").fetchone()[0]
        artifacts = connection.execute("SELECT count(*) FROM research_artifacts WHERE artifact_type='experiment_job_request'").fetchone()[0]
    with TestClient(execution_app(dsn, **options)) as client:
        response = client.post(f"/api/strategy-candidates/{candidate['candidate_id']}/executions", json=request)
        assert response.status_code in (409, 422, 503), response.text
    with psycopg.connect(dsn) as connection:
        assert connection.execute("SELECT count(*) FROM research_jobs").fetchone()[0] == before
        assert connection.execute("SELECT count(*) FROM research_artifacts WHERE artifact_type='experiment_job_request'").fetchone()[0] == artifacts


def test_retained_request_attribution_tamper_blocks_read_and_replay(authoring_inputs):  # noqa: F811
    """A changed durable request actor cannot be displayed or retried as human-authorized execution."""
    dsn, inputs = authoring_inputs
    candidate, request = approved_execution_inputs(dsn, inputs)
    path = f"/api/strategy-candidates/{candidate['candidate_id']}/executions"
    with TestClient(execution_app(dsn)) as client:
        created = client.post(path, json=request)
        assert created.status_code == 201, created.text
        job = created.json()
        with TestClient(execution_app(dsn, scope="foreign-scope")) as foreign:
            assert foreign.get(path + "/" + job["job_id"]).status_code == 404
        with psycopg.connect(dsn) as connection:
            connection.execute("UPDATE research_artifacts SET actor='agent:forged' WHERE artifact_type='experiment_job_request' AND artifact_id=%s",
                               [job["request_ref"].rsplit("/", 1)[1]])
        assert client.get(path + "/" + job["job_id"]).status_code == 409
        assert client.post(path, json=request).status_code == 409
        with psycopg.connect(dsn) as connection:
            assert connection.execute("SELECT count(*) FROM research_job_transitions WHERE job_id=%s", [job["job_id"]]).fetchone()[0] == 1
