"""Explicit acceptance of retained extended-hours inputs without changing Data findings."""

from collections.abc import Mapping
from typing import Any

from ..data_qualification_contracts import DataQualificationRequest


def accepts_retained_extended_hours(request: DataQualificationRequest, quality: Mapping[str, Any]) -> bool:
    """Allow only acknowledged outside-session findings on otherwise complete equity data.

    The Data report stays unchanged. Missing regular minutes, duplicates, zero
    activity, unknown findings and explicit study eligibility remain blocking.
    """
    if not request.accept_extended_hours or not request.equity_snapshot_id or request.equity_policy is not None:
        return False
    coverage = quality.get("equity_session_coverage", quality)
    if not isinstance(coverage, Mapping) or coverage.get("coverage_basis") != "retained_regular_session_calendar":
        return False
    details = coverage.get("symbols_detail", ())
    if not details or {row.get("symbol") for row in details} != set(request.symbols):
        return False
    expected_warnings = []
    for row in details:
        if not row.get("expected_bar_count") or any(row.get(key, 0) for key in (
            "missing_bar_count", "duplicate_observations", "zero_activity_bars",
        )):
            return False
        outside = row.get("outside_session_observations", 0)
        if outside:
            expected_warnings.append(
                f"{row['symbol']}: {outside} observations outside retained regular sessions; these remain replay inputs."
            )
    return bool(expected_warnings) and sorted(quality.get("warnings", ())) == sorted(expected_warnings)
