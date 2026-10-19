"""Select, run and reopen funded versus finite-credit custom Python research.

Two simultaneous one-share buys compete for cash150. Both wait two minutes to
fill at103, with fee1 each. This controlled example tests account assumptions,
not alpha. It retains an isolated PostgreSQL schema for inspection and reopen.
Run as ``python -m examples.research_account_policy_journey`` from the repository.
"""

import argparse
from datetime import timedelta
import json
import os
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from examples.python_research_journey import START, require, retain_inputs
from trader.backtest import BacktestCompletion, require_backtest_completion
from trader.backtest.recent_bars import InMemoryRecentBarReader
from trader.config import build_config
from trader.event_store import PostgresEventStore
from trader.portfolio import PortfolioState
from trader.risk import RiskContext
from trader.signals import Bar
from trader.strategies import materialize_decision_context
from trader_logging import RuntimeLogger, resolve_config
from trader.operational import operational_logging
from trader_research.experiments import (
    create_strategy_specification, validate_strategy_specification,
    create_risk_stack_specification, validate_risk_stack_specification,
    create_backtest_specification, validate_backtest_specification,
    run_backtest_specification, get_backtest_results, research_logging,
)
from trader_research.experiments.implementations import (
    BehaviorCase, PythonSourceBundle, capture_python_environment, submit_python_revision,
)
from trader_research.experiments.specifications import load_passed_backtest_specification
from trader_research.foundation import json_payload_hash
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore

SOURCES = Path(__file__).with_name('research_account_policy')
ORDER = {'symbol':'DEMO', 'side':'buy', 'qty':1, 'order_type':'market'}


def author(store):
    """Admit editable strategy and risk files against representative researcher expectations."""
    reader = InMemoryRecentBarReader(bars_by_symbol={'DEMO':[Bar(START-timedelta(minutes=1),100,100,100,100,100,None,None)]},
                                    asset_class='stocks', timeframe='1Min')
    decision = materialize_decision_context(decision_ts=START, symbols=['DEMO'], asset_class='stocks',
        timeframe='1Min', lookback=1, reader=reader, account=PortfolioState({},150))
    validations = {}
    for kind, filename, factory, context, inputs in (
        ('strategy','strategy.py','build_strategy',decision,()),
        ('risk_manager','risk.py','build_risk',RiskContext({},(),{'DEMO':100},'admission','case',START),(ORDER,ORDER))):
        result = submit_python_revision(name='Account policy '+kind, version='1', implementation_kind=kind,
            bundle=PythonSourceBundle({'idea':(SOURCES/filename).read_text()}, 'idea', capture_python_environment(), {'research':7}),
            factory_name=factory, behavior_cases=[BehaviorCase('two proposed units',context,(ORDER,ORDER),inputs)],
            artifact_store=store)
        validations[kind] = require(result,'implementation_validation_report')['validation_id']
    strategy = require(create_strategy_specification(implementation_validation_ref=validations['strategy'],
        parameters={}, artifact_store=store),'strategy_specification')
    strategy_check = require(validate_strategy_specification(strategy_specification_id=strategy['strategy_specification_id'],
        artifact_store=store),'strategy_specification_validation_report')
    risk = require(create_risk_stack_specification(risk_managers=[{'implementation_validation_ref':validations['risk_manager'],
        'parameters':{}}],artifact_store=store),'risk_stack_specification')
    risk_check = require(validate_risk_stack_specification(risk_stack_specification_id=risk['risk_stack_specification_id'],
        artifact_store=store),'risk_stack_specification_validation_report')
    return strategy_check['validation_id'], risk_check['validation_id']


def run_journey(dsn):
    """Execute four fresh trials and retain selected policy, fills and rejection reasons."""
    schema = 'account_journey_' + uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    scoped = make_conninfo(dsn,options=f'-c search_path={schema}')
    store, events = PostgresResearchArtifactStore(dsn=scoped), PostgresEventStore(dsn=scoped)
    completed = False
    try:
        with psycopg.connect(scoped,autocommit=True) as connection:
            snapshots, manifest = retain_inputs(connection)
            strategy, risk = author(store)
            quality = {key:manifest[key] for key in ('symbols','asset_class','timeframe','time_range','complete')}
            runs = {}
            for label, policy in (
                ('funded',{'capital':'funded'}), ('credit',{'capital':'credit','credit_limit':60}),
                ('credit_fee_gap',{'capital':'credit','credit_limit':57}), ('funded_repeat',{'capital':'funded'})):
                spec = require(create_backtest_specification(strategy_specification_validation_ref=strategy,
                    risk_stack_specification_validation_ref=risk, dataset_manifest=manifest, data_quality_report=quality,
                    initial_cash=150, reservation_policy=policy,
                    assumptions={'fees':{'fixed_per_order':1},'recorded_open_policy':{'convention':'full_minute_delay','delay_intervals':2}},
                    log_cycle_details=True,artifact_store=store),'backtest_specification')
                check = require(validate_backtest_specification(backtest_specification_id=spec['backtest_specification_id'],
                    artifact_store=store),'backtest_specification_validation_report')
                run_id = schema+'_'+label
                run = require(run_backtest_specification(event_store=events,config=build_config({'broker':{'type':'noop'},
                    'market_data':{'source':'noop'}}),backtest_specification_validation_ref=check['validation_id'],
                    artifact_store=store,snapshot_store=snapshots,run_id=run_id),'backtest_run')
                cash = connection.execute('SELECT cash_balance FROM portfolio_snapshots WHERE run_id=%s ORDER BY asof_ts DESC, snapshot_sequence DESC LIMIT 1',(run_id,)).fetchone()[0]
                rejected_rows = connection.execute("""SELECT failed.client_order_id, failed.rejection_reason,
                    EXISTS (SELECT 1 FROM order_events submitted WHERE submitted.run_id=failed.run_id
                        AND submitted.client_order_id=failed.client_order_id AND submitted.status='submitted')
                    FROM order_events failed WHERE failed.run_id=%s AND failed.status='rejected'
                    ORDER BY failed.client_order_id""", (run_id,)).fetchall()
                rejected = [{'client_order_id':identity, 'reason':reason,
                             'stage':'delayed_fill' if submitted else 'proposal_admission'}
                            for identity, reason, submitted in rejected_rows]
                runs[label] = {'run_id':run_id,'validation_id':check['validation_id'],'specification_id':spec['backtest_specification_id'],
                    'reservation_policy':spec['reservation_policy'],'cash_balance':cash,'rejections':rejected,
                    'sha256':json_payload_hash(run),'result':run['bundle']['result']}
            completed = True
            return {'schema':schema,'runs':runs}
    finally:
        events.close()
        store.close()
        if not completed:
            with psycopg.connect(dsn,autocommit=True) as admin:
                admin.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))


def reopen(dsn, receipt):
    """Verify exact policies, validation, result hashes and durable completion after restart."""
    schema = receipt['schema']
    if not isinstance(schema,str) or not schema.startswith('account_journey_') or not schema.replace('_','').isalnum():
        raise ValueError('Invalid account tutorial schema')
    scoped = make_conninfo(dsn,options=f'-c search_path={schema}')
    store, events = PostgresResearchArtifactStore(dsn=scoped,ensure_schema=False), PostgresEventStore(dsn=scoped)
    try:
        for row in receipt['runs'].values():
            spec, _ = load_passed_backtest_specification(store,row['validation_id'])
            run = require(get_backtest_results(run_id=row['run_id'],artifact_store=store),'backtest_run')
            assert spec['reservation_policy'] == row['reservation_policy']
            assert run['bundle']['result']['review_scope']['reservation_policy'] == row['reservation_policy']
            assert json_payload_hash(run) == row['sha256']
            require_backtest_completion(events,row['run_id'],BacktestCompletion.from_dict(run['bundle']['result']['completion']))
        return {'status':'reopened','policies':{label:row['reservation_policy'] for label,row in receipt['runs'].items()}}
    finally:
        events.close()
        store.close()


def main():
    """Keep credentials in the environment and common runtime logs on stderr."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=Path('account-policy-journey.json'))
    parser.add_argument('--reopen',type=Path)
    parser.add_argument('--log-format',choices=['human','json'],default='human')
    parser.add_argument('--log-level',choices=['DEBUG','INFO','WARNING','ERROR'],default='INFO')
    args = parser.parse_args()
    sink = RuntimeLogger('trader_research.account_journey',resolve_config(format=args.log_format,level=args.log_level))
    with research_logging(sink), operational_logging(sink):
        dsn = os.environ['TRADER_RESEARCH_DSN']
        if args.reopen:
            print(json.dumps(reopen(dsn,json.loads(args.reopen.read_text())),indent=2))
        else:
            receipt = run_journey(dsn)
            args.output.write_text(json.dumps(receipt,indent=2)+'\n')
            print(json.dumps({'receipt':str(args.output),'schema':receipt['schema'],
                'trials':{label:{key:row[key] for key in ('reservation_policy','cash_balance','rejections')} for label,row in receipt['runs'].items()}},indent=2))


if __name__ == '__main__':
    main()
