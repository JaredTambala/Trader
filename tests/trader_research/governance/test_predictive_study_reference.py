"""One reference case for a predeclared incremental return forecast comparison.

Subject: TRD-956's frozen study definition and worked held-out comparison.
Level: Deterministic reference replay through public Data label producers.
Collaborators: Retained synthetic snapshot, calendar, action evidence and exact-open policy.
Guarantees: The trace identifies the signal and label, distinguishes exit from maturity,
and recovers both paired losses with a rational-number oracle.
Non-goals: A production protocol, actual fitting, inference, or market efficacy.
"""

from datetime import datetime, timedelta
from fractions import Fraction
import json
from math import log
from pathlib import Path
from typing import Any

import pytest

from trader.backtest.execution.policy import RecordedOpenPolicy
from trader_research.data import (
    ExecutableLabelRequest,
    build_executable_label_series,
    build_session_momentum_labels,
)
from trader_research.foundation import json_payload_hash
from tests.trader_research.data.test_executable_labels import label_inputs


REFERENCE = Path(__file__).with_name("fixtures") / "predictive_study_reference_v1.json"


@pytest.fixture
def reference() -> dict[str, Any]:
    """Load the predeclared definition, replay inputs and independent expectations."""
    return json.loads(REFERENCE.read_text(encoding="utf-8"))


def _require_profile_identity(definition: dict[str, Any], frozen_sha256: str) -> None:
    if json_payload_hash(definition) != frozen_sha256:
        raise ValueError("Study definition differs from the frozen profile")


def test_worked_case_replays_mature_gross_return_and_paired_losses(reference: dict[str, Any]) -> None:
    """The recorded open return and both errors match the independent price fractions."""
    definition = reference["definition"]
    _require_profile_identity(definition, reference["profile_sha256"])
    score = definition["signal"]["fixed_score"]
    assert score == 0.2
    outcome = definition["outcome"]
    replay = reference["replay"]
    expected = reference["expected"]
    decision_at = datetime.fromisoformat(replay["decision_at"])
    request = ExecutableLabelRequest(
        replay["label_key"],
        outcome["security_id"],
        decision_at,
        datetime.fromisoformat(replay["scheduled_exit_at"]),
    )
    snapshot, calendar, actions = label_inputs()
    policy = RecordedOpenPolicy(
        outcome["execution_policy"]["convention"], outcome["execution_policy"]["delay_intervals"]
    )
    series = build_executable_label_series(
        snapshot=snapshot,
        calendar=calendar,
        actions=actions,
        requests=[request],
        execution_policy=policy,
        normal_sessions_only=outcome["normal_sessions_only"],
    )
    label, = series["observations"]

    assert snapshot.source.adjustment == "raw"
    assert snapshot.timeframe == "1Min"
    assert series["source_snapshot_id"] == replay["source_snapshot_id"]
    assert series["label_kind"] == outcome["label_kind"]
    assert series["execution_policy"] == outcome["execution_policy"]
    assert series["availability_convention"] == outcome["availability_convention"]
    assert series["costs_and_financing"] == outcome["costs_and_financing"]
    assert label["eligible"] and label["exclusions"] == []
    assert label["symbol"] == outcome["symbol"]
    assert label["security_id"] == outcome["security_id"]
    assert label["horizon_seconds"] == outcome["horizon_seconds"]
    assert (label["entry_at"], label["entry_price"]) == (expected["entry_at"], expected["entry_price"])
    assert (label["actual_exit_at"], label["exit_price"]) == (expected["exit_at"], expected["exit_price"])
    assert label["available_at"] == expected["label_available_at"]
    assert label["gross_return"] == expected["gross_return"]

    score_available_at = datetime.fromisoformat(replay["score_available_at"])
    assert datetime.fromisoformat(definition["simulated_frozen_at"]) < score_available_at <= decision_at
    development = definition["partitions"]["development"]
    held_out = definition["partitions"]["held_out"]
    assert datetime.fromisoformat(development["end"]) <= datetime.fromisoformat(held_out["start"])
    assert datetime.fromisoformat(held_out["start"]) <= decision_at < datetime.fromisoformat(held_out["end"])

    exit_at = datetime.fromisoformat(label["actual_exit_at"])
    available_at = datetime.fromisoformat(label["available_at"])
    # The exact exit open is a price reference. Only its completed minute establishes eligibility.
    assert available_at == exit_at + timedelta(minutes=1)
    assert exit_at < available_at <= datetime.fromisoformat(replay["scoring_as_of"])

    baseline = replay["forecasts"]["baseline"]
    candidate = replay["forecasts"]["candidate"]
    observed = label["gross_return"]
    baseline_squared_error = (observed - baseline) ** 2
    candidate_squared_error = (observed - candidate) ** 2
    paired_loss_difference = baseline_squared_error - candidate_squared_error

    exact_return = Fraction(expected["exit_price"] - expected["entry_price"], expected["entry_price"])
    exact_baseline_error = (exact_return - Fraction(str(baseline))) ** 2
    exact_candidate_error = (exact_return - Fraction(str(candidate))) ** 2
    exact_loss_difference = exact_baseline_error - exact_candidate_error
    assert exact_return == Fraction(expected["exact"]["gross_return"])
    assert exact_baseline_error == Fraction(expected["exact"]["baseline_squared_error"])
    assert exact_candidate_error == Fraction(expected["exact"]["candidate_squared_error"])
    assert exact_loss_difference == Fraction(expected["exact"]["paired_loss_difference"])
    assert observed == pytest.approx(float(exact_return), rel=0, abs=1e-15)
    assert baseline_squared_error == pytest.approx(float(exact_baseline_error), rel=0, abs=1e-15)
    assert candidate_squared_error == pytest.approx(float(exact_candidate_error), rel=0, abs=1e-15)
    assert paired_loss_difference == pytest.approx(float(exact_loss_difference), rel=0, abs=1e-15)
    assert paired_loss_difference > 0

    print(json.dumps({
        "profile_sha256": reference["profile_sha256"],
        "score": score,
        "score_available_at": replay["score_available_at"],
        "entry_at": label["entry_at"],
        "entry_price": label["entry_price"],
        "exit_at": label["actual_exit_at"],
        "exit_price": label["exit_price"],
        "label_available_at": label["available_at"],
        "gross_return": observed,
        "baseline_forecast": baseline,
        "candidate_forecast": candidate,
        "baseline_squared_error": baseline_squared_error,
        "candidate_squared_error": candidate_squared_error,
        "paired_loss_difference": paired_loss_difference,
        "exact": expected["exact"],
    }, sort_keys=True))


def test_profile_identity_survives_json_round_trip(reference: dict[str, Any]) -> None:
    """The frozen digest survives reserialization and different object key order."""
    reloaded = json.loads(json.dumps(reference["definition"], sort_keys=True, indent=2))
    assert reloaded == reference["definition"]
    _require_profile_identity(reloaded, reference["profile_sha256"])


@pytest.mark.parametrize(
    ("field", "new_value"),
    [("revision", 2), ("units", "simple_return_fraction"), ("fixed_score", 0.3), ("fixed_score", "0.2")],
    ids=["new-revision", "return-units", "changed-value", "string-value"],
)
def test_changed_signal_semantics_cannot_reuse_profile(
    reference: dict[str, Any], field: str, new_value: int | str
) -> None:
    """A changed revision, unit or fixed value requires a different profile digest."""
    definition = reference["definition"]
    changed = {**definition, "signal": {**definition["signal"], field: new_value}}
    with pytest.raises(ValueError, match="differs from the frozen profile"):
        _require_profile_identity(changed, reference["profile_sha256"])


def test_session_momentum_log_return_cannot_replace_executable_label(reference: dict[str, Any]) -> None:
    """A log return for the same symbol and maturity still requires a different profile."""
    snapshot, calendar, actions = label_inputs()
    series = build_session_momentum_labels(snapshot=snapshot, calendar=calendar, actions=actions)
    row, = series["observations"]
    association = row["variables"]["y"]
    assert association["exclusions"] == []
    assert association["start_at"] == reference["replay"]["decision_at"]
    assert association["available_at"] == reference["expected"]["label_available_at"]
    assert association["log_return"] == pytest.approx(log(489.5 / 459.5))
    assert association["log_return"] != pytest.approx(reference["expected"]["gross_return"])

    alternative = reference["alternative_outcome"]
    assert alternative["label_kind"] == series["label_kind"]
    changed = {**reference["definition"], "outcome": alternative}
    with pytest.raises(ValueError, match="differs from the frozen profile"):
        _require_profile_identity(changed, reference["profile_sha256"])
    print(json.dumps({"rejected_label": alternative["label_kind"], **association}, sort_keys=True))
