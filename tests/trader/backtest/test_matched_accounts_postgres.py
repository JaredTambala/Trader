"""Matched account reports survive PostgreSQL producer exit.

Subject: Actual counterfactual trades, daily curves and immutable comparison evidence.
Level: Real PostgreSQL integration with independent fresh-process reread.
Collaborators: Canonical runner, risk, complete baskets and retained account producer.
Guarantees: Matching inputs and charged baseline results persist; tampering rejects.
Non-goals: Fitted research controls, full programme data or venue guarantees.
"""

import json
import subprocess
import sys

import pytest

from trader.backtest import run_matched_accounts, load_matched_accounts
from trader_standard.risk import NoOpRiskManager
from tests.trader.backtest.test_matched_accounts import matched_fixture
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store

pytestmark = pytest.mark.postgres


def test_real_counterfactual_streams_reopen_with_exact_identity(action_store):
    """A new process reads all four independently charged accounts and the same comparison ID."""
    store, dsn = action_store
    setup, cases = matched_fixture()
    report = run_matched_accounts(setup=setup, cases=cases, risk_factory=NoOpRiskManager, event_store=store)
    script = '''
import json, sys
from trader.event_store import PostgresEventStore
from trader.backtest import load_matched_accounts
request = json.load(sys.stdin)
store = PostgresEventStore(dsn=request["dsn"])
try:
    print(json.dumps(load_matched_accounts(comparison_id=request["id"], event_store=store)))
finally:
    store.close()
'''
    child = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn, "id": report["comparison_id"]}),
                           capture_output=True, text=True, check=True)
    assert json.loads(child.stdout) == report
    assert [row["result"]["equity_curve"][-1]["equity"] for row in report["cases"]] == [1018, 1000, 1048, 1008]
    store.connection().execute("UPDATE matched_account_comparisons SET payload=jsonb_set(payload, "
        "'{cases,0,admissible}', 'false') WHERE comparison_id=%s", [report["comparison_id"]])
    store.connection().commit()
    with pytest.raises(ValueError, match="content"):
        load_matched_accounts(comparison_id=report["comparison_id"], event_store=store)
