"""Continuation notebook calculations and real Trader replay.

Subject: Causal same-clock features and executable long/cash comparisons.
Level: Notebook integration using real core execution and controlled prices.
Collaborators: Actual notebook cells, synthetic minute snapshot/calendar, nbclient.
Guarantees: Future prices cannot change past features; replay uses delayed fills;
    all analysis cells execute and retain an inspectable account comparison.
Non-goals: Historical efficacy, dividend-inclusive returns or venue liquidity.
"""

from datetime import timedelta
from dataclasses import replace
import json
from pathlib import Path
import pickle

from nbclient import NotebookClient
import nbformat
import pandas as pd
import pytest

from tests.cross_package.documentation.test_session_return_notebook import session_inputs  # noqa: F401, F811

ROOT = Path(__file__).resolve().parents[3]
NOTEBOOK = ROOT / 'src/trader_research/docs/continuation_research.ipynb'


def namespace():
    """Load the actual calculation and strategy cells without database reads."""
    result = {}
    for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
        if cell.id in {'imports', 'features', 'strategy'}:
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), result)
    return result


def test_continuation_features_are_past_only_and_keep_missing_sessions(session_inputs):  # noqa: F811
    """Changing future prices cannot affect prior scores; missing reference windows stay missing."""
    snapshot, calendar, _ = session_inputs
    ns = namespace()
    original = ns['continuation_table'](snapshot, calendar, 'SPY', 2, 3)
    cutoff = calendar.sessions[8].opens_at
    changed = replace(snapshot, bars=tuple(replace(b, open=b.open*2, high=b.high*2, low=b.low*2, close=b.close*2)
                      if b.ts >= cutoff else b for b in snapshot.bars))
    after = ns['continuation_table'](changed, calendar, 'SPY', 2, 3)
    columns = ['price', 'feature', 'volatility', 'score', 'long_signal']
    pd.testing.assert_frame_equal(original.loc[:7, columns], after.loc[:7, columns])
    missing_ts = calendar.sessions[5].opens_at + timedelta(minutes=119)
    missing = replace(snapshot, bars=tuple(b for b in snapshot.bars if b.ts != missing_ts))
    table = ns['continuation_table'](missing, calendar, 'SPY', 2, 3)
    assert len(table) == len(original)
    assert pd.isna(table.loc[5, 'feature'])
    assert pd.isna(table.loc[7, 'feature'])


def test_continuation_notebook_executes_core_accounts(session_inputs, tmp_path, monkeypatch):  # noqa: F811
    """Execute every cell and verify actual delayed trades plus unchanged cash account."""
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    fixture = tmp_path / 'inputs.pkl'
    fixture.write_bytes(pickle.dumps(session_inputs[:2]))
    for cell in notebook.cells:
        if cell.id == 'parameters':
            cell.source += f'\noutput_directory = Path({str(tmp_path / "results")!r})'
            cell.source += '\nsettings.update(lookback=2, volatility_window=3, score_start="2023-01-11", score_end="2023-01-17", capital=1000.0)'
        elif cell.id == 'load':
            cell.source = f'import pickle\nwith open({str(fixture)!r}, "rb") as f:\n    snapshot, calendar = pickle.load(f)'
    for cell in notebook.cells:
        if cell.id == 'strategy':
            cell.source += '\nfrom tests.support.duckdb_store import DuckDBEventStore\nopen_replay_store = lambda: DuckDBEventStore(" :memory:".strip())'
    monkeypatch.setenv('PYTHONPATH', str(ROOT / 'src'))
    monkeypatch.setenv('MPLBACKEND', 'Agg')
    executed = NotebookClient(notebook, timeout=180, kernel_name='python3').execute(cwd=str(ROOT))
    assert not any(o.output_type == 'error' for c in executed.cells if c.cell_type == 'code' for o in c.outputs)
    payload = json.loads(next((tmp_path / 'results').glob('*.json')).read_text())
    result_cell = next(c for c in executed.cells if c.id == 'results')
    images = [o for o in result_cell.outputs if 'image/png' in o.get('data', {})]
    assert len(images) == 2
    assert (tmp_path / 'results' / 'spy-performance.png').stat().st_size > 10000
    assert len(payload['summary']) == 8
    for row in payload['summary']:
        if row['policy'] == 'cash':
            assert row['final_equity'] == pytest.approx(1000)
            assert row['trades'] == 0
    trades = payload['runs']['SPY/buy_hold']['result']['trades']
    assert len(trades) == 1
    trade = trades[0]
    assert '16:31:00' in trade['fill_ts']  # 11:31 New York in January.
    snapshot, _, _ = session_inputs
    by_time = {b.ts: b for b in snapshot.bars if b.symbol == 'SPY'}
    from datetime import datetime
    fill_at = datetime.fromisoformat(trade['fill_ts'])
    decision_price = by_time[fill_at - timedelta(minutes=2)].close
    qty = 950.0 / decision_price
    raw_open = by_time[fill_at].open
    assert trade['fill_qty'] == pytest.approx(qty)
    assert trade['fill_price'] == pytest.approx(raw_open * 1.0001)
    assert trade['fee_amount'] == pytest.approx(qty * raw_open * 1.0001 * 0.0001)
    final_mark = by_time[max(t for t in by_time if t.date().isoformat() == '2023-01-17')].close
    expected = 1000 - qty * trade['fill_price'] - trade['fee_amount'] + qty * final_mark
    summary = next(row for row in payload['summary'] if row['symbol'] == 'SPY' and row['policy'] == 'buy_hold')
    assert summary['final_equity'] == pytest.approx(expected)
    assert all(c.execution_count is None and not c.outputs for c in nbformat.read(NOTEBOOK, 4).cells if c.cell_type == 'code')
