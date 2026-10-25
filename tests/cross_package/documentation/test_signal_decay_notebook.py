"""Development-only predictive decay and the dynamic-allocation admission decision.

Subject: Incremental residual labels and explicit evidence gate.
Level: Numerical notebook unit checks.
Collaborators: Real notebook functions, sklearn and controlled session prices.
Guarantees: Future exclusion, incremental outcomes and persistence alone cannot admit dynamics.
Non-goals: Empirical predictive power or qualification of a dynamic controller.
"""

from pathlib import Path

import nbformat
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
NOTEBOOK = ROOT / "notebooks/research/signal_decay_research.ipynb"


def namespace():
    """Load calculations without database or retained-result access."""
    ns = {}
    for cell in nbformat.read(NOTEBOOK, 4).cells:
        if cell.id in {"imports", "parameters", "functions"}:
            exec(compile(cell.source, str(NOTEBOOK), "exec"), ns)
    return ns


def test_signal_persistence_alone_does_not_admit_dynamic_allocation():
    """A persistent score with zero predictive return receives an explicit no-go."""
    ns = namespace()
    dates = pd.bdate_range("2023-01-02", periods=80, tz="UTC")
    table = pd.DataFrame(
        [
            dict(at=at, horizon=h, score=float(i % 7 + 1), residual_return=0.0)
            for i, at in enumerate(dates)
            for h in [1, 3, 5]
        ]
    )
    settings = dict(ns["settings"], bootstrap_draws=30)
    _, decision = ns["predictive_decay"](table, 0.8, dates, settings)
    assert decision["status"] == "no_go"
    assert "predictive_interval_includes_zero_h1" in decision["reasons"]
    assert decision["dynamic_execution_started"] is False


def test_positive_declining_effect_only_admits_design_review():
    """Controlled supported decay passes the gate without claiming controller execution."""
    ns = namespace()
    dates = pd.bdate_range("2023-01-02", periods=80, tz="UTC")
    table = pd.DataFrame(
        [
            dict(
                at=at,
                horizon=h,
                score=float(i % 7 + 1),
                residual_return=float(i % 7 + 1) * 0.001 / h,
            )
            for i, at in enumerate(dates)
            for h in [1, 3, 5]
        ]
    )
    estimates, decision = ns["predictive_decay"](
        table, 0.8, dates, dict(ns["settings"], bootstrap_draws=30)
    )
    np.testing.assert_allclose(estimates.slope, [0.001, 0.001 / 3, 0.0002])
    assert decision["status"] == "eligible_for_dynamic_design_review"
    assert decision["dynamic_execution_started"] is False


def test_labels_are_incremental_and_mature_before_development_cutoff():
    """Third-session labels use only that session and later prices cannot change development."""
    ns = namespace()
    dates = pd.bdate_range("2023-12-18", periods=15, tz="UTC")
    entries = pd.DataFrame({"A": 100 * 1.01 ** np.arange(15)}, index=dates)
    source = dict(
        settings={"market": "SPY"},
        observations=[
            dict(
                variant="raw",
                decision_at=str(at),
                symbol="A",
                score=0.9**i,
                intercept=0.0,
                factor_beta=[],
            )
            for i, at in enumerate(dates)
        ],
    )
    settings = dict(ns["settings"], variant="raw")
    original, rho, count = ns["decay_observations"](source, entries, entries, settings)
    np.testing.assert_allclose(original.residual_return, 0.01)
    assert original.available_at.max() < pd.Timestamp("2024-01-01", tz="UTC")
    assert abs(rho - 0.9) < 1e-10 and count > 0
    changed = entries.copy()
    changed.loc[changed.index >= pd.Timestamp("2024-01-01", tz="UTC")] *= 10
    repeated, new_rho, new_count = ns["decay_observations"](
        source, changed, changed, settings
    )
    pd.testing.assert_frame_equal(original, repeated)
    assert (rho, count) == (new_rho, new_count)
