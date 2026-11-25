"""Exercise the public command behind the first stock-signal review.

Subject: Offline, four-candidate research tutorial.
Level: Subprocess test of the documented Python entry point.
Collaborators: Real local knowledge reader, multiple-testing service and filesystem.
Guarantees: Synthetic data is labelled, correction is reproducible and conflicting evidence survives.
Non-goals: Estimating signal strength from historical prices or evaluating profitability.
"""

import json
from pathlib import Path
import subprocess
import sys

import pytest


def test_first_signal_review_retains_reproducible_evidence(tmp_path: Path) -> None:
    """The public command retains the labelled results and preserves a conflicting file."""
    command = [
        sys.executable,
        "-m",
        "examples.first_signal_review",
        "--output-dir",
        str(tmp_path),
    ]
    first = subprocess.run(command, text=True, capture_output=True, check=True)
    (path,) = (tmp_path / "multiple_testing").glob("*.json")
    assert f"Report: {path}" in first.stdout
    assert "Passing at 0.05: momentum_5d" in first.stdout
    original = path.read_bytes()
    report = json.loads(original)
    assert report["status"] == "completed"
    assert report["candidate_count"] == 4
    assert report["accepted_candidate_ids"] == ["momentum_5d"]
    family = report["candidate_family_manifest"]
    assert "synthetic" in family["measurement_provenance"]
    assert family["method_evidence"]["approval_scope"] == "offline tutorial only"
    results = {
        row["candidate_id"]: row["adjusted_p_value"] for row in report["results"]
    }
    assert results == pytest.approx(
        {
            "momentum_5d": 0.04,
            "momentum_10d": 0.05333333333333334,
            "momentum_20d": 0.05333333333333334,
            "momentum_60d": 0.20,
        }
    )

    second = subprocess.run(command, text=True, capture_output=True, check=True)
    assert first.stdout == second.stdout
    assert path.read_bytes() == original

    path.write_text("retained annotation", encoding="utf-8")
    conflict = subprocess.run(command, text=True, capture_output=True, check=False)
    assert conflict.returncode == 1
    assert "Different report already exists" in conflict.stderr
    assert path.read_text(encoding="utf-8") == "retained annotation"
