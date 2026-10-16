"""Maintained cash and passive target producers for real funded counterfactuals."""

from collections.abc import Mapping, Sequence
import math

from trader.market_data import RecentBarRequest
from trader.portfolio.targets import TargetContribution
from .target_rebalance import TargetContext


def cash_targets(context: TargetContext) -> Sequence[TargetContribution]:
    """Request a flat security book; the account still pays liquidation costs/earns cash interest."""
    return ()


class PassiveTargets:
    """Offer a declared long allocation once, then hold actual shares without rebalancing.

    Initial quantities use completed decision prices and pretrade NAV. Costs,
    delayed prices and mandate admission are delegated to the ordinary account
    runtime. A rejected initial attempt is not silently resubmitted. Subsequent
    targets preserve actual shares, including splits; cash dividends are not
    reinvested. The caller supplies a fresh instance for every replay.
    """

    def __init__(self, *, securities: Mapping[str, str], weights: Mapping[str, float], timeframe: str) -> None:
        """Freeze stable identity weights; their sum cannot exceed one."""
        if (not securities or not weights or not set(weights) <= set(securities)
                or len(set(securities.values())) != len(securities)
                or any(not math.isfinite(w) or w < 0 for w in weights.values()) or math.fsum(weights.values()) > 1):
            raise ValueError("Passive weights require a one-to-one scope and nonnegative weights totalling at most one")
        self._securities = dict(securities)
        self._weights = dict(weights)
        self._timeframe = timeframe
        self._offered = False

    def __call__(self, context: TargetContext) -> Sequence[TargetContribution]:
        """Size only the first target from completed prices; later retain actual share quantities."""
        if self._offered:
            return tuple(TargetContribution("passive", security,
                context.account.positions[symbol].qty if symbol in context.account.positions else 0, "passive:hold-actual")
                for security, symbol in self._securities.items())
        if context.recent_bar_reader is None:
            raise ValueError("Passive sizing requires the cutoff-bound historical reader")
        if not set(context.account.positions) <= set(self._securities.values()):
            raise ValueError("Passive funding includes an out-of-scope holding")
        prices = {}
        for symbol in self._securities.values():
            rows = context.recent_bar_reader.read(RecentBarRequest(symbol, "stocks", self._timeframe, context.decision_at, 1))
            if not rows or not math.isfinite(rows[0].close) or rows[0].close <= 0:
                raise ValueError("Passive sizing requires a completed positive price for every security")
            prices[symbol] = rows[0].close
        nav = context.account.cash_balance+math.fsum(p.qty*prices[symbol] for symbol, p in context.account.positions.items())
        if not math.isfinite(nav) or nav <= 0:
            raise ValueError("Passive sizing requires positive funded NAV")
        self._offered = True
        return tuple(TargetContribution("passive", security, nav*weight/prices[self._securities[security]],
                                        "passive:initial-completed-price") for security, weight in self._weights.items())
