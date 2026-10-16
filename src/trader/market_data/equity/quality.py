"""Explicit equity observation exclusions and decision-time data readiness."""

from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, time, timedelta, timezone
import hashlib
import json
import math
from typing import Sequence

from trader.market_data.queries.domain import BarRecord
from trader.market_data.equity.sessions import ExchangeCalendar, MINUTE, NEW_YORK
from trader.market_data.equity.snapshots import EquitySnapshotSource


@dataclass(frozen=True)
class EquityQualityPolicy:
    """Declared sample and decision-window requirements, never inferred from results."""

    decision_clock: time = time(11, 30)
    history_minutes: int = 60
    maximum_age_seconds: int = 60
    normal_sessions_only: bool = True
    require_positive_volume: bool = True

    def __post_init__(self) -> None:
        """Reject ambiguous clocks or invalid window/age limits."""
        if self.decision_clock.tzinfo is not None or self.decision_clock.second or self.decision_clock.microsecond:
            raise ValueError("Decision clock must be an exact naive New York minute")
        if isinstance(self.history_minutes, bool) or not isinstance(self.history_minutes, int) or self.history_minutes < 1:
            raise ValueError("Decision history must be a positive integer number of minutes")
        if (isinstance(self.maximum_age_seconds, bool) or not isinstance(self.maximum_age_seconds, int)
                or self.maximum_age_seconds < 0):
            raise ValueError("Maximum observation age must be nonnegative integer seconds")
        if not isinstance(self.normal_sessions_only, bool) or not isinstance(self.require_positive_volume, bool):
            raise ValueError("Eligibility switches must be explicit booleans")


def assess_equity_observations(*, rows: Sequence[BarRecord], source: EquitySnapshotSource,
                               calendar: ExchangeCalendar, policy: EquityQualityPolicy) -> dict[str, object]:
    """Report raw candidate defects before retention and bounded decision-data eligibility.

    Whole-session eligibility is retrospective sample evidence. Decision readiness
    inspects only completed observations in its declared trailing window. Neither
    value is order authorization or a guarantee of a subsequent executable fill.
    """
    symbols = {symbol for symbol, _ in source.security_ids}
    offset = MINUTE if source.timestamp_convention == "interval_end" else timedelta(0)
    indexed: dict[tuple[str, datetime], list[BarRecord]] = defaultdict(list)
    unscoped = []
    input_rows = []
    for index, row in enumerate(rows):
        payload = _safe(asdict(row))
        input_rows.append(payload)
        if row.ts.tzinfo is None or row.ts.utcoffset() is None:
            unscoped.append({"row": index, "reason": "ambiguous_timestamp", "observation": payload})
            continue
        timestamp = row.ts.astimezone(timezone.utc)-offset
        symbol = row.symbol.strip().upper()
        if (symbol not in symbols or row.timeframe != "1Min" or timestamp.second or timestamp.microsecond
                or not calendar.start_date <= timestamp.astimezone(NEW_YORK).date() <= calendar.end_date):
            unscoped.append({"row": index, "reason": "outside_declared_scope", "observation": payload})
            continue
        indexed[symbol, timestamp].append(row)
    session_results = []
    included = set()
    for session in calendar.sessions:
        expected = tuple(session.opens_at+i*MINUTE for i in range(int((session.closes_at-session.opens_at)/MINUTE)))
        boundary = datetime.combine(session.session_date, policy.decision_clock, NEW_YORK).astimezone(timezone.utc)
        for symbol in sorted(symbols):
            findings = []
            issues: dict[datetime, set[str]] = {}
            for timestamp in expected:
                key = symbol, timestamp
                included.add(key)
                observed = indexed.get(key, [])
                reasons = set()
                if not observed:
                    reasons.add("missing")
                else:
                    if len(observed) > 1:
                        reasons.add("duplicate")
                        values = {_canonical(_safe(asdict(row))) for row in observed}
                        if len(values) > 1:
                            reasons.add("conflicting")
                    for row in observed:
                        reasons.update(_row_issues(row, source))
                issues[timestamp] = reasons
                if reasons:
                    findings.append({"interval_start": timestamp.isoformat(), "reasons": sorted(reasons),
                                     "observations": [_safe(asdict(row)) for row in observed]})
            session_reasons = _blocking_reasons(issues.values(), policy)
            if policy.normal_sessions_only and not session.is_normal:
                session_reasons.add("normal_session_required")
            required = tuple(boundary-i*MINUTE for i in range(policy.history_minutes, 0, -1))
            decision_reasons = _blocking_reasons((issues.get(ts, {"outside_session"}) for ts in required), policy)
            if not session.opens_at < boundary <= session.closes_at:
                decision_reasons.add("outside_session")
            if policy.normal_sessions_only and not session.is_normal:
                decision_reasons.add("normal_session_required")
            valid_completed = [ts+MINUTE for ts in expected if ts+MINUTE <= boundary
                               and not _blocking_reasons((issues[ts],), policy)]
            latest = max(valid_completed) if valid_completed else None
            age = (boundary-latest).total_seconds() if latest is not None else None
            if age is None or age > policy.maximum_age_seconds:
                decision_reasons.add("stale")
            counts = {name: sum(name in reasons for reasons in issues.values()) for name in (
                "missing", "duplicate", "conflicting", "invalid_price_ohlc", "invalid_volume",
                "zero_volume", "source_mismatch", "invalid_auxiliary",
            )}
            session_results.append({
                "symbol": symbol, "session_date": session.session_date.isoformat(),
                "normal_session": session.is_normal, "expected_minutes": len(expected),
                "observed_minutes": sum(bool(indexed.get((symbol, ts))) for ts in expected),
                "counts": counts, "findings": findings,
                "research_sample_eligible": not session_reasons and not unscoped,
                "research_exclusions": sorted(session_reasons | ({"unscoped_input"} if unscoped else set())),
                "decision": {"at": boundary.isoformat(), "required_history_minutes": policy.history_minutes,
                             "latest_valid_completed_at": latest.isoformat() if latest else None,
                             "age_seconds": age, "new_trade_data_eligible": not decision_reasons,
                             "exclusions": sorted(decision_reasons)},
            })
    outside_session = [{"symbol": symbol, "interval_start": timestamp.isoformat(), "row_count": len(values)}
                       for (symbol, timestamp), values in indexed.items() if (symbol, timestamp) not in included]
    scope = {"source": source.to_dict(), "calendar_id": calendar.calendar_id,
             "policy": _safe(asdict(policy)), "rows": sorted(input_rows, key=_canonical)}
    return {
        "schema_version": 1, "input_id": "equity-quality-input-v1:"+hashlib.sha256(_canonical(scope).encode()).hexdigest(),
        "source": source.to_dict(), "calendar": calendar.to_dict(), "calendar_id": calendar.calendar_id,
        "policy": _safe(asdict(policy)), "sessions": session_results,
        "unscoped_findings": unscoped, "outside_session_observations": outside_session,
        "scope": "candidate_observations_before_strict_retention",
        "decision_semantics": "completed_observation_data_readiness_not_order_or_fill_authority",
    }


def _row_issues(row: BarRecord, source: EquitySnapshotSource) -> set[str]:
    issues = set()
    if row.source != source.provider:
        issues.add("source_mismatch")
    try:
        opening, high, low, close = (float(v) for v in (row.open, row.high, row.low, row.close))
        if (any(not math.isfinite(v) or v <= 0 for v in (opening, high, low, close))
                or low > min(opening, close) or high < max(opening, close) or low > high):
            issues.add("invalid_price_ohlc")
    except (TypeError, ValueError):
        issues.add("invalid_price_ohlc")
    try:
        volume = float(row.volume)
        if not math.isfinite(volume) or volume < 0:
            issues.add("invalid_volume")
        elif volume == 0:
            issues.add("zero_volume")
    except (TypeError, ValueError):
        issues.add("invalid_volume")
    for value in (row.vwap, row.trade_count):
        if value is not None:
            try:
                if not math.isfinite(float(value)) or float(value) < 0:
                    issues.add("invalid_auxiliary")
            except (TypeError, ValueError):
                issues.add("invalid_auxiliary")
    return issues


def _blocking_reasons(groups, policy: EquityQualityPolicy) -> set[str]:
    reasons = set().union(*groups)
    if not policy.require_positive_volume:
        reasons.discard("zero_volume")
    return reasons


def _safe(value: object) -> object:
    if isinstance(value, dict):
        return {key: _safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe(item) for item in value]
    if isinstance(value, (datetime, time)):
        return value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        return {"invalid_numeric": str(value)}
    return value


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
