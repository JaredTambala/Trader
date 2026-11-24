"""Direct-injection demo of an external Strategy implementation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from trader.config import build_config, load_yaml_config
from trader.cycle import run_cycle
from trader.event_store import NoOpEventStore
from trader.market_data import StaticMarketDataSource, StockBarEvent
from trader.portfolio import Portfolio
from trader.risk import RiskManager, RiskPipeline
from trader.strategies import Strategy, StrategyContext, StrategyOutput


class ExternalDemoStrategy(Strategy):
    """Propose a single buy when the configured symbol is in the decision scope."""

    def __init__(self, symbol: str = "AAPL", qty: float = 1.0) -> None:
        self._symbol = symbol
        self._qty = qty

    @property
    def strategy_id(self) -> str:
        """Identify this strategy when the host prepares the cycle."""
        return "external_demo"

    def evaluate(self, context: StrategyContext) -> StrategyOutput:
        """Propose a market buy for the configured symbol in this decision."""
        if self._symbol not in context.symbols:
            return StrategyOutput()
        order = {
            "symbol": self._symbol,
            "side": "buy",
            "qty": self._qty,
            "order_type": "market",
        }
        return StrategyOutput(orders=(order,))


def _build_demo_risk_manager() -> RiskManager:
    """Build a minimal injected risk pipeline for the demo."""
    return RiskPipeline()


def main() -> None:
    """Run one cycle against the checked-in no-op broker and store."""
    decision_at = datetime.now(UTC)
    bar_start = decision_at - timedelta(minutes=1)
    config_data = load_yaml_config("configs/external_strategy_demo.yaml")
    config = build_config(config_data)

    strategy = ExternalDemoStrategy(symbol="AAPL", qty=1.0)
    risk_manager = _build_demo_risk_manager()

    bar = StockBarEvent(
        symbol="AAPL",
        timeframe="1Min",
        ts=bar_start,
        ingested_at=decision_at,
        open=100.0,
        high=101.0,
        low=99.0,
        close=100.5,
        volume=10.0,
        trade_count=None,
        vwap=None,
        source="demo",
    )

    result = run_cycle(
        event_store=NoOpEventStore(),
        config=config,
        market_data_source=StaticMarketDataSource([bar]),
        ingest_market_data=False,
        decision_ts=decision_at,
        run_type="backtest",
        portfolio=Portfolio.empty(cash_balance=1000.0),
        strategy=strategy,
        risk_manager=risk_manager,
    )
    print("Cycle result:", result)


if __name__ == "__main__":
    main()
