"""Atomic financed accounts and retained rate evidence in actual PostgreSQL.

Subject: Charge/account commit, retry and recovery evidence.
Level: Guarded PostgreSQL integration and fresh-process reread.
Collaborators: Real financed runner, unique owned schema, actual portfolio snapshots.
Guarantees: Rate policy and daily cash survive restart; injected snapshot failure
cannot commit a charge, and committed intervals cannot charge twice.
Non-goals: Concurrent writers, live settlement, rate procurement or strategy resumption.
"""

from datetime import timedelta
import json
import subprocess
import sys

import pytest

from trader.portfolio import Portfolio
from trader.portfolio.financing import persist_cash_accrual
from tests.trader.portfolio.test_cash_financing import financing_policy, run_idle_financing_case
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store
from tests.trader.backtest.test_recorded_open_execution import open_capture

pytestmark = pytest.mark.postgres


def test_financing_policy_charges_and_account_survive_restart(action_store):
    """Reopen the actual two-day borrowed-cash account and its complete declared rate evidence."""
    store, dsn = action_store
    result, policy = run_idle_financing_case(store, borrowed=True)
    script = '''
import json, sys
from trader.event_store import PostgresEventStore
from trader.portfolio import Portfolio
store = PostgresEventStore(dsn=json.load(sys.stdin)["dsn"])
account = Portfolio.from_event_store(store)
policy = store.connection().execute("SELECT policy FROM cash_financing_policies").fetchone()[0]
charges = store.connection().execute("SELECT SUM(amount), COUNT(*) FROM cash_accrual_events").fetchone()
print(json.dumps({"cash":account.cash_balance,"qty":account.positions["SPY"].qty,
                  "policy":policy,"amount":charges[0],"charge_count":charges[1]}))
store.close()
'''
    child = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn}),
                           capture_output=True, text=True, check=True)
    observed = json.loads(child.stdout)
    expected = -1000 * 1.21**(2/365)
    assert observed["cash"] == pytest.approx(expected, abs=1e-9)
    assert observed["amount"] == pytest.approx(expected + 1000, abs=1e-9)
    assert observed["qty"] == 20
    assert observed["policy"] == policy.to_dict()
    assert observed["charge_count"] >= 3
    assert result.equity_curve[-1].equity == pytest.approx(2000 + expected, abs=1e-9)


def test_charge_snapshot_failure_rolls_back_and_retry_does_not_double_charge(action_store, monkeypatch):
    """Inject a failure after charge insert, retry once, and retain exactly one account change."""
    store, _ = action_store
    start = open_capture().start
    end = start + timedelta(days=365)
    policy = financing_policy(start, end)
    portfolio = Portfolio.empty(cash_balance=1000)
    record = store.record_event

    def fail_snapshot(event_type, payload):
        if event_type == "portfolio_snapshots":
            raise RuntimeError("injected charge snapshot failure")
        record(event_type, payload)

    monkeypatch.setattr(store, "record_event", fail_snapshot)
    with pytest.raises(RuntimeError, match="charge snapshot"):
        persist_cash_accrual(event_store=store, policy=policy, portfolio=portfolio, run_id="cash-retry", start=start, end=end)
    assert portfolio.cash_balance == 1000
    assert store.connection().execute("SELECT COUNT(*) FROM cash_accrual_events").fetchone()[0] == 0
    monkeypatch.setattr(store, "record_event", record)
    assert persist_cash_accrual(event_store=store, policy=policy, portfolio=portfolio, run_id="cash-retry", start=start, end=end)
    assert not persist_cash_accrual(event_store=store, policy=policy, portfolio=portfolio, run_id="cash-retry", start=start, end=end)
    assert portfolio.cash_balance == pytest.approx(1100)
    assert store.connection().execute("SELECT COUNT(*) FROM cash_accrual_events").fetchone()[0] == 1
