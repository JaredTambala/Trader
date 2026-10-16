"""Verify equity account journal atomicity and reconstruction in real PostgreSQL.

Subject: Action transactions and restart-visible account economics.
Level: Guarded PostgreSQL integration with a fresh Python process.
Collaborators: Actual runner, broker, event store and per-test owned SQL schema.
Guarantees: Signed account results survive restart; a failed snapshot rolls back
its action journal and leaves in-memory state unchanged.
Non-goals: Concurrent account writers, provider procurement, live orders or taxes.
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
from trader.portfolio import Portfolio, Position, persist_equity_account_action
from tests.trader.portfolio.test_account_corporate_actions import action_case, run_action_case


pytestmark = pytest.mark.postgres


@pytest.fixture
def action_store(postgres_settings):
    """Bootstrap only a uniquely owned schema inside the guarded verification database."""
    schema = "account_action_test_" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
        store = PostgresEventStore(dsn=dsn)
        try:
            yield store, dsn
        finally:
            store.close()
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.mark.parametrize("short", [False, True])
def test_signed_action_replay_survives_process_restart(action_store, short):
    """Reopen actual action/fill snapshots and recover the independently reconciled final cash."""
    store, dsn = action_store
    result, _, _ = run_action_case(store, short=short)
    expected = 1940 if short else 2060
    assert result.equity_curve[-1].equity == expected
    script = '''
import json, sys
from trader.event_store import PostgresEventStore
from trader.portfolio import Portfolio
request = json.load(sys.stdin)
store = PostgresEventStore(dsn=request["dsn"])
portfolio = Portfolio.from_event_store(store)
count = store.connection().execute("SELECT COUNT(*) FROM account_action_events").fetchone()[0]
print(json.dumps({"cash": portfolio.cash_balance, "net_qty": sum(p.qty for p in portfolio.positions.values()),
                  "action_count": count}))
store.close()
'''
    child = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn}),
                           text=True, capture_output=True, check=True)
    assert json.loads(child.stdout) == {"cash": expected, "net_qty": 0, "action_count": 2}


def test_failed_snapshot_rolls_back_journal_and_preserves_account(action_store, monkeypatch):
    """Inject failure after ledger insert and prove neither durable nor in-memory partial state survives."""
    store, _ = action_store
    _, policy, _ = action_case()
    portfolio = Portfolio({"SPY": Position("SPY", 10, 100)}, 1000)
    original_record = store.record_event

    def fail_snapshot(event_type, payload):
        if event_type == "position_snapshots":
            raise RuntimeError("injected snapshot write failure")
        original_record(event_type, payload)

    monkeypatch.setattr(store, "record_event", fail_snapshot)
    with pytest.raises(RuntimeError, match="snapshot write"):
        persist_equity_account_action(event_store=store, portfolio=portfolio, policy=policy,
                                       action=policy.evidence.actions[0], run_id="rollback")
    assert store.connection().execute("SELECT COUNT(*) FROM account_action_events").fetchone()[0] == 0
    assert store.connection().execute("SELECT COUNT(*) FROM position_snapshots").fetchone()[0] == 0
    assert portfolio.positions["SPY"] == Position("SPY", 10, 100)
    assert portfolio.cash_balance == 1000
    monkeypatch.setattr(store, "record_event", original_record)
    assert persist_equity_account_action(event_store=store, portfolio=portfolio, policy=policy,
                                        action=policy.evidence.actions[0], run_id="rollback")
    assert portfolio.positions["SPY"] == Position("SPY", 20, 50)


def test_complete_snapshot_console_positions_do_not_resurrect_holdings(action_store):
    """Installed SQL projections choose the final account even after same-time action groups."""
    from trader.event_store.console_read_contract import CONSOLE_READ_VIEW_SQL

    store, _ = action_store
    run_action_case(store)
    connection = store.connection()
    schema = connection.execute("SELECT current_schema()").fetchone()[0]
    for name in ("backtest_runs", "backtest_positions", "backtest_exposure"):
        definition = CONSOLE_READ_VIEW_SQL[name].replace("public.", f'"{schema}".').replace(
            "console_read.", f'"{schema}".')
        connection.execute(definition)
    assert connection.execute("SELECT COUNT(*) FROM backtest_positions").fetchone()[0] == 0
