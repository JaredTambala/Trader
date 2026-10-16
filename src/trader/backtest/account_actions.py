"""Preflight and ordered application of corporate actions during raw-price replay."""

from datetime import datetime
from typing import Mapping, Sequence

from trader.event_store import EventStore
from trader.market_data.availability import bar_available_at
from trader.market_data.equity.corporate_actions import EquityCorporateAction
from trader.portfolio import EquityAccountActions, Portfolio, persist_equity_account_action
from trader.signals import Bar


class AccountActionReplay:
    """Apply declared actions before the first subsequent strategy decision.

    Actions are recorded at their effective times, including overnight events.
    Decisions using pre-action price intervals are excluded until a completed
    post-action raw observation exists. This prevents a split-adjusted holding
    from trading against an unadjusted pre-split close.
    """

    def __init__(self, policy: EquityAccountActions, *, start: datetime, end: datetime,
                 bars_by_symbol: Mapping[str, Sequence[Bar]]) -> None:
        """Validate complete coverage and post-action valuation evidence before writes."""
        self.policy = policy
        symbols = dict(policy.security_symbols)
        self.actions = tuple(action for action in policy.in_window(start, end)
                             if symbols[action.security_id] in bars_by_symbol)
        self._index = 0
        self._unpriced_windows = []
        for action in self.actions:
            symbol = symbols[action.security_id]
            bars = bars_by_symbol[symbol]
            if any(bar.timing.interval_start < action.effective_at < bar.timing.interval_end for bar in bars):
                raise ValueError("Corporate actions inside a price interval require finer raw bars")
            post_action = [bar_available_at(bar) for bar in bars
                           if bar.timing.interval_start >= action.effective_at and bar_available_at(bar) <= end]
            if not post_action:
                raise ValueError("Corporate actions require a completed post-effective raw price within the replay")
            self._unpriced_windows.append((action.effective_at, min(post_action)))

    def valuation_eligible(self, timestamp: datetime) -> bool:
        """Whether post-action share units have a completed matching raw-price mark."""
        return not any(start <= timestamp < end for start, end in self._unpriced_windows)

    def eligible_schedule(self, schedule: Mapping[datetime, Sequence[str]],
                          bars_by_symbol: Mapping[str, Sequence[Bar]]) -> dict[datetime, list[str]]:
        """Exclude stale pre-action decision references without synthesizing prices."""
        mapping = dict(self.policy.security_symbols)
        intervals = {(symbol, bar_available_at(bar)): bar.timing.interval_start
                     for symbol, bars in bars_by_symbol.items() for bar in bars}
        result = {}
        for timestamp, symbols in schedule.items():
            if any(start <= timestamp < end for start, end in self._unpriced_windows):
                continue
            eligible = [symbol for symbol in symbols if not any(
                mapping[action.security_id] == symbol
                and intervals[(symbol, timestamp)] < action.effective_at <= timestamp
                for action in self.actions)]
            if eligible:
                result[timestamp] = eligible
        return result

    def apply_through(self, timestamp: datetime, *, event_store: EventStore,
                      portfolio: Portfolio, run_id: str) -> tuple[EquityCorporateAction, ...]:
        """Persist each due action once, preserving split-before-distribution ordering."""
        applied = []
        while self._index < len(self.actions) and self.actions[self._index].effective_at <= timestamp:
            action = self.actions[self._index]
            persist_equity_account_action(event_store=event_store, portfolio=portfolio,
                                          policy=self.policy, action=action, run_id=run_id)
            applied.append(action)
            self._index += 1
        return tuple(applied)
