"""Source-aware, immutable equity inputs for exact historical replay."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import cached_property
from datetime import datetime, timezone
import hashlib
import json
import math
from typing import Mapping, Sequence
from urllib.parse import urlsplit

from trader.signals import Bar
from trader.market_data.availability import completed_bar, bar_available_at, fixed_bar_duration
from trader.timeframes import normalize_timeframe

from trader.market_data.queries.domain import BarRecord


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Snapshot timestamps must be timezone-aware")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class EquitySnapshotSource:
    """Explicit provider facts; unknown feed or adjustment must not be inferred.

    Security IDs and their observation time describe the supplied mapping, not
    proof of historical universe membership or historical action availability.
    """

    provider: str
    endpoint: str
    feed: str
    adjustment: str
    timestamp_convention: str
    extracted_at: datetime
    security_ids: tuple[tuple[str, str], ...]
    identity_observed_at: datetime
    symbol_mapping_asof: str
    corporate_action_policy: str
    timezone: str = "UTC"

    def __post_init__(self) -> None:
        """Reject ambiguous source identity and detach caller-owned collections."""
        for name in ("provider", "feed", "adjustment", "symbol_mapping_asof", "corporate_action_policy"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Snapshot source {name} is required")
            object.__setattr__(self, name, value.strip())
        if not isinstance(self.endpoint, str):
            raise ValueError("Snapshot endpoint must be a string")
        url = urlsplit(self.endpoint)
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError("Snapshot endpoint must be an HTTPS URL without credentials or query parameters")
        if self.timestamp_convention not in {"interval_start", "interval_end"}:
            raise ValueError("Snapshot timestamp convention must identify interval_start or interval_end")
        if self.timezone != "UTC":
            raise ValueError("Snapshot bar storage timezone must be UTC")
        if any(not isinstance(s, str) or not isinstance(i, str) for s, i in self.security_ids):
            raise ValueError("Snapshot symbol/security identities must be strings")
        identities = tuple(sorted((s.strip().upper(), i.strip()) for s, i in self.security_ids))
        if not identities or any(not s or not i for s, i in identities):
            raise ValueError("Snapshot requires nonempty symbol/security identities")
        if len({s for s, _ in identities}) != len(identities) or len({i for _, i in identities}) != len(identities):
            raise ValueError("Snapshot security identities must be unique per symbol and security")
        if len(identities) > 64:
            raise ValueError("Snapshot supports at most 64 securities")
        object.__setattr__(self, "security_ids", identities)
        object.__setattr__(self, "extracted_at", _utc(self.extracted_at))
        object.__setattr__(self, "identity_observed_at", _utc(self.identity_observed_at))

    def to_dict(self) -> dict[str, object]:
        """Return JSON-safe provenance without credentials."""
        result = asdict(self)
        result["extracted_at"] = self.extracted_at.isoformat()
        result["identity_observed_at"] = self.identity_observed_at.isoformat()
        result["security_ids"] = [list(pair) for pair in self.security_ids]
        return result

    @classmethod
    def from_dict(cls, value: Mapping[str, object]) -> EquitySnapshotSource:
        """Validate persisted provenance with the same public constructor."""
        fields = dict(value)
        for key in ("extracted_at", "identity_observed_at"):
            fields[key] = datetime.fromisoformat(str(fields[key]))
        return cls(**fields)  # type: ignore[arg-type]


@dataclass(frozen=True)
class EquitySnapshot:
    """A declared source/window and the exact observations retained within it.

    Identity includes extraction and security-mapping observations. Repeating the
    identical capture is idempotent; a new extraction or correction is a new ID.
    Snapshot retention does not assert completeness or research eligibility.
    """

    source: EquitySnapshotSource
    timeframe: str
    start: datetime
    end: datetime
    bars: tuple[BarRecord, ...]

    def __post_init__(self) -> None:
        """Normalize, reject mixed/duplicate rows and enforce declared coverage."""
        if not isinstance(self.source, EquitySnapshotSource):
            raise ValueError("Snapshot requires explicit EquitySnapshotSource")
        start, end = _utc(self.start), _utc(self.end)
        timeframe = normalize_timeframe(self.timeframe)
        if start > end:
            raise ValueError("Snapshot end must be at or after start")
        symbols = {symbol for symbol, _ in self.source.security_ids}
        normalized = []
        seen = set()
        for row in self.bars:
            symbol, ts = row.symbol.strip().upper(), _utc(row.ts)
            if symbol not in symbols or normalize_timeframe(row.timeframe) != timeframe:
                raise ValueError("Snapshot bar symbol/timeframe is outside its declared scope")
            if not start <= ts <= end:
                raise ValueError("Snapshot bar timestamp is outside its declared window")
            if row.source != self.source.provider:
                raise ValueError("Snapshot contains a bar from a different provider")
            if (symbol, ts) in seen:
                raise ValueError("Snapshot contains duplicate symbol/timestamp observations")
            seen.add((symbol, ts))
            values = [float(v) for v in (row.open, row.high, row.low, row.close, row.volume)]
            if any(not math.isfinite(v) for v in values):
                raise ValueError("Snapshot OHLCV must be finite")
            if any(float(v) <= 0 for v in values[:4]) or float(row.volume) < 0:
                raise ValueError("Snapshot prices must be positive and volume nonnegative")
            opening, high, low, close, volume = values
            if low > min(opening, close) or high < max(opening, close) or low > high:
                raise ValueError("Snapshot contains inconsistent OHLC")
            for name in ("vwap", "trade_count"):
                value = getattr(row, name)
                if value is not None and (not math.isfinite(float(value)) or float(value) < 0):
                    raise ValueError(f"Snapshot {name} must be finite and nonnegative")
            normalized.append(BarRecord(symbol, timeframe, ts, *(float(v) for v in values),
                                        None if row.trade_count is None else float(row.trade_count),
                                        None if row.vwap is None else float(row.vwap), row.source))
        if not normalized:
            raise ValueError("Cannot retain an empty equity snapshot")
        object.__setattr__(self, "bars", tuple(sorted(normalized, key=lambda r: (r.symbol, r.ts))))
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)
        object.__setattr__(self, "timeframe", timeframe)

    @cached_property
    def snapshot_id(self) -> str:
        """Hash immutable source/values once per instance; fresh loads verify anew."""
        digest = hashlib.sha256(_json_bytes(self.metadata()))
        for row in self.bars:
            digest.update(_json_bytes(bar_payload(row)))
        return "equity-snapshot-v1:" + digest.hexdigest()

    def metadata(self) -> dict[str, object]:
        """Return the declared scope and source facts for durable storage."""
        return {"schema_version": 1, "asset_class": "stocks", "source": self.source.to_dict(),
                "timeframe": self.timeframe, "start": self.start.isoformat(), "end": self.end.isoformat()}

    def replay_bars(self, *, symbols: Sequence[str], timeframe: str, start: datetime,
                    end: datetime, lookback_bars: int = 0) -> dict[str, list[Bar]]:
        """Select replay and warmup only from this capture; never fall back to live tables."""
        start, end = _utc(start), _utc(end)
        available = {symbol for symbol, _ in self.source.security_ids}
        selected = tuple(symbol.strip().upper() for symbol in symbols)
        if not selected or len(set(selected)) != len(selected) or not set(selected) <= available:
            raise ValueError("Replay symbols must be a unique nonempty subset of the retained snapshot")
        completion_end = self.end
        if self.source.timestamp_convention == "interval_start":
            completion_end += fixed_bar_duration(self.timeframe)
        if normalize_timeframe(timeframe) != self.timeframe or not self.start <= start <= end <= completion_end:
            raise ValueError("Replay timeframe/window is outside the retained snapshot")
        if isinstance(lookback_bars, bool) or not isinstance(lookback_bars, int) or lookback_bars < 0:
            raise ValueError("Replay lookback must be a nonnegative integer")
        grouped: dict[str, list[Bar]] = {symbol: [] for symbol in selected}
        for row in self.bars:
            if row.symbol in grouped and row.ts <= end:
                grouped[row.symbol].append(completed_bar(
                    Bar(row.ts, row.open, row.high, row.low, row.close,
                        row.volume, row.vwap, row.trade_count),
                    self.timeframe, convention=self.source.timestamp_convention,
                ))
        for symbol, rows in grouped.items():
            prior = [row for row in rows if bar_available_at(row) < start]
            current = [row for row in rows if start <= bar_available_at(row) <= end]
            if not current:
                raise ValueError(f"Snapshot has no replay observations for {symbol}")
            grouped[symbol] = (prior[-lookback_bars:] if lookback_bars else []) + current
        return grouped


def bar_payload(row: BarRecord) -> dict[str, object]:
    """Serialize one normalized bar without changing numeric or timestamp identity."""
    payload = asdict(row)
    payload["ts"] = row.ts.isoformat()
    return payload


def _json_bytes(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
