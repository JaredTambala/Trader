"""Chronological cash accrual between actual replay account changes."""

from datetime import datetime, timedelta, timezone

from trader.event_store import EventStore
from trader.portfolio import Portfolio
from trader.portfolio.financing import CashFinancingPolicy, persist_cash_accrual


class CashFinancingReplay:
    """Advance an explicitly financed account through decisions, fills and idle days."""

    def __init__(self, policy: CashFinancingPolicy, *, start: datetime, end: datetime) -> None:
        """Validate the complete replay interval before any account mutation."""
        policy.validate_window(start, end)
        self.policy = policy
        self._last_timestamp = start
        self._end = end

    def daily_boundaries(self) -> tuple[datetime, ...]:
        """Supply UTC daily observations even when no market decision occurs."""
        boundary = self._last_timestamp.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        result = []
        while boundary < self._end:
            result.append(boundary)
            boundary += timedelta(days=1)
        return tuple(result)

    def advance(self, timestamp: datetime, *, portfolio: Portfolio, store: EventStore, run_id: str) -> bool:
        """Accrue on the preceding cash balance before actions and due fills change it."""
        if timestamp == self._last_timestamp:
            return False
        applied = persist_cash_accrual(event_store=store, policy=self.policy, portfolio=portfolio,
                                      run_id=run_id, start=self._last_timestamp, end=timestamp)
        self._last_timestamp = timestamp
        return applied
