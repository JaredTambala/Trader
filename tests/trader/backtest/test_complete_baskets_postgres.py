"""Real PostgreSQL atomic basket publication and fresh-process account recovery.

Subject: Complete net basket fills, retained actual-price assessment and rollback.
Level: Guarded integration through the actual universe runner and database.
Collaborators: Maintained target strategy, pending broker, transactions and snapshot reader.
Guarantees: Three net legs and costs reopen together; an outcome failure commits none.
Non-goals: Live venue atomicity, strategy resumption or short-economics qualification.
"""

import json
import subprocess
import sys

import pytest

from trader.portfolio import Portfolio
from tests.trader.backtest.test_complete_baskets import run_basket_case
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store

pytestmark=pytest.mark.postgres


def test_complete_basket_and_actual_mandate_survive_restart(action_store):
    """A fresh reader sees all A6/B-5/C3 holdings, cash 597 and a NAV-997 accepted mandate."""
    store,dsn=action_store
    run_basket_case(store)
    script='''
import json,sys
from trader.event_store import PostgresEventStore
from trader.portfolio import Portfolio
store=PostgresEventStore(dsn=json.load(sys.stdin)["dsn"])
a=Portfolio.from_event_store(store)
e=store.connection().execute("SELECT evidence FROM rebalance_executions WHERE outcome='filled'").fetchone()[0]
print(json.dumps({"cash":a.cash_balance,"positions":{s:p.qty for s,p in a.positions.items()},
"nav":e["mandate_assessment"]["measures"]["nav"],"accepted":e["mandate_assessment"]["accepted"]}))
store.close()
'''
    child=subprocess.run([sys.executable,'-c',script],input=json.dumps({'dsn':dsn}),capture_output=True,text=True,check=True)
    assert json.loads(child.stdout)=={'cash':597,'positions':{'A':6,'B':-5,'C':3},'nav':997,'accepted':True}


def test_postgres_basket_failure_cannot_commit_a_subset_of_legs(action_store):
    """Failing after all leg writes rolls back every fill and restores the funded flat account."""
    store,_=action_store
    original=store.record_event
    def fail_outcome(event_type,payload):
        if event_type=='rebalance_executions':
            raise RuntimeError('injected basket evidence failure')
        return original(event_type,payload)
    store.record_event=fail_outcome
    with pytest.raises(RuntimeError,match='basket evidence'):
        run_basket_case(store)
    account=Portfolio.from_event_store(store)
    assert not account.positions and account.cash_balance==1000
    assert store.connection().execute('SELECT COUNT(*) FROM fill_events').fetchone()[0]==0
    assert store.connection().execute('SELECT COUNT(*) FROM rebalance_executions').fetchone()[0]==0
