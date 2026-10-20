"""No-op strategy implementation."""

from __future__ import annotations

from trader.strategies import Strategy, StrategyContext, StrategyOutput
from trader.strategy_metadata import StrategyInfo


class NoOpStrategy(Strategy):
    """Strategy implementation that intentionally emits no orders.

    It is used for infrastructure tests, dry runs, and backtests where the
    surrounding runtime behavior is under test instead of strategy logic.
    """

    @property
    def strategy_id(self) -> str:
        """Return the stable no-op strategy identifier stored in run metadata and artifacts."""
        return "noop"

    @property
    def strategy_info(self) -> StrategyInfo:
        """Return structured no-op strategy metadata for run persistence and artifact exports."""
        return StrategyInfo(
            strategy_id="noop",
            name="noop",
            version="1",
            description="No-op strategy.",
            parameters={},
            author="trader_standard",
            source=f"{self.__class__.__module__}.{self.__class__.__qualname__}",
        )

    def evaluate(self, context: StrategyContext) -> StrategyOutput:
        """Return no candidate orders for every bounded decision context."""
        del context
        return StrategyOutput()
