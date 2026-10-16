"""Durable no-trade producer lineage through admission, execution and process restart.

Subject: Custom Python observation evidence in the existing prediction event store.
Level: PostgreSQL/subprocess integration.
Collaborators: Real implementation admission, artifact store and core event store.
Guarantees: An admitted producer writes evidence without orders and a fresh process
reopens exactly its uncertainty, input/fit references and diagnostics.
Non-goals: Scientific calibration, Console projection or general multi-tenant security.
"""

import json
import subprocess
import sys
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader.event_store import PostgresEventStore
from trader.portfolio import Portfolio
from trader_research.experiments.implementations import (
    register_strategy_implementation, validate_strategy_implementation,
    load_passed_implementation, instantiate_strategy, close_runtime_instance,
)
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.trader_research.experiments.test_observation_evidence import SOURCE, NOW


@pytest.mark.postgres
def test_no_trade_producer_evidence_reopens(postgres_settings):
    """A new process reads actual producer evidence persisted through the ordinary host adapter."""
    _verify_no_trade_producer_evidence(postgres_settings, "trusted_local")


@pytest.mark.postgres
def test_managed_producer_profile_reopens(postgres_settings):
    """The retained managed profile reexecutes inside an OS worker after host process restart."""
    _verify_no_trade_producer_evidence(postgres_settings, "linux_bwrap")


def _verify_no_trade_producer_evidence(postgres_settings, execution_profile):
    schema = "observation_" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        artifacts = events = strategy = None
        try:
            dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
            artifacts = PostgresResearchArtifactStore(dsn=dsn)
            events = PostgresEventStore(dsn=dsn)
            registered = register_strategy_implementation(name="evidence", version="1", source_code=SOURCE,
                                                          factory_name="build_strategy", runtime_requirements={"execution_profile": execution_profile}, artifact_store=artifacts)
            assert registered.ok
            implementation_id = registered.data["implementation_version"]["implementation_version_id"]
            validation = validate_strategy_implementation(implementation_version_id=implementation_id, artifact_store=artifacts)
            assert validation.ok, validation.errors
            impl, _ = load_passed_implementation(artifacts,
                validation.data["implementation_validation_report"]["validation_id"], expected_kind="strategy")
            strategy = instantiate_strategy(impl, symbols=["SPY"], asset_class="stocks", timeframe="1Min", parameters={})
            assert strategy.generate_orders(run_id="r", cycle_id="c", decision_ts=NOW,
                                            event_store=events, portfolio=Portfolio.empty()) == ()
            code = '''import sys, json, psycopg
from trader.predictions import PredictionObservation
from trader.event_store import NoOpEventStore
from trader.portfolio import Portfolio
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from trader_research.experiments.implementations import load_passed_implementation, instantiate_strategy, close_runtime_instance
from datetime import datetime
request = json.load(sys.stdin)
with psycopg.connect(request["dsn"]) as connection:
    rows = connection.execute("SELECT value_payload, payload FROM prediction_events WHERE run_id='r'").fetchall()
    assert len(rows) == 1
    value = PredictionObservation.from_dict(json.loads(rows[0][0]))
    evidence = json.loads(rows[0][1])
    assert value.provenance.fit_ref == "fixture-fit-v1"
    assert value.provenance.source_refs == ("fixture-input-v1",)
    assert value.uncertainty == {"standard_error": 0.001}
    assert evidence["implementation_ref"] == request["implementation_id"]
    assert evidence["diagnostics"][0]["value"] == 60
    assert connection.execute("SELECT count(*) FROM order_events").fetchone()[0] == 0
    print("PASS: retained producer lineage without orders")
artifacts = PostgresResearchArtifactStore(dsn=request["dsn"], ensure_schema=False)
strategy = None
try:
    implementation, _ = load_passed_implementation(artifacts, request["validation_id"], expected_kind="strategy")
    assert implementation.runtime_requirements["execution_profile"] == request["execution_profile"]
    strategy = instantiate_strategy(implementation, symbols=["SPY"], asset_class="stocks", timeframe="1Min", parameters={})
    assert strategy.generate_orders(run_id="restarted", cycle_id="c", decision_ts=datetime.fromisoformat(request["clock"]),
                                    event_store=NoOpEventStore(), portfolio=Portfolio.empty()) == ()
finally:
    close_runtime_instance(strategy)
    artifacts.close()
'''
            reopened = subprocess.run([sys.executable, "-c", code],
                input=json.dumps({"dsn": dsn, "implementation_id": implementation_id, "execution_profile": execution_profile,
                    "validation_id": validation.data["implementation_validation_report"]["validation_id"], "clock": NOW.isoformat()}),
                text=True, capture_output=True, timeout=30)
            assert reopened.returncode == 0, reopened.stderr
            assert "PASS:" in reopened.stdout
        finally:
            close_runtime_instance(strategy)
            if events is not None:
                events.close()
            if artifacts is not None:
                artifacts.close()
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.mark.postgres
def test_supervised_failure_reopens_with_partial_evidence(postgres_settings, tmp_path):
    """A fresh process sees failed worker identity and earlier fills without fabricated completion."""
    from tests.trader_research.experiments.test_managed_supervision_linux import verify_failed_supervised_replay
    from tests.cross_package.workflows.test_model_backtest_integration import _config
    schema = "supervision_" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        events = None
        try:
            dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
            events = PostgresEventStore(dsn=dsn)
            receipt = verify_failed_supervised_replay(events, _config(tmp_path / "unused.db"))
            code = """import json, sys, psycopg
request=json.load(sys.stdin)
with psycopg.connect(request['dsn']) as connection:
    status, message = connection.execute("SELECT status,error_message FROM runs WHERE run_id='failed-research-attempt'").fetchone()
    assert status == 'failed'
    assert json.loads(message) == request['receipt']
    assert connection.execute('SELECT count(*) FROM fill_events').fetchone()[0] == 1
    print('PASS: failed worker receipt and partial fills reopen')
"""
            reopened = subprocess.run([sys.executable, "-c", code], input=json.dumps({"dsn": dsn, "receipt": receipt}),
                                      text=True, capture_output=True, timeout=30)
            assert reopened.returncode == 0, reopened.stderr
            assert "PASS:" in reopened.stdout
        finally:
            if events is not None:
                events.close()
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
