"""Backtest runtime narrative through actual execution and retained evidence.

Subject: Scoped backtest, strategy, risk, pending-fill and basket diagnostics.
Level: Integration with independent persisted-evidence assertions.
Collaborators: Real runner, risk pipeline, deterministic broker and DuckDB store.
Guarantees: Correlated actual outcomes, no rolled-back fill claims, unchanged economics.
Non-goals: Full research-service lifecycle, worker liveness or live venue logging.
"""
from datetime import timedelta
import io
import json
import logging

import pytest

from trader.backtest import BacktestRunner, BacktestSpec, RecordedOpenPolicy
from trader.config import build_config
from trader.diagnostics import active
from trader.risk import RiskPipeline
from trader_logging import RuntimeLogger, LogConfig
from trader_standard.risk import NoOpRiskManager
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.backtest.test_recorded_open_execution import BuyOnce, open_capture
from tests.trader.backtest.test_complete_baskets import run_basket_case, ResizeLeg


def replay(store, sink, *, risk=None, max_runs=None, details=True, callback=None):
    """Execute known distinct recorded opens through the public runner."""
    snapshot = open_capture()
    config = build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}})
    return BacktestRunner(config, BacktestSpec(snapshot.start + timedelta(minutes=1),
        snapshot.end, snapshot.timeframe, max_runs=max_runs), strategy=BuyOnce(),
        risk_manager=risk or NoOpRiskManager(), event_store=store, data_snapshot=snapshot,
        execution_policy=RecordedOpenPolicy("full_minute_delay"), initial_cash=1000).run(
            runtime_logger=sink, log_cycle_details=details, progress_callback=callback)


def records(stream):
    """Decode the actual emitted stream rather than constructing expected log objects."""
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_delayed_fill_narrative_matches_retained_account_and_order(tmp_path):
    """Proposal, risk, queue, eligibility and committed fill share IDs and actual prices."""
    stream = io.StringIO()
    sink = RuntimeLogger("test", LogConfig("DEBUG", "json"), stream)
    store = DuckDBEventStore(str(tmp_path / "narrative.duckdb"))
    try:
        result = replay(store, sink)
        logs = records(stream)
        names = [r["event"] for r in logs]
        expected = ["strategy.proposed", "risk.approved", "execution.pending", "execution.eligible", "execution.filled"]
        assert [names.index(name) for name in expected] == sorted(names.index(name) for name in expected)
        events = [next(r for r in logs if r["event"] == name) for name in expected]
        assert len({r["correlation"]["order_id"] for r in events}) == 1
        assert all(r["correlation"]["run_id"] == result.run_id for r in logs)
        assert len({r["correlation"]["operation_id"] for r in logs}) == 1
        fill = events[-1]["fields"]
        row = store.connection().execute('SELECT fill_price,fee_amount FROM fill_events').fetchone()
        assert (fill["fill_price"], fill["fee_amount"]) == row
        assert fill["cash_balance"] == 1000 - row[0] - row[1]
        assert fill["decision_ts"] != fill["fill_ts"]
        assert next(r for r in logs if r["event"] == "backtest.progress")["fields"]["no_trade_cycles"] == 3
        assert sink.failure_count == 0 and not active()
    finally:
        store.close()


def test_logging_threshold_does_not_change_economic_results(tmp_path):
    """Silenced and detailed runs retain equal fills, account and equity paths."""
    outcomes = []
    for level in ("DEBUG", "CRITICAL"):
        store = DuckDBEventStore(str(tmp_path / f"{level}.duckdb"))
        try:
            result = replay(store, RuntimeLogger("test", LogConfig(level, "json"), io.StringIO()))
            fills = store.connection().execute('SELECT fill_qty,fill_price,fee_amount FROM fill_events').fetchall()
            outcomes.append((result.equity_curve, fills, result.net_qty))
        finally:
            store.close()
    assert outcomes[0] == outcomes[1]


def test_ordered_risk_transform_and_rejection_are_visible(tmp_path):
    """Two manager stages report the actual resized quantity and subsequent rejection."""
    class Resize(NoOpRiskManager):
        def evaluate(self, orders, context):
            return [{**o, "qty": 0.5} for o in orders], []

    class Reject(NoOpRiskManager):
        def evaluate(self, orders, context):
            return [], [{**o, "rejection_reason": "test_limit"} for o in orders]

    stream = io.StringIO()
    store = DuckDBEventStore(str(tmp_path / "risk.duckdb"))
    try:
        replay(store, RuntimeLogger("test", LogConfig(format="json"), stream), risk=RiskPipeline([Resize(), Reject()]))
        risk = [r for r in records(stream) if r["event"].startswith("risk.")]
        assert [r["event"] for r in risk] == ["risk.transformed", "risk.rejected"]
        assert [(r["fields"]["before_qty"], r["fields"]["after_qty"]) for r in risk] == [(1, 0.5), (0.5, None)]
        assert [r["fields"]["manager_position"] for r in risk] == [0, 1]
        assert risk[-1]["fields"]["reason_code"] == "test_limit"
        assert not any(r["event"] == "execution.filled" for r in records(stream))
    finally:
        store.close()


@pytest.mark.parametrize("failure", [False, True])
def test_basket_logs_only_committed_legs(tmp_path, monkeypatch, failure):
    """Outer basket rollback cannot leave log claims that any leg filled."""
    stream = io.StringIO()
    sink = RuntimeLogger("test", LogConfig(format="json"), stream)
    monkeypatch.setattr("trader.backtest.core.RuntimeLogger", lambda *args: sink)
    store = DuckDBEventStore(str(tmp_path / "basket.duckdb"))
    original = store.record_event

    def record(kind, payload):
        if failure and kind == "rebalance_executions":
            raise RuntimeError("private error text")
        return original(kind, payload)

    store.record_event = record
    try:
        if failure:
            with pytest.raises(RuntimeError):
                run_basket_case(store)
            assert not any(r["event"] in {"execution.filled", "execution.basket_committed"} for r in records(stream))
            assert records(stream)[-1]["event"] == "backtest.failed"
            assert "private error text" not in stream.getvalue()
        else:
            run_basket_case(store)
            fills = [r for r in records(stream) if r["event"] == "execution.filled"]
            assert len(fills) == 3
            assert all(r["fields"]["cash_balance"] == 597 for r in fills)
            basket = next(r for r in records(stream) if r["event"] == "execution.basket_committed")
            assert basket["fields"]["outcome"] == "filled"
            assert basket["correlation"]["basket_id"]
    finally:
        store.close()


def test_basket_risk_edit_explains_whole_basket_rejection(tmp_path, monkeypatch):
    """Changed risk leg yields an explicit basket exclusion with no false fills."""
    stream = io.StringIO()
    monkeypatch.setattr("trader.backtest.core.RuntimeLogger", lambda *args: RuntimeLogger("test", LogConfig(format="json"), stream))
    store = DuckDBEventStore(str(tmp_path / "reject.duckdb"))
    try:
        run_basket_case(store, risk=ResizeLeg())
        basket = next(r for r in records(stream) if r["event"] == "execution.basket_committed")
        assert basket["fields"]["reason_code"] == "missing_or_transformed_risk_leg"
        assert not any(r["event"] == "execution.filled" for r in records(stream))
    finally:
        store.close()


def test_cancelled_pending_order_and_logger_levels_remain_observable(tmp_path):
    """Replay boundary cancels pending work without mutating process-wide verbosity."""
    stream = io.StringIO()
    logger = logging.getLogger("trader.cycle")
    original_level = logger.level

    def inspect(*args):
        assert logger.level == original_level

    store = DuckDBEventStore(str(tmp_path / "cancel.duckdb"))
    try:
        replay(store, RuntimeLogger("test", LogConfig(format="json"), stream), max_runs=1, callback=inspect)
        cancel = next(r for r in records(stream) if r["event"] == "execution.cancelled")
        assert cancel["fields"]["reason_code"] == "replay_boundary"
        assert logger.level == original_level and not active()
    finally:
        store.close()


def test_concurrent_replays_keep_distinct_run_contexts(tmp_path):
    """Two real replays on separate stores keep their events and state isolated."""
    from concurrent.futures import ThreadPoolExecutor

    def execute(index):
        stream = io.StringIO()
        store = DuckDBEventStore(str(tmp_path / f"concurrent-{index}.duckdb"))
        try:
            result = replay(store, RuntimeLogger("test", LogConfig(format="json"), stream))
            assert not active()
            return result.run_id, records(stream)
        finally:
            store.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(execute, range(2)))
    assert results[0][0] != results[1][0]
    for run_id, logs in results:
        assert {r["correlation"]["run_id"] for r in logs} == {run_id}


def test_broken_diagnostic_sink_does_not_fail_actual_replay(tmp_path):
    """A failed stderr-like stream cannot change fills or prevent completion."""
    class Broken:
        def write(self, text):
            raise OSError("unavailable")

    sink = RuntimeLogger("test", stream=Broken(), fallback=io.StringIO())
    store = DuckDBEventStore(str(tmp_path / "broken.duckdb"))
    try:
        result = replay(store, sink)
        assert result.failed_runs == 0
        assert store.connection().execute('SELECT COUNT(*) FROM fill_events').fetchone()[0] == 1
        assert sink.failure_count > 0 and not active()
    finally:
        store.close()
