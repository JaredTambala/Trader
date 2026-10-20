"""Portable Strategy source through the production backtest cycle.

Subject: Canonical Strategy evaluation at the backtest execution boundary.
Level: Cross-package integration with the real runner, host adapter and DuckDB event store.
Collaborators: FunctionStrategyAdapter, StrategyHost, BacktestRunner and NoOpRiskManager.
Guarantees: One bounded strategy source can produce candidate orders through the normal
cycle/risk/broker path while the host keeps account and event-store authority.
Non-goals: Scientific performance, paper broker connectivity or live-order admission.
"""

from datetime import datetime, timedelta, timezone
import asyncio

from trader.backtest import BacktestRunner, BacktestSpec
from trader.config import build_config
from trader.event_store import NoOpEventStore
from trader.portfolio import Portfolio
from trader.strategies import StrategyOutput
from trader_standard.risk import NoOpRiskManager
from trader_research.experiments.implementations import strategy_from_function
from trader_research.experiments.implementations.strategy_adapter import StrategyHost
from tests.support.duckdb_store import DuckDBEventStore


def test_portable_strategy_source_streams_through_the_same_host():
    """Streaming consumes the same host-generated orders as the batch cycle."""
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def evaluate(context):
        return StrategyOutput(orders=({
            "symbol": context.symbols[0], "side": "buy", "qty": 1.0, "order_type": "market",
        },))

    host = StrategyHost(
        strategy_from_function(evaluate, strategy_id="portable-stream-fixture"),
        symbols=("SPY",), asset_class="stocks", timeframe="1Min",
    )

    async def collect():
        return [order async for order in host.order_stream(
            run_id="stream-run", cycle_id="stream-cycle", decision_ts=now,
            event_store=NoOpEventStore(), portfolio=Portfolio.empty(cash_balance=100),
        )]

    assert asyncio.run(collect()) == [{
        "symbol": "SPY", "side": "buy", "qty": 1.0, "order_type": "market",
    }]


def test_portable_strategy_source_runs_through_backtest_host(tmp_path):
    """The backtest cycle receives orders only after host evaluation and validation."""
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    store = DuckDBEventStore(str(tmp_path / "portable.duckdb"))
    try:
        for index in range(3):
            ts = start + timedelta(minutes=index)
            for symbol in ("AAA", "BBB"):
                store.record_event("stock_bar_events", {
                    "symbol": symbol, "timeframe": "1Min", "ts": ts,
                    "ingested_at": ts, "open": 100.0, "high": 101.0,
                    "low": 99.0, "close": 100.0, "volume": 10.0,
                    "source": "portable_strategy_test",
                })

        def evaluate(context):
            """Return one bounded intent for each symbol in the synchronized context."""
            return StrategyOutput(orders=tuple(
                {"symbol": symbol, "side": "buy", "qty": 1.0, "order_type": "market"}
                for symbol in context.symbols
            ))

        source = strategy_from_function(
            evaluate,
            strategy_id="portable-cycle-fixture",
            evaluation_scope="universe_snapshot",
        )
        host = StrategyHost(
            source,
            symbols=("AAA", "BBB"),
            asset_class="stocks",
            timeframe="1Min",
        )
        config = build_config({
            "runtime": {"mode": "backtest"},
            "market_data": {"asset_class": "stocks", "symbols": ["AAA", "BBB"]},
            "broker": {"type": "internal"},
        })
        result = BacktestRunner(
            config,
            BacktestSpec(start=start, end=start + timedelta(minutes=2), timeframe="1Min"),
            strategy=host,
            risk_manager=NoOpRiskManager(),
            event_store=store,
            initial_cash=10_000.0,
            run_id="portable-cycle-run",
        ).run()

        assert result.success_runs == 2
        assert store.connection().execute(
            "SELECT COUNT(*) FROM order_events WHERE run_id='portable-cycle-run' AND status='created'"
        ).fetchone()[0] == 4
    finally:
        store.close()
