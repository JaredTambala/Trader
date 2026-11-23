"""Fixed-forecast allocation mathematics and actual pretrade account boundary.

Subject: Common forecast identity, constrained risk/cost allocation and account-dependent trades.
Level: Numerical and core-account integration.
Collaborators: Real notebook/SciPy, Trader/DuckDB with explicit controlled prices.
Guarantees: Analytic constrained solution, cost no-trade region, finite inputs and live holdings supplied.
Non-goals: Forecast efficacy or empirical optimality.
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
NOTEBOOK = ROOT / "notebooks/research/fixed_forecast_allocation_research.ipynb"


def namespace():
    """Load allocator definitions independently of external evidence files."""
    ns = {}
    for c in nbformat.read(NOTEBOOK, 4).cells:
        if c.id in {
            "imports",
            "platform-imports",
            "estimator-imports",
            "parameters",
            "functions",
        }:
            exec(compile(c.source, str(NOTEBOOK), "exec"), ns)
    return ns


def test_mean_variance_matches_independent_two_stock_solution():
    """Match the independent two-stock solution for fixed forecast allocation."""
    ns = namespace()
    context = dict(
        mu=np.array([0.002, -0.002]), beta=np.ones(2), covariance=np.eye(2) * 0.04
    )
    settings = dict(ns["settings"], gross_budget=0.5, name_cap=0.25)
    w, evidence = ns["allocate_forecast"](
        context, np.zeros(2), ["same", "same"], settings, "mean_variance", 1.0
    )
    np.testing.assert_allclose(w, [0.05, -0.05], atol=1e-6)
    assert evidence["solver_success"] and abs(evidence["market_beta"]) < 1e-7
    bad = dict(context, mu=np.array([np.nan, 0]))
    with pytest.raises(ValueError, match="Nonfinite"):
        ns["allocate_forecast"](
            bad, np.zeros(2), ["same", "same"], settings, "simple", 1.0
        )


def test_cost_term_admits_cash_and_respects_actual_holdings():
    """Small forecast cannot pay entry costs; an existing feasible position can remain held."""
    ns = namespace()
    settings = dict(ns["settings"], borrow_rate=0)
    context = dict(
        mu=np.array([1e-5, -1e-5]), beta=np.ones(2), covariance=np.eye(2) * 0.0001
    )
    flat, _ = ns["allocate_forecast"](
        context, np.zeros(2), ["same", "same"], settings, "cost_aware", 1.0
    )
    np.testing.assert_allclose(flat, [0, 0], atol=1e-6)
    held = np.array([0.02, -0.02])
    kept, _ = ns["allocate_forecast"](
        context, held, ["same", "same"], settings, "cost_aware", 1.0
    )
    np.testing.assert_allclose(kept, held, atol=1e-6)


def test_account_callback_receives_drifted_positions(factor_inputs):  # noqa: F811
    """Second allocation sees actual filled holdings marked at current prices."""
    from notebooks.research.account_support import price_panel, run_account

    snapshot, calendar, _ = factor_inputs
    symbols = ["AAA", "BBB"]
    prices, _ = price_panel(snapshot, calendar, symbols)
    dates = prices.index[[30, 31]]
    observed = []

    def allocator(at, pretrade):
        observed.append(pretrade)
        return np.array([0.04, -0.04])

    settings = dict(
        capital=10000.0,
        score_start="2023-02-13",
        score_end="2023-02-17",
        fee_bps=1.0,
        slippage_bps=1.0,
    )
    result, audit, _ = run_account(
        snapshot,
        calendar,
        symbols,
        {at: np.zeros(2) for at in dates},
        settings,
        "fixed-forecast-test",
        store_factory=lambda: DuckDBEventStore(":memory:"),
        allocator=allocator,
    )
    np.testing.assert_allclose(observed[0], [0, 0])
    assert observed[1][0] > 0 and observed[1][1] < 0
    np.testing.assert_allclose(
        observed[1],
        np.array(audit[1]["held"]) * audit[1]["prices"] / audit[1]["equity"],
    )
    assert result.position_count == 0 and result.failed_runs == 0


def test_future_prices_cannot_change_earlier_risk_inputs():
    """Immutable forecasts are unchanged by labels, while past-only covariance excludes later prices."""
    ns = namespace()
    index = pd.bdate_range("2023-01-02", periods=20, tz="UTC")
    rng = np.random.default_rng(11)
    prices = pd.DataFrame(
        100 * np.cumprod(1 + rng.normal(0, 0.01, (20, 2)), axis=0),
        index=index,
        columns=["A", "B"],
    )
    settings = dict(
        ns["settings"],
        score_start=str(index[12].date()),
        score_end=str(index[-1].date()),
        covariance_span=10,
        minimum_covariance_rows=5,
    )
    source = dict(
        settings=dict(
            score_start=settings["score_start"],
            score_end=settings["score_end"],
            shrinkage=0.5,
        ),
        observations=[
            dict(variant="market", label_available_at=str(index[10]), score=1)
        ],
        calibration=[
            dict(
                variant="market", latest_label_available_at=str(index[10]), slope=0.001
            )
        ],
        decision_eligibility=[
            dict(decision_at=str(at), eligible=True) for at in index[12:]
        ],
        scored=[
            dict(
                variant="market",
                decision_at=str(at),
                symbol=s,
                forecast=0.001,
                market_beta=1,
                label=999,
            )
            for at in index[12:]
            for s in prices
        ],
    )
    original, _, identity, gamma = ns["freeze_inputs"](source, prices, settings)
    changed = prices.copy()
    changed.iloc[13:] *= 3
    for r in source["scored"]:
        r["label"] = -999
    updated, _, new_identity, new_gamma = ns["freeze_inputs"](source, changed, settings)
    assert identity == new_identity and gamma == new_gamma
    np.testing.assert_allclose(
        original[index[13]]["covariance"], updated[index[13]]["covariance"]
    )
    assert original[index[13]]["training_end"] < index[13]
