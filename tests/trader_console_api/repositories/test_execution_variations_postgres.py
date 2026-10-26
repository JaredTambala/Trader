"""Source-linked repeated execution admission without changing immutable inputs.

Subject: Same-definition reruns, changed definitions and source command identity.
Level: PostgreSQL HTTP/application/repository integration.
Collaborators: Real guarded Postgres, actual command service/router; seeded immutable inputs.
Guarantees: Exact revision pins, scoped source ownership, durable lineage and retry identity.
Non-goals: Producer execution, scientific efficacy, source-bar quality or browser behavior.
"""

from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb
import pytest

from trader_console_api.repositories.backtest_definitions import BacktestDefinitionRepository
from trader_console_api.routers.backtest_definitions import router as definitions
from trader_console_api.services.backtest_definitions import BacktestDefinitionService
from tests.trader_console_api.repositories.test_named_experiments_postgres import (
    _Database, _client, _create, _seed_definition, installed as installed_storage,
)

pytestmark = pytest.mark.postgres


@pytest.fixture
def variation_storage(postgres_settings):
    """Reuse the scoped installer/cleanup fixture without changing producer tables."""
    yield from installed_storage.__wrapped__(postgres_settings)


def test_source_linked_variation_and_same_settings_rerun_preserve_source(variation_storage):
    """A changed B and identical C retain A while explicit revision prevents latest drift."""
    dsn, scope = variation_storage
    definition_id = _seed_definition(dsn, scope)
    with psycopg.connect(dsn) as connection:
        original = connection.execute("SELECT fingerprint,definition FROM console_app.backtest_definitions WHERE scope_id=%s AND definition_id=%s", [scope, UUID(definition_id)]).fetchone()
        variant_id, fingerprint = uuid4(), uuid4().hex + uuid4().hex
        variant = {**original[1], "strategy_parameters": {"period": 37}}
        connection.execute("INSERT INTO console_app.backtest_definitions(scope_id,definition_id,revision,fingerprint,definition) VALUES(%s,%s,1,%s,%s)", [scope, variant_id, fingerprint, Jsonb(variant)])
    with _client(dsn, scope) as client:
        experiment_id = _create(client)["experiment_id"]
        request = {"definition_id": definition_id, "definition_revision": 1, "experiment_id": experiment_id, "idempotency_key": "source-A"}
        source = client.post("/api/backtests/executions", json=request).json()
        _seed_definition(dsn, scope, definition_id=UUID(definition_id), revision=2, symbol="MSFT")
        linked = {**request, "source_execution_id": source["execution_id"]}
        variation = client.post("/api/backtests/executions", json={**linked, "definition_id": str(variant_id), "idempotency_key": "variation-B"})
        assert variation.status_code == 202, variation.text
        rerun = client.post("/api/backtests/executions", json={**linked, "idempotency_key": "same-settings-C"})
        assert rerun.status_code == 202, rerun.text
        assert rerun.json()["definition_revision"] == 1
        assert rerun.json()["definition_fingerprint"] == original[0]
        assert variation.json()["source_execution_id"] == rerun.json()["source_execution_id"] == source["execution_id"]
        assert len({source["execution_id"], variation.json()["execution_id"], rerun.json()["execution_id"]}) == 3
        assert client.post("/api/backtests/executions", json={**linked, "idempotency_key": "same-settings-C"}).json() == rerun.json()
        assert client.post("/api/backtests/executions", json={**linked, "idempotency_key": "same-settings-C", "definition_revision": 2}).status_code == 409
        assert client.post("/api/backtests/executions", json={**linked, "idempotency_key": "same-settings-C", "source_execution_id": variation.json()["execution_id"]}).status_code == 409
        assert client.get("/api/backtests/executions/" + source["execution_id"]).json() == source
        client.app.include_router(definitions)
        client.app.state.backtest_definition_service = BacktestDefinitionService(BacktestDefinitionRepository(_Database(dsn), scope), None)
        exact = client.get("/api/backtests/definitions/" + definition_id, params={"revision": 1})
        assert exact.status_code == 200 and exact.json()["revision"] == 1
        assert exact.json()["definition"]["data_scope"]["symbols"] == ["AAPL"]
    with psycopg.connect(dsn) as connection:
        unchanged = connection.execute("SELECT fingerprint,definition FROM console_app.backtest_definitions WHERE scope_id=%s AND definition_id=%s AND revision=1", [scope, UUID(definition_id)]).fetchone()
        assert unchanged == original
        assert connection.execute("SELECT definition->'strategy_parameters' FROM console_app.backtest_definitions WHERE scope_id=%s AND definition_id=%s", [scope, variant_id]).fetchone()[0] == {"period": 37}


def test_source_link_requires_authorized_named_command_and_exact_revision(variation_storage):
    """Foreign, cross-scope, standalone and missing sources cannot be relabelled as owned history."""
    dsn, scope = variation_storage
    definition_id = _seed_definition(dsn, scope)
    foreign_definition = _seed_definition(dsn, scope, owner="human:other", symbol="MSFT")
    with _client(dsn, scope, "human:other") as other:
        foreign_experiment = _create(other)["experiment_id"]
        foreign_source = other.post("/api/backtests/executions", json={"definition_id": foreign_definition, "experiment_id": foreign_experiment, "idempotency_key": "foreign-source"}).json()["execution_id"]
    with _client(dsn, scope) as client:
        experiment = _create(client)["experiment_id"]
        request = {"definition_id": definition_id, "definition_revision": 1, "experiment_id": experiment, "idempotency_key": "denied"}
        standalone = client.post("/api/backtests/executions", json={"definition_id": definition_id, "idempotency_key": "standalone"}).json()["execution_id"]
        for source in (foreign_source, standalone, str(uuid4())):
            assert client.post("/api/backtests/executions", json={**request, "source_execution_id": source}).status_code == 404
        assert client.post("/api/backtests/executions", json={**request, "definition_revision": 999}).status_code == 404
        assert client.get("/api/backtests/executions", params={"experiment_id": experiment}).json()["items"] == []
    with _client(dsn, scope + "-other") as other_scope:
        assert other_scope.post("/api/backtests/executions", json={**request, "source_execution_id": foreign_source}).status_code == 404
