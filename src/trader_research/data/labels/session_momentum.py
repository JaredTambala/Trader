"""Session-momentum predictors and distinct paper/executable outcomes.

All statistical prices are completed minute observations on the retained regular
session calendar. Raw recorded opens belong only to the executable outcome.
"""

from bisect import bisect_right
from dataclasses import replace
from datetime import date, datetime, time, timezone
import math
from typing import Any, cast

from trader.backtest.execution.policy import RecordedOpenPolicy
from trader.market_data.equity.corporate_actions import CorporateActionEvidence, build_total_return_series
from trader.market_data.equity.sessions import ExchangeCalendar, ExchangeSession, NEW_YORK, build_session_observation_grid
from trader.market_data.equity.snapshots import EquitySnapshot
from trader_research.foundation import ExecutableLabelRequest

from .derivation import build_executable_label_series


def build_session_momentum_labels(*, snapshot: EquitySnapshot, calendar: ExchangeCalendar,
                                 actions: CorporateActionEvidence) -> dict[str, object]:
    """Derive normal-session E1 variables and separately timed executable labels.

    The statistical convention is the existing forward total-return index with
    reinvestment at each completed minute. A missing minute inside an individual
    return window excludes that variable, rather than silently bridging a gap.
    The previous close is the immediately preceding declared exchange session,
    including an early close; it never skips a missing session price.

    Args:
        snapshot: Retained raw one-minute capture, including prior-session warmup.
        calendar: Explicit complete exchange calendar covering the capture.
        actions: Complete effective-time action evidence with historical knowledge.

    Returns:
        JSON-safe predictors, outcomes, reference clocks and exclusion evidence.
        Executable returns are gross hypothetical one-share outcomes, not P&L.

    Raises:
        ValueError: Source, calendar or corporate-action evidence is unusable.
    """
    grid = build_session_observation_grid(snapshot, calendar, interval_minutes=1)
    complete = tuple(row for row in grid.observations if row.complete and row.close is not None)
    returns = build_total_return_series(snapshot=snapshot, grid=replace(grid, observations=complete), actions=actions)
    return_rows = cast(list[dict[str, Any]], returns["observations"])
    levels = {(str(r["symbol"]), str(r["available_at"])): float(r["total_return_index"]) for r in return_rows}
    missing = {symbol: sorted(r.available_at for r in grid.observations
                             if r.symbol == symbol and not r.complete)
               for symbol, _ in snapshot.source.security_ids}
    requests = []
    for session in calendar.sessions:
        for _, security_id in snapshot.source.security_ids:
            requests.append(ExecutableLabelRequest(
                f"{security_id}:{session.session_date}", security_id,
                _clock(session.session_date, time(15, 30)), _clock(session.session_date, time(15, 59))))
    executable = build_executable_label_series(snapshot=snapshot, calendar=calendar, actions=actions,
        requests=requests, execution_policy=RecordedOpenPolicy("full_minute_delay", 1), normal_sessions_only=True)
    outcomes = {r["label_key"]: r for r in cast(list[dict[str, Any]], executable["observations"])}
    observations = []
    previous: ExchangeSession | None = None
    for session in calendar.sessions:
        morning = _clock(session.session_date, time(10))
        decision = _clock(session.session_date, time(15, 30))
        prior = previous.closes_at if previous else None
        for symbol, security_id in snapshot.source.security_ids:
            exclusions: list[str] = []
            variables = {}
            for name, start, end in (("x", prior, morning), ("z", prior, decision),
                                     ("y", decision, session.closes_at)):
                variable = _variable(symbol, start, end, session.is_normal, levels, missing[symbol])
                variables[name] = variable
                exclusions.extend(f"{name}:{reason}" for reason in variable["exclusions"])
            observations.append({"session_date": session.session_date.isoformat(), "symbol": symbol,
                "security_id": security_id, "normal_session": session.is_normal,
                "association_eligible": not exclusions, "association_exclusions": exclusions,
                "variables": variables, "executable": outcomes[f"{security_id}:{session.session_date}"]})
        previous = session
    return {"schema_version": 1, "label_kind": "session_momentum_association_and_execution",
            "source_snapshot_id": snapshot.snapshot_id, "source_grid_id": grid.grid_id,
            "calendar": calendar.to_dict(), "calendar_id": calendar.calendar_id,
            "action_evidence": actions.to_dict(), "action_evidence_id": actions.evidence_id,
            "statistical_convention": returns["convention"], "statistical_interval_minutes": 1,
            "knowledge_mode": "point_in_time", "execution_policy": executable["execution_policy"],
            "costs_and_financing": executable["costs_and_financing"],
            "observations": observations}


def _variable(symbol: str, start: datetime | None, end: datetime, normal: bool,
              levels: dict[tuple[str, str], float], missing: list[datetime]) -> dict[str, Any]:
    reasons = []
    if not normal:
        reasons.append("not_normal_session")
    if start is None:
        reasons.append("previous_session_unavailable")
    elif normal:
        for label, stamp in (("start", start), ("end", end)):
            if (symbol, stamp.isoformat()) not in levels:
                reasons.append(f"{label}:missing_completed_reference")
        if bisect_right(missing, end) > bisect_right(missing, start):
            reasons.append("missing_minute_in_return_window")
    value = None
    if start is not None and not reasons:
        ratio = levels[(symbol, end.isoformat())] / levels[(symbol, start.isoformat())]
        if ratio <= 0 or not math.isfinite(ratio):
            raise ValueError("Session momentum requires positive finite total-return prices")
        value = math.log(ratio)
    return {"log_return": value, "start_at": start.isoformat() if start else None,
            "available_at": end.isoformat(), "exclusions": reasons}


def _clock(day: date, local_clock: time) -> datetime:
    return datetime.combine(day, local_clock, NEW_YORK).astimezone(timezone.utc)
