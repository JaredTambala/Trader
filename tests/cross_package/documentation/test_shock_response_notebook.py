"""Executable shock-response learning material and causal event calculations.

Subject: Session-aligned event features, matched controls and notebook presentation.
Level: Numerical and notebook integration contracts.
Collaborators: Real notebook cells, Trader records, pandas and nbclient; explicitly
    synthetic minute prices supplied only by the test.
Guarantees: Independent return arithmetic, past-only scales/control selection,
    nonoverlap, missing-minute exclusions and embedded images under Agg.
Non-goals: Historical efficacy, account execution, statistical coverage guarantees.
"""

from dataclasses import replace
from datetime import timedelta
import json
import math
from pathlib import Path
import pickle

from nbclient import NotebookClient
import nbformat
import numpy as np
import pandas as pd
import pytest

from tests.cross_package.documentation.test_session_return_notebook import session_inputs  # noqa: F401

ROOT = Path(__file__).resolve().parents[3]
NOTEBOOK = ROOT / "src/trader_research/docs/shock_response_research.ipynb"


def namespace():
    """Load actual calculation cells without running data access or presentation."""
    result = {}
    for cell in nbformat.read(NOTEBOOK, 4).cells:
        if cell.id in {"imports", "hourly-functions", "statistics-functions"}:
            exec(compile(cell.source, str(NOTEBOOK), "exec"), result)
    return result


def settings():
    """Use short explicit estimation windows for twelve controlled sessions."""
    return dict(symbols=["SPY", "QQQ"], volatility_sessions=3, volume_sessions=2,
                shock_threshold=2., activity_threshold=1.5, delay_minutes=1,
                horizons=[60, 180], control_sessions=10, controls=1,
                bootstrap_draws=20, block_sessions=2, minimum_dates=2, seed=1701)


def test_hourly_prices_past_windows_and_delayed_references(session_inputs):  # noqa: F811
    """Independent raw-bar arithmetic proves feature/response timestamps and lagging."""
    snapshot, calendar, _ = session_inputs
    ns, config = namespace(), settings()
    frame = ns['hourly_observations'](snapshot, calendar, ['SPY'], config)
    row = frame[(frame.session_number == 7) & (frame.bin_number == 0)].iloc[0]
    prices = {bar.ts: bar for bar in snapshot.bars if bar.symbol == 'SPY'}
    at = calendar.sessions[7].opens_at + timedelta(hours=1)
    expected_return = math.log(prices[at-timedelta(minutes=1)].close / prices[at-timedelta(hours=1)].open)
    past = []
    for session in calendar.sessions[4:7]:
        past.append(math.log(prices[session.opens_at+timedelta(minutes=59)].close / prices[session.opens_at].open))
    assert row.bin_return == pytest.approx(expected_return)
    assert row.scale == pytest.approx(np.std(past, ddof=1))
    assert row.relative_volume == 1.
    assert row.response_60 == pytest.approx(math.log(prices[at+timedelta(minutes=59)].close / prices[at-timedelta(minutes=1)].close))
    assert row.delayed_180 == pytest.approx(math.log(prices[at+timedelta(minutes=181)].open / prices[at+timedelta(minutes=1)].open))
    assert not frame[frame.bin_number >= 3].clock_eligible.any()
    changed = replace(snapshot, bars=tuple(replace(b, open=b.open*2, high=b.high*2, low=b.low*2, close=b.close*2)
                      if b.ts >= at else b for b in snapshot.bars))
    after = ns['hourly_observations'](changed, calendar, ['SPY'], config)
    cols = ['bin_return', 'scale', 'relative_volume', 'z', 'shock']
    pd.testing.assert_frame_equal(frame[frame['at'] <= at][cols], after[after['at'] <= at][cols])
    missing = replace(snapshot, bars=tuple(b for b in snapshot.bars if b.ts != at+timedelta(minutes=120)))
    absent = ns['hourly_observations'](missing, calendar, ['SPY'], config)
    candidate = absent[(absent.session_number == 7) & (absent.bin_number == 0)].iloc[0]
    assert candidate.bin_return == row.bin_return
    assert not candidate.outcome_complete
    assert pd.isna(candidate.delayed_60)


def test_selection_suppresses_events_and_matches_only_mature_history(session_inputs):  # noqa: F811
    """Future outcomes cannot change event admission or matching; overlapping shocks stay suppressed."""
    snapshot, calendar, _ = session_inputs
    ns, config = namespace(), settings()
    frame = ns['hourly_observations'](snapshot, calendar, ['SPY'], config)
    frame['shock'] = False
    frame.loc[frame.session_number.eq(8) & frame.bin_number.isin([0, 1, 2]), 'shock'] = True
    chosen = ns['select_events'](frame, config)
    assert chosen.suppressed.tolist() == [False, True, True]
    first = chosen.iloc[0]
    assert len(first.controls) == 1
    assert first.controls[0] < first.session_date
    candidates = frame[frame.session_date.isin(first.controls) & frame.bin_number.eq(0)]
    assert (candidates.longest_end < first['at']).all()
    sign = np.sign(first.bin_return)
    assert first.excess_delayed_60 == pytest.approx(sign * (first.delayed_60-candidates.delayed_60.mean()))
    changed = frame.copy()
    changed.loc[changed['at'] >= first['at'], ['response_60', 'response_180', 'delayed_60', 'delayed_180']] = 999.
    changed.loc[changed['at'].eq(first['at']), 'outcome_complete'] = False
    future = ns['select_events'](changed, config)
    assert future.controls.tolist() == chosen.controls.tolist()
    assert future.suppressed.tolist() == chosen.suppressed.tolist()
    weights = ns['joint_date_weights']([str(s.session_date) for s in calendar.sessions], 20, 2, 17)
    assert weights.shape == (20, 12)
    assert np.all(weights.sum(axis=1) == 12)


def test_notebook_executes_and_embeds_visible_figures(session_inputs, tmp_path, monkeypatch):  # noqa: F811
    """Execute all cells with controlled inputs and retain two actual PNGs despite Agg."""
    notebook = nbformat.read(NOTEBOOK, 4)
    fixture = tmp_path / 'inputs.pkl'
    fixture.write_bytes(pickle.dumps(session_inputs[:2]))
    for cell in notebook.cells:
        if cell.id == 'parameters':
            cell.source += f'\noutput_directory = Path({str(tmp_path)!r})'
            cell.source += f'\nsettings.update({settings()!r}, report_start="2023-01-02", report_end="2023-01-31")'
        elif cell.id == 'load':
            cell.source = f'import pickle\nwith open({str(fixture)!r}, "rb") as file:\n    snapshot, calendar = pickle.load(file)'
    monkeypatch.setenv('PYTHONPATH', str(ROOT / 'src'))
    monkeypatch.setenv('MPLBACKEND', 'Agg')
    executed = NotebookClient(notebook, timeout=180, kernel_name='python3').execute(cwd=str(ROOT))
    images = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs if 'image/png' in o.get('data', {})]
    assert len(images) == 2
    assert (tmp_path / 'spy-shock-responses.png').stat().st_size > 10000
    payload = json.loads(next(tmp_path.glob('shock-response-*.json')).read_text())
    assert len(payload['summary']) == 96
    assert any(row['status'] == 'unresolved: too few dates' for row in payload['summary'])
    assert all(c.execution_count is None and not c.outputs for c in nbformat.read(NOTEBOOK, 4).cells if c.cell_type == 'code')


def test_joint_date_intervals_preserve_identical_assets_and_known_contrast():
    """Shared date resampling retains a known activity difference and cross-asset equality."""
    ns, config = namespace(), settings()
    dates = ['2023-01-02', '2023-01-03', '2023-01-04', '2023-01-05']
    records = []
    for symbol in config['symbols']:
        for index, day in enumerate(dates):
            for activity, extra in [('ordinary', 0.), ('high', .0002)]:
                row = dict(symbol=symbol, session_date=day, direction='positive', activity=activity)
                for horizon in config['horizons']:
                    for metric in ('signed_response', 'signed_delayed', 'excess_response', 'excess_delayed'):
                        row[f'{metric}_{horizon}'] = .001 * (index + 1) + extra
                records.append(row)
    summary = ns['response_summary'](pd.DataFrame(records), dates, config)
    selected = summary[(summary.direction == 'positive') & (summary.group == 'high minus ordinary')]
    assert selected.mean_bps.to_numpy() == pytest.approx(np.full(len(selected), 2.))
    assert selected.lower_bps.to_numpy() == pytest.approx(np.full(len(selected), 2.))
    assert selected.upper_bps.to_numpy() == pytest.approx(np.full(len(selected), 2.))
    columns = ['mean_bps', 'lower_bps', 'upper_bps', 'status']
    pd.testing.assert_frame_equal(summary[summary.symbol.eq('SPY')][columns].reset_index(drop=True),
                                  summary[summary.symbol.eq('QQQ')][columns].reset_index(drop=True))


def test_no_events_produces_unresolved_groups_without_invented_estimates():
    """An empty event sample remains a readable, explicitly unresolved result."""
    ns, config = namespace(), settings()
    columns = ['symbol', 'direction', 'activity', 'session_date']
    columns += [f'{metric}_{horizon}' for horizon in config['horizons']
                for metric in ('signed_response', 'signed_delayed', 'excess_response', 'excess_delayed')]
    summary = ns['response_summary'](pd.DataFrame(columns=columns), ['2023-01-02', '2023-01-03'], config)
    assert summary.events.eq(0).all()
    assert summary.mean_bps.isna().all()
    assert summary.status.eq('unresolved: too few dates').all()
