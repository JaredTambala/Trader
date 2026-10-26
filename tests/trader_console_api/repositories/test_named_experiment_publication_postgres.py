"""Named execution publication and authorized result reopening.

Subject: Existing Console command worker -> core producer -> existing review projections.
Level: Guarded PostgreSQL/API/actual-worker integration.
Collaborators: Actual maintained admission, real Data artifacts, core runner/accounting and SQL;
    injected human authentication only. Fault tests deliberately interrupt publication/producer boundaries.
Guarantees: Correct immutable membership, explicit retry/rerun identities, owner isolation on every
    evidence route, direct-run economic parity, and authoritative failure/lease reconciliation.
Non-goals: Browser interaction, scientific approval, profitability or broad performance benchmarking.
Cohesion: A shared small trading fixture exercises the complete publication seam and its failure modes.
"""

import asyncio
from dataclasses import replace
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import psycopg
from psycopg.conninfo import make_conninfo
import pytest

from trader.backtest import BacktestRunner, BacktestSpec, build_backtest_assumptions
from trader.backtest.persistence import persist_backtest_result
from trader_console_api import create_app
from trader_console_api.backtest_executor import BacktestDefinitionExecutor, _assumption_mapping, _canonical_config_snapshot
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import BacktestDefinition, TraderPrincipal
from trader_console_api.data_scope_contracts import BacktestDataScopeHandoff
from trader_console_api.repositories.backtest_definitions_schema import install_backtest_definition_schema
from trader_console_api.repositories.backtest_executions import BacktestExecutionRepository
from trader_console_api.repositories.backtest_executions_schema import install_backtest_execution_schema
from trader_console_api.repositories.comparison_schema import install_comparison_schema
from trader_console_api.repositories.implementation_admissions_schema import install_implementation_admission_schema
from trader_console_api.repositories.saved_data_scopes_schema import install_saved_data_scope_schema
from trader_console_api.worker import BacktestExecutionWorker, deterministic_execution_run_id
from trader_standard.catalogue import maintained_catalogue
from tests.cross_package.qualification.support.realistic_optimization_fixture import build_backtest_config
from tests.cross_package.workflows.manual_research_inputs import seed_ingredients, SYMBOL
from tests.trader.event_store.test_console_read_contract_postgres import installed_console_read_contract as installed_console_read_contract
from tests.trader_console_api.repositories.test_named_experiments_postgres import _Database

pytestmark = pytest.mark.postgres
OWNER = "human:jared"


def _app(dsn, scope, owner=OWNER):
    class Authentication:
        async def authenticate(self, request):
            return TraderPrincipal(principal_id=owner)
    settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": dsn,
        "TRADER_CONSOLE_SCOPE_ID": scope, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
    return create_app(settings, authentication_provider=Authentication() if owner else None)


def _post(client, path, body, status=201):
    response = client.post(path, json=body)
    assert response.status_code == status, response.text
    return response.json()


@pytest.fixture
def publication(postgres_settings, installed_console_read_contract):
    """Prepare real Data/admission ingredients; create every command through actual API admission."""
    dsn, scope = make_conninfo(**postgres_settings), "publication-" + uuid4().hex
    ingredients = seed_ingredients(dsn)
    with psycopg.connect(dsn) as connection:
        for install in (install_saved_data_scope_schema, install_backtest_definition_schema,
                        install_backtest_execution_schema, install_implementation_admission_schema, install_comparison_schema):
            install(connection)
    with TestClient(_app(dsn, scope), headers={"Authorization": "fixture-human"}) as client:
        saved = _post(client, "/api/data-scopes", {**ingredients["scope_request"], "created_by": OWNER})
        profiles = client.get("/api/backtests/maintained-implementations").json()["items"]
        lineages = {}
        for kind, profile_id in (("strategy", "bollinger_band"), ("risk_manager", "max_orders_per_run")):
            profile = next(item for item in profiles if item["profile_id"] == profile_id and item["implementation_kind"] == kind)
            receipt = _post(client, f"/api/backtests/maintained-implementations/{kind}/{profile_id}/admissions", {
                "idempotency_key": kind, "catalogue_version": profile["catalogue_version"],
                "expected_implementation_version_id": profile["implementation_version_id"], "expected_source_hash": profile["source_hash"]})
            lineages[kind] = receipt["profile"]["lineage"]
        draft = dict(display_name="Actual named replay", strategy_profile_id="bollinger_band", strategy_catalogue_version="standard-1",
            strategy_parameters={"period": 3, "stddev_multiplier": 1.0, "target_qty_when_long": 1.0},
            strategy_implementation_lineage=lineages["strategy"], risk_profile_id="max_orders_per_run",
            risk_catalogue_version="standard-1", risk_parameters={"limit": 10}, risk_implementation_lineage=lineages["risk_manager"],
            asset_class="crypto", symbols=[SYMBOL], timeframe="1Min", start=ingredients["start"], end=ingredients["end"],
            initial_cash=1000, assumptions={"fee_bps": 5, "slippage_bps": 3},
            data_scope={key: value for key, value in saved.items() if key in BacktestDataScopeHandoff.model_fields})
        definition = _post(client, "/api/backtests/definitions", draft)
    config = replace(build_backtest_config(postgres_settings), strategy_timeframe="1Min", market_data_asset_class="crypto", market_data_symbols=(SYMBOL,))
    yield dsn, scope, config, definition
    with psycopg.connect(dsn) as connection:
        for table in ("comparison_views", "backtest_executions", "named_experiments", "backtest_definitions", "saved_data_scopes", "implementation_admissions"):
            connection.execute(f"DELETE FROM console_app.{table} WHERE scope_id=%s", [scope])


def _experiment(client, key):
    return _post(client, "/api/named-experiments", {"name": "Experiment " + key, "question": "Ordinary exploratory replay", "idempotency_key": key})["experiment_id"]


def _submit(client, definition_id, experiment_id, key):
    return _post(client, "/api/backtests/executions", {"definition_id": definition_id,
        "experiment_id": experiment_id, "idempotency_key": key}, 202)


def _worker(dsn, scope, config):
    return BacktestExecutionWorker(BacktestExecutionRepository(_Database(dsn), scope),
        BacktestDefinitionExecutor.from_config(config), worker_id="actual-publication-worker", lease_seconds=60)


def _economics(dsn, run_id):
    """Read only economic fields; run/order identities and observation clocks deliberately differ."""
    queries = {
        "orders": "SELECT symbol,side,qty,order_type,status FROM console_read.order_lifecycle WHERE run_id=%s ORDER BY created_at,symbol,side,qty,status",
        "fills": "SELECT fill_ts,fill_qty,raw_fill_price,fill_price,fee_amount,slippage_amount FROM console_read.fill_lifecycle WHERE run_id=%s ORDER BY fill_ts,fill_qty",
        "positions": "SELECT position_index,symbol,qty,avg_price,last_price,market_value,unrealized_pnl FROM console_read.backtest_positions WHERE run_id=%s ORDER BY position_index",
        "equity": "SELECT point_index,ts,strategy_equity,benchmark_equity FROM console_read.backtest_equity_curve WHERE run_id=%s ORDER BY point_index",
        "metrics": "SELECT total_runs,failed_runs,total_fees,total_slippage,strategy_start_equity,strategy_end_equity,strategy_total_return FROM console_read.backtest_performance WHERE run_id=%s",
    }
    with psycopg.connect(dsn) as connection:
        return {name: connection.execute(query, [run_id]).fetchall() for name, query in queries.items()}


def test_actual_worker_membership_retry_rerun_and_direct_accounting_parity(publication):
    """Two experiments retain three real commands; identical settings match direct economic evidence."""
    dsn, scope, config, stored = publication
    with TestClient(_app(dsn, scope), headers={"Authorization": "fixture-human"}) as client:
        first, second = _experiment(client, "first"), _experiment(client, "second")
        commands = [_submit(client, stored["definition_id"], experiment, key)
                    for experiment, key in ((first, "first"), (second, "second"), (first, "deliberate-rerun"))]
        assert _submit(client, stored["definition_id"], first, "first")["execution_id"] == commands[0]["execution_id"]
        worker = _worker(dsn, scope, config)
        for _ in commands:
            assert asyncio.run(worker.run_once())
        assert not asyncio.run(worker.run_once())
        receipts = [client.get("/api/backtests/executions/" + command["execution_id"]).json() for command in commands]
        assert all(receipt["status"] == "completed" for receipt in receipts), receipts
        assert len({receipt["run_id"] for receipt in receipts}) == 3
        assert {item["run_id"] for item in client.get(f"/api/experiments/{first}/runs").json()["items"]} == {receipts[0]["run_id"], receipts[2]["run_id"]}
        assert [item["run_id"] for item in client.get(f"/api/experiments/{second}/runs").json()["items"]] == [receipts[1]["run_id"]]
        run_id = receipts[0]["run_id"]
        detail = client.get("/api/runs/" + run_id)
        assert detail.status_code == 200, detail.text
        assert detail.json()["run"]["experiment_id"] == first
        chart = client.get("/api/runs/" + run_id + "/chart")
        assert chart.status_code == 200 and chart.json()["coverage"]["source_count"] == 8, chart.text
        assert chart.json()["coverage"]["source_total"] == 8
        assert client.get("/api/runs/" + run_id + "/trades").json()["page"]["total"] == 3
        assert client.get("/api/runs/" + run_id + "/risk-decisions").json()["page"]["total"] == 3
        evidence = client.get("/api/runs/" + run_id + "/comparison-evidence")
        assert evidence.status_code == 200 and evidence.json()["scope"]["saved_scope_id"] == stored["definition"]["data_scope"]["saved_scope_id"]
        assert evidence.json()["scope"]["benchmark_id"] == "equal_weight_buy_and_hold"
        assert detail.json()["performance"]["strategy_start_equity"] == 1000
        comparison = _post(client, f"/api/experiments/{first}/comparison-views", {"name": "Same basis",
            "run_ids": [receipts[0]["run_id"], receipts[2]["run_id"]], "reference_run_id": run_id})
        assert comparison["evaluation"]["state"] == "ready", comparison
    definition = BacktestDefinition.model_validate(stored["definition"])
    catalogue = maintained_catalogue()
    direct_id = "direct-" + uuid4().hex
    result = BacktestRunner(config=config, spec=BacktestSpec(start=definition.start, end=definition.end, timeframe=definition.timeframe),
        strategy=catalogue.build_strategy(definition.strategy_profile_id, version=definition.strategy_catalogue_version,
            parameters=definition.strategy_parameters, symbols=definition.symbols, asset_class=definition.asset_class, timeframe=definition.timeframe),
        risk_manager=catalogue.build_risk_manager(definition.risk_profile_id, version=definition.risk_catalogue_version, parameters=definition.risk_parameters),
        symbols=definition.symbols, asset_class=definition.asset_class, initial_cash=definition.initial_cash,
        assumptions=build_backtest_assumptions(_assumption_mapping(definition)), run_id=direct_id,
        config_snapshot=_canonical_config_snapshot(definition, config)).run()
    persist_backtest_result(direct_id, result, config)
    expected = _economics(dsn, direct_id)
    assert expected["orders"] and expected["fills"] and expected["positions"] and expected["equity"] and expected["metrics"]
    for receipt in receipts:
        assert _economics(dsn, receipt["run_id"]) == expected
    with TestClient(_app(dsn, scope), headers={"Authorization": "fixture-human"}) as restarted:
        assert restarted.get("/api/backtests/definitions/" + stored["definition_id"]).json() == stored
        assert restarted.get("/api/runs/" + run_id).json() == detail.json()
    suffixes = ("", "/chart", "/trades", "/risk-decisions", "/comparison-evidence")
    for other_scope, owner in ((scope, None), (scope, "human:other"), (scope + "-other", OWNER)):
        with TestClient(_app(dsn, other_scope, owner), headers={"Authorization": "fixture-human"} if owner else {}) as denied:
            assert first not in {item["experiment_id"] for item in denied.get("/api/experiments").json()["items"]}
            assert denied.get(f"/api/experiments/{first}/runs").json()["items"] == []
            for suffix in suffixes:
                assert denied.get("/api/runs/" + run_id + suffix).status_code == 404
            assert denied.get(f"/api/experiments/{first}/comparison-views").status_code == 404
            assert denied.get(f"/api/experiments/{first}/comparison-views/{comparison['view']['view_id']}").status_code == 404
            assert denied.get("/api/runs/" + direct_id).status_code == 200
            target = denied.get("/api/experiments/standalone_backtests/runs", params={"compatible_with_run_id": run_id})
            assert target.status_code == 200 and target.json()["items"]
            assert all(item["comparison_exclusion_reason"] == "target_run_not_found" for item in target.json()["items"])
    with psycopg.connect(dsn) as connection:
        assert connection.execute("SELECT count(*) FROM research_artifacts WHERE artifact_type IN ('backtest_run','experiment_protocol','evaluation_report')").fetchone() == (0,)
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute("ALTER TABLE console_app.named_experiments RENAME TO publication_temporarily_missing_metadata")
        try:
            with TestClient(_app(dsn, scope)) as unavailable:
                assert unavailable.get("/api/experiments").status_code == 503
                response = unavailable.get("/api/runs/" + run_id)
                assert response.status_code == 503 and "Install Console named experiment storage" in response.json()["message"]
        finally:
            connection.execute("ALTER TABLE console_app.publication_temporarily_missing_metadata RENAME TO named_experiments")


def test_worker_failure_source_drift_and_reserved_lease_remain_explicit(publication, monkeypatch):
    """Pre-producer rejection, current-source drift and worker loss retain truthful durable receipts."""
    dsn, scope, config, stored = publication
    with TestClient(_app(dsn, scope), headers={"Authorization": "fixture-human"}) as client:
        experiment = _experiment(client, "failure")
        command = _submit(client, stored["definition_id"], experiment, "failed")
        with monkeypatch.context() as faults:
            def reject(*args, **kwargs):
                raise ValueError("Fixture producer construction rejected")
            faults.setattr("trader_console_api.backtest_executor.execute_resolved_backtest", reject)
            assert asyncio.run(_worker(dsn, scope, config).run_once())
        failed = client.get("/api/backtests/executions/" + command["execution_id"]).json()
        assert failed["status"] == "failed" and "construction rejected" in failed["terminal_error_message"]
        assert client.get("/api/runs/" + failed["run_id"]).json()["run"]["status"] == "failed"
        lost = _submit(client, stored["definition_id"], experiment, "lost-worker")
        async def reserve():
            async with BacktestExecutionRepository(_Database(dsn), scope).session(write=True) as session:
                claim = await session.claim_next(worker_id="lost", lease_seconds=60, max_attempts=3)
                assert claim.execution_id == lost["execution_id"]
                await session.reserve_run_id(UUID(claim.execution_id), worker_id="lost", attempt=claim.attempt,
                    run_id=deterministic_execution_run_id(claim.execution_id, claim.definition_fingerprint))
        asyncio.run(reserve())
        with psycopg.connect(dsn) as connection:
            connection.execute("UPDATE console_app.backtest_executions SET lease_expires_at=clock_timestamp()-interval '1 second' WHERE execution_id=%s", [lost["execution_id"]])
        assert not asyncio.run(_worker(dsn, scope, config).run_once())
        assert client.get("/api/backtests/executions/" + lost["execution_id"]).json()["terminal_error_code"] == "worker_lease_expired"
        drift = _submit(client, stored["definition_id"], experiment, "drift")
        validation_id = stored["definition"]["strategy_implementation_lineage"]["implementation_validation_id"]
        with psycopg.connect(dsn) as connection:
            connection.execute("UPDATE research_artifacts SET payload=jsonb_set(payload,'{source_hash}',to_jsonb(%s::text)) WHERE artifact_id=%s", ["f" * 64, validation_id])
        assert asyncio.run(_worker(dsn, scope, config).run_once())
        rejected = client.get("/api/backtests/executions/" + drift["execution_id"]).json()
        assert rejected["status"] == "failed", rejected
        with psycopg.connect(dsn) as connection:
            assert connection.execute("SELECT count(*) FROM public.runs WHERE run_id=%s", [rejected["run_id"]]).fetchone() == (0,)
