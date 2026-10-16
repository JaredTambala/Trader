"""Recorded-open fills and complete accounts survive a fresh PostgreSQL process.

Subject: Actual pending execution, retained result policy and durable account state.
Level: Guarded PostgreSQL integration.
Collaborators: Public runner, owned database schema and a separate Python reader.
Guarantees: Exact open timestamp/price and policy remain inspectable after restart.
Non-goals: Resuming a pending strategy, live fills, role provisioning or alpha evidence.
"""

from datetime import datetime, timezone
import json
import subprocess
import sys

import pytest

from trader.backtest import RecordedOpenPolicy
from trader.backtest.persistence_payloads import build_backtest_metrics_snapshot_payload
from tests.trader.backtest.test_recorded_open_execution import run_open_case
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store


pytestmark = pytest.mark.postgres


def test_recorded_open_and_policy_survive_fresh_process(action_store):
    """Reopen canonical fills, result evidence and the exact cash/holdings account."""
    store, dsn = action_store
    policy = RecordedOpenPolicy("full_minute_delay", 2)
    result, _, snapshot = run_open_case(store, policy)
    store.record_event("metrics_snapshots", build_backtest_metrics_snapshot_payload(
        run_id=result.run_id, result=result, ts=datetime.now(timezone.utc)))
    script = '''
import json, sys
from trader.event_store import PostgresEventStore
from trader.portfolio import Portfolio
request = json.load(sys.stdin)
store = PostgresEventStore(dsn=request["dsn"])
account = Portfolio.from_event_store(store)
fill = store.connection().execute("SELECT fill_ts, raw_fill_price FROM fill_events").fetchone()
result = json.loads(store.connection().execute("SELECT payload FROM metrics_snapshots ORDER BY ts DESC LIMIT 1").fetchone()[0])
print(json.dumps({"cash": account.cash_balance, "qty": account.positions["SPY"].qty,
    "fill_ts": fill[0].isoformat(), "raw_price": fill[1],
    "policy": result["review_scope"]["execution_policy"]}))
store.close()
'''
    child = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn}),
                           text=True, capture_output=True, check=True)
    assert json.loads(child.stdout) == {"cash": 870, "qty": 1,
        "fill_ts": snapshot.bars[3].ts.isoformat(), "raw_price": 130, "policy": policy.to_dict()}
