"""Local evidence-file readers for human-authored market-data research."""

from datetime import date, datetime
import json
from pathlib import Path

from trader.market_data.equity.sessions import ExchangeCalendar, ExchangeSession


def load_exchange_calendar(path: str | Path) -> ExchangeCalendar:
    """Rehydrate a retained calendar without guessing exchange sessions.

    Args:
        path: Explicit JSON file containing the output of ExchangeCalendar.to_dict.

    Returns:
        Core calendar with source, extraction time, coverage and session clocks.

    Raises:
        OSError: The file cannot be read.
        ValueError: JSON, dates or core calendar invariants are invalid.
        KeyError: A required calendar field is absent.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return ExchangeCalendar(
        source=data["source"], extracted_at=datetime.fromisoformat(data["extracted_at"]),
        start_date=date.fromisoformat(data["start_date"]),
        end_date=date.fromisoformat(data["end_date"]),
        sessions=tuple(ExchangeSession(
            date.fromisoformat(row["session_date"]), datetime.fromisoformat(row["opens_at"]),
            datetime.fromisoformat(row["closes_at"]),
        ) for row in data["sessions"]),
    )
