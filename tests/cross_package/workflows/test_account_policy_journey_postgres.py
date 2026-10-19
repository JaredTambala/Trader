"""Researcher account-policy selection through actual managed execution and restart.

Subject: Funded versus finite-credit pending-order and fee outcomes.
Level: Cross-package PostgreSQL/Bubblewrap/fresh-process journey qualification.
Collaborators: Public editable example, real strategy/risk workers, canonical spec services,
retained equity snapshots, actual core execution and durable event/artifact stores.
Guarantees: Independently calculated cash/fills, policy identity, fresh state and reopen.
Non-goals: Interest modelling, conditional borrowing, alpha efficacy or performance gains.
"""

import json
import os
from pathlib import Path
import subprocess
import sys

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader_research.experiments import get_backtest_results
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore


@pytest.mark.postgres
def test_managed_account_policy_journey_executes_and_reopens(postgres_settings, tmp_path):
    """Cash150 admits one funded buy or two credit buys, including actual fees and delayed gaps."""
    dsn = make_conninfo(**postgres_settings)
    path = tmp_path/'account-policy.json'
    environment = {**os.environ,'TRADER_RESEARCH_DSN':dsn}
    root = Path(__file__).resolve().parents[3]
    process = subprocess.run([sys.executable,'-m','examples.research_account_policy_journey','--output',str(path),
        '--log-format','json','--log-level','DEBUG'],env=environment,capture_output=True,text=True,timeout=180,cwd=root)
    (tmp_path/'account-policy.stderr').write_text(process.stderr)
    assert process.returncode == 0, process.stderr[-6000:]
    receipt = json.loads(path.read_text())
    try:
        runs = receipt['runs']
        # Independent arithmetic: one filled unit costs103+1; two cost208.
        for label, count, cash, fees in (('funded',1,46,1),('credit',2,-58,2),
                                        ('credit_fee_gap',1,46,1),('funded_repeat',1,46,1)):
            run, result = runs[label], runs[label]['result']
            assert run['cash_balance'] == cash
            assert len(result['trades']) == count
            assert result['net_qty'] == count and result['total_fees'] == fees
            assert all(item['fill_qty'] == 1 and item['fill_price'] == 103 and item['fee_amount'] == 1
                       and item['fill_ts'] == '2026-01-05T15:02:00+00:00' for item in result['trades'])
            assert result['review_scope']['reservation_policy'] == run['reservation_policy']
        assert runs['funded']['specification_id'] == runs['funded_repeat']['specification_id']
        assert runs['funded']['result']['review_scope']['scope_fingerprint'] != runs['credit']['result']['review_scope']['scope_fingerprint']
        assert runs['funded']['rejections'][0]['reason'] == 'insufficient_cash'
        assert runs['credit_fee_gap']['rejections'][0]['reason'] == 'insufficient_cash'
        assert runs['funded']['rejections'][0]['stage'] == 'proposal_admission'
        assert runs['credit_fee_gap']['rejections'][0]['stage'] == 'delayed_fill'
        assert not runs['credit']['rejections']
        scoped = make_conninfo(dsn,options=f"-c search_path={receipt['schema']}")
        store = PostgresResearchArtifactStore(dsn=scoped,ensure_schema=False)
        try:
            run = get_backtest_results(run_id=runs['credit']['run_id'],artifact_store=store).data['backtest_run']
            assert run['bundle']['provenance']['backtest_specification']['reservation_policy']['credit_limit'] == 60
        finally:
            store.close()
        with psycopg.connect(scoped) as connection:
            for row in runs.values():
                policy = connection.execute('SELECT config_snapshot FROM runs WHERE run_id=%s',(row['run_id'],)).fetchone()[0]
                policy = json.loads(policy) if isinstance(policy,str) else policy
                assert policy['account_admission']['capital'] == row['reservation_policy']['capital']
                assert connection.execute('SELECT count(*) FROM risk_decisions WHERE run_id=%s',(row['run_id'],)).fetchone()[0] == 2
        reopened = subprocess.run([sys.executable,'-m','examples.research_account_policy_journey','--reopen',str(path),
            '--log-format','json'],env=environment,capture_output=True,text=True,timeout=60,cwd=root)
        assert reopened.returncode == 0, reopened.stderr[-3000:]
        assert json.loads(reopened.stdout)['status'] == 'reopened'
        logs = [json.loads(line) for line in process.stderr.splitlines()]
        assert any(row['event'] == 'execution.rejected' and row['fields'].get('reason_code') == 'insufficient_cash' for row in logs)
        assert any(row['event'] == 'decision.completed' and row['correlation'].get('run_id') == runs['funded']['run_id']
                   and row['fields'].get('orders_rejected') == 1 for row in logs)
        assert not any('backtest.started' in line for line in reopened.stderr.splitlines())
    finally:
        with psycopg.connect(dsn,autocommit=True) as connection:
            connection.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(receipt['schema'])))
