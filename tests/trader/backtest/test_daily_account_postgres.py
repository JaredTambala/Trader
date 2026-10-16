"""Daily account evidence recovered from real PostgreSQL after producer exit.

Subject: Retained calendar/account/rate evidence and content-bound daily series.
Level: PostgreSQL integration with independent fresh-process reopen.
Collaborators: Actual funded replay, complete account snapshots and producer.
Guarantees: NAV/returns and calendar/flow conventions survive restart with identity checks.
Non-goals: External provider truth, concurrency, short borrowing or inference statistics.
"""

import json
import subprocess
import sys

import pytest

from tests.trader.backtest.test_daily_account_evidence import run_daily_case,publish
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store

pytestmark=pytest.mark.postgres


@pytest.mark.parametrize("short", [False, True])
def test_daily_evidence_reopens_without_reexecuting_account(action_store,short):
    """A fresh reader recovers the three hand-calculated NAVs and original funded denominator."""
    store,dsn=action_store
    result,snapshot,calendar=run_daily_case(store,short=short)
    report=publish(store,result,snapshot,calendar)
    script='''
import json,sys
from trader.event_store import PostgresEventStore
from trader.backtest.accounts import load_daily_account_series
args=json.load(sys.stdin)
store=PostgresEventStore(dsn=args["dsn"])
report=load_daily_account_series(store,args["series_id"])
print(json.dumps({"navs":[p["nav"] for p in report["observations"]],
"initial":report["funded"]["initial_nav"],"flows":report["policy"]["external_flows"],
"calendar_id":report["calendar_id"],"terminal":report["terminal_stub"]["cumulative_net_return"]}))
store.close()
'''
    child=subprocess.run([sys.executable,'-c',script],input=json.dumps({'dsn':dsn,'series_id':report['series_id']}),
                         capture_output=True,text=True,check=True)
    output=json.loads(child.stdout)
    assert output['navs']==([1000,900,800] if short else [1000,1100,1200])
    assert output['initial']==1000
    assert output['flows']=='none'
    assert output['calendar_id']==calendar.calendar_id
    assert output['terminal']==pytest.approx(-.2 if short else .2)
