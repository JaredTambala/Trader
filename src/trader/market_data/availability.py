"""Normalize source-labelled intervals before exposing completed replay inputs."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Protocol

from trader.signals import Bar, BarTiming
from trader.timeframes import normalize_timeframe


def fixed_bar_duration(timeframe: str) -> timedelta:
    """Return an unambiguous fixed duration; reject calendar-dependent intervals.

    Daily bars are conservatively treated as full 24-hour source intervals.
    Exchange-session daily/weekly/monthly observations need explicit BarTiming.
    """
    normalized = normalize_timeframe(timeframe)
    for suffix, seconds in (("Min", 60), ("Hour", 3600), ("Day", 86400)):
        if normalized.endswith(suffix):
            return timedelta(seconds=int(normalized.removesuffix(suffix)) * seconds)
    raise ValueError("Calendar-dependent bars require explicit interval and availability timing")


def completed_bar(bar: Bar, timeframe: str, *, convention: str = "interval_start") -> Bar:
    """Retain the source label and attach validated completion/availability clocks.

    Explicit timing takes precedence over fixed-duration inference. Provider
    reception delay can be represented by available_at later than interval_end.
    """
    if bar.timing is not None:
        return bar
    timestamp = utc_timestamp(bar.ts)
    duration = fixed_bar_duration(timeframe)
    if convention == "interval_start":
        start, end = timestamp, timestamp + duration
    elif convention == "interval_end":
        start, end = timestamp - duration, timestamp
    else:
        raise ValueError("Bar timestamp convention must be interval_start or interval_end")
    return replace(bar, timing=BarTiming(start, end, end))


def bar_available_at(bar: Bar) -> datetime:
    """Return validated replay availability, refusing unidentified intervals."""
    if bar.timing is None:
        raise ValueError("Replay bars require interval and availability timing")
    return bar.timing.available_at


def utc_timestamp(value: datetime) -> datetime:
    """Normalize existing naive-UTC or aware source timestamps to aware UTC."""
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class TimedMarketEvent(Protocol):
    """Fields needed to derive a market event's information clock."""

    ts: datetime
    timeframe: str
    timing: BarTiming | None


def event_available_at(event: TimedMarketEvent) -> datetime:
    """Resolve availability for interval-start stored/provider events."""
    if event.timing is not None:
        return event.timing.available_at
    return utc_timestamp(event.ts) + fixed_bar_duration(event.timeframe)
