"""Independent account campaign across PostgreSQL persistence and fresh replay.

Subject: Manual ledger reconciliation and deterministic economic identity after restart.
Level: Real PostgreSQL runtime campaign with a second interpreter.
Collaborators: Canonical runner, all journals and independent Decimal checker.
Guarantees: Every named case recovers and reexecutes to the same independently checked economics.
Non-goals: Model validity, complete historical datasets or live execution.
"""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tests.trader.backtest.account_qualification import ORACLES, reconcile_account, run_oracle_case
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store

pytestmark = pytest.mark.postgres


def test_independent_accounts_recover_and_replay_deterministically(action_store):
    """All manual scenarios survive process exit and a fresh real replay preserves business identity."""
    store, dsn = action_store
    reports = []
    for name in sorted(ORACLES):
        result = run_oracle_case(store, name)
        report = reconcile_account(store.connection(), run_id=result.run_id, name=name)
        assert report["economics"]["nav"] == pytest.approx(result.equity_curve[-1].equity, abs=1e-8)
        reports.append(report)
    script = '''
import json, sys
from trader.event_store import PostgresEventStore
from tests.trader.backtest.account_qualification import reconcile_account, run_oracle_case
request = json.load(sys.stdin)
store = PostgresEventStore(dsn=request["dsn"])
output = []
try:
    for prior in request["reports"]:
        name = prior["economics"]["case"]
        recovered = reconcile_account(store.connection(), run_id=prior["run_id"], name=name)
        assert recovered == prior
        rerun = run_oracle_case(store, name)
        replay = reconcile_account(store.connection(), run_id=rerun.run_id, name=name)
        assert replay["economic_digest"] == prior["economic_digest"]
        output.append({"case": name, "original_run_id": prior["run_id"], "replay_run_id": rerun.run_id,
                       "economic_digest": replay["economic_digest"], "recovered": True, "replayed": True})
    print(json.dumps(output))
finally:
    store.close()
'''
    child = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn, "reports": reports}),
                           capture_output=True, text=True, check=True)
    recovered = json.loads(child.stdout)
    assert len(recovered) == len(ORACLES)
    output_path = os.environ.get("TRADER_ACCOUNT_QUALIFICATION_OUTPUT")
    if output_path:
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps({"classification": "engineering_account_qualification_not_strategy_performance",
            "status": "passed", "fixture": "tests/trader/backtest/fixtures/account_oracles.json",
            "reports": reports, "fresh_process": recovered}, indent=2)+"\n")
