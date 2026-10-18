"""Exact economic evidence and paired timing decisions for hot-path qualification.

This module deliberately has no trading implementation. It compares canonical
outputs and retains failures rather than regenerating expected results.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import hashlib
import json
import math
from statistics import median
from typing import Any


BASELINE = "0da86ec"
WORKLOADS = {"orders": 100_000, "managed": 10_000, "universe": 10_000, "signals": 10_000}
BUDGETS = {"signal_phase_improvement": .20, "end_to_end_regression": .05,
           "future_core_improvement": .25, "repetitions": 5}
# These fields describe wall time, not market time. Economic created_at values
# on orders, fills and snapshots are deliberately NOT removed.
VOLATILE = {"runs": {"finished_at"}, "run_events": {"started_at", "finished_at"},
            "risk_compositions": {"created_at"}, "signal_events": {"generated_at"}}
TABLES = ("runs", "run_events", "signal_events", "indicator_events", "order_events",
          "fill_events", "position_snapshots", "portfolio_snapshots", "risk_compositions",
          "risk_decisions", "rebalance_plans", "rebalance_executions", "account_action_events",
          "cash_accrual_events", "borrow_charge_events")


def json_value(value: Any) -> Any:
    """Encode supported database values without rounding financial numbers."""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"Unsupported evidence value: {type(value).__name__}")


def encoded(value: Any) -> bytes:
    """Return canonical bytes; exact float representations remain comparable."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=json_value).encode()


def result_economics(result: dict) -> dict:
    """Exclude only declared wall-clock result fields, retaining all other facts."""
    return {key: value for key, value in result.items()
            if key not in {"started_at", "finished_at", "duration_seconds"}}


def evidence_order(table: str, primary_columns: list[str]) -> list[str]:
    """Order lifecycle upserts by their logical clock, never mutable heap location.

    Append-only order/account journals retain physical append order because their
    random surrogate IDs do not encode sequence. All financial fields are hashed.
    """
    if table == "run_events":
        return ["decision_ts", "cycle_id"]
    if table in {"order_events", "portfolio_snapshots"}:
        return []
    return primary_columns


def fingerprint_rows(table: str, rows, identities: dict | None = None) -> dict:
    """Hash an ordered row stream without sorting away order-sequence changes."""
    digest = hashlib.sha256()
    count = 0
    identities = identities if identities is not None else {}
    for row in rows:
        document = {k: v for k, v in row.items() if k not in VOLATILE.get(table, set())}
        for field in ("order_event_id", "snapshot_id"):
            value = document.get(field)
            if value is not None:
                namespace = identities.setdefault(field, {})
                document[field] = namespace.setdefault(value, f"{field}:{len(namespace)}")
        digest.update(encoded(document) + b"\n")
        count += 1
    return {"count": count, "sha256": digest.hexdigest()}


def assert_equivalent(before: dict, after: dict) -> None:
    """Reject altered results, durable evidence or false completion explicitly."""
    for sample in (before, after):
        if not sample.get("reopened") or sample.get("failed_runs") != 0:
            raise AssertionError("Run did not complete and reopen successfully")
    assert_semantic_equivalence(before, after)


def assert_semantic_equivalence(before: dict, after: dict) -> None:
    """Compare exact values and ordered evidence without claiming database durability."""
    for field in ("input_digest", "decisions", "economics_sha256", "tables"):
        if before[field] != after[field]:
            raise AssertionError(f"Economic/evidence mismatch: {field}")
    if before.get("provenance", {}).get("intent_sha256") != after.get("provenance", {}).get("intent_sha256"):
        raise AssertionError("Managed researcher code, environment or admission evidence changed")


def paired_report(baseline: list[dict], candidate: list[dict], *, signal_phase=False) -> dict:
    """Report exact parity and frozen budgets, or inconclusive for short/noisy samples."""
    if len(baseline) != len(candidate) or len(baseline) < BUDGETS["repetitions"]:
        return {"status": "inconclusive", "reason": "five paired repetitions required"}
    fields = ("full_seconds", "signal_phase_seconds") if signal_phase else ("full_seconds",)
    if any(not math.isfinite(sample[field]) or sample[field] <= 0
           for sample in (*baseline, *candidate) for field in fields):
        return {"status": "inconclusive", "reason": "positive finite timings required"}
    for before, after in zip(baseline, candidate, strict=True):
        if signal_phase:
            assert_semantic_equivalence(before, after)
        else:
            assert_equivalent(before, after)
    old = median(x["full_seconds"] for x in baseline)
    new = median(x["full_seconds"] for x in candidate)
    ratios = [a["full_seconds"] / b["full_seconds"] for b, a in zip(baseline, candidate, strict=True)]
    phase_gain = None
    if signal_phase:
        phase_gain = 1 - median(x["signal_phase_seconds"] for x in candidate) / median(
            x["signal_phase_seconds"] for x in baseline)
    status = "pass" if new / old <= 1 + BUDGETS["end_to_end_regression"] else "fail"
    if signal_phase and phase_gain < BUDGETS["signal_phase_improvement"]:
        status = "fail"
    # A wide paired spread cannot establish a small regression budget.
    if max(ratios) - min(ratios) > .15:
        status = "inconclusive"
    return {"status": status, "economic_parity": "exact", "baseline_median_seconds": old,
            "candidate_median_seconds": new, "full_improvement": 1 - new / old,
            "signal_phase_improvement": phase_gain, "paired_ratios": ratios,
            "baseline_samples": baseline, "candidate_samples": candidate, "budgets": BUDGETS}
