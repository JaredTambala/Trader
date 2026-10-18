"""Economic oracle and performance verdict contracts.

Subject: The cross-checkout qualification oracle, not a trading implementation.
Level: Pure contract tests plus an explicitly guarded PostgreSQL smoke.
Collaborators: Immutable row fixtures; smoke launches the real campaign subprocess.
Guarantees: Changed fills, risk evidence, sequence and false completion fail;
insufficient or noisy timing evidence cannot pass the performance gate.
Non-goals: These unit cases do not establish a measured production speedup.
"""

from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tests.cross_package.qualification.hot_path_evidence import (
    assert_equivalent, fingerprint_rows, paired_report, result_economics)


def sample():
    """Supply a minimal fully reopened evidence record with ordered risk/fill facts."""
    return {"reopened": True, "failed_runs": 0, "input_digest": "fixed",
        "decisions": 2, "economics_sha256": "exact",
        "tables": {"fill_events": fingerprint_rows("fill_events", [
            {"client_order_id": "first", "fill_price": 10, "fill_qty": 2},
            {"client_order_id": "second", "fill_price": 11, "fill_qty": 1}]),
            "risk_decisions": fingerprint_rows("risk_decisions", [{"outcome": "approved"}])},
        "full_seconds": 10, "signal_phase_seconds": 5}


@pytest.mark.parametrize("mutation", ["fill", "risk", "sequence", "completion", "curve"])
def test_oracle_rejects_economic_or_durability_mutation(mutation):
    """Each independently changed economic or durability fact invalidates parity."""
    before = sample()
    after = deepcopy(before)
    if mutation == "completion":
        after["reopened"] = False
    elif mutation == "curve":
        after["economics_sha256"] = "different"
    elif mutation == "risk":
        after["tables"]["risk_decisions"] = fingerprint_rows("risk_decisions", [])
    else:
        rows = [{"client_order_id": "first", "fill_price": 10, "fill_qty": 2},
                {"client_order_id": "second", "fill_price": 11, "fill_qty": 1}]
        if mutation == "fill":
            rows[0]["fill_price"] = 10.00000000001
        else:
            rows.reverse()
        after["tables"]["fill_events"] = fingerprint_rows("fill_events", rows)
    with pytest.raises(AssertionError):
        assert_equivalent(before, after)


def test_wall_metadata_exclusion_retains_economic_timestamps():
    """Elapsed-time fixes may differ, while order/fill timestamps cannot be normalized away."""
    original = {"started_at": "wall", "finished_at": "wall", "duration_seconds": 1,
                "trades": [{"fill_ts": "historical"}], "equity_curve": [100, 101]}
    assert result_economics(original) == {"trades": [{"fill_ts": "historical"}], "equity_curve": [100, 101]}
    assert fingerprint_rows("order_events", [{"created_at": "a"}]) != fingerprint_rows(
        "order_events", [{"created_at": "b"}])
    assert fingerprint_rows("signal_events", [{"generated_at": "a", "bar_ts": "market"}]) == fingerprint_rows(
        "signal_events", [{"generated_at": "b", "bar_ts": "market"}])
    assert fingerprint_rows("signal_events", [{"bar_ts": "a"}]) != fingerprint_rows("signal_events", [{"bar_ts": "b"}])


def test_paired_budget_includes_drain_and_requires_repeatable_gain():
    """A faster compute phase cannot hide a slower completed run or an unmet phase budget."""
    before = [sample() for _ in range(5)]
    after = [dict(sample(), full_seconds=9, signal_phase_seconds=3) for _ in range(5)]
    assert paired_report(before, after, signal_phase=True)["status"] == "pass"
    for row in after:
        row["full_seconds"] = 11
    assert paired_report(before, after, signal_phase=True)["status"] == "fail"
    assert paired_report(before[:2], after[:2])["status"] == "inconclusive"
    after[0]["full_seconds"] = 5
    assert paired_report(before, after)["status"] == "inconclusive"


@pytest.mark.parametrize("elapsed", [0, -1, float("nan"), float("inf")])
def test_invalid_stopwatch_cannot_pass_a_budget(elapsed):
    """Missing or corrupt timings cannot be interpreted as an optimization."""
    before = [sample() for _ in range(5)]
    after = [dict(sample(), full_seconds=elapsed) for _ in range(5)]
    assert paired_report(before, after)["status"] == "inconclusive"


@pytest.mark.postgres
def test_postgres_campaign_reopens_identical_evidence(postgres_settings, tmp_path):
    """Two real producer runs must reopen exact economics in independent processes."""
    script = Path(__file__).with_name("hot_path_campaign.py")
    outputs = []
    for index in range(2):
        path = tmp_path / f"sample-{index}.json"
        completed = subprocess.run([sys.executable, str(script), "run", "--count", "20", "--output", str(path)],
            capture_output=True, text=True, env=os.environ.copy(), timeout=90)
        assert completed.returncode == 0, completed.stderr
        outputs.append(json.loads(path.read_text()))
    assert_equivalent(*outputs)
    assert outputs[0]["tables"]["fill_events"]["count"] == 2


def test_cycle_upserts_use_market_clock_and_preserve_all_fields():
    """Batching may relocate heap rows; the logical cycle sequence and economic fields remain exact."""
    from tests.cross_package.qualification.hot_path_evidence import evidence_order
    assert evidence_order("run_events", []) == ["decision_ts", "cycle_id"]
    assert evidence_order("order_events", ["order_event_id"]) == []
    assert evidence_order("portfolio_snapshots", ["snapshot_id"]) == []
    first = {"cycle_id": "a", "decision_ts": "2026-01-01", "status": "success"}
    second = {"cycle_id": "b", "decision_ts": "2026-01-02", "status": "success"}
    def order(row):
        return tuple(row[name] for name in evidence_order("run_events", []))
    baseline = fingerprint_rows("run_events", [first, second])
    assert baseline == fingerprint_rows("run_events", sorted([second, first], key=order))
    assert baseline != fingerprint_rows("run_events", [first, {**second, "status": "failed"}])
    assert baseline != fingerprint_rows("run_events", [first, {**second, "decision_ts": "2026-01-03"}])
