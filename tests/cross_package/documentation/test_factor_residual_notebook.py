"""Executable factor-residual notebook and shared-account evidence.

Subject: Causal regressions, coherent residual state and constrained Trader execution.
Level: Notebook calculation and in-process integration.
Collaborators: Real sklearn/scipy and actual Trader host, broker and account over
    explicitly synthetic prices, DuckDB evidence and nbclient rendering.
Guarantees: Known model recovery, no future-price/label influence, unchanged session
    grid, bounded allocations, delayed fills and embedded readable performance.
Non-goals: Historical efficacy, corporate-action qualification, live borrow access.
"""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import pickle

from nbclient import NotebookClient
import nbformat
import numpy as np
import pandas as pd
import pytest

from trader.market_data.equity.sessions import ExchangeCalendar
from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource
from trader.market_data.queries.domain import BarRecord

ROOT = Path(__file__).resolve().parents[3]
NOTEBOOK = ROOT / "src/trader_research/docs/factor_residual_research.ipynb"
DEFINITIONS = {"imports", "price-functions", "state-functions", "calibration-functions", "allocation-functions", "strategy"}


def namespace():
    """Load actual notebook functions without accessing a database or making outputs."""
    result = {}
    for cell in nbformat.read(NOTEBOOK, 4).cells:
        if cell.id in DEFINITIONS:
            exec(compile(cell.source, f"{NOTEBOOK}:{cell.id}", "exec"), result)
    return result


def settings():
    """Declare shorter formation/calibration windows for deterministic test inputs."""
    return dict(market="SPY", fit_window=8, training_span=16, state_window=3, min_scoring_sessions=3, scale_floor=.0001,
                ridge_alpha=.001, shrinkage=.5, min_calibration_rows=12,
                score_start="2023-02-13", score_end="2023-02-17", capital=10000.,
                gross_budget=.35, weight_cap=.15, beta_bound=.05, fee_bps=1.,
                slippage_bps=1., borrow_rate=.03, assumed_available_shares=1000000.,
                collateral_ratio=1.5)


@pytest.fixture(scope="module")
def factor_inputs():
    """Build controlled stocks and factors with persistent factor moves and residual reversals."""
    extracted = datetime(2026, 1, 1, tzinfo=timezone.utc)
    days = pd.bdate_range("2023-01-02", periods=40).date
    calendar = ExchangeCalendar.from_local_records(
        [{"date": str(day), "open": "09:30", "close": "16:00"} for day in days],
        source="explicitly synthetic factor fixture", extracted_at=extracted,
        start_date=days[0], end_date=days[-1])
    cohort = {"AAA": "XLK", "BBB": "XLK", "CCC": "XLF", "DDD": "XLF"}
    symbols = [*cohort, "SPY", "XLK", "XLF"]
    source = EquitySnapshotSource("synthetic", "https://example.test/factor-bars", "synthetic", "raw",
        "interval_start", extracted, tuple((s, "synthetic-"+s) for s in symbols), extracted,
        str(days[0]), "synthetic fixture with no actions")
    rng = np.random.default_rng(13)
    market = rng.normal(.0002, .004, len(days))
    sector = rng.normal(0, .002, (2, len(days)))
    residual_state = rng.normal(0, .009, (4, len(days)))
    innovations = np.diff(residual_state, axis=1, prepend=np.zeros((4, 1)))
    returns = {"SPY": market, "XLK": market+sector[0], "XLF": market+sector[1]}
    for i, s in enumerate(cohort):
        returns[s] = (0.7+i*.2)*market + .4*sector[i//2] + innovations[i]
    levels = {s:100*np.cumprod(1+r) for s,r in returns.items()}
    bars = []
    for i, session in enumerate(calendar.sessions):
        for s in symbols:
            price = levels[s][i]
            for minute in (119, 120, 121, 389):
                bars.append(BarRecord(s,"1Min",session.opens_at+timedelta(minutes=minute),
                    price,price,price,price,10000,1,None,"synthetic"))
    snapshot = EquitySnapshot(source,"1Min",calendar.sessions[0].opens_at,calendar.sessions[-1].closes_at,tuple(bars))
    return snapshot,calendar,cohort


def test_factor_fit_coherent_state_and_future_independence(factor_inputs):
    """Known OLS coefficient and current-fit residual sum match independent calculations."""
    ns = namespace()
    snapshot, calendar, cohort = factor_inputs
    prices, entries, _ = ns["same_clock_prices"](snapshot,calendar,cohort,"SPY")
    table, _ = ns["residual_observations"](prices,entries,cohort,settings())
    selected = table[(table.symbol == "AAA") & (table.variant == "market")].iloc[4]
    at = selected.decision_at
    i = prices.index.get_loc(at)
    returns = prices.pct_change(fill_method=None)
    training = returns.iloc[i-8:i]
    x,y = training.SPY.to_numpy(), training.AAA.to_numpy()
    beta = np.cov(x,y,ddof=1)[0,1]/np.var(x,ddof=1)
    alpha = np.mean(y)-beta*np.mean(x)
    recent = returns.iloc[i-2:i+1]
    assert selected.factor_beta == pytest.approx([beta])
    assert selected.intercept == pytest.approx(alpha)
    assert selected.residual_state == pytest.approx((recent.AAA-alpha-beta*recent.SPY).sum())
    assert selected.training_end < selected.decision_at
    assert selected.label_available_at > selected.decision_at
    altered = prices.copy()
    altered.loc[altered.index > at, "AAA"] *= 1.5
    after, _ = ns["residual_observations"](altered,entries,cohort,settings())
    columns = ["decision_at","symbol","variant","factor_beta","score","residual_state","market_beta"]
    pd.testing.assert_frame_equal(table[table.decision_at.le(at)][columns],after[after.decision_at.le(at)][columns])


def test_calibration_rejects_future_labels_and_weights_respect_constraints(factor_inputs):
    """Changing scoring outcomes cannot alter frozen calibration, forecasts or target weights."""
    ns = namespace()
    snapshot,calendar,cohort = factor_inputs
    prices,entries,_ = ns["same_clock_prices"](snapshot,calendar,cohort,"SPY")
    rows,_=ns["residual_observations"](prices,entries,cohort,settings())
    model,scored=ns["calibrate"](rows,settings())
    poisoned=rows.copy()
    poisoned.loc[poisoned.label_available_at.ge(pd.Timestamp(settings()["score_start"],tz="UTC")),"label"]=999.
    changed,after=ns["calibrate"](poisoned,settings())
    pd.testing.assert_frame_equal(model,changed)
    assert scored.forecast.tolist() == after.forecast.tolist()
    allocations,_=ns["allocation_table"](scored,prices,snapshot,cohort,settings())
    for _, group in allocations.groupby(["variant","decision_at"]):
        assert group.weight.abs().max() <= .15+1e-7
        assert group.weight.abs().sum() <= settings()["gross_budget"]+1e-7
        assert abs(group.weight @ group.market_beta) <= .05+1e-7
        assert (group.groupby("sector").weight.sum().abs() < 1e-7).all()


def test_missing_cohort_and_session_are_explicit(factor_inputs):
    """Missing names fail; missing returns retain dates and cause shared, bounded exclusions."""
    ns=namespace()
    snapshot,calendar,cohort=factor_inputs
    missing=replace(snapshot,bars=tuple(b for b in snapshot.bars if b.symbol!="AAA"))
    with pytest.raises(ValueError,match="Retained cohort missing: AAA"):
        ns["same_clock_prices"](missing,calendar,cohort,"SPY")
    stamp=calendar.sessions[30].opens_at+timedelta(minutes=119)
    missing=replace(snapshot,bars=tuple(b for b in snapshot.bars if not (b.symbol=="AAA" and b.ts==stamp)))
    prices,entries,audit=ns["same_clock_prices"](missing,calendar,cohort,"SPY")
    assert len(prices)==len(calendar.sessions)
    assert audit.loc["AAA","missing_reference"]==1
    config={**settings(),"score_start":"2023-02-06","score_end":"2023-02-24"}
    rows,features=ns["residual_observations"](prices,entries,cohort,config)
    # A gap invalidates two one-session returns and every exact state using either.
    assert not features[features.symbol.eq("AAA") & features.decision_at.isin(prices.index[30:34])].eligible.any()
    recovered=rows[rows.symbol.eq("AAA") & rows.decision_at.eq(prices.index[34])].iloc[0]
    assert len(recovered.training_dates)==8
    assert prices.index[30] not in recovered.training_dates
    assert prices.index[31] not in recovered.training_dates
    assert all(prices.index[18] <= at < prices.index[34] for at in recovered.training_dates)
    _,scored=ns["calibrate"](rows,config)
    allocations,decisions=ns["allocation_table"](scored,prices,missing,cohort,config)
    excluded=set(decisions.loc[~decisions.eligible,"decision_at"])
    assert set(prices.index[30:34]) <= excluded
    calendars=[set(g.decision_at) for _,g in allocations.groupby("variant")]
    assert calendars[0]==calendars[1]==calendars[2]
    assert not calendars[0] & excluded
    with pytest.raises(ValueError,match="common scoring decisions"):
        ns["allocation_table"](scored,prices,missing,cohort,{**config,"min_scoring_sessions":30})


def test_large_moves_require_matching_review_evidence(factor_inputs):
    """A real shock stays unchanged after explicit review; missing or mismatched reviews fail."""
    ns=namespace()
    snapshot,calendar,cohort=factor_inputs
    prices,_,_=ns["same_clock_prices"](snapshot,calendar,cohort,"SPY")
    prices.loc[prices.index[20]:,"AAA"] *= .5
    value=prices.AAA.pct_change(fill_method=None).iloc[20]
    with pytest.raises(ValueError,match="Unreviewed large raw-price"):
        ns["audit_price_jumps"](prices,[])
    review=dict(symbol="AAA",date=str(prices.index[20].date()),observed_return=value,
                evidence_ref="synthetic:known-test-price-shock",reason="Controlled test deliberately changes price.")
    original=prices.copy()
    audit=ns["audit_price_jumps"](prices,[review])
    assert audit.reviewed.all()
    pd.testing.assert_frame_equal(prices,original)
    with pytest.raises(ValueError,match="no longer matches"):
        ns["audit_price_jumps"](prices,[{**review,"observed_return":-.9}])
    with pytest.raises(ValueError,match="does not match"):
        ns["audit_price_jumps"](prices,[{**review,"date":"2000-01-01"}])


def test_factor_notebook_executes_actual_accounts_and_embeds_charts(factor_inputs,tmp_path,monkeypatch):
    """Every cell executes with real delayed broker fills, three shared accounts and chart export."""
    notebook=nbformat.read(NOTEBOOK,4)
    fixture=tmp_path/"inputs.pkl"
    snapshot,calendar,cohort=factor_inputs
    missing_decisions={calendar.sessions[i].opens_at+timedelta(minutes=120) for i in (30,31)}
    sparse=replace(snapshot,bars=tuple(b for b in snapshot.bars if not (b.symbol=="AAA" and b.ts in missing_decisions)))
    fixture.write_bytes(pickle.dumps((sparse,calendar,cohort)))
    for cell in notebook.cells:
        if cell.id=="parameters":
            cell.source += f"\nreviewed_price_events=[]\ncohort_exclusions=[]\nsettings={settings()!r}\ncohort={factor_inputs[2]!r}\noutput_directory=Path({str(tmp_path/'results')!r})"
        elif cell.id=="inventory":
            cell.source="print('Explicitly synthetic test inventory supplied by test fixture.')"
        elif cell.id=="load":
            cell.source=f"import pickle\nwith open({str(fixture)!r},'rb') as file:\n    snapshot,calendar,cohort=pickle.load(file)"
        elif cell.id=="strategy":
            cell.source+="\nfrom tests.support.duckdb_store import DuckDBEventStore\nopen_replay_store=lambda: DuckDBEventStore(':memory:')"
    monkeypatch.setenv("PYTHONPATH",str(ROOT/"src"))
    monkeypatch.setenv("MPLBACKEND","Agg")
    executed=NotebookClient(notebook,timeout=180,kernel_name="python3").execute(cwd=str(ROOT))
    payload=json.loads(next((tmp_path/"results").glob("*.json")).read_text())
    result_cell=next(c for c in executed.cells if c.id=="results")
    assert any("image/png" in output.get("data",{}) for output in result_cell.outputs)
    checkpoint=pickle.loads(next((tmp_path/"results").glob("analysis-inputs-*.pkl")).read_bytes())
    assert checkpoint["settings"]==settings()
    assert checkpoint["snapshot"].snapshot_id==sparse.snapshot_id
    assert set(checkpoint["allocations"].variant)=={"raw","market","market_sector"}
    assert len(payload["summary"])==3
    skipped=[row for row in payload["decision_eligibility"] if not row["eligible"]]
    assert len(skipped)==2 and all(row["reason"]=="missing_decision:AAA" for row in skipped)
    skipped_dates={str(factor_inputs[1].sessions[i].session_date) for i in (30,31)}
    assert all(row["fills"] > 0 for row in payload["summary"])
    for run in payload["runs"].values():
        trades=run["result"]["trades"]
        assert all("16:31:00" in t["fill_ts"] for t in trades)
        assert run["result"]["failed_runs"]==0
        for skipped_date in skipped_dates:
            assert not any(t["fill_ts"].startswith(skipped_date) for t in trades)
            assert any(p["ts"].startswith(skipped_date) for p in run["result"]["equity_curve"])
            assert not any(row["at"].startswith(skipped_date) for row in run["decisions"])
        assert run["result"]["equity_curve"][0]["equity"] == settings()["capital"]
        assert len({r["symbol"] for r in run["decisions"]})==4
        cash = settings()["capital"] - run["result"]["provenance"]["total_borrow_fees"]
        positions = {}
        for trade in trades:
            signed = trade["fill_qty"] * (1 if trade["side"] == "buy" else -1)
            cash -= signed * trade["fill_price"] + trade["fee_amount"]
            positions[trade["symbol"]] = positions.get(trade["symbol"],0) + signed
        snapshot, calendar, _ = factor_inputs
        last_session = next(s for s in calendar.sessions if str(s.session_date) == settings()["score_end"])
        marks = {b.symbol:b.close for b in snapshot.bars if b.ts == last_session.closes_at-timedelta(minutes=1)}
        independent_equity = cash + sum(qty*marks[symbol] for symbol,qty in positions.items())
        assert run["result"]["equity_curve"][-1]["equity"] == pytest.approx(independent_equity)
        assert run["result"]["provenance"]["total_borrow_fees"] > 0
        first=trades[0]
        assert first["fee_amount"]==pytest.approx(first["fill_qty"]*first["fill_price"]*.0001)
    assert all(not c.outputs and c.execution_count is None for c in nbformat.read(NOTEBOOK,4).cells if c.cell_type=="code")


@pytest.mark.parametrize("cap,beta_bound",[(.05,1.0),(.3,.03),(.3,1.0)])
def test_smooth_projection_matches_two_asset_closed_form(cap,beta_bound):
    """Two neutral names reduce to one scalar with independent name, gross and beta limits."""
    ns=namespace()
    group=pd.DataFrame(dict(decision_at=[pd.Timestamp("2024-01-02",tz="UTC")]*2,
        symbol=["AAA","BBB"],sector=["XLK","XLK"],variant=["market"]*2,
        score=[3.,-1.],forecast=[3.,-1.],market_beta=[.5,1.5]))
    config={**settings(),"weight_cap":cap,"beta_bound":beta_bound}
    result=ns["project_weights"](group,config)
    desired=np.array([3.,-1.])/4*config["gross_budget"]
    limit=min(cap,config["gross_budget"]/2,beta_bound)
    expected=np.clip((desired[0]-desired[1])/2,-limit,limit)
    assert result.weight.tolist()==pytest.approx([expected,-expected],abs=1e-7)
    group["forecast"]=0.
    assert ns["project_weights"](group,config).weight.tolist()==pytest.approx([0.,0.],abs=1e-9)
