"""Exchange-session observation grids derived only from retained minute inputs."""

from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
from typing import Mapping, Sequence
from zoneinfo import ZoneInfo

from trader.market_data.equity.snapshots import EquitySnapshot


NEW_YORK = ZoneInfo("America/New_York")
MINUTE = timedelta(minutes=1)


@dataclass(frozen=True)
class ExchangeSession:
    """One exchange-local regular session, with explicit UTC boundaries."""

    session_date: date
    opens_at: datetime
    closes_at: datetime

    def __post_init__(self) -> None:
        """Reject ambiguous, reversed or non-minute calendar boundaries."""
        for name in ("opens_at", "closes_at"):
            value = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("Session boundaries must be timezone-aware")
            value = value.astimezone(timezone.utc)
            if value.second or value.microsecond or value.astimezone(NEW_YORK).date() != self.session_date:
                raise ValueError("Session boundaries must be exact minutes on their New York date")
            object.__setattr__(self, name, value)
        if self.opens_at >= self.closes_at:
            raise ValueError("Session open must precede close")

    @property
    def is_normal(self) -> bool:
        """Identify the declared 09:30–16:00 regular-session profile."""
        return (self.opens_at.astimezone(NEW_YORK).time() == time(9, 30)
                and self.closes_at.astimezone(NEW_YORK).time() == time(16))


@dataclass(frozen=True)
class ExchangeCalendar:
    """Complete provider calendar response for a declared inclusive date range.

    Absence means exchange closure only inside this explicitly covered range.
    The caller must supply a complete calendar response, including early closes.
    """

    source: str
    extracted_at: datetime
    start_date: date
    end_date: date
    sessions: tuple[ExchangeSession, ...]

    def __post_init__(self) -> None:
        """Freeze calendar ordering and validate the bounded provider evidence."""
        if not self.source.strip() or self.start_date > self.end_date:
            raise ValueError("Calendar requires source and a valid covered date range")
        if self.extracted_at.tzinfo is None or self.extracted_at.utcoffset() is None:
            raise ValueError("Calendar extraction time must be timezone-aware")
        sessions = tuple(sorted(self.sessions, key=lambda row: row.session_date))
        if len({row.session_date for row in sessions}) != len(sessions):
            raise ValueError("Calendar contains duplicate session dates")
        if any(not self.start_date <= row.session_date <= self.end_date for row in sessions):
            raise ValueError("Calendar session falls outside its covered dates")
        object.__setattr__(self, "sessions", sessions)
        object.__setattr__(self, "extracted_at", self.extracted_at.astimezone(timezone.utc))

    @classmethod
    def from_local_records(cls, records: Sequence[Mapping[str, str]], *, source: str,
                           extracted_at: datetime, start_date: date, end_date: date) -> "ExchangeCalendar":
        """Normalize explicit date/open/close records using New York DST rules."""
        sessions = []
        for record in records:
            day = date.fromisoformat(record["date"])
            sessions.append(ExchangeSession(
                day, datetime.combine(day, time.fromisoformat(record["open"]), NEW_YORK),
                datetime.combine(day, time.fromisoformat(record["close"]), NEW_YORK),
            ))
        return cls(source, extracted_at, start_date, end_date, tuple(sessions))

    def to_dict(self) -> dict[str, object]:
        """Return the complete calendar evidence, including local dates and UTC boundaries."""
        return json.loads(_json(asdict(self)))

    @property
    def calendar_id(self) -> str:
        """Bind coverage, source and session boundaries to a stable identity."""
        return "exchange-calendar-v1:" + hashlib.sha256(_json(self.to_dict()).encode()).hexdigest()


@dataclass(frozen=True)
class SessionObservation:
    """One scheduled interval; unavailable observations never fabricate OHLCV."""

    symbol: str
    session_date: date
    interval_start: datetime
    interval_end: datetime
    available_at: datetime
    normal_session: bool
    partial_interval: bool
    missing_minutes: tuple[datetime, ...]
    open: float | None
    high: float | None
    low: float | None
    close: float | None
    volume: float | None

    @property
    def complete(self) -> bool:
        """Report exact minute coverage, independent of partial-session-bin eligibility."""
        return not self.missing_minutes


@dataclass(frozen=True)
class SessionObservationGrid:
    """Derived observations pinned to the source capture and full calendar evidence."""

    snapshot_id: str
    calendar: ExchangeCalendar
    interval_minutes: int
    observations: tuple[SessionObservation, ...]

    def to_dict(self) -> dict[str, object]:
        """Return durable JSON-safe producer output with all exclusion evidence."""
        return {
            "schema_version": 1, "convention": "regular_session_aligned",
            "source_snapshot_id": self.snapshot_id, "calendar_id": self.calendar.calendar_id,
            "calendar": self.calendar.to_dict(), "interval_minutes": self.interval_minutes,
            "observations": [json.loads(_json(asdict(row))) for row in self.observations],
        }

    @property
    def grid_id(self) -> str:
        """Identify the actual derived values, exclusions and calendar semantics."""
        return session_grid_identity(self.to_dict())


def session_grid_identity(payload: Mapping[str, object]) -> str:
    """Recompute a derived grid identity from its complete persisted payload."""
    return "session-grid-v1:" + hashlib.sha256(_json(payload).encode()).hexdigest()


def build_session_observation_grid(snapshot: EquitySnapshot, calendar: ExchangeCalendar,
                                   *, interval_minutes: int = 60) -> SessionObservationGrid:
    """Aggregate exact minute bars within explicit sessions, marking partial/missing bins.

    Clock-hour aggregates cannot reconstruct session-hour OHLC and are rejected.
    Extended-hours observations are excluded, and intervals never cross sessions.
    Availability is the interval end, not the provider's interval-start label.
    """
    if snapshot.timeframe != "1Min":
        raise ValueError("Session grids require minute inputs; clock-hour aggregates cannot reconstruct them")
    if isinstance(interval_minutes, bool) or not isinstance(interval_minutes, int) or interval_minutes not in {1, 60}:
        raise ValueError("Session grid interval must be 1 or 60 minutes")
    offset = MINUTE if snapshot.source.timestamp_convention == "interval_end" else timedelta(0)
    indexed = {(row.symbol, row.ts-offset): row for row in snapshot.bars}
    if any(timestamp.second or timestamp.microsecond for _, timestamp in indexed):
        raise ValueError("Session grid inputs must use exact minute boundaries")
    source_start = (snapshot.start-offset).astimezone(NEW_YORK).date()
    source_end = (snapshot.end-offset).astimezone(NEW_YORK).date()
    if source_start < calendar.start_date or source_end > calendar.end_date:
        raise ValueError("Calendar does not cover all snapshot dates")
    observations = []
    duration = timedelta(minutes=interval_minutes)
    for session in calendar.sessions:
        if not source_start <= session.session_date <= source_end:
            continue
        for symbol, _ in snapshot.source.security_ids:
            start = session.opens_at
            while start < session.closes_at:
                end = min(start+duration, session.closes_at)
                expected = tuple(start+i*MINUTE for i in range(int((end-start)/MINUTE)))
                missing = tuple(ts for ts in expected if (symbol, ts) not in indexed)
                rows = [indexed[symbol, ts] for ts in expected if (symbol, ts) in indexed]
                values = ((rows[0].open, max(row.high for row in rows), min(row.low for row in rows),
                           rows[-1].close, sum(row.volume for row in rows)) if not missing
                          else (None, None, None, None, None))
                observations.append(SessionObservation(symbol, session.session_date, start, end, end,
                                    session.is_normal, end-start < duration, missing, *values))
                start = end
    return SessionObservationGrid(snapshot.snapshot_id, calendar, interval_minutes, tuple(observations))


def completed_price_at(grid: SessionObservationGrid, *, symbol: str, session_date: date,
                       local_clock: time) -> float:
    """Return the close available exactly at a local boundary, or explicitly block.

    An 11:30 boundary uses the interval ending at 11:30, never the close of the
    bar starting at 11:30. No stale previous observation is silently substituted.
    """
    boundary = datetime.combine(session_date, local_clock, NEW_YORK).astimezone(timezone.utc)
    matches = [row for row in grid.observations if row.symbol == symbol.strip().upper()
               and row.session_date == session_date and row.available_at == boundary]
    if len(matches) != 1 or not matches[0].complete or matches[0].close is None:
        raise ValueError(f"No complete observation at {symbol} {session_date} {local_clock}")
    return matches[0].close


def _json(value: object) -> str:
    def encode(item: object) -> str:
        if isinstance(item, (datetime, date)):
            return item.isoformat()
        raise TypeError(f"Unsupported session-grid value: {type(item).__name__}")
    return json.dumps(value, default=encode, sort_keys=True, separators=(",", ":"), allow_nan=False)
