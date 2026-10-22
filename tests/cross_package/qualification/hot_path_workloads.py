"""Real execution workloads and measurement adapters for hot-path qualification.

Synthetic prices and declared strategies isolate engineering performance from
scientific model quality. Persistence, risk, execution and managed admission are real.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import math
from time import perf_counter

from trader.backtest import BacktestRunner, BacktestSpec, BacktestAssumptions, FeeAssumptions
from trader.config import build_config
from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource
from trader.market_data.queries.domain import BarRecord
from tests.support.runtime_harness import ExecutionHarness
from trader_standard.risk import NoOpRiskManager


START = datetime(2026, 1, 5, 15, tzinfo=timezone.utc)


def snapshot(count: int, symbols=("DEMO",), warmup=257) -> EquitySnapshot:
    """Retain explicitly synthetic minute inputs, including unchanged warmup."""
    records = tuple(BarRecord(symbol, "1Min", START + timedelta(minutes=i),
        100 + 2 * math.sin(i / 5), 103, 97, 100 + 2 * math.sin(i / 5), 1000, 1,
        None, "hot_path_fixture") for symbol in symbols for i in range(-warmup, count))
    source = EquitySnapshotSource(provider="hot_path_fixture", endpoint="https://example.test/hot-path",
        feed="synthetic", adjustment="raw", timestamp_convention="interval_start", extracted_at=START,
        security_ids=tuple((s, "fixture-" + s) for s in symbols), identity_observed_at=START,
        symbol_mapping_asof="2026-01-05", corporate_action_policy="synthetic; no actions")
    return EquitySnapshot(source, "1Min", START - timedelta(minutes=warmup),
                          START + timedelta(minutes=count - 1), records)


class ClockRuntimeStrategy(ExecutionHarness):
    """Make one alternating market proposal every ten decisions per universe member."""

    strategy_id = "hot-path-clock"

    def __init__(self, symbols, scope):
        self.symbols = symbols
        self.scope = scope

    @property
    def decision_scope(self):
        """Use the explicitly selected production decision scheduling policy."""
        return self.scope

    def generate_orders(self, *, decision_ts, **kwargs):
        """Submit known-count intents using the historical clock, never wall time."""
        index = int((decision_ts - START).total_seconds() / 60)
        if index % 10:
            return []
        return [{"symbol": s, "side": "buy" if index % 20 == 0 else "sell",
                 "qty": 1, "order_type": "market"} for s in self.symbols]


def maintained_signals():
    """Exercise the maintained SMA, EMA and RSI implementations without math substitutions."""
    from trader_standard.indicators import SmaIndicator, EmaIndicator, RsiIndicator
    from trader_standard.signals import SmaCrossoverSignal, EmaCrossoverSignal, RsiThresholdSignal
    return (SmaCrossoverSignal(SmaIndicator(32), SmaIndicator(256)),
            EmaCrossoverSignal(EmaIndicator(32), EmaIndicator(256)),
            RsiThresholdSignal(RsiIndicator(256)))


def runner(store, data, workload):
    """Construct the real replay with identical economics and evidence switches."""
    symbols = tuple(s for s, _ in data.source.security_ids)
    if workload == "signals":
        from trader_standard.strategies.policy_driven import (
            LongFlatSignalRuntimeStrategy, SignalThresholdEntryPolicy, SignalThresholdExitPolicy)
        signals = maintained_signals()
        strategy = LongFlatSignalRuntimeStrategy(strategy_id="hot-path-signals", symbols=symbols,
            asset_class="stocks", timeframe="1Min", signals=signals, primary_signal=signals[0].name,
            entry_policy=SignalThresholdEntryPolicy((signals[0].name,)),
            exit_policy=SignalThresholdExitPolicy((signals[0].name,)))
    else:
        strategy = ClockRuntimeStrategy(symbols, "universe_snapshot" if workload == "universe" else "per_symbol")
    return BacktestRunner(build_config({"market_data": {"asset_class": "stocks", "symbols": list(symbols)}}),
        BacktestSpec(START, data.end, "1Min"), strategy=strategy, risk_manager=NoOpRiskManager(),
        event_store=store, data_snapshot=data, initial_cash=1_000_000, run_id="hot_path_run",
        started_at=START, assumptions=BacktestAssumptions(fees=FeeAssumptions(fixed_per_order=.01)))


class TimedCursor:
    """Measure result transfer separately from SQL execution without changing rows."""

    def __init__(self, raw, measurement):
        self.raw, self.measurement = raw, measurement

    def fetchall(self):
        """Preserve the complete real database response and account for its transfer."""
        start = perf_counter()
        result = self.raw.fetchall()
        self.measurement.seconds["fetch"] += perf_counter() - start
        self.measurement.counts["rows_fetched"] += len(result)
        return result

    def execute(self, query, *args, **kwargs):
        """Include cursor-style reads used by risk and halt state helpers."""
        self.measurement.measure(self.raw.execute, query, *args, **kwargs)
        return self

    def __enter__(self):
        self.raw.__enter__()
        return self

    def __exit__(self, *args):
        return self.raw.__exit__(*args)

    def __getattr__(self, name):
        return getattr(self.raw, name)


class TimedConnection:
    """Count real SQL calls; this is instrumentation, not a fake event store."""

    def __init__(self, raw):
        self.raw = raw
        self.counts = Counter()
        self.seconds = Counter()

    def execute(self, query, *args, **kwargs):
        """Measure SQL wait and leave transaction/autocommit behavior untouched."""
        return TimedCursor(self.measure(self.raw.execute, query, *args, **kwargs), self)

    def cursor(self, *args, **kwargs):
        """Preserve cursor lifecycle while observing queries and result transfer."""
        return TimedCursor(self.raw.cursor(*args, **kwargs), self)

    def measure(self, operation, query, *args, **kwargs):
        """Account for one actual SQL call on either supported connection surface."""
        text = query if isinstance(query, str) else query.as_string(self.raw)
        kind = "read" if text.lstrip().upper().startswith("SELECT") else "write"
        if "FROM order_events ORDER BY" in text:
            self.counts["risk_history_reads"] += 1
        start = perf_counter()
        cursor = operation(query, *args, **kwargs)
        self.seconds[kind] += perf_counter() - start
        self.counts[kind] += 1
        return cursor

    def __getattr__(self, name):
        return getattr(self.raw, name)


def managed_trial(events, dsn, data):
    """Admit and execute the public custom-Python tutorial at the larger bar count."""
    import psycopg
    from examples.python_research_journey import execute_trial, submit_revision, require
    from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
    from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
    from trader_research.data import bind_retained_equity_snapshot, build_replay_data_identity
    with psycopg.connect(dsn, autocommit=True) as connection:
        captures = PostgresEquitySnapshotStore(connection)
        captures.install_schema()
        captures.save(data)
        records = tuple(b for b in data.bars if b.ts >= START)
        manifest = {"dataset_id": "hot-path", "symbols": ["DEMO"], "asset_class": "stocks",
            "timeframe": "1Min", "time_range": {"start": START.isoformat(), "end": data.end.isoformat()},
            "total_rows": len(records), "complete": True, "source_filter": None,
            "replay_data_identity": build_replay_data_identity(records, provider="hot_path_fixture",
                source_policy="observed", asset_class="stocks", symbols=("DEMO",), timeframe="1Min",
                inspected_at=START).to_dict()}
        manifest = bind_retained_equity_snapshot(manifest, data)
        artifacts = PostgresResearchArtifactStore(dsn=dsn)
        try:
            strategy = require(submit_revision(artifacts, "strategy", 101,
                ({"symbol": "DEMO", "side": "buy", "qty": 4, "order_type": "market"},)),
                "implementation_validation_report")
            risk = require(submit_revision(artifacts, "risk_manager", 2,
                ({"symbol": "DEMO", "side": "buy", "qty": 2, "order_type": "market"},)),
                "implementation_validation_report")
            return execute_trial(artifacts, events, captures, manifest, strategy, risk,
                                 "hot_path_run")["bundle"]["result"]
        finally:
            artifacts.close()
