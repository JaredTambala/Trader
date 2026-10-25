"""Exploratory pairs responses, statistical-gate comparisons and funded execution.

Subject: Frozen-fit forward labels and usable-fit policy versus the original screen.
Level: Numerical notebook unit tests and core account integration.
Collaborators: Real pandas/sklearn and Trader/DuckDB; explicit controlled prices.
Guarantees: Future outcomes cannot alter origin features, missing sessions retain horizons,
calendar-day borrow and two-leg costs are counted, and rejected statistics cannot hide responses.
Non-goals: Historical alpha, bootstrap coverage calibration, corporate-action or loan qualification.
"""

from pathlib import Path
import nbformat
import numpy as np
import pandas as pd
import pytest

from tests.cross_package.documentation.test_factor_residual_notebook import (
    factor_inputs,  # noqa: F401
)
from tests.support.duckdb_store import DuckDBEventStore

ROOT = Path(__file__).resolve().parents[3]
NOTEBOOK = ROOT / "notebooks/research/pairs_research.ipynb"


def namespace():
    """Load pure calculations without data loading, plotting or live database access."""
    ns = {}
    for cell in nbformat.read(NOTEBOOK, 4).cells:
        if cell.id in {
            "imports",
            "platform-imports",
            "parameters",
            "functions",
            "response-functions",
        }:
            exec(compile(cell.source, str(NOTEBOOK), "exec"), ns)
    return ns


def response_inputs():
    """Provide one rejected statistical fit with a usable positive hedge."""
    dates = pd.bdate_range("2024-01-01", periods=15, tz="UTC")
    prices = pd.DataFrame(
        {"A": 100 * np.exp(np.linspace(0.03, -0.01, len(dates))), "B": 100.0},
        index=dates,
    )
    models = pd.DataFrame(
        [
            dict(
                pair="A/B",
                formation_at=dates[0],
                training_end=dates[0] - pd.Timedelta(days=1),
                estimated=True,
                usable=True,
                admitted=False,
                intercept=0.0,
                hedge=1.0,
                mean=0.0,
                scale=0.01,
            )
        ]
    )
    return prices, prices * 1.001, models


def test_frozen_fit_labels_match_independent_share_and_cost_arithmetic():
    """Rejected fits retain forward responses; delayed entry, both legs and elapsed borrow are explicit."""
    ns = namespace()
    prices, entries, models = response_inputs()
    settings = dict(ns["settings"], score_end=str(prices.index[-1].date()))
    table = ns["pair_observations"](prices, entries, models, [("A", "B")], settings)
    first = table[(table["at"] == prices.index[4]) & table.horizon.eq(1)].iloc[0]
    w = np.array([-0.5, 0.5])
    relative = entries.iloc[5].to_numpy() / entries.iloc[4].to_numpy()
    gross = w @ (relative - 1)
    costs = 0.0002 * (abs(w) @ (1 + relative))
    # Friday to Monday accrues three calendar days of borrowing.
    borrow = 0.03 * 3 / 365 * 0.5
    assert first.gross_return == pytest.approx(gross)
    assert first.scenario_net_return == pytest.approx(gross - costs - borrow)
    assert first.signed_spread_response == pytest.approx(
        -np.log(prices.A.iloc[5] / prices.A.iloc[4]) / 0.01
    )
    assert not first.original_admitted and first.return_reason == ""
    assert first.label_available_at == prices.index[5] + pd.Timedelta(minutes=1)
    changed = entries.copy()
    changed.iloc[5:, 0] *= 1.3
    revised = ns["pair_observations"](prices, changed, models, [("A", "B")], settings)
    pd.testing.assert_series_equal(table.z, revised.z)
    assert table.gross_return.iloc[0] == revised.gross_return.iloc[0]
    assert (
        first.gross_return
        != revised[(revised["at"] == prices.index[4]) & revised.horizon.eq(1)]
        .iloc[0]
        .gross_return
    )


def test_missing_prices_do_not_compress_horizons_or_remove_excluded_pairs():
    """Unavailable endpoints and final horizons remain explicit rows for every pair-date."""
    ns = namespace()
    prices, entries, models = response_inputs()
    entries.iloc[1, 0] = np.nan
    settings = dict(ns["settings"], score_end=str(prices.index[-1].date()))
    table = ns["pair_observations"](
        prices, entries, models, [("A", "B"), ("B", "A")], settings
    )
    start = table[table.pair.eq("A/B") & table["at"].eq(prices.index[0])].set_index(
        "horizon"
    )
    assert start.loc[1, "return_reason"] == "missing_delayed_open"
    assert start.loc[3, "label_available_at"] == prices.index[3] + pd.Timedelta(
        minutes=1
    )
    assert table[table.pair.eq("B/A")].return_reason.eq("formation_unavailable").all()
    assert len(table) == len(prices) * 3 * 2
    assert (
        table[table["at"].eq(prices.index[-1]) & table.pair.eq("A/B")]
        .return_reason.eq("horizon_outside_period")
        .all()
    )


def test_labels_keep_origin_coefficients_across_month_boundary():
    """A future monthly fit cannot redefine the spread of an already observed departure."""
    ns = namespace()
    prices, entries, models = response_inputs()
    dates = pd.bdate_range("2024-01-26", periods=len(prices), tz="UTC")
    prices.index = entries.index = dates
    models.loc[0, "formation_at"] = pd.Timestamp("2024-01-01", tz="UTC")
    second = models.iloc[0].to_dict()
    second.update(formation_at=pd.Timestamp("2024-02-01", tz="UTC"), hedge=2.0)
    combined = pd.concat([models, pd.DataFrame([second])], ignore_index=True)
    settings = dict(ns["settings"], score_end=str(dates[-1].date()))
    a = ns["pair_observations"](prices, entries, combined, [("A", "B")], settings)
    combined.loc[1, "hedge"] = 3.0
    b = ns["pair_observations"](prices, entries, combined, [("A", "B")], settings)
    pd.testing.assert_frame_equal(
        a[a["at"] < second["formation_at"]], b[b["at"] < second["formation_at"]]
    )


def test_block_summary_keeps_unassessed_groups_and_known_constant_response():
    """Known response means and intervals are exact; an absent pair remains visibly unassessed."""
    ns = namespace()
    dates = pd.bdate_range("2024-01-01", periods=30, tz="UTC")
    observations = pd.DataFrame(
        [
            dict(
                pair="A/B",
                at=at,
                horizon=h,
                z=2.5,
                signed_spread_response=0.25,
                distance_reduction=0.25,
                gross_return=0.01,
                scenario_net_return=0.009,
            )
            for at in dates
            for h in [1, 3, 5]
        ]
    )
    settings = dict(ns["settings"], response_bootstrap_draws=30)
    summary = ns["response_summary"](
        observations, dates, [("A", "B"), ("C", "D")], settings
    )
    selected = summary[
        summary.pair.eq("A/B")
        & summary.group.eq("abs(z)>=2")
        & summary.metric.eq("gross_return")
    ]
    np.testing.assert_allclose(selected[["mean", "lower", "upper"]], 0.01)
    assert selected.dates.eq(30).all()
    assert summary[summary.pair.eq("C/D")].status.eq("unassessed").all()


def test_usable_policy_trades_a_statistically_rejected_fit_in_real_account(
    factor_inputs,  # noqa: F811
):
    """The same controlled fit gives cash under original admission and funded trades under exploration."""
    from notebooks.research.account_support import price_panel, run_account

    ns = namespace()
    snapshot, calendar, _ = factor_inputs
    symbols = ["AAA", "BBB"]
    prices, _ = price_panel(snapshot, calendar, symbols)
    mean = float(np.log(prices.AAA.iloc[30] / prices.BBB.iloc[30])) - 0.03

    def fit(window, left, right, settings):
        return dict(
            left=left,
            right=right,
            usable=True,
            admitted=False,
            intercept=0,
            hedge=1.0,
            mean=mean,
            scale=0.01,
            spread_return_risk=0.01,
        )

    ns["fit_pair"] = fit
    settings = dict(
        ns["settings"],
        capital=10000.0,
        score_start="2023-02-13",
        score_end="2023-02-17",
    )
    _, original, _ = ns["pair_signals"](
        prices, [("AAA", "BBB")], settings, prices.index
    )
    _, events, states = ns["pair_signals"](
        prices, [("AAA", "BBB")], settings, prices.index, admission="usable_fit"
    )
    assert original.empty and events.action.eq("entry").any()
    targets, _ = ns["pair_targets"](
        states, symbols, dict.fromkeys(symbols, "sector"), settings, "equal_gross"
    )
    result, _, _ = run_account(
        snapshot,
        calendar,
        symbols,
        targets,
        settings,
        "exploratory-test",
        store_factory=lambda: DuckDBEventStore(":memory:"),
    )
    assert result.failed_runs == 0 and result.position_count == 0
    assert (
        len(result.trades) >= 4
        and result.total_fees > 0
        and result.provenance["borrow_fees"] > 0
    )
