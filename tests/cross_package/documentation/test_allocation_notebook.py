"""Sector allocation notebook numerical and core-account contracts.

Subject: Causal covariance estimation, common allocation mandate and funded replay.
Level: Numerical unit checks and executable notebook integration.
Collaborators: Actual notebook cells, sklearn/SciPy, Trader core/DuckDB and synthetic ETF bars.
Guarantees: Independent minimum-variance oracle, cap feasibility, future-data independence,
    delayed real fills, account reconciliation, evidence IDs and embedded charts.
Non-goals: Historical allocation efficacy, provider completeness, venue fill realism.
"""

from dataclasses import replace
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
import pickle

from nbclient import NotebookClient
import nbformat
import numpy as np
import pandas as pd
import pytest

from tests.cross_package.documentation.test_session_return_notebook import session_inputs  # noqa: F401, F811
from trader.market_data.queries.domain import BarRecord

ROOT = Path(__file__).resolve().parents[3]
NOTEBOOK = ROOT / "src/trader_research/docs/allocation_research.ipynb"
SYMBOLS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV"]


def namespace():
    """Load actual notebook functions without notebook I/O or computation cells."""
    result = {}
    for cell in nbformat.read(NOTEBOOK, 4).cells:
        if cell.id in {"imports", "parameters", "estimators"}:
            exec(compile(cell.source.split("allocations, schedule = weekly_allocations")[0], str(NOTEBOOK), "exec"), result)
        elif cell.id == "observations":
            exec(compile(cell.source.split("prices = allocation_prices")[0], str(NOTEBOOK), "exec"), result)
    return result


@pytest.fixture
def cohort(session_inputs):  # noqa: F811
    """Construct sparse eight-asset prices explicitly for controlled integration."""
    base, calendar, _ = session_inputs
    bars = []
    for asset, symbol in enumerate(SYMBOLS):
        for index, session in enumerate(calendar.sessions):
            price = 100*math.exp(0.002*index + 0.01*math.sin(index*(asset+1)/4))
            for minute in (119, 120, 121, 122, 123, 389):
                bars.append(BarRecord(symbol, "1Min", session.opens_at+timedelta(minutes=minute),
                    price, price, price, price, 1000, 1, None, "synthetic"))
    source = replace(base.source, security_ids=tuple((s, "synthetic-"+s) for s in SYMBOLS))
    return replace(base, source=source, bars=tuple(bars)), calendar


def test_allocation_numerical_oracle_and_common_mandate():
    """Diagonal covariance matches analytic inverse-variance weights and common caps."""
    ns = namespace()
    covariance = np.diag([1, 2, 3, 4, 5, 6, 7, 8])
    expected = 1/np.diag(covariance)
    expected /= expected.sum()
    actual = ns["allocate"](covariance, "sample_minimum_variance", 0.8)
    np.testing.assert_allclose(actual, expected, atol=2e-6)
    for policy in ns["policies"]:
        weights = ns["allocate"](covariance, policy, 0.2)
        assert weights.sum() == pytest.approx(1)
        assert weights.min() >= -1e-8
        assert weights.max() <= 0.2+1e-8
    with pytest.raises(ValueError, match="infeasible cap"):
        ns["allocate"](covariance, "equal_weight", 0.1)


def test_allocation_future_data_and_missing_cohort_are_explicit(cohort):
    """Later prices cannot alter previous allocations; incomplete formation excludes the common week."""
    snapshot, calendar = cohort
    ns = namespace()
    settings = dict(ns["settings"], symbols=SYMBOLS, lookback=4, minimum_formation_observations=4, score_start="2023-01-09", score_end="2023-01-17")
    prices = ns["allocation_prices"](snapshot, calendar, SYMBOLS)
    original, schedule = ns["weekly_allocations"](prices, settings, calendar, snapshot)
    changed = prices.copy()
    changed.iloc[7:] *= 2
    after, _ = ns["weekly_allocations"](changed, settings, calendar, snapshot)
    for first, second in zip(original[:4], after[:4], strict=True):
        assert first == second
        assert first["training_end"] < first["decision_at"]
        assert first["observations"] == 4
    changed = prices.copy()
    changed.iloc[3, 0] = np.nan
    reduced, excluded = ns["weekly_allocations"](changed, settings, calendar, snapshot)
    assert excluded[0]["reasons"] == ["insufficient_fixed_window_observations"]
    assert len(reduced) == 4
    with pytest.raises(ValueError, match="at least 2"):
        ns["require_rebalance_sample"](excluded, 2)
    missing = replace(snapshot, bars=tuple(b for b in snapshot.bars if b.symbol != SYMBOLS[0]))
    assert ns["allocation_prices"](missing, calendar, SYMBOLS)[SYMBOLS[0]].isna().all()


def test_allocation_week_uses_first_normal_session(cohort):
    """An early-close Monday defers that week's rebalance to the next normal session."""
    snapshot, calendar = cohort
    ns = namespace()
    monday = calendar.sessions[5]
    assert monday.session_date.weekday() == 0
    early_close = replace(monday, closes_at=monday.closes_at-timedelta(hours=3))
    changed_calendar = replace(calendar, sessions=tuple(early_close if s == monday else s for s in calendar.sessions))
    settings = dict(ns["settings"], symbols=SYMBOLS, lookback=4, minimum_formation_observations=4, score_start="2023-01-09", score_end="2023-01-17")
    prices = ns["allocation_prices"](snapshot, changed_calendar, SYMBOLS)
    records, _ = ns["weekly_allocations"](prices, settings, changed_calendar, snapshot)
    assert records[0]["decision_at"].date() == calendar.sessions[6].session_date
    assert all(r["decision_at"].date() != monday.session_date for r in records)


def test_allocation_common_schedule_excludes_missing_future_boundary(cohort):
    """One absent fill bar excludes that week equally without filling or changing fit windows."""
    snapshot, calendar = cohort
    ns = namespace()
    settings = dict(ns["settings"], symbols=SYMBOLS, lookback=4, minimum_formation_observations=4, score_start="2023-01-09", score_end="2023-01-17")
    prices = ns["allocation_prices"](snapshot, calendar, SYMBOLS)
    missing_at = calendar.sessions[5].opens_at+timedelta(minutes=121)
    missing = replace(snapshot, bars=tuple(b for b in snapshot.bars if not (b.symbol == SYMBOLS[0] and b.ts == missing_at)))
    records, schedule = ns["weekly_allocations"](prices, settings, calendar, missing)
    assert len(schedule) == 2
    assert schedule[0]["reasons"] == ["missing_cohort_execution_boundary"]
    assert len(schedule[0]["missing_execution_bars"]) == 1
    expected_dates = {schedule[1]["decision_at"]}
    for policy in ns["policies"]:
        assert {r["decision_at"] for r in records if r["policy"] == policy} == expected_dates
    assert len(records) == 4


@pytest.mark.parametrize("excluded_session", [5, 10])
def test_allocation_excluded_weeks_preserve_cash_or_holdings(cohort, excluded_session):
    """An excluded initial week holds cash; an excluded later week retains actual positions."""
    from tests.support.duckdb_store import DuckDBEventStore

    snapshot, calendar = cohort
    ns = namespace()
    strategy = next(c for c in nbformat.read(NOTEBOOK, 4).cells if c.id == "strategy")
    exec(compile(strategy.source, str(NOTEBOOK), "exec"), ns)
    ns["open_replay_store"] = lambda: DuckDBEventStore(":memory:")
    settings = dict(ns["settings"], symbols=SYMBOLS, lookback=4, minimum_formation_observations=4, score_start="2023-01-09", score_end="2023-01-17", capital=1000.0)
    missing_at = calendar.sessions[excluded_session].opens_at+timedelta(minutes=121)
    missing = replace(snapshot, bars=tuple(b for b in snapshot.bars if not (b.symbol == SYMBOLS[0] and b.ts == missing_at)))
    prices = ns["allocation_prices"](missing, calendar, SYMBOLS)
    records, schedule = ns["weekly_allocations"](prices, settings, calendar, missing)
    result, audit, _ = ns["run_allocation"](missing, calendar, records, "equal_weight", settings)
    eligible = next(row["decision_at"] for row in schedule if row["eligible"])
    assert len(result.trades) == len(SYMBOLS)
    assert all(trade.fill_ts.date() == eligible.date() for trade in result.trades)
    assert all(row["at"].date() == eligible.date() for row in audit)
    assert all(point.equity == pytest.approx(1000) for point in result.equity_curve if point.ts < eligible)
    assert result.position_count == len(SYMBOLS)
    assert result.provenance["rejected_orders"] == 0
    assert len({p.ts.date() for p in result.equity_curve}) == 7


def test_allocation_partial_coverage_keeps_fixed_horizon_and_daily_returns(cohort):
    """One absent price omits two daily rows without bridging time or widening the fit."""
    snapshot, calendar = cohort
    ns = namespace()
    settings = dict(ns["settings"], symbols=SYMBOLS, lookback=6, minimum_formation_observations=4,
                    score_start="2023-01-16", score_end="2023-01-17")
    prices = ns["allocation_prices"](snapshot, calendar, SYMBOLS)
    changed = prices.copy()
    changed.iloc[6, 0] = np.nan
    records, schedule = ns["weekly_allocations"](changed, settings, calendar, snapshot)
    assert schedule[0]["eligible"]
    assert schedule[0]["fixed_window_rows"] == 6
    assert schedule[0]["observed_return_rows"] == 4
    assert [r["decision_at"] for r in schedule[0]["omitted_return_rows"]] == list(prices.index[6:8])
    for record in records:
        assert record["observations"] == 4
        assert record["fixed_window_start"] == prices.index[4]
        assert record["fixed_window_end"] == prices.index[9]
    returns = changed.pct_change(fill_method=None).iloc[4:10]
    expected = returns.iloc[[0, 1, 4, 5]]
    assert not expected.isna().any().any()
    sample = next(row for row in records if row["policy"] == "sample_minimum_variance")
    np.testing.assert_allclose(sample["covariance"], np.cov(expected.to_numpy(), rowvar=False, ddof=1))
    poisoned = changed.copy()
    poisoned.iloc[10:] *= 100
    future_records, _ = ns["weekly_allocations"](poisoned, settings, calendar, snapshot)
    assert records == future_records
    pd.testing.assert_frame_equal(returns.loc[expected.index], expected)
    below = dict(settings, minimum_formation_observations=5)
    rejected, excluded = ns["weekly_allocations"](changed, below, calendar, snapshot)
    assert rejected == []
    assert excluded[0]["reasons"] == ["insufficient_fixed_window_observations"]


def test_allocation_notebook_executes_funded_accounts(cohort, tmp_path, monkeypatch):
    """Run every cell using actual core accounts and reconcile equal-weight fill cash."""
    notebook = nbformat.read(NOTEBOOK, 4)
    fixture = tmp_path / "inputs.pkl"
    fixture.write_bytes(pickle.dumps(cohort))
    for cell in notebook.cells:
        if cell.id == "parameters":
            cell.source += f'\noutput_directory = Path({str(tmp_path / "results")!r})'
            cell.source += f'\nsettings.update(symbols={SYMBOLS!r}, lookback=4, minimum_formation_observations=4, minimum_rebalances=2, score_start="2023-01-09", score_end="2023-01-17", capital=1000.0)'
        elif cell.id == "load":
            cell.source = f'import pickle\nwith open({str(fixture)!r}, "rb") as f:\n    snapshot, calendar = pickle.load(f)'
        elif cell.id == "strategy":
            cell.source += '\nfrom tests.support.duckdb_store import DuckDBEventStore\nopen_replay_store = lambda: DuckDBEventStore(":memory:")'
    monkeypatch.setenv("PYTHONPATH", str(ROOT / "src"))
    monkeypatch.setenv("MPLBACKEND", "Agg")
    executed = NotebookClient(notebook, timeout=180, kernel_name="python3").execute(cwd=str(ROOT))
    results = next(c for c in executed.cells if c.id == "results")
    assert len([o for o in results.outputs if "image/png" in o.get("data", {})]) == 3
    payload = json.loads(next((tmp_path / "results").glob("allocation-*.json")).read_text())
    assert len(payload["summary"]) == 4
    assert len(payload["schedule"]) == 2
    assert all(row["eligible"] for row in payload["schedule"])
    assert all(row["initial_cash_waiting_sessions"] == 0 for row in payload["summary"])
    for run in payload["runs"].values():
        assert run["result"]["provenance"]["rejected_orders"] == 0
        assert len(run["result"]["provenance"]["fill_event_ids"]) == len(run["result"]["trades"])
    trades = payload["runs"]["equal_weight"]["result"]["trades"]
    first = trades[0]
    assert "16:33:00" in first["fill_ts"]
    snapshot, _, = cohort
    bar = next(b for b in snapshot.bars if b.symbol == first["symbol"] and b.ts == datetime.fromisoformat(first["fill_ts"]))
    assert first["fill_qty"] == pytest.approx(950/8/bar.close)
    assert first["fill_price"] == pytest.approx(bar.open*1.0001)
    assert first["fee_amount"] == pytest.approx(first["fill_qty"]*first["fill_price"]*0.0001)
    holdings = dict.fromkeys(SYMBOLS, 0.0)
    cash = 1000.0
    for trade in trades:
        signed = trade["fill_qty"]*(1 if trade["side"] == "buy" else -1)
        holdings[trade["symbol"]] += signed
        cash -= signed*trade["fill_price"]+trade["fee_amount"]
    final_marks = {s: max((b for b in snapshot.bars if b.symbol == s), key=lambda b: b.ts).close for s in SYMBOLS}
    expected = cash+sum(holdings[s]*final_marks[s] for s in SYMBOLS)
    summary = next(row for row in payload["summary"] if row["policy"] == "equal_weight")
    assert summary["final_equity"] == pytest.approx(expected)
    assert cash >= 0
    assert all(c.execution_count is None and not c.outputs for c in nbformat.read(NOTEBOOK, 4).cells if c.cell_type == "code")
