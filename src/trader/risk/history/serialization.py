"""Closed plain-data projection of risk history for isolated manager transport."""

from dataclasses import asdict
from datetime import datetime, timedelta
from math import isfinite
from typing import Mapping

from .models import HistoryRequirement, OrderHistoryUpdate, RiskHistoryView


def requirement_payload(requirement: HistoryRequirement) -> dict[str, object]:
    """Encode one manager declaration without executable objects."""
    return {"count": requirement.count, "horizon_seconds": requirement.horizon.total_seconds(),
            "strategy_id": requirement.strategy_id,
            "required_since": requirement.required_since.isoformat() if requirement.required_since else None}


def requirement_from_payload(value: Mapping[str, object]) -> HistoryRequirement:
    """Validate a worker declaration before the host allocates history capacity."""
    if set(value) != {"count", "horizon_seconds", "strategy_id", "required_since"}:
        raise ValueError("Invalid risk history declaration fields")
    seconds = value["horizon_seconds"]
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not isfinite(seconds) or seconds < 0:
        raise ValueError("Invalid risk history horizon")
    return HistoryRequirement(count=value["count"], horizon=timedelta(seconds=seconds),
                              strategy_id=value["strategy_id"],
                              required_since=datetime.fromisoformat(value["required_since"]) if value["required_since"] else None)


def history_payload(view: RiskHistoryView | None) -> dict[str, object] | None:
    """Serialize only the already-selected immutable manager view."""
    if view is None:
        return None
    return {"account_id": view.account_id, "run_id": view.run_id,
            "decision_ts": view.decision_ts.isoformat(), "coverage_start": view.coverage_start.isoformat(),
            "version": view.version,
            "active": [{**asdict(row), "occurred_at": row.occurred_at.isoformat()} for row in view.active],
            "terminal": [{**asdict(row), "occurred_at": row.occurred_at.isoformat()} for row in view.terminal],
            "requirements": [requirement_payload(requirement) for requirement in view.requirements]}


def history_from_payload(value: Mapping[str, object] | None) -> RiskHistoryView | None:
    """Rebuild validated immutable facts, refusing unknown fields and future records."""
    if value is None:
        return None
    if set(value) != {"account_id", "run_id", "decision_ts", "coverage_start", "version", "active", "terminal", "requirements"}:
        raise ValueError("Invalid risk history view fields")
    def rows(key: str) -> tuple[OrderHistoryUpdate, ...]:
        return tuple(OrderHistoryUpdate(**{**row, "occurred_at": datetime.fromisoformat(row["occurred_at"])}) for row in value[key])
    return RiskHistoryView(account_id=value["account_id"], run_id=value["run_id"],
                           decision_ts=datetime.fromisoformat(value["decision_ts"]),
                           coverage_start=datetime.fromisoformat(value["coverage_start"]), version=value["version"],
                           active=rows("active"), terminal=rows("terminal"),
                           requirements=tuple(requirement_from_payload(row) for row in value["requirements"]))
