"""Economic parity across the two supported execution producers.

Subject: Saved-definition and admitted-source compilation into the same engine.
Level: Cross-package PostgreSQL integration.
Collaborators: Real maintained strategy, research validation, producers and event stores.
Guarantees: Equivalent windows, holdings and costs produce identical nonempty fill,
position and cash evidence through independently resolved implementations.
Non-goals: HTTP admission and browser interaction, covered by the journey campaigns.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader.config import build_config
from trader.event_store import PostgresEventStore
from trader.market_data.queries.stored import BarQuery, fetch_all_bars
from trader_console_api.backtest_executor import BacktestDefinitionExecutor
from trader_research.data import build_replay_data_identity
from trader_research.foundation import InMemoryResearchArtifactStore
from trader_research.experiments import (
    register_strategy_implementation, validate_strategy_implementation,
    create_strategy_specification, validate_strategy_specification,
    create_backtest_specification, validate_backtest_specification, run_backtest_specification,
)
from tests.trader_console_api.services.test_backtest_executor import _definition
from tests.trader_console_api.support import implementation_lineage

pytestmark = pytest.mark.postgres
SOURCE = '''
from trader_standard.strategies import build_bollinger_band_strategy

def build_strategy(symbols, asset_class, timeframe, **kwargs):
    return build_bollinger_band_strategy(symbols=tuple(symbols), asset_class=asset_class,
        timeframe=timeframe, period=3, stddev_multiplier=0.5, target_qty_when_long=2)
'''


def _value(result, artifact, field):
    assert result.ok, result.errors
    return result.data[artifact][field]


def test_both_producers_preserve_identical_economics(postgres_settings):
    """Real producers resolve the same trading policy and retain identical funded evidence."""
    schema = 'producer_parity_' + uuid4().hex
    with psycopg.connect(**postgres_settings) as connection:
        connection.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    dsn = make_conninfo(**postgres_settings, options=f'-c search_path={schema}')
    events = PostgresEventStore(dsn=dsn)
    try:
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        prices = [100, 100, 100, 80, 85, 120, 110, 70, 75, 130]
        for index, price in enumerate(prices):
            ts = start + timedelta(minutes=index)
            events.record_event('stock_bar_events', dict(symbol='AAPL', timeframe='1Min', ts=ts,
                ingested_at=ts, open=price, high=price, low=price, close=price, volume=1000, source='fixture'))
        end = start + timedelta(minutes=len(prices))
        config = build_config({'database': {'event_store':'postgres', 'pg_dsn':dsn},
                               'market_data': {'source':'noop', 'asset_class':'stock', 'symbols':['AAPL']}})
        definition = _definition().model_copy(update={
            'end':end, 'data_scope':_definition().data_scope.model_copy(update={'end':end}), 'strategy_profile_id':'bollinger_band',
            'strategy_implementation_lineage':implementation_lineage('bollinger_band'),
            'strategy_parameters':{'period':3, 'stddev_multiplier':0.5, 'target_qty_when_long':2},
            'initial_cash':1000.0,
            'assumptions':_definition().assumptions.model_copy(update={'fee_fixed_per_order':1.0, 'slippage_bps':5.0}),
        })
        async def progress(*args):
            pass
        outcome = asyncio.run(BacktestDefinitionExecutor.from_config(config).execute(
            definition, run_id='saved-parity', progress=progress))
        assert outcome.status == 'completed'
        artifacts = InMemoryResearchArtifactStore()
        implementation = register_strategy_implementation(name='parity', version='1', source_code=SOURCE,
            factory_name='build_strategy', artifact_store=artifacts)
        identity = _value(implementation, 'implementation_version', 'implementation_version_id')
        validation = validate_strategy_implementation(implementation_version_id=identity, artifact_store=artifacts)
        strategy = create_strategy_specification(implementation_validation_ref=_value(validation,
            'implementation_validation_report', 'validation_id'), artifact_store=artifacts)
        strategy_validation = validate_strategy_specification(strategy_specification_id=_value(strategy,
            'strategy_specification', 'strategy_specification_id'), artifact_store=artifacts)
        manifest = dict(dataset_id='parity', symbols=['AAPL'], asset_class='stock', timeframe='1Min',
            time_range={'start':start.isoformat(), 'end':end.isoformat()}, total_rows=len(prices), complete=True,
            source_filter=None)
        manifest['replay_data_identity'] = build_replay_data_identity(
            fetch_all_bars(events, BarQuery(('AAPL',), 'stock', '1Min', start, end)),
            provider='fixture', source_policy='observed', asset_class='stock', symbols=('AAPL',),
            timeframe='1Min', inspected_at=start).to_dict()
        specification = create_backtest_specification(strategy_specification_validation_ref=_value(
            strategy_validation, 'strategy_specification_validation_report', 'validation_id'),
            dataset_manifest=manifest, data_quality_report=manifest, initial_cash=1000,
            assumptions={'fees':{'fixed_per_order':1.0}, 'slippage':{'bps':5.0}}, artifact_store=artifacts)
        checked = validate_backtest_specification(backtest_specification_id=_value(specification,
            'backtest_specification', 'backtest_specification_id'), artifact_store=artifacts)
        result = run_backtest_specification(event_store=events, config=config, artifact_store=artifacts,
            backtest_specification_validation_ref=_value(checked, 'backtest_specification_validation_report', 'validation_id'),
            run_id='research-parity')
        assert result.ok, result.errors
        with psycopg.connect(dsn) as connection:
            for query in (
                'SELECT fill_ts,fill_qty,fill_price,fee_amount FROM fill_events WHERE run_id=%s ORDER BY fill_ts',
                'SELECT asof_ts,symbol,qty,avg_price,cash_balance FROM position_snapshots WHERE run_id=%s ORDER BY asof_ts,symbol',
                'SELECT asof_ts,position_count,cash_balance FROM portfolio_snapshots WHERE run_id=%s ORDER BY snapshot_sequence',
            ):
                saved = connection.execute(query, ['saved-parity']).fetchall()
                research = connection.execute(query, ['research-parity']).fetchall()
                assert saved and saved == research
        assert outcome.processed_cycles == result.data['backtest_run']['summary']['total_runs']
    finally:
        events.close()
        with psycopg.connect(**postgres_settings) as connection:
            connection.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
