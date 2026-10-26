"""Ordinary owner observations over retained execution membership.

Subject: Append/reopen prose and truthful failure/run identity.
Level: PostgreSQL-backed HTTP integration.
Collaborators: Actual repositories, services, routers, PostgreSQL and typed contracts;
only the deployment principal is supplied by the named-experiment test helper.
Guarantees: Durable exact retries, scope/owner isolation, stale identity rejection and
failed-command notes without scientific artifacts or producer results.
Non-goals: Producer execution, frontend presentation, scientific approval or broker authority.
"""

from uuid import uuid4

import psycopg
import pytest

from trader_console_api.repositories.run_observations import RunObservationRepository
from trader_console_api.repositories.run_observations_schema import install_run_observation_schema
from trader_console_api.routers.run_observations import router
from trader_console_api.services.run_observations import RunObservationService
from tests.trader_console_api.repositories.test_named_experiments_postgres import (
    OWNER, _Database, _client, _create, _seed_definition,
)

from tests.trader_console_api.repositories import test_named_experiments_postgres as named_fixture

installed = named_fixture.installed
pytestmark = pytest.mark.postgres


@pytest.fixture
def observation_store(installed):
    """Install additive storage and delete notes before their existing command fixtures."""
    dsn, scope = installed
    with psycopg.connect(dsn) as connection:
        install_run_observation_schema(connection)
        install_run_observation_schema(connection)
    yield dsn, scope
    with psycopg.connect(dsn) as connection:
        connection.execute("DELETE FROM console_app.run_observations WHERE scope_id = %s", [scope])


def _notes_client(dsn, scope, owner=OWNER):
    """Mount real note boundaries over the existing guarded database and authentication helper."""
    client = _client(dsn, scope, owner)
    client.app.include_router(router)
    client.app.state.run_observation_service = RunObservationService(RunObservationRepository(_Database(dsn), scope))
    return client


def _execution(client, dsn, scope, *, status="failed", run_id=None):
    """Retain a command outcome directly; no fabricated scientific or producer evidence."""
    experiment = _create(client)["experiment_id"]
    definition = _seed_definition(dsn, scope)
    command = client.post("/api/backtests/executions", json={
        "definition_id": definition, "experiment_id": experiment, "idempotency_key": "execution-1",
    }).json()
    with psycopg.connect(dsn) as connection:
        connection.execute("UPDATE console_app.backtest_executions SET status=%s, run_id=%s WHERE scope_id=%s AND execution_id=%s",
                           [status, run_id, scope, command["execution_id"]])
    return f'/api/named-experiments/{experiment}/executions/{command["execution_id"]}/observations'


def test_failed_command_notes_reopen_without_producer_or_scientific_artifacts(observation_store):
    """Failure prose persists unchanged across reconnects, and exact retry never duplicates it."""
    dsn, scope = observation_store
    request = {"observation": "  Source coverage unavailable  ", "next_action": "Qualify a wider retained window", "expected_run_id": None, "idempotency_key": "note-1"}
    with _notes_client(dsn, scope) as client:
        path = _execution(client, dsn, scope)
        initial = client.get(path)
        assert initial.status_code == 200 and initial.json()["execution"]["status"] == "failed"
        assert initial.json()["execution"]["run_id"] is None and initial.json()["items"] == []
        first = client.post(path, json=request)
        assert first.status_code == 201, first.text
        assert first.json()["observation"] == "Source coverage unavailable"
        assert first.json()["owner"] == OWNER and first.json()["run_id"] is None
        assert client.post(path, json=request).json() == first.json()
        assert client.post(path, json={**request, "observation": "Changed prose"}).status_code == 409
        assert first.headers["cache-control"] == "no-store"
    with _notes_client(dsn, scope) as reopened:
        result = reopened.get(path).json()
        assert result["items"] == [first.json()]
        assert result["execution"]["status"] == "failed"
        assert result["page"]["total"] == 1


def test_observations_enforce_owner_scope_and_exact_experiment_membership(observation_store):
    """Foreign owner, scope, experiment and agent requests cannot read or append notes."""
    dsn, scope = observation_store
    request = {"observation": "Inspect the failure", "expected_run_id": None, "idempotency_key": "note-1"}
    with _notes_client(dsn, scope) as client:
        path = _execution(client, dsn, scope)
        wrong_experiment = path.split("/")
        wrong_experiment[3] = str(uuid4())
        assert client.get("/".join(wrong_experiment)).status_code == 404
        assert client.post("/".join(wrong_experiment), json=request).status_code == 404
    for other_scope, owner, expected in ((scope, "human:other", 404), (scope + "-other", OWNER, 404), (scope, None, 401), (scope, "agent:research", 403)):
        with _notes_client(dsn, other_scope, owner) as other:
            assert other.get(path).status_code == expected
            assert other.post(path, json=request).status_code == expected


def test_run_lookup_paging_and_stale_identity_keep_notes_exact(observation_store):
    """Run lookup derives membership server-side; a later run assignment requires explicit refresh."""
    dsn, scope = observation_store
    with _notes_client(dsn, scope) as client:
        path = _execution(client, dsn, scope, status="partial")
        request = {"observation": "Stopped before result publication", "expected_run_id": None, "idempotency_key": "before-run"}
        assert client.post(path, json=request).status_code == 201
        command = client.get(path).json()["execution"]
        with psycopg.connect(dsn) as connection:
            connection.execute("UPDATE console_app.backtest_executions SET run_id='partial-run' WHERE scope_id=%s AND execution_id=%s",
                               [scope, command["execution_id"]])
        assert client.post(path, json={**request, "idempotency_key": "stale"}).status_code == 409
        by_run = "/api/runs/partial-run/observations"
        current = client.get(by_run).json()
        assert current["execution"]["execution_id"] == command["execution_id"]
        assert current["items"][0]["run_id"] is None
        for number in range(2):
            response = client.post(by_run, json={"observation": f"Partial result observation {number}", "expected_run_id": "partial-run", "idempotency_key": f"run-{number}"})
            assert response.status_code == 201 and response.json()["run_id"] == "partial-run"
        page = client.get(by_run + "?limit=1&offset=1").json()
        assert page["page"]["total"] == 3 and page["page"]["has_more"] and len(page["items"]) == 1
        assert client.get("/api/runs/historical-unowned/observations").status_code == 404
        assert client.post(by_run, json={"observation": " ", "expected_run_id": "partial-run", "idempotency_key": "blank"}).status_code == 422
        assert client.post(by_run, json={"observation": "Prose", "expected_run_id": "partial-run", "idempotency_key": "authority", "owner": "human:other"}).status_code == 422


def test_explicit_observation_installer_and_status_are_repeatable(observation_store, monkeypatch, capsys):
    """The documented installer is additive and status observes its shape without DDL."""
    from trader_console_api.repositories.run_observations_schema import main
    dsn, _scope = observation_store
    monkeypatch.setenv("TRADER_CONSOLE_DATABASE_URL", dsn)
    main(["install"])
    main(["status"])
    assert capsys.readouterr().out.count("Run observation storage version 1 is available.") == 2
