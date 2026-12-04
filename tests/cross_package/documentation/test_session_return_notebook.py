"""Executable session-return notebook and its platform data boundary.

Subject: Researcher-visible notebook calculations and retained-data loading.
Level: Documentation integration and focused numerical contracts.
Collaborators: Actual notebook cells, Trader session grid, pandas, nbclient;
    explicitly synthetic prices, with optional isolated real PostgreSQL retention.
Guarantees: Cells execute, dates remain causal, losses share the same observations,
    unavailable inputs stay explicit, and the shipped notebook remains output-free.
Non-goals: Historical dataset qualification, statistical significance, profitability.
"""

from datetime import date, datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import pickle
from uuid import uuid4

from nbclient import NotebookClient
import nbformat
import pandas as pd
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from tests.cross_package.qualification.support.development_postgres import WORKTREE_TEST_ENV
from tests.cross_package.qualification.support.postgres_verification import verification_mode_enabled
from trader.market_data.equity.corporate_actions import CorporateActionEvidence
from trader.market_data.equity.sessions import ExchangeCalendar
from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader.market_data.queries.domain import BarRecord
from trader_research.infrastructure.postgres import read_only_research_dsn


ROOT = Path(__file__).resolve().parents[3]
NOTEBOOK = ROOT / "notebooks/research/session_return_research.ipynb"


def notebook_namespace():
    """Read the shipped calculation definitions rather than a duplicate implementation."""
    namespace = {}
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for cell in notebook.cells:
        if cell.id in {"imports", "observation-functions", "model-functions", "scoring-functions"}:
            exec(compile(cell.source, f"{NOTEBOOK}:{cell.id}", "exec"), namespace)
    return namespace


@pytest.fixture(scope="module")
def session_inputs():
    """Build twelve explicitly synthetic full sessions with a known linear relation."""
    extracted = datetime(2026, 1, 1, tzinfo=timezone.utc)
    days = [date(2023, 1, 2) + timedelta(days=i) for i in range(17)
            if (date(2023, 1, 2) + timedelta(days=i)).weekday() < 5][:12]
    calendar = ExchangeCalendar.from_local_records(
        [{"date": str(day), "open": "09:30", "close": "16:00"} for day in days],
        source="synthetic controlled calendar", extracted_at=extracted,
        start_date=days[0], end_date=days[-1],
    )
    source = EquitySnapshotSource(
        "synthetic", "https://example.test/bars", "synthetic", "raw", "interval_start",
        extracted, (("SPY", "synthetic-spy"), ("QQQ", "synthetic-qqq")), extracted,
        str(days[0]), "synthetic no-action coverage",
    )
    bars = []
    for symbol in ("SPY", "QQQ"):
        previous_close = 100.0
        for index, session in enumerate(calendar.sessions):
            morning = ((index % 5) - 2) * 0.002
            pre_close = morning * 0.7
            closing = 0.0002 + 0.5 * morning
            opening = previous_close
            for minute in range(390):
                if minute < 30:
                    change = morning * (minute + 1) / 30
                elif minute < 360:
                    change = morning + (pre_close - morning) * (minute - 29) / 330
                else:
                    change = pre_close + closing * (minute - 359) / 30
                close = previous_close * math.exp(change)
                bars.append(BarRecord(symbol, "1Min", session.opens_at + timedelta(minutes=minute),
                                      opening, max(opening, close), min(opening, close), close,
                                      100, 1, None, "synthetic"))
                opening = close
            previous_close = close
    snapshot = EquitySnapshot(source, "1Min", calendar.sessions[0].opens_at,
                              calendar.sessions[-1].closes_at, tuple(bars))
    actions = CorporateActionEvidence("synthetic", "1", extracted, snapshot.start, snapshot.end,
                                      ("synthetic-spy", "synthetic-qqq"), True, ())
    return snapshot, calendar, actions


@pytest.fixture
def analysis(session_inputs):
    """Load real notebook functions and real Trader session grid over controlled inputs."""
    namespace = notebook_namespace()
    snapshot, calendar, actions = session_inputs
    labels = namespace["raw_session_labels"](snapshot, calendar)
    table = namespace["observation_table"](labels, ("SPY", "QQQ"))
    return namespace, table


def forecast(namespace, table):
    """Use a short declared window suitable for the controlled twelve-session fixture."""
    return namespace["rolling_forecasts"](
        table, "morning_return", start=date(2023, 1, 2), end=date(2023, 1, 31), window=4, min_pairs=3,
    )


def test_notebook_known_relation_and_training_boundaries(analysis):
    """OLS recovers the known slope and every fitted target precedes its forecast."""
    namespace, table = analysis
    forecasts = forecast(namespace, table)
    fitted = forecasts[forecasts.status.eq("forecast")]
    assert len(fitted) > 0
    assert fitted.slope.tolist() == pytest.approx([0.5] * len(fitted))
    assert fitted.intercept.tolist() == pytest.approx([0.0002] * len(fitted))
    assert (fitted.training_target_available_at < fitted.forecast_available_at).all()
    assert (fitted.training_window_end < fitted.session_date).all()
    assert fitted.training_count.max() == 4
    assert "insufficient_history" in forecasts.status.values
    scores = namespace["score_forecasts"](forecasts, table)
    summary = namespace["summarise_scores"](scores)
    assert (summary.skill_vs_mean > 0.99).all()


def test_current_and_future_targets_cannot_change_an_existing_forecast(analysis):
    """Poisoning current/later targets changes scores but leaves the existing forecast intact."""
    namespace, table = analysis
    before = forecast(namespace, table)
    target_day = table.session_date.unique()[7]
    altered = table.copy(deep=True)
    altered.loc[altered.session_date >= target_day, "closing_return"] = 999.0
    after = forecast(namespace, altered)
    pd.testing.assert_frame_equal(before[before.session_date <= target_day], after[after.session_date <= target_day])
    missing = table.copy(deep=True)
    mask = missing.session_date.eq(target_day)
    missing.loc[mask, "closing_return"] = float("nan")
    missing.loc[mask, "closing_return_exclusions"] = "missing_completed_reference"
    forecasts = forecast(namespace, missing)
    pd.testing.assert_frame_equal(before[before.session_date <= target_day], forecasts[forecasts.session_date <= target_day])
    scored = namespace["score_forecasts"](forecasts, missing)
    assert set(scored.loc[scored.session_date.eq(target_day), "score_status"]) == {"target_unavailable"}


def test_late_available_target_and_missing_pairs_do_not_expand_window(analysis):
    """A late outcome is unavailable for training; older rows never replace missing window pairs."""
    namespace, table = analysis
    changed = table.copy(deep=True)
    target_day = table.session_date.unique()[7]
    previous_days = sorted(table.session_date.unique())[3:7]
    changed.loc[changed.session_date.isin(previous_days[:2]), "closing_return_exclusions"] = "missing_minute"
    changed.loc[changed.session_date.eq(previous_days[2]), "closing_return_available_at"] += pd.Timedelta(days=20)
    result = forecast(namespace, changed)
    rows = result[result.session_date.eq(target_day)]
    assert rows.training_count.tolist() == [1, 1]
    assert rows.status.tolist() == ["insufficient_history", "insufficient_history"]


def test_duplicate_sessions_and_zero_predictor_variation_are_explicit(analysis):
    """Duplicate dates fail; a constant predictor reports an unidentifiable fit."""
    namespace, table = analysis
    with pytest.raises(ValueError, match="Duplicate"):
        forecast(namespace, pd.concat([table, table.iloc[:1]], ignore_index=True))
    changed = table.copy(deep=True)
    changed["morning_return"] = 0.0
    result = forecast(namespace, changed)
    assert "no_predictor_variation" in result.status.values
    assert not result.status.eq("forecast").any()


def test_notebook_requires_explicit_database_and_dataset():
    """Missing settings fail before I/O; connection options preserve the selected schema."""
    namespace = notebook_namespace()
    with pytest.raises(ValueError, match="TRADER_RESEARCH_DSN"):
        read_only_research_dsn("")
    with pytest.raises(ValueError, match="Select a snapshot_id"):
        namespace["load_equity_snapshot"]("", "")
    options = psycopg.conninfo.conninfo_to_dict(read_only_research_dsn("dbname=example options='-c search_path=chosen'"))
    assert "search_path=chosen" in options["options"]
    assert "default_transaction_read_only=on" in options["options"]


def test_session_return_notebook_executes_with_explicit_controlled_inputs(session_inputs, tmp_path, monkeypatch):
    """Execute every analysis/output cell with visible fixture injection and inspect its export."""
    original = NOTEBOOK.read_bytes()
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    fixture_path = tmp_path / "controlled-inputs.pkl"
    fixture_path.write_bytes(pickle.dumps(session_inputs[:2]))
    for cell in notebook.cells:
        if cell.id == "parameters":
            cell.source += '\nscore_start = date(2023, 1, 2)\nscore_end = date(2023, 1, 31)\nlookback_sessions = 4\nminimum_pairs = 3\n'
            cell.source += 'settings.update(score_start=str(score_start), score_end=str(score_end), lookback_sessions=4, minimum_pairs=3)'
        if cell.id == "inventory":
            cell.source = 'print("CONTROLLED SYNTHETIC VERIFICATION: database reads injected by the test")'
            cell.source += f'\nimport pickle\nwith open({str(fixture_path)!r}, "rb") as fixture_file:\n    controlled_inputs = pickle.load(fixture_file)'
            cell.source += '\nload_equity_snapshot = lambda dsn, snapshot_id: controlled_inputs[0]'
            cell.source += '\nload_exchange_calendar = lambda path: controlled_inputs[1]'
    monkeypatch.setenv("PYTHONPATH", str(ROOT / "src"))
    monkeypatch.setenv("MPLBACKEND", "Agg")
    executed = NotebookClient(notebook, timeout=60, kernel_name="python3").execute(cwd=str(tmp_path))
    for cell in executed.cells:
        if cell.cell_type == "code":
            assert not any(output.output_type == "error" for output in cell.outputs)
    output = json.loads(next((tmp_path / "artifacts/session_return_research").glob("*.json")).read_text())
    assert output["settings"]["interpretation"] == "exploratory_association"
    assert output["estimator"]["class"] == "sklearn.linear_model.LinearRegression"
    assert len(output["summary"]) == 4
    assert all(row["scored_sessions"] > 0 for row in output["summary"])
    assert NOTEBOOK.read_bytes() == original


@pytest.mark.postgres
def test_notebook_loads_exact_retained_inputs_from_postgres(session_inputs, request, tmp_path):
    """Notebook reads its actual Trader dataset references from a separate, cleaned-up schema."""
    namespace = notebook_namespace()
    if WORKTREE_TEST_ENV in os.environ:
        if verification_mode_enabled() or any(k.startswith("PG_TEST_") for k in os.environ):
            raise pytest.UsageError("Select either a worktree or a release verification database.")
        postgres_settings = request.getfixturevalue("development_postgres_settings")
    else:
        postgres_settings = request.getfixturevalue("postgres_settings")
    schema = "session_notebook_" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            retention = PostgresEquitySnapshotStore(connection)
            retention.install_schema()
            snapshot, calendar, actions = session_inputs
            retention.save(snapshot)
            dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
            calendar_path = tmp_path / "calendar.json"
            calendar_path.write_text(json.dumps(calendar.to_dict()))
            loaded = (namespace["load_equity_snapshot"](dsn, snapshot.snapshot_id),
                      namespace["load_exchange_calendar"](calendar_path))
            assert loaded == session_inputs[:2]
            with psycopg.connect(read_only_research_dsn(dsn)) as reader:
                assert reader.execute("SHOW transaction_read_only").fetchone()[0] == "on"
        finally:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def test_raw_returns_keep_overnight_gap_and_missing_minutes(session_inputs):
    """Raw predictors include overnight gaps; a missing afternoon bar cannot erase morning data."""
    from dataclasses import replace

    namespace = notebook_namespace()
    snapshot, calendar, _ = session_inputs
    day = calendar.sessions[5]
    missing_at = day.opens_at + timedelta(minutes=120)
    bars = tuple(replace(bar, open=bar.open * 0.98, high=bar.high * 0.98,
                         low=bar.low * 0.98, close=bar.close * 0.98)
                 if day.opens_at <= bar.ts < day.closes_at else bar
                 for bar in snapshot.bars if bar.ts != missing_at)
    changed = replace(snapshot, bars=bars)
    baseline = namespace["observation_table"](namespace["raw_session_labels"](snapshot, calendar), ("SPY",))
    actual = namespace["observation_table"](namespace["raw_session_labels"](changed, calendar), ("SPY",))
    before = baseline[baseline.session_date.eq(day.session_date)].iloc[0]
    after = actual[actual.session_date.eq(day.session_date)].iloc[0]
    assert after.morning_return == pytest.approx(before.morning_return + math.log(0.98))
    assert after.morning_return_exclusions == ""
    assert "missing_minute" in after.pre_close_return_exclusions
    assert after.closing_return == pytest.approx(before.closing_return)
