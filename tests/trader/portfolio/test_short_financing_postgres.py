"""Conditional stock-loan account recovery and atomic charging in PostgreSQL.

Subject: Loan source/policy, charges and complete signed account persistence.
Level: Guarded actual-runner integration and fresh-process reread.
Collaborators: Real PostgreSQL transactions, financing and account snapshots.
Guarantees: Source-labelled short fees recover, publication failure changes nothing,
and a committed interval cannot charge twice.
Non-goals: Broker access, live margin, concurrent writers or automatic strategy resume.
"""

from datetime import timedelta
import json
import subprocess
import sys

import pytest

from trader.portfolio import Portfolio,Position
from trader.portfolio.financing import persist_short_account_accrual
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store
from tests.trader.backtest.test_short_account_execution import run_short_case
from tests.trader.portfolio.test_short_financing import borrow_policy
from tests.trader.portfolio.test_cash_financing import financing_policy
from tests.trader.backtest.test_recorded_open_execution import open_capture

pytestmark=pytest.mark.postgres


def test_conditional_short_account_reopens_with_loan_source_and_charge(action_store):
    """A fresh process sees cash 1999, ten borrowed shares and one dollar of scenario-labelled stock-loan cost."""
    store,dsn=action_store
    run_short_case(store)
    script='''
import json,sys
from trader.event_store import PostgresEventStore
from trader.portfolio import Portfolio
store=PostgresEventStore(dsn=json.load(sys.stdin)["dsn"])
a=Portfolio.from_event_store(store)
p=store.connection().execute("SELECT policy FROM short_borrow_policies").fetchone()[0]
f=store.connection().execute("SELECT SUM(borrow_fee) FROM borrow_charge_events").fetchone()[0]
print(json.dumps({"cash":a.cash_balance,"qty":a.positions["SPY"].qty,"fee":f,
"classification":p["classification"],"availability":p["availability_assumption"]}))
store.close()
'''
    child=subprocess.run([sys.executable,'-c',script],input=json.dumps({'dsn':dsn}),capture_output=True,text=True,check=True)
    result=json.loads(child.stdout)
    assert result['cash']==pytest.approx(1999)
    assert result['qty']==-10 and result['fee']==pytest.approx(1)
    assert result['classification']=='conditional_research_not_historical_deployability'
    assert result['availability']=='assumed_available'


def test_stock_loan_and_cash_charge_rollback_and_retry_are_atomic(action_store,monkeypatch):
    """Failure after interest publication rolls back both ledgers; a committed retry cannot double-charge."""
    store,_=action_store
    start=open_capture().start
    end=start+timedelta(days=1)
    account=Portfolio({'SPY':Position('SPY',-10,100)},cash_balance=2000)
    args={'store':store,'run_id':'short-retry','portfolio':account,
        'cash_policy':financing_policy(start,end,credit=0,debit=0),'short_policy':borrow_policy(start,end),
        'prices':{'SPY':100},'mark_evidence':{'source':'explicit known-answer mark'},'start':start,'end':end}
    original=store.record_event
    def fail_snapshot(event_type,payload):
        if event_type=='portfolio_snapshots':
            raise RuntimeError('injected loan snapshot failure')
        return original(event_type,payload)
    monkeypatch.setattr(store,'record_event',fail_snapshot)
    with pytest.raises(RuntimeError,match='loan snapshot'):
        persist_short_account_accrual(**args)
    assert account.cash_balance==2000
    assert store.connection().execute('SELECT COUNT(*) FROM cash_accrual_events').fetchone()[0]==0
    assert store.connection().execute('SELECT COUNT(*) FROM borrow_charge_events').fetchone()[0]==0
    monkeypatch.setattr(store,'record_event',original)
    assert persist_short_account_accrual(**args)
    assert not persist_short_account_accrual(**args)
    assert account.cash_balance==pytest.approx(1999)
    assert store.connection().execute('SELECT COUNT(*) FROM borrow_charge_events').fetchone()[0]==1
