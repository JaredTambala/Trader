"""Universe strategy decisions remain separate from auxiliary account timestamps.

Subject: Synchronized decision dispatch while pending execution advances time.
Level: Actual runner integration over retained uneven two-symbol inputs.
Collaborators: Public strategy contract, recorded-open policy and SQL store.
Guarantees: Missing one symbol cannot cause a universe strategy to run per-symbol.
Non-goals: Signal semantics, basket feasibility or historical dataset quality.
"""

from dataclasses import replace
from datetime import timedelta

from trader.backtest import BacktestRunner,BacktestSpec,RecordedOpenPolicy
from trader.config import build_config
from tests.support.runtime_harness import ExecutionHarness
from trader_standard.risk import NoOpRiskManager
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.test_recorded_open_execution import open_capture


class ObserveUniverse(ExecutionHarness):
    """Record the real public strategy calls without generating trades."""

    def __init__(self):
        """Start an empty observed-decision sequence."""
        self.decisions=[]

    @property
    def strategy_id(self):
        """Identify this synchronization oracle."""
        return 'universe-clock-oracle'

    @property
    def decision_scope(self):
        """Require synchronized complete universe inputs."""
        return 'universe_snapshot'

    def generate_orders(self,*,decision_ts,**kwargs):
        """Retain actual dispatched decisions for comparison with the independent schedule."""
        self.decisions.append(decision_ts)
        return []


def test_auxiliary_incomplete_timestamp_does_not_dispatch_universe_strategy(tmp_path):
    """An execution-clock tick at minute two must not invoke a partial universe decision."""
    original=open_capture()
    missing=original.start+timedelta(minutes=1)
    snapshot=replace(original,bars=tuple(replace(row,symbol=symbol) for symbol in ('A','B') for row in original.bars
        if not (symbol=='B' and row.ts==missing)),
        source=replace(original.source,security_ids=(('A','security-A'),('B','security-B'))))
    strategy=ObserveUniverse()
    store=DuckDBEventStore(str(tmp_path/'universe-clock.duckdb'))
    try:
        result=BacktestRunner(build_config({'market_data':{'asset_class':'stocks','symbols':['A','B']}}),
            BacktestSpec(snapshot.start+timedelta(minutes=1),snapshot.end,'1Min'),strategy=strategy,
            risk_manager=NoOpRiskManager(),event_store=store,data_snapshot=snapshot,
            execution_policy=RecordedOpenPolicy('full_minute_delay'),initial_cash=1000).run()
        assert strategy.decisions==[snapshot.start+timedelta(minutes=i) for i in (1,3,4)]
        assert result.total_runs==3
    finally:
        store.close()
