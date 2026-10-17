"""Observable replay scale and backend producer convention qualification.

Subject: Whole-run logging volume, economic parity and measured overhead.
Level: In-process integration and source-boundary contract.
Collaborators: Actual runner, immutable synthetic bars, no-op strategy/risk/store,
real common formatter and measured in-memory sink. No database or venue.
Guarantees: 100,000 real decisions produce bounded INFO with unchanged outcomes;
repeated median overhead excludes measured sink writes, but includes formatting.
Non-goals: Persistence throughput, scientific validity or production filesystem cost.
"""

from dataclasses import replace
from datetime import timedelta
import io
import json
import math
import os
from pathlib import Path
from statistics import median
from time import perf_counter, process_time

import pytest

from trader.backtest import BacktestRunner, BacktestSpec
from trader.config import build_config
from trader.event_store import NoOpEventStore
from trader_logging import LogConfig, RuntimeLogger
from trader_standard.risk import NoOpRiskManager
from trader_standard.strategies.noop import NoOpStrategy
from tests.trader.market_data.test_snapshots import capture


class MeasuredStream(io.StringIO):
    """Retain actual rendered evidence and measure sink-only calls separately."""

    def __init__(self):
        super().__init__()
        self.sink_seconds = 0.0

    def write(self, value):
        """Measure real in-memory delivery without excluding renderer work."""
        start = perf_counter()
        try:
            return super().write(value)
        finally:
            self.sink_seconds += perf_counter() - start

    def flush(self):
        """Include flushing in the reported sink cost."""
        start = perf_counter()
        try:
            return super().flush()
        finally:
            self.sink_seconds += perf_counter() - start


@pytest.mark.skipif(os.getenv("TRADER_QUALIFY_LOG_SCALE") != "1",
                    reason="Explicit repeated 100,000-decision performance qualification")
def test_large_replay_volume_parity_and_overhead(tmp_path):
    """Alternating disabled/INFO trials meet the contract's five-percent budget."""
    count = 100_000
    base = capture()
    bars = tuple(replace(base.bars[0], ts=base.start + timedelta(minutes=i))
                 for i in range(count + 1))
    snapshot = replace(base, bars=bars, end=bars[-1].ts)
    config = build_config({"market_data": {"symbols": ["SPY"], "asset_class": "stocks"},
                           "broker": {"type": "noop"}})
    spec = BacktestSpec(snapshot.start + timedelta(minutes=1), snapshot.end, "1Min")
    timings = {"CRITICAL": [], "INFO": []}
    samples = []
    expected = None
    for repetition in range(3):
        for level in (("CRITICAL", "INFO") if repetition % 2 == 0 else ("INFO", "CRITICAL")):
            stream = MeasuredStream()
            sink = RuntimeLogger("qualification.scale", LogConfig(level, "json"), stream)
            runner = BacktestRunner(config, spec, strategy=NoOpStrategy(),
                risk_manager=NoOpRiskManager(), event_store=NoOpEventStore(), data_snapshot=snapshot)
            cpu_start = process_time()
            start = perf_counter()
            result = runner.run(runtime_logger=sink)
            elapsed = perf_counter() - start
            cpu_seconds = process_time() - cpu_start
            timings[level].append(elapsed - stream.sink_seconds)
            assert result.total_runs == count and result.failed_runs == 0
            economics = (result.net_qty, result.equity_curve)
            if expected is None:
                expected = economics
            assert economics == expected
            assert sink.failure_count == 0
            rows = [json.loads(line) for line in stream.getvalue().splitlines()]
            if level == "INFO":
                progress = [row for row in rows if row["event"] == "backtest.progress"]
                assert progress[-1]["fields"]["no_trade_cycles"] == count
                assert progress[-1]["fields"]["processed"] == count
                assert len(progress) <= math.ceil(elapsed / 5) + 1
                assert len(rows) <= math.ceil(elapsed / 5) + 25
                assert {row["correlation"]["run_id"] for row in rows} == {result.run_id}
            else:
                assert rows == []
            samples.append({"level": level, "elapsed_seconds": elapsed,
                "sink_seconds": stream.sink_seconds, "cpu_seconds": cpu_seconds,
                "lines": len(rows), "decisions": count})
            print(json.dumps(samples[-1]), flush=True)
            (tmp_path / f"{level}-{repetition}.jsonl").write_text(stream.getvalue())
    overhead = median(timings["INFO"]) / median(timings["CRITICAL"]) - 1
    report = {"samples": samples, "median_seconds_excluding_sink": {
        level: median(values) for level, values in timings.items()},
        "overhead_fraction": overhead, "budget_fraction": .05}
    (tmp_path / "scale-report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report))
    assert overhead <= .05, report


def test_owned_backend_producers_have_no_competing_stdlib_renderers():
    """Inventoried backend sources cannot reinstall removed logger/configuration paths."""
    root = Path(__file__).resolve().parents[3]
    sources = [root / "src" / name for name in ("trader", "trader_standard", "trader_mlflow", "trader_research",
        "trader_console_api", "trader_agents", "trader_mcp")]
    files = [path for source in sources for path in source.rglob("*.py")]
    files += [root / name for name in ("run_operator.py", "run_order_recovery.py",
        "examples/run_library_trader_service.py", "examples/run_injected_trader_service.py")]
    forbidden = ("logging.basicConfig(", "logging.getLogger(", "ReplayAwareLogger")
    # The MCP SDK handler projects static safe events through the shared emitter.
    exemptions = {("src/trader_mcp/observability/console.py", "logging.getLogger(")}
    violations = [(str(path.relative_to(root)), token)
                  for path in files for token in forbidden
                  if token in path.read_text()
                  and (str(path.relative_to(root)), token) not in exemptions]
    assert violations == []
