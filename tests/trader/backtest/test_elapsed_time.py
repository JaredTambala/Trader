"""Monotonic replay duration independent of historical identity and wall clocks.

Subject: BacktestRunner timing on completed, empty and exceptional paths.
Level: Integration through real replay and persisted evidence.
Collaborators: Real strategy/broker and DuckDB store; controlled clocks and log sinks.
Guarantees: Wall-clock jumps cannot alter duration, historical fills or run identity.
Non-goals: Performance measurement (the separate PostgreSQL campaign owns that).
"""

from datetime import datetime, timedelta, timezone
import io
import json
from itertools import chain, repeat

import pytest

from trader.backtest import BacktestRunner, BacktestSpec, RecordedOpenPolicy, serialize_backtest_result
from trader.config import build_config
from trader.identifiers import deterministic_run_session_id
from trader_logging import LogConfig, RuntimeLogger
from trader_standard.risk import NoOpRiskManager
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.test_recorded_open_execution import BuyOnce, open_capture


@pytest.mark.parametrize("outcome", ["completed", "no_symbols", "no_bars", "failed"])
@pytest.mark.parametrize("format", ["human", "json"])
@pytest.mark.parametrize("wall_year", [2000, 2040])
@pytest.mark.parametrize("injected", [False, True])
def test_elapsed_duration_is_separate_from_wall_and_market_clocks(tmp_path, monkeypatch, outcome, format, wall_year, injected):
    """Every exit reports elapsed seconds even when wall time moves across the historical start."""
    historical_start = datetime(2026, 1, 5, tzinfo=timezone.utc)
    ticks = chain((50.0,), repeat(52.5))
    monkeypatch.setattr("trader.backtest.core.perf_counter", lambda: next(ticks))
    wall_starts = iter(()) if injected else iter((historical_start,))

    class WallClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return next(wall_starts, datetime(wall_year, 1, 1, tzinfo=timezone.utc))

    monkeypatch.setattr("trader.backtest.core.datetime", WallClock)
    snapshot = open_capture()
    start = snapshot.end + timedelta(days=1) if outcome == "no_bars" else snapshot.start + timedelta(minutes=1)
    end = start + timedelta(minutes=4) if outcome == "no_bars" else snapshot.end
    stream = io.StringIO()
    sink = RuntimeLogger("duration", LogConfig("INFO", format), stream)
    store = DuckDBEventStore(str(tmp_path / "elapsed.duckdb"))
    runner = BacktestRunner(build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}}),
        BacktestSpec(start, end, "1Min"), strategy=BuyOnce(), risk_manager=NoOpRiskManager(),
        symbols=[] if outcome == "no_symbols" else ["SPY"], event_store=store, data_snapshot=None if outcome == "no_bars" else snapshot,
        started_at=historical_start if injected else None, initial_cash=1000,
        execution_policy=RecordedOpenPolicy("full_minute_delay"))

    def fail(*args):
        raise RuntimeError("controlled interruption")

    try:
        if outcome == "failed":
            with pytest.raises(RuntimeError, match="controlled interruption"):
                runner.run(runtime_logger=sink, progress_callback=fail)
        else:
            result = runner.run(runtime_logger=sink)
            assert result.duration_seconds == 2.5
            assert serialize_backtest_result(result)["duration_seconds"] == 2.5
            assert result.run_id == deterministic_run_session_id("backtest", historical_start)
            if outcome == "completed":
                assert result.started_at == historical_start
                assert result.finished_at.year == wall_year
                assert result.trades[0].raw_fill_price == 120
                assert result.trades[0].fill_ts == snapshot.start + timedelta(minutes=2)
            else:
                assert result.total_runs == 0 and result.trades == ()
        event = "backtest.failed" if outcome == "failed" else "backtest.completed"
        if format == "json":
            records = [json.loads(line) for line in stream.getvalue().splitlines()]
            assert next(row for row in records if row["event"] == event)["fields"]["duration_seconds"] == 2.5
        else:
            line = next(line for line in stream.getvalue().splitlines() if event in line)
            assert json.loads(line.split(" fields=", 1)[1])["duration_seconds"] == 2.5
    finally:
        store.close()
