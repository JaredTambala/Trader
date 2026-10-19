"""Admitted synthetic mean-reversion workloads using canonical research execution."""

from datetime import timedelta

import psycopg

from examples.python_research_journey import execute_trial, require
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader.portfolio import PortfolioState
from trader.risk import RiskContext
from trader.risk.history import HistoryRequirement, RiskHistoryView
from trader.signals import Bar
from trader.strategies import DecisionContext
from trader_research.data import bind_retained_equity_snapshot, build_replay_data_identity
from trader_research.experiments.implementations import BehaviorCase, PythonSourceBundle, capture_python_environment, submit_python_revision
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore


STRATEGY = '''from trader.strategies import DecisionStrategy, DecisionResult
class MeanReversion(DecisionStrategy):
    strategy_id = "transport-mean-reversion"
    decision_scope = "universe_snapshot"
    required_lookback = LOOKBACK
    def decide(self, context):
        orders = []
        for symbol in context.symbols:
            bars = context.windows[symbol]
            if not bars:
                continue
            mean = sum(bar.close for bar in bars) / len(bars)
            position = context.account.positions.get(symbol) if context.account else None
            qty = position.qty if position else 0
            if bars[0].close < mean - .3 and qty == 0:
                orders.append({"symbol": symbol, "side": "buy", "qty": 1, "order_type": "market"})
            elif bars[0].close > mean + .3 and qty > 0:
                orders.append({"symbol": symbol, "side": "sell", "qty": qty, "order_type": "market"})
        return DecisionResult(orders=orders)
def build_strategy():
    return MeanReversion()
'''

RISK = '''from trader.risk import RiskManager
from trader.risk.history import HistoryRequirement
class QuantityCap(RiskManager):
    def history_requirements(self):
        return (HistoryRequirement(count=64),)
    def validate(self, orders, context):
        assert context.history is not None
        assert len(context.history.terminal) <= 64
        assert all(row.occurred_at <= context.decision_ts for row in context.history.terminal)
        return [dict(order, qty=min(order["qty"], 2)) for order in orders]
def build_risk():
    return QuantityCap()
'''


def run_trial(events, dsn, data, lookback, meter):
    """Admit exact source twice against known answers, then replay retained bars."""
    symbols = tuple(symbol for symbol, _ in data.source.security_ids)
    start = data.start + timedelta(minutes=257)
    bars = tuple(Bar(start - timedelta(minutes=i + 1), 100, 102, 98, 98 if i == 0 else 100, 100, None, None)
                 for i in range(lookback))
    context = DecisionContext(start, symbols, "stocks", "1Min", PortfolioState({}, 1000),
                              {symbol: bars for symbol in symbols}, lookback)
    expected = tuple({"symbol": symbol, "side": "buy", "qty": 1, "order_type": "market"} for symbol in symbols)
    requirement = HistoryRequirement(count=64)
    history = RiskHistoryView("fixture", "fixture", start, start, 0, (), (), (requirement,))
    risk_context = RiskContext({}, (), {s: 100 for s in symbols}, "fixture", "fixture", start, history=history)
    artifacts = PostgresResearchArtifactStore(dsn=dsn)
    try:
        environment = capture_python_environment()
        validations = []
        for kind, source, factory, case in (
            ("strategy", STRATEGY.replace("LOOKBACK", str(lookback)), "build_strategy", BehaviorCase("mean reversion entry", context, expected)),
            ("risk_manager", RISK, "build_risk", BehaviorCase("bounded quantity", risk_context, expected, expected)),
        ):
            bundle = PythonSourceBundle({"idea": source}, "idea", environment, {"research": 7})
            validations.append(require(submit_python_revision(name="Transport " + kind, version="1",
                implementation_kind=kind, bundle=bundle, factory_name=factory,
                behavior_cases=[case], artifact_store=artifacts), "implementation_validation_report"))
        with psycopg.connect(dsn, autocommit=True) as connection:
            captures = PostgresEquitySnapshotStore(connection)
            captures.install_schema()
            captures.save(data)
            records = tuple(bar for bar in data.bars if bar.ts >= start)
            manifest = {"dataset_id": "transport-profile", "symbols": list(symbols), "asset_class": "stocks",
                "timeframe": "1Min", "time_range": {"start": start.isoformat(), "end": data.end.isoformat()},
                "total_rows": len(records), "complete": True, "source_filter": None,
                "replay_data_identity": build_replay_data_identity(records, provider="hot_path_fixture",
                    source_policy="observed", asset_class="stocks", symbols=symbols, timeframe="1Min",
                    inspected_at=start).to_dict()}
            manifest = bind_retained_equity_snapshot(manifest, data)
            meter.phase = "replay"
            result = execute_trial(artifacts, events, captures, manifest, *validations, "hot_path_run")
            return result["bundle"]["result"], environment
    finally:
        artifacts.close()
