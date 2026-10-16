"""Separate raw execution observations from action-aware statistical returns."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import math

from trader.market_data.equity.sessions import SessionObservationGrid
from trader.market_data.equity.snapshots import EquitySnapshot


@dataclass(frozen=True)
class EquityCorporateAction:
    """An effective split or cash dividend, with separately observed knowledge time.

    Split value is new shares per old share. Dividend value is cash per share
    after any split effective at the same instant. Other action types remain
    explicit records but are blocked by the return producer.
    """

    action_id: str
    security_id: str
    kind: str
    effective_at: datetime
    value: float
    known_at: datetime | None
    currency: str = "USD"

    def __post_init__(self) -> None:
        """Validate action identity, numeric amount and explicit knowledge timestamps."""
        if not self.action_id.strip() or not self.security_id.strip() or not self.kind.strip():
            raise ValueError("Corporate action identity, security and kind are required")
        object.__setattr__(self, "effective_at", _utc(self.effective_at))
        if self.known_at is not None:
            object.__setattr__(self, "known_at", _utc(self.known_at))
        value = float(self.value)
        if not math.isfinite(value) or value < 0 or (self.kind == "split" and value == 0):
            raise ValueError("Corporate action value must be finite and valid for its kind")
        object.__setattr__(self, "value", value)


@dataclass(frozen=True)
class CorporateActionEvidence:
    """Versioned effective-date coverage, distinct from endpoint pagination success.

    Complete coverage is an explicit evidence assertion for the named securities
    and effective-time window. A process-date-filtered response alone does not
    establish this assertion or historical knowledge availability.
    """

    source: str
    source_version: str
    extracted_at: datetime
    start: datetime
    end: datetime
    security_ids: tuple[str, ...]
    complete: bool
    actions: tuple[EquityCorporateAction, ...]

    def __post_init__(self) -> None:
        """Freeze validated action coverage and reject duplicate/ambiguous records."""
        if not self.source.strip() or not self.source_version.strip():
            raise ValueError("Corporate-action evidence requires source and source version")
        for name in ("extracted_at", "start", "end"):
            object.__setattr__(self, name, _utc(getattr(self, name)))
        if self.start > self.end or not isinstance(self.complete, bool):
            raise ValueError("Corporate-action evidence requires valid coverage and explicit completeness")
        identities = tuple(sorted(self.security_ids))
        if not identities or any(not isinstance(v, str) or not v.strip() for v in identities):
            raise ValueError("Corporate-action security identities are required")
        if len(set(identities)) != len(identities):
            raise ValueError("Corporate-action security identities must be unique")
        actions = tuple(sorted(self.actions, key=lambda a: (a.effective_at, a.kind != "split", a.action_id)))
        if len({a.action_id for a in actions}) != len(actions):
            raise ValueError("Duplicate corporate action IDs are not allowed")
        for action in actions:
            if action.security_id not in identities or not self.start <= action.effective_at <= self.end:
                raise ValueError("Corporate action falls outside declared evidence coverage")
            if action.known_at is not None and action.known_at > self.extracted_at:
                raise ValueError("Corporate action knowledge time follows evidence extraction")
        object.__setattr__(self, "security_ids", identities)
        object.__setattr__(self, "actions", actions)

    def to_dict(self) -> dict[str, object]:
        """Return complete source, coverage, action and knowledge evidence."""
        return json.loads(_json(asdict(self)))

    @property
    def evidence_id(self) -> str:
        """Identify source revisions and action corrections without rewriting history."""
        return "corporate-actions-v1:" + hashlib.sha256(_json(self.to_dict()).encode()).hexdigest()


def build_total_return_series(*, snapshot: EquitySnapshot, grid: SessionObservationGrid,
                              actions: CorporateActionEvidence, knowledge_mode: str = "point_in_time",
                              currency: str = "USD") -> dict[str, object]:
    """Produce raw closes and a forward total-return index under explicit action evidence.

    Each interval starts with one share. Splits change share count; dividends
    accrue cash at their effective time. At the next observation, terminal
    share value plus cash defines the interval return. The statistical index
    assumes reinvestment at that observation, starting at 100. It is not a
    payable-date cash ledger and must never supply execution fill prices.
    """
    if snapshot.source.adjustment != "raw":
        raise ValueError("Total-return construction requires raw inputs to prevent double adjustment")
    if grid.snapshot_id != snapshot.snapshot_id:
        raise ValueError("Session grid does not identify the supplied raw capture")
    if knowledge_mode not in {"point_in_time", "retrospective"}:
        raise ValueError("Action knowledge mode must be point_in_time or retrospective")
    if not actions.complete:
        raise ValueError("Complete effective-date corporate-action coverage is required")
    securities = dict(snapshot.source.security_ids)
    if not set(securities.values()) <= set(actions.security_ids):
        raise ValueError("Corporate-action evidence does not cover the snapshot security identities")
    if not grid.observations or any(not row.complete or row.close is None for row in grid.observations):
        raise ValueError("Total-return input grid must contain complete observations")
    first = min(row.interval_start for row in grid.observations)
    last = max(row.available_at for row in grid.observations)
    if actions.start > first or actions.end < last:
        raise ValueError("Corporate-action evidence does not cover the observation window")
    relevant = [a for a in actions.actions if a.security_id in securities.values() and first <= a.effective_at <= last]
    if any(a.kind not in {"split", "cash_dividend"} for a in relevant):
        raise ValueError("Unsupported corporate action requires a specific economic treatment")
    if any(a.kind == "cash_dividend" and a.currency != currency for a in relevant):
        raise ValueError("Dividend currency differs from the declared observation currency")
    output = []
    for symbol, security_id in snapshot.source.security_ids:
        observations = sorted((r for r in grid.observations if r.symbol == symbol), key=lambda r: r.available_at)
        previous = None
        level = 100.0
        for row in observations:
            # The first observed close defines the base; earlier actions are
            # already reflected in that raw price and are not applied twice.
            applied = [a for a in relevant if a.security_id == security_id and previous is not None
                       and previous.available_at <= a.effective_at < row.available_at]
            if knowledge_mode == "point_in_time" and any(
                a.known_at is None or a.known_at > row.available_at for a in applied
            ):
                raise ValueError("Historical action knowledge is unavailable at the observation cutoff")
            shares, cash = 1.0, 0.0
            for action in applied:
                if action.kind == "split":
                    shares *= action.value
                else:
                    cash += shares*action.value
            interval_return = None
            if previous is not None:
                ratio = (shares*row.close+cash)/previous.close
                level *= ratio
                interval_return = ratio-1.0
                if not math.isfinite(level) or not math.isfinite(ratio):
                    raise ValueError("Corporate-action return is not finite")
            output.append({
                "symbol": symbol, "security_id": security_id, "available_at": row.available_at.isoformat(),
                "raw_close": row.close, "total_return_index": level, "interval_total_return": interval_return,
                "share_multiplier": shares, "cash_per_initial_share": cash,
                "applied_action_ids": [a.action_id for a in applied],
            })
            previous = row
    return {
        "schema_version": 1, "source_snapshot_id": snapshot.snapshot_id, "source_grid_id": grid.grid_id,
        "action_evidence_id": actions.evidence_id, "action_evidence": actions.to_dict(),
        "knowledge_mode": knowledge_mode, "currency": currency,
        "convention": "forward_total_return_reinvested_at_observation",
        "index_base": 100.0, "observations": output,
        "execution_price_source": "unmodified_raw_snapshot",
    }


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Corporate-action timestamps must be timezone-aware")
    return value.astimezone(timezone.utc)


def _json(value: object) -> str:
    return json.dumps(value, default=lambda v: v.isoformat(), sort_keys=True, separators=(",", ":"), allow_nan=False)
