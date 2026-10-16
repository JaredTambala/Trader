"""Python source/environment identity across durable admission and process restart.

Subject: Canonical implementation and validation artifacts.
Level: PostgreSQL and subprocess integration.
Collaborators: Real PostgresResearchArtifactStore and installed numerical stack.
Guarantees: Reopened admitted code executes identically; modified helper content fails.
Non-goals: OS sandboxing, live trading or E1 scientific acceptance.
"""

import json
import subprocess
import sys
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader_research.experiments.implementations import validate_strategy_implementation
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.trader_research.experiments.test_python_bundles import _register


@pytest.mark.postgres
def test_python_bundle_reopens_from_postgres(postgres_settings):
    """Fresh execution consumes the exact admitted helper sources and numerical lock."""
    schema = 'python_bundle_' + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        store = None
        try:
            dsn = make_conninfo(**postgres_settings, options=f'-c search_path={schema}')
            store = PostgresResearchArtifactStore(dsn=dsn)
            _, implementation, _ = _register(store)
            validated = validate_strategy_implementation(
                implementation_version_id=implementation.implementation_version_id, artifact_store=store)
            report_id = validated.data['implementation_validation_report']['validation_id']
            code = '''
import json, sys
from trader_research.experiments.implementations import load_passed_implementation, instantiate_strategy
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from trader.portfolio import Portfolio
from trader.event_store import NoOpEventStore
from datetime import datetime, timezone
request = json.load(sys.stdin)
store = PostgresResearchArtifactStore(dsn=request['dsn'], ensure_schema=False)
try:
    implementation, _ = load_passed_implementation(store, request['report'], expected_kind='strategy')
    strategy = instantiate_strategy(implementation, symbols=['SPY'], asset_class='stocks', timeframe='1Min', parameters={})
    orders = strategy.generate_orders(run_id='reopen', cycle_id='c', decision_ts=datetime(2026,1,1,tzinfo=timezone.utc),
        event_store=NoOpEventStore(), portfolio=Portfolio.empty(cash_balance=100))
    print(json.dumps(orders))
finally:
    store.close()
'''
            request = json.dumps({'dsn': dsn, 'report': report_id})
            def reopen():
                return subprocess.run([sys.executable, '-c', code], input=request,
                    text=True, capture_output=True, timeout=30)
            first, second = reopen(), reopen()
            assert first.returncode == second.returncode == 0, 'Fresh-process admission/execution failed'
            assert json.loads(first.stdout) == json.loads(second.stdout)
            assert json.loads(first.stdout)[0]['qty'] > 3
            connection.execute(sql.SQL('UPDATE {}.research_artifacts SET payload=jsonb_set(payload, '
                "'{{runtime_requirements,python_bundle,sources,helper}}', %s::jsonb) WHERE artifact_id=%s").format(sql.Identifier(schema)),
                (json.dumps('corrupted helper'), implementation.implementation_version_id))
            tampered = reopen()
            assert tampered.returncode != 0
            assert 'identity does not match' in tampered.stderr
        finally:
            if store is not None:
                store.close()
            connection.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
