"""Pairs formation, lifecycle and actual shared-account notebook execution.

Subject: Causal pair formation, frozen hedges, net targets and funded execution.
Level: Numerical and core-account integration.
Collaborators: Real sklearn/statsmodels, notebook functions, Trader/DuckDB; synthetic inputs.
Guarantees: Known pair admission, future independence, overlap netting and paid terminal exit.
Non-goals: Historical pair efficacy, borrow availability or corporate-action qualification.
"""

from pathlib import Path

import nbformat
import numpy as np
import pandas as pd
import pytest

from tests.cross_package.documentation.test_factor_residual_notebook import (
    factor_inputs,  # noqa: F401
)  # noqa: F401
from tests.support.duckdb_store import DuckDBEventStore

ROOT = Path(__file__).resolve().parents[3]
NOTEBOOK = ROOT / "notebooks/research/pairs_research.ipynb"


def namespace():
    """Load the authored cells without database loading or account execution."""
    ns = {}
    for cell in nbformat.read(NOTEBOOK, 4).cells:
        if cell.id in {"imports", "platform-imports", "parameters", "functions"}:
            exec(compile(cell.source, str(NOTEBOOK), "exec"), ns)
    return ns


def test_pair_fit_and_future_independence():
    """A constructed stationary spread is admitted without using future prices."""
    ns = namespace()
    rng = np.random.default_rng(7)
    index = pd.bdate_range("2023-01-02", periods=320, tz="UTC")
    base = 4 + np.cumsum(rng.normal(0, 0.02, len(index)))
    spread = np.zeros(len(index))
    for i in range(1, len(index)):
        spread[i] = 0.35 * spread[i - 1] + rng.normal(0, 0.006)
    prices = pd.DataFrame(
        {"A": np.exp(0.3 + 1.2 * base + spread), "B": np.exp(base)}, index=index
    )
    settings = dict(
        ns["settings"],
        score_start="2023-07-03",
        score_end="2024-03-01",
        candidate_count=1,
    )
    model = ns["fit_pair"](prices.iloc[:126], "A", "B", settings)
    assert model["hedge"] == pytest.approx(1.2, abs=0.04)
    assert model["admitted"], model
    before = ns["pair_signals"](prices, [("A", "B")], settings, list(index))
    changed = prices.copy()
    changed.iloc[200:, 0] *= 1.3
    after = ns["pair_signals"](changed, [("A", "B")], settings, list(index))
    pd.testing.assert_frame_equal(
        before[0][before[0].formation_at < index[200]],
        after[0][after[0].formation_at < index[200]],
    )
    assert [s for s in before[2] if s["at"] < index[200]] == [
        s for s in after[2] if s["at"] < index[200]
    ]
    assert (before[0].training_end < before[0].formation_at).all()
    missing = prices.iloc[:126].copy()
    missing.iloc[30, 0] = np.nan
    assert (
        ns["fit_pair"](missing, "A", "B", settings)["reason"] == "incomplete_formation"
    )


def test_entry_hedges_remain_frozen_across_refit():
    """An open trade keeps its old coefficients when monthly formation changes."""
    ns = namespace()
    dates = pd.to_datetime(
        ["2024-01-30", "2024-01-31", "2024-02-01", "2024-02-02"], utc=True
    )
    prices = pd.DataFrame(
        {"A": np.exp([4.03] * 4), "B": np.exp([4.0] * 4)}, index=dates
    )
    calls = []

    def fit(window, left, right, settings):
        calls.append(len(window))
        return dict(
            left=left,
            right=right,
            admitted=True,
            intercept=0,
            hedge=1 if len(calls) == 1 else 2,
            mean=0,
            scale=0.01,
            spread_return_risk=0.01,
        )

    ns["fit_pair"] = fit
    settings = dict(ns["settings"], score_start="2024-01-01", max_hold=2)
    _, events, states = ns["pair_signals"](prices, [("A", "B")], settings, list(dates))
    assert states[1]["active"][0]["hedge"] == 1
    exit_row = events[events.action.eq("exit")].iloc[0]
    assert exit_row.hedge == 1 and exit_row.reason == "max_hold" and exit_row.age == 2


def test_overlapping_pair_contributions_net_and_obey_caps():
    """Shared legs net once, and retained contributions sum to final security targets."""
    ns = namespace()
    at = pd.Timestamp("2024-01-02", tz="UTC")
    states = [
        dict(
            at=at,
            active=[
                dict(
                    pair="A/B",
                    left="A",
                    right="B",
                    hedge=2,
                    direction=1,
                    spread_return_risk=0.01,
                ),
                dict(
                    pair="B/C",
                    left="B",
                    right="C",
                    hedge=1,
                    direction=1,
                    spread_return_risk=0.02,
                ),
            ],
        )
    ]
    for policy in ["equal_gross", "equal_risk"]:
        targets, parts = ns["pair_targets"](
            states,
            ["A", "B", "C"],
            dict.fromkeys(["A", "B", "C"], "sector"),
            ns["settings"],
            policy,
        )
        sums = dict.fromkeys(["A", "B", "C"], 0.0)
        for row in parts.itertuples():
            sums[row.left] += row.left_weight
            sums[row.right] += row.right_weight
        np.testing.assert_allclose(targets[at], [sums[s] for s in sums])
        assert np.abs(targets[at]).sum() <= ns["settings"]["sector_gross_cap"] + 1e-10
        assert np.max(np.abs(targets[at])) <= ns["settings"]["name_cap"] + 1e-10


def test_actual_shared_account_delays_and_liquidates(factor_inputs):  # noqa: F811
    """Core execution charges costs and borrow then closes both long and short positions."""
    from notebooks.research.account_support import price_panel, run_account

    snapshot, calendar, cohort = factor_inputs
    symbols = ["AAA", "BBB"]
    prices, _ = price_panel(snapshot, calendar, symbols)
    settings = dict(
        capital=10000.0,
        score_start="2023-02-13",
        score_end="2023-02-17",
        fee_bps=1.0,
        slippage_bps=1.0,
    )
    at = prices.index[30]
    result, audit, _ = run_account(
        snapshot,
        calendar,
        symbols,
        {at: np.array([0.1, -0.1])},
        settings,
        "pair-test",
        store_factory=lambda: DuckDBEventStore(":memory:"),
    )
    assert result.failed_runs == 0 and result.provenance["rejected_orders"] == 0
    assert result.provenance["borrow_fees"] > 0 and result.total_fees > 0
    assert len(result.trades) == 4
    assert min(t.fill_ts for t in result.trades) == at + pd.Timedelta(minutes=1)
    assert result.position_count == 0
    assert audit[0]["weights"] == [0.1, -0.1]


def test_formation_reporting_separates_unavailable_windows_and_failed_rules():
    """Missing data is unassessed; overlapping statistical failures do not inflate fitted count."""
    ns = namespace()
    rows = pd.DataFrame(
        [
            dict(
                pair="A/B",
                estimated=False,
                admitted=False,
                reason="incomplete_formation",
            ),
            dict(
                pair="A/B",
                estimated=True,
                admitted=False,
                reason="cointegration_screen;validation_instability",
            ),
            dict(pair="C/D", estimated=True, admitted=True, reason=""),
        ]
    )
    counts, failures = ns["formation_summary"](rows)
    assert counts.iloc[0].to_dict() == dict(
        candidate_windows=3, incomplete_windows=1, estimated_fits=2, admitted_fits=1
    )
    assert failures.loc["A/B"].to_dict() == dict(
        cointegration_screen=1, incomplete_formation=1, validation_instability=1
    )


def test_missing_formation_retains_coverage_without_fabricating_fit():
    """A gap preserves its expected/available/observed counts and never creates a p-value."""
    ns = namespace()
    window = pd.DataFrame({"A": [100.0] * 126, "B": [90.0] * 126})
    window.loc[10, "B"] = np.nan
    fit = ns["fit_pair"](window, "A", "B", dict(ns["settings"], candidate_count=6))
    assert not fit["estimated"] and not fit["admitted"]
    assert fit["expected_sessions"] == fit["available_sessions"] == 126
    assert fit["observed_sessions"] == 125 and fit["missing_sessions"] == 1
    assert "pvalue" not in fit
    assert fit["pvalue_cutoff"] == pytest.approx(0.05 / 6)
