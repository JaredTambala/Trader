"""Momentum notebook realised accounting and paired outcome interpretation.

Subject: FIFO costs, session holding periods and complete-cohort comparisons.
Level: Numerical unit tests against actual notebook definitions.
Collaborators: Real pandas/NumPy; synthetic fills and weekly outcomes.
Guarantees: Partial-lot costs reconcile, invalid inventories fail, incomplete weeks
are excluded and paired calendar-block intervals are reproducible.
Non-goals: Historical alpha, broker execution or generalisable uncertainty.
"""

from pathlib import Path

import nbformat
import numpy as np
import pandas as pd
import pytest

NOTEBOOK = (
    Path(__file__).resolve().parents[3]
    / "notebooks/research/cross_sectional_momentum_research.ipynb"
)


def definitions():
    """Read only post-run calculations, without database access or strategy execution."""
    ns = {"pd": pd, "np": np}
    notebook = nbformat.read(NOTEBOOK, 4)
    exec(next(c.source for c in notebook.cells if c.id == "attribution-functions"), ns)
    return ns


def fill(day, side, qty, raw, price, fee):
    """Create an explicit fill with separate raw price and paid execution costs."""
    return dict(
        symbol="A",
        fill_ts=f"2024-01-{day:02d} 16:31:00+00:00",
        side=side,
        fill_qty=qty,
        raw_fill_price=raw,
        fill_price=price,
        fee_amount=fee,
    )


def test_fifo_partial_sales_reconcile_costs_and_sessions():
    """Partial FIFO sales allocate entry costs once and count exchange sessions over a weekend."""
    result = dict(
        position_count=0,
        provenance={},
        equity_curve=[dict(equity=1025)],
        trades=[
            fill(5, "buy", 10, 10, 10.1, 1),
            fill(8, "sell", 4, 12, 11.9, 0.4),
            fill(9, "buy", 2, 11, 11.1, 0.2),
            fill(10, "sell", 8, 13, 12.9, 0.8),
        ],
    )
    # Raw profit = 8 + 18 + 4 = 30; slippage 2.4, fees 2.4, net 25.2.
    result["equity_curve"][-1]["equity"] = 1025.2
    lots = definitions()["closed_lot_attribution"](
        result, {"A": "sector"}, pd.bdate_range("2024-01-05", "2024-01-10"), 1000
    )
    np.testing.assert_allclose(lots.quantity, [4, 6, 2])
    np.testing.assert_allclose(lots.holding_sessions, [1, 3, 1])
    assert lots.gross_pnl.sum() == pytest.approx(30)
    assert lots.slippage.sum() == pytest.approx(2.4)
    assert lots.fees.sum() == pytest.approx(2.4)
    assert lots.contribution_pp.sum() == pytest.approx(2.52)
    for group in ["symbol", "sector", "holding_period"]:
        assert lots.groupby(group).net_pnl.sum().sum() == pytest.approx(25.2)


@pytest.mark.parametrize(
    "trades, message",
    [
        ([fill(5, "sell", 1, 10, 10, 0)], "Sale exceeds"),
        ([fill(5, "buy", 1, 10, 10, 0)], "Unclosed purchases"),
    ],
)
def test_invalid_inventory_is_rejected(trades, message):
    """Missing purchases and terminal holdings cannot become spurious realised profit."""
    result = dict(
        position_count=0, provenance={}, equity_curve=[dict(equity=1000)], trades=trades
    )
    with pytest.raises(ValueError, match=message):
        definitions()["closed_lot_attribution"](
            result, {"A": "sector"}, ["2024-01-05"], 1000
        )


def test_equity_mismatch_is_rejected():
    """An unexplained cash flow fails reconciliation rather than disappearing from attribution."""
    result = dict(
        position_count=0,
        provenance={},
        equity_curve=[dict(equity=1001)],
        trades=[fill(5, "buy", 1, 10, 10, 0), fill(8, "sell", 1, 10, 10, 0)],
    )
    with pytest.raises(ValueError, match="does not reconcile"):
        definitions()["closed_lot_attribution"](
            result, {"A": "sector"}, ["2024-01-05", "2024-01-08"], 1000
        )


def test_complete_cohort_paired_blocks_preserve_gaps_and_reproduce_interval():
    """Exclude incomplete outcomes and resample the full intended calendar with paired groups."""
    dates = pd.date_range("2024-01-01", periods=12, freq="7D")
    rows = []
    for i in [0, 1, 4, 7, 8, 11]:
        for lookback in [20, 60]:
            for symbol, selected, feature, label in [
                ("A", True, 2, i / 100),
                ("B", False, 1, 0),
            ]:
                rows.append(
                    dict(
                        at=dates[i],
                        lookback=lookback,
                        symbol=symbol,
                        selected=selected,
                        feature=feature,
                        label=np.nan if i == 11 and symbol == "B" else label,
                    )
                )
    ranks = pd.DataFrame(rows)
    original = ranks.copy(deep=True)
    paired, summary = definitions()["paired_forward_summary"](
        ranks, pd.DataFrame({"at": dates}), 2
    )
    pd.testing.assert_frame_equal(ranks, original)
    assert (summary.complete_weeks == 5).all()
    assert (summary.excluded_rank_weeks == 1).all()
    assert (paired["at"] != dates[11]).all()
    np.testing.assert_allclose(summary.spread_mean, 0.04)
    # Independent reconstruction proves missing intended weeks were not compressed.
    values = np.full(12, np.nan)
    values[[0, 1, 4, 7, 8]] = np.array([0, 1, 4, 7, 8]) / 100
    starts = np.random.default_rng(42).integers(0, 9, size=(1000, 3))
    sample = values[(starts[:, :, None] + np.arange(4)).reshape(1000, 12)]
    counts = np.isfinite(sample).sum(axis=1)
    means = np.nansum(sample, axis=1)[counts > 0] / counts[counts > 0]
    expected = np.quantile(means, [0.05, 0.95])
    np.testing.assert_allclose(summary[["ci90_low", "ci90_high"]], [expected, expected])


@pytest.mark.parametrize(
    "held, bucket",
    [
        (5, "0–5 sessions"),
        (6, "6–20 sessions"),
        (20, "6–20 sessions"),
        (21, "21+ sessions"),
    ],
)
def test_holding_bucket_boundaries(held, bucket):
    """Bucket boundaries use session counts, including longer profitable holdings."""
    dates = pd.bdate_range("2024-01-01", periods=23)
    purchase = fill(1, "buy", 1, 10, 10, 0)
    sale = dict(
        purchase,
        side="sell",
        fill_price=12,
        raw_fill_price=12,
        fill_ts=f"{dates[held].date()} 16:31:00+00:00",
    )
    result = dict(
        position_count=0,
        provenance={},
        equity_curve=[dict(equity=1002)],
        trades=[purchase, sale],
    )
    lots = definitions()["closed_lot_attribution"](result, {"A": "sector"}, dates, 1000)
    assert lots.holding_period.tolist() == [bucket]
    assert lots.net_pnl.sum() == pytest.approx(2)


def test_figures_embed_png_without_an_interactive_backend():
    """Saved notebook charts remain readable when executed with the headless Agg backend."""
    ns = definitions()
    outputs = []
    ns["display"] = outputs.append
    fig, ax = ns["plt"].subplots()
    ax.plot([0, 1], [0, 1])
    ns["show_study_figure"](fig)
    assert len(outputs) == 1
    assert outputs[0].data.startswith(b"\x89PNG\r\n\x1a\n")
