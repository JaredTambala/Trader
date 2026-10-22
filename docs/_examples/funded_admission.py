"""Run a small custom Python strategy with explicit funded account admission.

The caller supplies a retained five-minute equity snapshot and an owned event
store. This research example submits one unit per decision; it is an admission
and pending-order lesson, not an alpha strategy.
"""

from datetime import timedelta

from trader.backtest import BacktestRunner, BacktestSpec, RecordedOpenPolicy
from trader.config import build_config
from trader.event_store import EventStore
from trader.market_data.equity.snapshots import EquitySnapshot
from trader.portfolio.reservations import ReservationPolicy
from trader.strategies import Strategy, StrategyContext, StrategyOutput
from trader_standard.risk import NoOpRiskManager


class OneUnitIdea(Strategy):
    """Ask for a unit every completed bar; the host owns shared cash commitments."""

    @property
    def strategy_id(self) -> str:
        """Return the stable example strategy identity."""
        return "funded-admission-example"

    def __init__(self, symbols: tuple[str, ...]):
        self.symbols = symbols

    def evaluate(self, context: StrategyContext) -> StrategyOutput:
        """Produce one unit per bounded symbol without reading host authority."""
        return StrategyOutput(orders=tuple(
            {"symbol": symbol, "side": "buy", "qty": 1, "order_type": "market"}
            for symbol in context.symbols
        ))


def run_funded_example(event_store: EventStore, snapshot: EquitySnapshot):
    """Replay explicit funded policy and delayed fills over caller-owned observations.

    Prices near 100 with starting cash 200 illustrate why two simultaneously
    pending buys cannot both spend the same cash. Fees and actual fill gaps are
    checked before the execution portfolio changes.
    """
    symbols = tuple(sorted({bar.symbol for bar in snapshot.bars}))
    config = build_config({"market_data": {"asset_class": "stocks", "symbols": symbols}})
    return BacktestRunner(config, BacktestSpec(snapshot.start + timedelta(minutes=1), snapshot.end, "1Min"),
        strategy=OneUnitIdea(symbols), risk_manager=NoOpRiskManager(), event_store=event_store,
        data_snapshot=snapshot, initial_cash=200, reservation_policy=ReservationPolicy(capital="funded"),
        execution_policy=RecordedOpenPolicy("full_minute_delay", 2), run_id="funded-example").run()
