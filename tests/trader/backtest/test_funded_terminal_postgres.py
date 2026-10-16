"""Funded/terminal evidence recovery in an owned PostgreSQL schema.

Subject: Durable pre-entry capital and complete terminal account transition.
Level: PostgreSQL integration and independent fresh-process reread.
Collaborators: Real runner, broker, transaction and complete snapshot reader.
Guarantees: Both entry/exit costs survive reopening, and boundary publication
failure cannot leave a closed position or extra fill committed.
Non-goals: Operator database migration, live trading or research profitability.
"""

import json
import subprocess
import sys

import pytest

from trader.portfolio import Portfolio
from tests.trader.backtest.test_funded_terminal_policy import run_funded_case
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store

pytestmark = pytest.mark.postgres


def test_funded_and_terminal_account_reopen_together(action_store):
    """A fresh process reads 1000 initial NAV, 996 final cash, no holdings and four dollars of fees."""
    store,dsn = action_store
    run_funded_case(store)
    script = '''
import json,sys
from trader.event_store import PostgresEventStore
from trader.portfolio import Portfolio
store=PostgresEventStore(dsn=json.load(sys.stdin)["dsn"])
account=Portfolio.from_event_store(store)
rows=dict(store.connection().execute("SELECT kind,evidence FROM backtest_account_boundaries").fetchall())
fees=store.connection().execute("SELECT SUM(fee_amount) FROM fill_events").fetchone()[0]
print(json.dumps({"initial":rows["funded"]["initial_nav"],"final":account.cash_balance,
"positions":len(account.positions),"fees":fees,"outcome":rows["terminal"]["outcome"]}))
store.close()
'''
    child = subprocess.run([sys.executable,'-c',script],input=json.dumps({'dsn':dsn}),capture_output=True,text=True,check=True)
    assert json.loads(child.stdout) == {'initial':1000,'final':996,'positions':0,'fees':4,'outcome':'liquidated'}


def test_failed_terminal_publish_rolls_back_real_postgres_fill(action_store):
    """Nested PostgreSQL transactions keep the original held position when the final boundary fails."""
    store,_ = action_store
    original=store.record_event
    def fail_terminal(event_type,payload):
        if event_type=='backtest_account_boundaries' and payload['kind']=='terminal':
            raise RuntimeError('injected boundary failure')
        return original(event_type,payload)
    store.record_event=fail_terminal
    with pytest.raises(RuntimeError,match='boundary failure'):
        run_funded_case(store)
    account=Portfolio.from_event_store(store)
    assert account.cash_balance==898
    assert account.positions['SPY'].qty==1
    assert store.connection().execute('SELECT COUNT(*) FROM fill_events').fetchone()[0]==1
