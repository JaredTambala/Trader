"""Shared recorded-open selection for execution and offline executable labels."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import math
from typing import Literal, Mapping, Sequence

from trader.market_data.availability import utc_timestamp
from trader.signals import Bar


@dataclass(frozen=True)
class RecordedOpenPolicy:
    """Declare a bar-reference delay, without claiming venue executability.

    Attributes:
        convention: One complete minute, one intervening hour, or the separately
            labelled optimistic open at the decision boundary.
        delay_intervals: Positive count of the declared interval, or zero for
            optimistic execution. Higher counts provide delay sensitivity.
    """

    convention: Literal["full_minute_delay", "intervening_hour_delay", "optimistic_next_open"]
    delay_intervals: int = 1

    def __post_init__(self) -> None:
        """Reject ambiguous delay labels and invalid interval counts."""
        if self.convention not in {"full_minute_delay", "intervening_hour_delay", "optimistic_next_open"}:
            raise ValueError("Unknown recorded-open convention")
        if type(self.delay_intervals) is not int:
            raise ValueError("Recorded-open delay must be an integer interval count")
        if self.convention == "optimistic_next_open":
            if self.delay_intervals != 0:
                raise ValueError("Optimistic next-open requires explicit zero delay intervals")
        elif self.delay_intervals < 1:
            raise ValueError("Conservative recorded-open execution requires a full intervening interval")

    def target_at(self, decision_at: datetime) -> datetime:
        """Return the exact required open boundary; never advance across missing bars."""
        seconds = 3600 if self.convention == "intervening_hour_delay" else 60
        return utc_timestamp(decision_at) + timedelta(seconds=seconds * self.delay_intervals)

    def to_dict(self) -> dict[str, object]:
        """Retain the execution convention in comparison and label identity."""
        return {"convention": self.convention, "delay_intervals": self.delay_intervals,
                "missing_open": "reject", "zero_activity": "reject", "reference": "recorded_open"}


@dataclass(frozen=True)
class RecordedOpenReference:
    """Selected raw open or exclusion, with the activity evidence availability clock.

    Eligibility uses completed-bar activity as a retrospective proxy. The open
    timestamp is the fill reference; eligibility_available_at is when that
    qualifying bar is complete, and gates offline outcome maturity.
    """

    timestamp: datetime
    price: float | None
    reason: str | None
    eligibility_available_at: datetime | None


class RecordedOpenIndex:
    """Index immutable price observations for both replay fills and future labels.

    Only the exact target interval's open is eligible. No close, previous price,
    interpolation, or next available observation can substitute for a missing
    open. Volume/trade counts qualify the bar as a research execution proxy;
    they do not assert an observed quote or liquidity at its opening instant.
    """

    def __init__(self, bars_by_symbol: Mapping[str, Sequence[Bar]]) -> None:
        """Reject missing timing and ambiguous duplicate open references."""
        self._bars: dict[tuple[str, datetime], Bar] = {}
        for symbol, bars in bars_by_symbol.items():
            for bar in bars:
                if bar.timing is None:
                    raise ValueError("Recorded opens require explicit interval timing")
                key = (symbol, bar.timing.interval_start)
                if key in self._bars:
                    raise ValueError("Duplicate recorded open reference")
                self._bars[key] = bar

    def select(self, *, symbol: str, decision_at: datetime,
               policy: RecordedOpenPolicy) -> RecordedOpenReference:
        """Select a policy-matched open for a simulator or offline response label."""
        return self.at(symbol=symbol, timestamp=policy.target_at(decision_at))

    def at(self, *, symbol: str, timestamp: datetime) -> RecordedOpenReference:
        """Select an exact predeclared boundary, also used for scheduled exits."""
        timestamp = utc_timestamp(timestamp)
        bar = self._bars.get((symbol, timestamp))
        if bar is None:
            return RecordedOpenReference(timestamp, None, "missing_exact_recorded_open", None)
        if not math.isfinite(bar.open) or bar.open <= 0:
            return RecordedOpenReference(timestamp, None, "invalid_recorded_open", bar.timing.available_at)
        if not math.isfinite(bar.volume) or bar.volume <= 0 or (
                bar.trade_count is not None and (not math.isfinite(bar.trade_count) or bar.trade_count <= 0)):
            return RecordedOpenReference(timestamp, None, "zero_or_unknown_activity", bar.timing.available_at)
        return RecordedOpenReference(timestamp, float(bar.open), None, bar.timing.available_at)
