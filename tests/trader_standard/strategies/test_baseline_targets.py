"""Maintained passive/cash policies through the public target context.

Subject: One-time sizing and subsequent actual-share preservation.
Level: Deterministic policy test with a fixed cutoff-reader collaborator.
Collaborators: Real position/context values; reader returns declared completed observations.
Guarantees: Splits and rejected entry attempts do not manufacture future passive trades.
Non-goals: Market prices, execution admission or economic comparison qualification.
"""

from datetime import datetime, timezone
from trader.portfolio import PortfolioState, Position
from trader.signals import Bar
from trader_standard.strategies import PassiveTargets, TargetContext, cash_targets


def fixed_windows():
    """Supply one explicitly fixed completed price for initial sizing."""
    return {"A": (Bar(datetime(2023, 1, 1, tzinfo=timezone.utc), 100, 100, 100, 100, 1, None, None),)}


def test_passive_preserves_actual_split_shares_and_cash_never_targets_security():
    """Initial half allocation buys five; a later split's ten shares are held, not sold back to five."""
    now = datetime(2023, 1, 1, tzinfo=timezone.utc)
    producer = PassiveTargets(securities={"id-A": "A"}, weights={"id-A": .5}, timeframe="1Min")
    assert producer(TargetContext(now, PortfolioState({}, 1000), fixed_windows()))[0].desired_qty == 5
    split = TargetContext(now, PortfolioState({"A": Position("A", 10, 50)}, 500), fixed_windows())
    assert producer(split)[0].desired_qty == 10
    assert cash_targets(split) == ()


def test_passive_does_not_retry_a_rejected_initial_attempt():
    """A denied first entry remains flat instead of secretly selecting a later entry."""
    now = datetime(2023, 1, 1, tzinfo=timezone.utc)
    producer = PassiveTargets(securities={"id-A": "A"}, weights={"id-A": .5}, timeframe="1Min")
    context = TargetContext(now, PortfolioState({}, 1000), fixed_windows())
    assert producer(context)[0].desired_qty == 5
    assert producer(context)[0].desired_qty == 0
