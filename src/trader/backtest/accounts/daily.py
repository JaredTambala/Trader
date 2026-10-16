"""Same-clock account observations with explicit mark and return eligibility."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
import math
from typing import Mapping, Sequence

from trader.market_data.availability import bar_available_at, utc_timestamp
from trader.portfolio import PortfolioState
from trader.portfolio.financing import CashFinancingPolicy, calculate_cash_accrual
from trader.signals import Bar


@dataclass(frozen=True)
class DailyAccountPolicy:
    """Exchange-local observation clock and declared valuation/flow conventions.

    Attributes:
        local_clock: New York wall clock, identical across all admitted sessions.
        max_mark_age: Maximum age since a held security's completed bar became available.
        external_flows: Must explicitly be ``none``; deposits/redemptions are unsupported.
    """

    local_clock: time
    max_mark_age: timedelta
    external_flows: str

    def __post_init__(self) -> None:
        """Reject timezone-bearing/subminute clocks and unsupported account flow treatment."""
        if (self.local_clock.tzinfo is not None or self.local_clock.second or self.local_clock.microsecond
                or self.max_mark_age < timedelta(0) or self.external_flows != "none"):
            raise ValueError("Declare a naive minute clock, nonnegative mark age and external_flows='none'")

    def to_dict(self) -> dict[str, object]:
        """Return the complete observation convention used for series identity."""
        return {"local_clock": self.local_clock.isoformat(), "timezone": "America/New_York",
                "max_mark_age_seconds": self.max_mark_age.total_seconds(), "external_flows": self.external_flows,
                "early_close": "exclude_if_clock_outside_session", "zero_activity": "exclude",
                "cash_treatment": "retained_effective_annual_actual_365"}


def value_account_observation(*, timestamp: datetime, state_at: datetime, state: PortfolioState,
                              bars: Mapping[str, Sequence[Bar]], policy: DailyAccountPolicy,
                              financing: CashFinancingPolicy, action_times: Mapping[str, datetime],
                              conditional_short_evidence: bool = False) -> dict[str, object]:
    """Value actual signed cash and holdings; never replace unusable marks with fabricated prices.

    Cash is extended from the latest complete account to the observation using
    its retained rate policy. No intervening account event may be omitted by
    the caller. Held shorts need retained conditional loan evidence and an exact
    charged account boundary; loan/collateral cash is never projected as unrestricted cash.
    """
    timestamp, state_at = utc_timestamp(timestamp), utc_timestamp(state_at)
    if state_at > timestamp:
        raise ValueError("Account snapshot is after the requested observation")
    reasons = []
    has_shorts = any(position.qty < 0 for position in state.positions.values())
    if has_shorts and not conditional_short_evidence:
        reasons.append("short_economics_not_qualified")
    if has_shorts and state_at != timestamp:
        reasons.append("short_cash_boundary_missing")
    if not math.isfinite(state.cash_balance) or any(not math.isfinite(p.qty) for p in state.positions.values()):
        raise ValueError("Daily account requires finite cash and positions")
    cash = state.cash_balance if has_shorts else calculate_cash_accrual(
        financing, start=state_at, end=timestamp, cash_balance=state.cash_balance).cash_after
    marks = {}
    for symbol, position in sorted(state.positions.items()):
        if position.qty == 0:
            continue
        candidates = [bar for bar in bars.get(symbol, ()) if bar_available_at(bar) <= timestamp]
        bar = max(candidates, key=bar_available_at) if candidates else None
        reason = None
        if bar is None:
            reason = "missing_mark"
        elif timestamp - bar_available_at(bar) > policy.max_mark_age:
            reason = "stale_mark"
        elif bar.volume <= 0 or (bar.trade_count is not None and bar.trade_count <= 0):
            reason = "zero_activity_mark"
        elif symbol in action_times and bar.timing.interval_start < action_times[symbol]:
            reason = "pre_action_mark"
        if reason:
            reasons.append(reason + ":" + symbol)
        else:
            marks[symbol] = {"price": bar.close, "available_at": bar_available_at(bar).isoformat(),
                             "age_seconds": (timestamp-bar_available_at(bar)).total_seconds(), "qty": position.qty}
    nav = None if reasons else math.fsum([cash, *(mark["qty"]*mark["price"] for mark in marks.values())])
    if nav is not None and not math.isfinite(nav):
        raise ValueError("Daily account valuation overflows the supported numeric range")
    return {"timestamp": timestamp.isoformat(), "account_asof": state_at.isoformat(), "cash": cash,
            "marks": marks, "nav": nav, "eligible": not reasons, "exclusions": reasons,
            "cash_accrual_since_snapshot": cash-state.cash_balance}


def add_net_return(observation: dict[str, object], *, prior_nav: float | None,
                   prior_at: datetime, initial_nav: float, kind: str) -> dict[str, object]:
    """Attach a simple return only across adjacent eligible account observations."""
    nav = observation["nav"]
    eligible = bool(observation["eligible"]) and prior_nav is not None and prior_nav > 0
    return {**observation, "return_kind": kind, "return_start": prior_at.isoformat(),
            "net_return": nav / prior_nav - 1 if eligible else None,
            "return_eligible": eligible,
            "return_exclusion": None if eligible else "unusable_current_or_previous_nav",
            "cumulative_net_return": nav / initial_nav - 1 if nav is not None else None}
