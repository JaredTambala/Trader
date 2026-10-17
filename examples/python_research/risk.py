"""Researcher-owned quantity cap for the controlled authoring tutorial."""

from trader.risk import RiskManager
from rules import cap


class QuantityCap(RiskManager):
    """Clip proposed quantity without gaining broker or account authority."""

    def validate(self, orders, context):
        """Approve each proposed order up to the declared cap."""
        return [dict(order, qty=min(order["qty"], cap)) for order in orders]


def build_risk_manager():
    """Construct the isolated risk rule."""
    return QuantityCap()
