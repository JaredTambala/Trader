"""Retained target attribution and aggregate account fills in real PostgreSQL.

Subject: Netting decision persistence and economic state after process restart.
Level: Guarded PostgreSQL integration through the maintained target strategy.
Collaborators: Actual universe runner, broker, owned schema and fresh Python process.
Guarantees: Shared-stock contributions net once, costs reflect three security trades,
and desired/contributed exposures remain inspectable without reconstructing a model.
Non-goals: Pair estimation, allocation constraints, complete baskets or borrow qualification.
"""

import json
import subprocess
import sys

import pytest

from tests.trader.portfolio.test_target_netting import run_target_case
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store

pytestmark = pytest.mark.postgres


def test_target_attribution_and_net_fills_survive_restart(action_store):
    """Recover independent A6/B-5/C3 holdings, three fees and shared-stock attribution."""
    store, dsn = action_store
    run_target_case(store)
    script = '''
import json, sys
from trader.event_store import PostgresEventStore
from trader.portfolio import Portfolio
store = PostgresEventStore(dsn=json.load(sys.stdin)["dsn"])
account = Portfolio.from_event_store(store)
plan = store.connection().execute("SELECT plan FROM rebalance_plans ORDER BY decision_at LIMIT 1").fetchone()[0]
fees = store.connection().execute("SELECT SUM(fee_amount) FROM fill_events").fetchone()[0]
print(json.dumps({"cash": account.cash_balance, "positions": {s:p.qty for s,p in account.positions.items()},
    "fees": fees, "attribution": [[c["desired_qty"],c["contributed_qty"],c["netted_qty"]]
       for c in plan["contributions"] if c["security_id"] == "security-A" ]}))
store.close()
'''
    child = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn}),
                           capture_output=True, text=True, check=True)
    assert json.loads(child.stdout) == {"cash": 597, "positions": {"A": 6, "B": -5, "C": 3},
                                      "fees": 3, "attribution": [[10, 6, 4], [-4, 0, -4]]}


def test_rejected_mandate_and_source_inputs_survive_restart(action_store):
    """Reopen a rejected gross-limit decision with no fills and its complete supplied model."""
    from tests.trader.portfolio.test_portfolio_mandate import inputs, mandate
    store, dsn = action_store
    run_target_case(store, mandate=mandate(gross_max=1), exposure_provider=lambda context: inputs(context.decision_at))
    script = '''
import json, sys
from trader.event_store import PostgresEventStore
store = PostgresEventStore(dsn=json.load(sys.stdin)["dsn"])
plan = store.connection().execute("SELECT plan FROM rebalance_plans ORDER BY decision_at LIMIT 1").fetchone()[0]
count = store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0]
print(json.dumps({"assessment":plan["mandate_assessment"],"fills":count}))
store.close()
'''
    child = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn}),
                           capture_output=True, text=True, check=True)
    result = json.loads(child.stdout)
    assert result["fills"] == 0
    assert result["assessment"]["violations"] == ["gross_limit"]
    assert result["assessment"]["inputs"]["betas"] == {"A":1,"B":1.5,"C":.5}
    assert result["assessment"]["measures"]["nav"] == 1000
