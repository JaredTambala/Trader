"""A controlled capacity experiment: two simultaneous buys, once per fresh trial."""

from trader.strategies import Strategy, StrategyOutput


class CompetingBuys(Strategy):
    """Preserve decision state within a run while making the initial competition explicit."""

    def __init__(self):
        self.proposed = False

    @property
    def strategy_id(self):
        """Identify this controlled strategy in retained run evidence."""
        return "competing-buys"

    def evaluate(self, context):
        """Propose both competing buys on the first decision, then retain state."""
        if self.proposed:
            return StrategyOutput()
        self.proposed = True
        order = {"symbol": "DEMO", "side": "buy", "qty": 1, "order_type": "market"}
        return StrategyOutput(orders=(order, dict(order)))


def build_strategy():
    """Start each trial with fresh strategy state."""
    return CompetingBuys()
