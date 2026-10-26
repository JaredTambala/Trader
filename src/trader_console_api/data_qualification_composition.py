"""Explicit local retained-calendar composition for the human qualification boundary."""

from trader.market_data.equity.sessions import ExchangeCalendar
from trader_research.infrastructure.market_data import load_exchange_calendar


def read_configured_calendar(path: str) -> ExchangeCalendar:
    """Read server-selected evidence; browser requests never supply filesystem paths."""
    return load_exchange_calendar(path)
