"""Committed backtest publication under delayed and failed final writes.

Subject: Core result receipt, publication barriers and fresh-process evidence.
Level: Guarded PostgreSQL integration with actual runner, writer and readers.
Collaborators: Real PostgreSQL; controlled final-commit delay/failure and log sink.
Guarantees: Computed work cannot publish success; reopening verifies the same prefix.
Non-goals: Scientific validation, process resume or release-scale performance.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import timedelta
import io
import json
import os
import subprocess
import sys
from threading import Event
from time import perf_counter

import pytest

from trader.backtest import (BacktestRunner, BacktestSpec, RecordedOpenPolicy,
                             load_backtest_completion, read_backtest_persistence, require_backtest_completion)
from trader.config import build_config
from trader.event_store import BufferedEventStore, PostgresEventStore
from trader.event_store.evidence import WriterLimits
from trader.event_store.evidence.postgres import PostgresGroupSink
from trader_logging import LogConfig, RuntimeLogger
from trader_standard.risk import NoOpRiskManager
from tests.trader.backtest.test_recorded_open_execution import BuyOnce, open_capture, run_open_case
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store

pytestmark = pytest.mark.postgres


def _runner(store):
    snapshot = open_capture()
    return BacktestRunner(build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}}),
        BacktestSpec(snapshot.start + timedelta(minutes=1), snapshot.end, "1Min"),
        strategy=BuyOnce(), risk_manager=NoOpRiskManager(), event_store=store,
        data_snapshot=snapshot, execution_policy=RecordedOpenPolicy("full_minute_delay", 2), initial_cash=1000)


@pytest.mark.parametrize("outcome", ["commit", "failure", "timeout"])
def test_final_commit_gates_return_and_completion_logs(action_store, outcome):
    """Fully computed, readable fills do not constitute success before the final lifecycle commit."""
    reader, dsn = action_store
    entered, release = Event(), Event()

    class HeldCompletion(PostgresGroupSink):
        def commit(self, groups):
            if any(w.event_type == "__run_session_finish__" and w.thaw()["status"] == "success"
                   for group in groups for w in group.writes):
                entered.set()
                assert release.wait(10)
                if outcome == "failure":
                    raise RuntimeError("Controlled final commit failure")
            super().commit(groups)

    store = BufferedEventStore(PostgresEventStore(dsn=dsn),
        writer_factory=lambda stream, owner: HeldCompletion(lambda: PostgresEventStore(dsn=dsn), stream, owner),
        limits=WriterLimits(drain_timeout_seconds=.3 if outcome == "timeout" else 10))
    logs = io.StringIO()
    sink = RuntimeLogger("completion", LogConfig("INFO", "json"), logs)
    try:
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(_runner(store).run, runtime_logger=sink)
            try:
                assert entered.wait(5)
                held_at = perf_counter()
                run_id, status = reader.connection().execute("SELECT run_id, status FROM runs").fetchone()
                assert status == "started"
                prefix = read_backtest_persistence(reader, run_id)
                assert prefix["status"] == "started" and prefix["completion"] is None
                assert prefix["binding"]["mode"] == "ordered"
                assert prefix["committed_sequence"] > prefix["binding"]["after_sequence"]
                assert reader.connection().execute("SELECT raw_fill_price FROM fill_events").fetchone() == (130,)
                with pytest.raises(ValueError, match="successful committed lifecycle"):
                    load_backtest_completion(reader, run_id)
                assert not future.done()
                assert "backtest.completed" not in logs.getvalue()
                if outcome == "timeout":
                    with pytest.raises(RuntimeError, match="drain_timeout"):
                        future.result(5)
                else:
                    release.set()
                    if outcome == "failure":
                        with pytest.raises(RuntimeError):
                            future.result(5)
                    else:
                        result = future.result(5)
                        assert result.duration_seconds >= perf_counter() - held_at
                        require_backtest_completion(reader, run_id, result.completion)
                        assert result.completion.required_sequence < store.health().committed_sequence
            finally:
                release.set()
        records = [json.loads(line) for line in logs.getvalue().splitlines()]
        phases = [row["fields"]["phase"] for row in records if row["event"] == "backtest.progress"]
        assert "draining" in phases
        assert ("committed" in phases) == (outcome == "commit")
        assert any(row["event"] == "backtest.completed" for row in records) == (outcome == "commit")
        assert sink.failure_count == 0
    finally:
        release.set()
        try:
            store.close()
        except RuntimeError:
            assert outcome != "commit"


def test_receipt_reopens_in_fresh_process_and_rejects_identity_or_watermark_drift(action_store):
    """The reopened prefix contains the actual order/fill/account evidence; forged receipts fail."""
    reader, dsn = action_store
    store = BufferedEventStore(PostgresEventStore(dsn=dsn),
        writer_factory=lambda stream, owner: PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), stream, owner))
    try:
        result, _, _ = run_open_case(store, RecordedOpenPolicy("full_minute_delay", 2))
    finally:
        store.close()
    code = """
import json, os
from dataclasses import asdict
from trader.backtest import load_backtest_completion
from trader.event_store import PostgresEventStore
from trader.portfolio import Portfolio
store = PostgresEventStore(dsn=os.environ['COMPLETION_TEST_DSN'])
try:
    receipt = load_backtest_completion(store, os.environ['COMPLETION_RUN_ID'])
    fills = store.connection().execute('SELECT raw_fill_price FROM fill_events').fetchall()
    orders = store.connection().execute('SELECT count(*) FROM order_events').fetchone()[0]
    print(json.dumps({'receipt': asdict(receipt), 'cash': Portfolio.from_event_store(store).cash_balance,
                     'fills': fills, 'orders': orders}))
finally:
    store.close()
"""
    process = subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, text=True,
        env={**os.environ, "COMPLETION_TEST_DSN": dsn, "COMPLETION_RUN_ID": result.run_id}, timeout=30)
    reopened = json.loads(process.stdout)
    assert reopened["receipt"] == asdict(result.completion)
    assert reopened["cash"] == 870 and reopened["fills"] == [[130]] and reopened["orders"] > 0
    with pytest.raises(ValueError, match="does not match"):
        require_backtest_completion(reader, result.run_id, replace(result.completion, run_id="other"))
    reader.connection().execute("UPDATE evidence_streams SET committed_sequence=0 WHERE stream_id=%s",
                                (result.completion.stream_id,))
    with pytest.raises(ValueError, match="not committed"):
        load_backtest_completion(reader, result.run_id)


def test_metrics_publication_requires_receipt(action_store, monkeypatch):
    """A result without a matching durable receipt cannot become a Console metrics artifact."""
    from trader.backtest import persist_backtest_result
    reader, _ = action_store
    result, _, _ = run_open_case(reader, RecordedOpenPolicy("full_minute_delay", 2))
    monkeypatch.setattr("trader.backtest.persistence.build_event_store", lambda config: reader)
    with pytest.raises(ValueError, match="does not match"):
        persist_backtest_result(result.run_id, replace(result, completion=None), build_config({}))


def test_outer_transaction_cannot_claim_committed_replay(action_store):
    """Caller-owned SQL transactions cannot turn read-your-writes into completion evidence."""
    store, _ = action_store
    with store.transaction(), pytest.raises(ValueError, match="enclosing transaction"):
        _runner(store).run()
    assert store.connection().execute("SELECT count(*) FROM runs").fetchone() == (0,)


def test_buffered_comparisons_return_only_after_all_reports_commit(action_store):
    """Funded daily returns and matched controls can be reopened immediately by another reader."""
    from trader.backtest import run_matched_accounts, load_matched_accounts
    from trader.backtest.accounts import load_daily_account_series
    from tests.trader.backtest.test_matched_accounts import matched_fixture
    reader, dsn = action_store
    store = BufferedEventStore(PostgresEventStore(dsn=dsn),
        writer_factory=lambda stream, owner: PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), stream, owner))
    try:
        setup, cases = matched_fixture()
        report = run_matched_accounts(setup=setup, cases=cases, risk_factory=NoOpRiskManager, event_store=store)
        assert [row["result"]["equity_curve"][-1]["equity"] for row in report["cases"]] == [1018, 1000, 1048, 1008]
        assert load_matched_accounts(comparison_id=report["comparison_id"], event_store=reader) == report
        for case in report["cases"]:
            daily = case["daily_account"]
            assert load_daily_account_series(reader, daily["series_id"]) == daily
            assert daily["completion"] == case["result"]["completion"]
    finally:
        store.close()


def test_computed_progress_reports_lag_while_fill_is_not_committed(action_store):
    """A final computed count can coexist with a lower committed prefix and an incomplete run."""
    reader, dsn = action_store
    entered, release, draining = Event(), Event(), Event()

    class HeldFill(PostgresGroupSink):
        def commit(self, groups):
            if any(w.event_type == "fill_events" for group in groups for w in group.writes):
                entered.set()
                assert release.wait(10)
            super().commit(groups)

    class ObservedLogs(io.StringIO):
        def write(self, value):
            result = super().write(value)
            if '"phase":"draining"' in value:
                draining.set()
            return result

    store = BufferedEventStore(PostgresEventStore(dsn=dsn),
        writer_factory=lambda stream, owner: HeldFill(lambda: PostgresEventStore(dsn=dsn), stream, owner))
    logs = ObservedLogs()
    try:
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(_runner(store).run, runtime_logger=RuntimeLogger("lag", LogConfig("INFO", "json"), logs))
            try:
                assert entered.wait(5) and draining.wait(5)
                rows = [json.loads(line) for line in logs.getvalue().splitlines()]
                fields = next(row["fields"] for row in rows if row["event"] == "backtest.progress")
                assert fields["computed_cycles"] == fields["total"] == 4
                assert fields["accepted_sequence"] > fields["committed_sequence"]
                assert fields["pending_groups"] > 0 and fields["pending_bytes"] > 0
                assert fields["writer_state"] == "ready"
                assert reader.connection().execute("SELECT count(*) FROM fill_events").fetchone() == (0,)
                assert not future.done()
            finally:
                release.set()
            future.result(5)
    finally:
        release.set()
        store.close()
