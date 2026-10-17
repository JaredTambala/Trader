"""Researcher-owned single-entry idea for the controlled authoring tutorial."""

from trader.strategies import DecisionResult, DecisionStrategy
from rules import threshold


class EntryIdea(DecisionStrategy):
    """Enter once when the most recent completed close is below the threshold."""

    strategy_id = "researcher-entry-idea"
    required_lookback = 1

    def __init__(self):
        """Keep trial-local state so repeated runs can detect accidental reuse."""
        self.decisions = 0

    def decide(self, context):
        """Propose four shares at the first eligible decision only."""
        self.decisions += 1
        symbol = context.symbols[0]
        if self.decisions != 1 or context.windows[symbol][0].close >= threshold:
            return DecisionResult()
        return DecisionResult(orders=[
            {"symbol": symbol, "side": "buy", "qty": 4, "order_type": "market"}
        ])


def build_strategy():
    """Construct fresh state for one trial."""
    return EntryIdea()
