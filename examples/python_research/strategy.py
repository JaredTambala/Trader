"""Researcher-owned single-entry idea for the controlled authoring tutorial."""

from trader.strategies import Strategy, StrategyOutput
from rules import threshold


class EntryIdea(Strategy):
    """Enter once when the most recent completed close is below the threshold."""

    strategy_id = "researcher-entry-idea"
    required_lookback = 1

    def __init__(self, qty=4):
        """Keep trial-local state so repeated runs can detect accidental reuse."""
        self.decisions = 0
        self.qty = qty

    def evaluate(self, context):
        """Propose four shares at the first eligible decision only."""
        self.decisions += 1
        symbol = context.symbols[0]
        if self.decisions != 1 or context.windows[symbol][0].close >= threshold:
            return StrategyOutput()
        return StrategyOutput(orders=(
            {"symbol": symbol, "side": "buy", "qty": self.qty, "order_type": "market"},
        ))


def build_strategy(qty=4):
    """Construct fresh state for one trial."""
    return EntryIdea(qty=qty)
