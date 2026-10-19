"""A controlled capacity experiment: two simultaneous buys, once per fresh trial."""

from trader.strategies import DecisionResult, DecisionStrategy


class CompetingBuys(DecisionStrategy):
    """Preserve decision state within a run while making the initial competition explicit."""

    def __init__(self):
        self.proposed = False

    @property
    def strategy_id(self):
        """Identify this controlled strategy in retained run evidence."""
        return "competing-buys"

    def decide(self, context):
        """Propose both competing buys on the first decision, then retain state."""
        if self.proposed:
            return DecisionResult()
        self.proposed = True
        order = {"symbol": "DEMO", "side": "buy", "qty": 1, "order_type": "market"}
        return DecisionResult(orders=(order, dict(order)))


def build_strategy():
    """Start each trial with fresh strategy state."""
    return CompetingBuys()
