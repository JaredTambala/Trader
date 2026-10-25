"""Independent momentum ranks and actual long-only account contracts.

Subject: Session-lagged ranks, common weekly comparisons and funded execution.
Level: Numerical/unit and core-account integration.
Collaborators: Real notebook code, pandas/SciPy, core/DuckDB; synthetic retained bars.
Guarantees: Skip-session timing, future independence, capped top-third targets, shared dates and costs.
Non-goals: Historical alpha, total-return qualification and survivor-free universe claims.
"""

from pathlib import Path
import nbformat
import numpy as np

from tests.cross_package.documentation.test_factor_residual_notebook import (
    factor_inputs,  # noqa: F401
)  # noqa: F401
from tests.support.duckdb_store import DuckDBEventStore

ROOT = Path(__file__).resolve().parents[3]
NOTEBOOK = ROOT / "notebooks/research/cross_sectional_momentum_research.ipynb"


def namespace():
    """Load definitions without triggering retained-data reads."""
    ns = {}
    for c in nbformat.read(NOTEBOOK, 4).cells:
        if c.id in {"imports", "platform-imports", "parameters", "functions"}:
            exec(compile(c.source, str(NOTEBOOK), "exec"), ns)
    return ns


def test_rank_skip_and_future_independence(factor_inputs):  # noqa: F811
    """Today's price and later outcomes cannot change today's lagged rank or weights."""
    from notebooks.research.account_support import price_panel

    snapshot, calendar, cohort = factor_inputs
    symbols = sorted(cohort)
    ns = namespace()
    prices, entries = price_panel(snapshot, calendar, symbols)
    settings = dict(
        ns["settings"],
        lookbacks=[3, 5],
        volatility_window=5,
        minimum_volatility_observations=5,
        weight_cap=0.6,
        score_start="2023-02-01",
        score_end="2023-02-24",
    )
    original, rows, schedule = ns["momentum_schedule"](
        prices, entries, calendar, set(prices.index), settings
    )
    at = next(iter(original["momentum_3"]))
    i = prices.index.get_loc(at)
    expected = prices.iloc[i - 1] / prices.iloc[i - 4] - 1
    actual = rows[rows["at"].eq(at) & rows.lookback.eq(3)].set_index("symbol").feature
    np.testing.assert_allclose(actual.loc[symbols], expected.loc[symbols])
    changed = prices.copy()
    changed.loc[at:] *= 1.7
    changed_entries = entries.copy()
    changed_entries.loc[at:] *= 1.3
    updated, _, _ = ns["momentum_schedule"](
        changed, changed_entries, calendar, set(prices.index), settings
    )
    for policy, targets in original.items():
        np.testing.assert_allclose(targets[at], updated[policy][at])
        assert set(targets) == set(original["equal_weight"])
        for weights in targets.values():
            assert abs(weights.sum() - settings["invested_fraction"]) < 1e-8
            assert weights.min() >= -1e-8
            assert (
                weights.max()
                <= settings["weight_cap"] * settings["invested_fraction"] + 1e-8
            )
    first = original["momentum_3"][at]
    assert (first > 1e-8).sum() == 2
    excluded, _, audit = ns["momentum_schedule"](
        prices, entries, calendar, set(prices.index) - {at}, settings
    )
    assert not audit[audit["at"].eq(at)].eligible.iloc[0]
    assert all(at not in v for v in excluded.values())


def test_momentum_real_account_is_long_only_and_closes(factor_inputs):  # noqa: F811
    """Core replay produces paid fills with no short borrow charges and a flat terminal account."""
    from notebooks.research.account_support import price_panel, run_account

    snapshot, calendar, cohort = factor_inputs
    symbols = sorted(cohort)
    ns = namespace()
    prices, entries = price_panel(snapshot, calendar, symbols)
    settings = dict(
        ns["settings"],
        lookbacks=[3, 5],
        volatility_window=5,
        minimum_volatility_observations=5,
        weight_cap=0.6,
        score_start="2023-02-13",
        score_end="2023-02-17",
    )
    targets, _, _ = ns["momentum_schedule"](
        prices, entries, calendar, set(prices.index), settings
    )
    result, audit, _ = run_account(
        snapshot,
        calendar,
        symbols,
        targets["momentum_3"],
        settings,
        "momentum-test",
        store_factory=lambda: DuckDBEventStore(":memory:"),
    )
    assert result.position_count == 0 and result.total_fees > 0
    assert result.provenance["borrow_fees"] == 0
    assert all(min(row["weights"]) >= 0 for row in audit)
    assert len(result.trades) == 4
