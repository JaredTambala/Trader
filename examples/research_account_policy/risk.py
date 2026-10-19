"""Researcher-owned risk rule; host account admission remains the final authority."""

from trader.risk import RiskManager


class UnitCap(RiskManager):
    """Reduce individual proposals to one share without modifying account state."""

    def validate(self, orders, context):
        """Leave identity intact while reducing each requested quantity to one."""
        return [dict(order, qty=min(order["qty"], 1)) for order in orders]


def build_risk():
    """Construct a fresh managed rule for each research run."""
    return UnitCap()
