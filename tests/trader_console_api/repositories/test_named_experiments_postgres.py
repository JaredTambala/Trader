"""Named experiment persistence and authenticated command admission.

Subject: Console metadata and immutable execution membership across reconnects.
Level: PostgreSQL-backed HTTP integration.
Collaborators: Real Psycopg, repositories, services, routers and contracts; explicit principal provider.
Guarantees: Durable identities, owner/scope isolation, optimistic edits, exact retries and additive installation.
Non-goals: Producer execution/publication, research efficacy, frontend interactions or live trading.
"""

from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb
import pytest

from trader_console_api.contracts import TraderPrincipal
from trader_console_api.repositories.backtest_definitions_schema import install_backtest_definition_schema
from trader_console_api.repositories.backtest_executions import BacktestExecutionRepository
from trader_console_api.repositories.backtest_executions_schema import INSTALL_SQL, install_backtest_execution_schema
from trader_console_api.repositories.named_experiments import NamedExperimentRepository
from trader_console_api.repositories.named_experiments_schema import install_named_experiment_schema
from trader_console_api.named_experiment_contracts import NamedExperimentStorageUnavailable
from trader_console_api.repositories.saved_data_scopes_schema import install_saved_data_scope_schema
from trader_console_api.routers.backtest_executions import router as executions
from trader_console_api.routers.named_experiments import router as experiments
from trader_console_api.services.backtest_executions import BacktestExecutionService
from trader_console_api.services.named_experiments import NamedExperimentService
from tests.trader_console_api.services.test_backtest_worker import _definition

pytestmark = pytest.mark.postgres
OWNER = "human:jared"


class _Database:
    """Use a fresh real connection per repository transaction to prove reopen durability."""

    def __init__(self, dsn):
        self.dsn = dsn

    @asynccontextmanager
    async def command_transaction(self):
        """Commit successful commands and roll back failed admission."""
        async with await psycopg.AsyncConnection.connect(self.dsn) as connection:
            yield connection

    @asynccontextmanager
    async def transaction(self):
        """Keep every observation read only."""
        async with await psycopg.AsyncConnection.connect(self.dsn) as connection:
            await connection.execute("SET TRANSACTION READ ONLY")
            yield connection


def _client(dsn, scope, owner=OWNER):
    """Mount actual boundaries with only deployment authentication supplied by a fixture."""
    app = FastAPI()
    app.include_router(experiments)
    app.include_router(executions)
    database = _Database(dsn)
    app.state.named_experiment_service = NamedExperimentService(NamedExperimentRepository(database, scope))
    app.state.backtest_execution_service = BacktestExecutionService(BacktestExecutionRepository(database, scope))
    if owner is not None:
        class Authentication:
            async def authenticate(self, _request):
                return TraderPrincipal(principal_id=owner)
        app.state.authentication_provider = Authentication()
    return TestClient(app)


@pytest.fixture
def installed(postgres_settings):
    """Install in the guarded test database and clean only this test's scoped records."""
    dsn, scope = make_conninfo(**postgres_settings), "named-test-" + uuid4().hex
    with psycopg.connect(dsn) as connection:
        install_backtest_definition_schema(connection)
        install_saved_data_scope_schema(connection)
        install_backtest_execution_schema(connection)
    yield dsn, scope
    with psycopg.connect(dsn) as connection:
        for table in ("backtest_executions", "named_experiments", "backtest_definitions", "saved_data_scopes"):
            connection.execute(f"DELETE FROM console_app.{table} WHERE scope_id = %s", [scope])


def _create(client, key="experiment-1", name="Mean reversion"):
    """Create a named question through its authenticated public route."""
    response = client.post("/api/named-experiments", json={"name": name, "question": "Does it persist?", "idempotency_key": key})
    assert response.status_code == 201, response.text
    return response.json()


def _seed_definition(dsn, scope, *, owner=OWNER, definition_id=None, revision=1, symbol="AAPL"):
    """Retain valid immutable definition/scope inputs without invoking research validation."""
    definition = _definition()
    saved_id = uuid4()
    handoff = definition.data_scope.model_copy(update={"saved_scope_id": saved_id, "symbols": (symbol,)})
    definition = definition.model_copy(update={"data_scope": handoff, "symbols": (symbol,)})
    definition_id = definition_id or uuid4()
    fingerprint = uuid4().hex + uuid4().hex
    payload = handoff.model_dump(mode="json", exclude={"saved_scope_id", "fingerprint", "evidence_status", "evidence_reason"})
    payload.update(name="Window", research_role="backtest_authoring", created_by=owner)
    with psycopg.connect(dsn) as connection:
        connection.execute(
            "INSERT INTO console_app.saved_data_scopes (scope_id,saved_scope_id,revision,fingerprint,idempotency_key,scope,created_by,evidence_status) "
            "VALUES(%s,%s,1,%s,%s,%s,%s,'active')",
            [scope, saved_id, handoff.fingerprint if revision == 1 and symbol == "AAPL" else fingerprint, str(saved_id), Jsonb(payload), owner],
        )
        connection.execute(
            "INSERT INTO console_app.backtest_definitions(scope_id,definition_id,revision,fingerprint,definition) VALUES(%s,%s,%s,%s,%s)",
            [scope, definition_id, revision, fingerprint, Jsonb(definition.model_dump(mode="json"))],
        )
    return str(definition_id)


def test_metadata_survives_restart_edits_and_exact_creation_replay(installed):
    """Two empty experiments persist; stale edits and changed creation intent conflict."""
    dsn, scope = installed
    with _client(dsn, scope) as client:
        first = _create(client)
        second = _create(client, "experiment-2", "Momentum")
        changed = client.put("/api/named-experiments/" + first["experiment_id"], json={"name": "Revised", "question": None, "expected_revision": 1})
        assert changed.status_code == 200 and changed.json()["revision"] == 2
        assert client.put("/api/named-experiments/" + first["experiment_id"], json={"name": "Stale", "expected_revision": 1}).status_code == 409
        assert _create(client)["experiment_id"] == first["experiment_id"]
        assert client.post("/api/named-experiments", json={"name": "Changed intent", "idempotency_key": "experiment-1"}).status_code == 409
    with _client(dsn, scope) as restarted:
        listed = restarted.get("/api/named-experiments").json()
        assert {item["experiment_id"] for item in listed["items"]} == {first["experiment_id"], second["experiment_id"]}
        assert restarted.get("/api/named-experiments/" + first["experiment_id"]).json()["name"] == "Revised"
    for other_scope, other_owner in ((scope, "human:other"), (scope + "-other", OWNER)):
        with _client(dsn, other_scope, other_owner) as other:
            assert other.get("/api/named-experiments").json()["items"] == []
            assert other.get("/api/named-experiments/" + first["experiment_id"]).status_code == 404
    with _client(dsn, scope, None) as anonymous:
        assert anonymous.get("/api/named-experiments").status_code == 401
    with _client(dsn, scope, "agent:research") as agent:
        assert agent.get("/api/named-experiments").status_code == 403


def test_named_execution_pins_retries_reruns_and_independent_data_scopes(installed):
    """Exact retry retains revision while fresh keys rerun and each definition pins its own Data."""
    dsn, scope = installed
    definition_id = _seed_definition(dsn, scope)
    with _client(dsn, scope) as client:
        experiment = _create(client)["experiment_id"]
        request = {"definition_id": definition_id, "experiment_id": experiment, "idempotency_key": "run-1"}
        first = client.post("/api/backtests/executions", json=request)
        assert first.status_code == 202, first.text
        unchanged = client.post("/api/backtests/executions", json={**request, "idempotency_key": "same-definition-rerun"}).json()
        assert unchanged["execution_id"] != first.json()["execution_id"]
        assert unchanged["definition_revision"] == first.json()["definition_revision"] == 1
        assert unchanged["definition_fingerprint"] == first.json()["definition_fingerprint"]
        _seed_definition(dsn, scope, definition_id=UUID(definition_id), revision=2, symbol="MSFT")
        replay = client.post("/api/backtests/executions", json=request).json()
        assert replay == first.json() and replay["definition_revision"] == 1
        second = client.post("/api/backtests/executions", json={**request, "idempotency_key": "run-2"}).json()
        assert second["definition_revision"] == 2 and second["execution_id"] != replay["execution_id"]
        assert second["experiment_id"] == replay["experiment_id"] == experiment
        assert client.post("/api/backtests/executions", json={**request, "experiment_id": None}).status_code == 409
        assert client.post("/api/backtests/executions", json={**request, "definition_id": str(uuid4())}).status_code == 409
        listed = client.get("/api/backtests/executions", params={"experiment_id": experiment}).json()
        assert listed["page"]["total"] == 3
        other_experiment = _create(client, "other")["experiment_id"]
        assert client.post("/api/backtests/executions", json={**request, "experiment_id": other_experiment}).status_code == 409
    for principal in (None, "human:other"):
        with _client(dsn, scope, principal) as other:
            assert other.get("/api/backtests/executions").json()["items"] == []
            assert other.get("/api/backtests/executions/" + replay["execution_id"]).status_code == 404
            assert other.post("/api/backtests/executions", json=request).status_code in (403, 404)
    with _client(dsn, scope + "-other") as other:
        assert other.post("/api/backtests/executions", json=request).status_code == 404


def test_foreign_saved_scope_cannot_enter_named_experiment(installed):
    """Scope-only definition visibility never grants saved-scope ownership for named admission."""
    dsn, scope = installed
    definition_id = _seed_definition(dsn, scope, owner="human:other")
    with _client(dsn, scope) as client:
        experiment = _create(client)["experiment_id"]
        response = client.post("/api/backtests/executions", json={"definition_id": definition_id, "experiment_id": experiment, "idempotency_key": "foreign"})
        assert response.status_code == 404
        assert client.get("/api/backtests/executions").json()["items"] == []
        standalone = client.post("/api/backtests/executions", json={"definition_id": definition_id, "idempotency_key": "historical-supported"})
        assert standalone.status_code == 202 and standalone.json()["experiment_id"] is None


def test_explicit_upgrade_reinstall_and_incompatible_shape(postgres_settings):
    """Installing membership preserves legacy commands and rejects incompatible metadata."""
    dsn = make_conninfo(**postgres_settings)
    # All DDL and seed rows in this test roll back; no shared relation is permanently replaced.
    with psycopg.connect(dsn) as connection:
        try:
            connection.execute("CREATE SCHEMA IF NOT EXISTS console_app")
            install_backtest_definition_schema(connection)
            connection.execute("ALTER TABLE IF EXISTS console_app.backtest_executions RENAME TO executions_625_test_backup")
            connection.execute(INSTALL_SQL)
            scope, definition_id, execution_id = "legacy-" + uuid4().hex, uuid4(), uuid4()
            connection.execute("INSERT INTO console_app.backtest_definitions(scope_id,definition_id,revision,fingerprint,definition) VALUES(%s,%s,1,%s,'{}')", [scope, definition_id, "a" * 64])
            connection.execute("INSERT INTO console_app.backtest_executions(scope_id,execution_id,definition_id,definition_revision,definition_fingerprint,idempotency_key,status) VALUES(%s,%s,%s,1,%s,'old','queued')", [scope, execution_id, definition_id, "a" * 64])
            install_backtest_execution_schema(connection)
            install_backtest_execution_schema(connection)
            row = connection.execute("SELECT execution_id,experiment_id FROM console_app.backtest_executions WHERE scope_id=%s", [scope]).fetchone()
            assert row == (execution_id, None)
            connection.execute("ALTER TABLE console_app.named_experiments ADD COLUMN incompatible integer")
            with pytest.raises(NamedExperimentStorageUnavailable, match="incompatible"):
                install_named_experiment_schema(connection)
        finally:
            connection.rollback()
