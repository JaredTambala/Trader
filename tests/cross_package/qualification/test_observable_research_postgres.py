"""Runtime narrative matched to independent durable execution evidence.

Subject: Per-symbol/universe outcomes, rollback and concurrent run correlation.
Level: PostgreSQL integration with real runner, broker and risk pipeline.
Collaborators: Synthetic retained bars, real SQL transactions, explicit rejecting
risk manager and one injected basket publication failure.
Guarantees: Log fill claims equal independently reopened committed rows; concurrent
runs share a sink without exchanging identities; missing data remains no-trade.
Non-goals: Live orders, researcher estimator validity or provider suitability.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
import io
import json
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader.backtest import BacktestRunner, BacktestSpec, RecordedOpenPolicy
from trader.config import build_config
from trader.event_store import PostgresEventStore
from trader_logging import RuntimeLogger, LogConfig
from trader_standard.risk import NoOpRiskManager
from tests.trader.backtest.test_complete_baskets import run_basket_case
from tests.trader.backtest.test_recorded_open_execution import BuyOnce, open_capture


class RejectAll(NoOpRiskManager):
    """Supply an explicit deterministic risk rejection through the real pipeline."""

    def evaluate(self, orders, context):
        """Reject every proposed order with a safe public reason code."""
        return [], [{**order, "rejection_reason": "qualification_limit"} for order in orders]


@pytest.mark.postgres
def test_durable_outcomes_and_concurrent_logging(postgres_settings, tmp_path, monkeypatch):
    """Both decision scopes and concurrent runs log only independently committed fills."""
    dsn = make_conninfo(**postgres_settings)
    stream = io.StringIO()
    sink = RuntimeLogger("qualification.durable", LogConfig("DEBUG", "json"), stream)
    monkeypatch.setattr("trader.backtest.core.RuntimeLogger", lambda *args: sink)

    def execute(case):
        schema = "observable_" + uuid4().hex
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            scoped = make_conninfo(dsn, options=f"-c search_path={schema}")
            store = PostgresEventStore(dsn=scoped)
            try:
                if case.startswith("basket"):
                    original = store.record_event
                    if case == "basket_failure":
                        def record(kind, payload):
                            if kind == "rebalance_executions":
                                raise RuntimeError("private-publication-canary")
                            return original(kind, payload)
                        store.record_event = record
                    if case == "basket_failure":
                        with pytest.raises(RuntimeError):
                            run_basket_case(store)
                        result = None
                    else:
                        result = run_basket_case(store)
                else:
                    snapshot = open_capture()
                    if case == "missing_open":
                        snapshot = replace(snapshot, bars=tuple(
                            bar for index, bar in enumerate(snapshot.bars) if index != 2))
                    runner = BacktestRunner(
                        build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}}),
                        BacktestSpec(snapshot.start + timedelta(minutes=1), snapshot.end, "1Min"),
                        strategy=BuyOnce(), risk_manager=RejectAll() if case == "risk" else NoOpRiskManager(),
                        event_store=store, data_snapshot=snapshot, initial_cash=1000,
                        execution_policy=RecordedOpenPolicy("full_minute_delay"))
                    result = runner.run(runtime_logger=sink, log_cycle_details=True)
                with psycopg.connect(scoped) as reopened:
                    fills = reopened.execute("SELECT run_id,fill_qty,fill_price,fee_amount FROM fill_events").fetchall()
                    run_ids = reopened.execute("SELECT run_id FROM runs").fetchall()
                expected = 3 if case == "basket" else (1 if case == "trade" else 0)
                assert len(fills) == expected
                return case, result.run_id if result else run_ids[0][0], fills
            finally:
                store.close()
                admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

    results = [execute(case) for case in ("basket", "basket_failure", "risk", "missing_open")]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results.extend(pool.map(execute, ("trade", "trade")))
    rows = [json.loads(line) for line in stream.getvalue().splitlines()]
    (tmp_path / "durable-outcomes.jsonl").write_text(stream.getvalue())
    assert sink.failure_count == 0
    assert "private-publication-canary" not in stream.getvalue()
    assert len({run_id for _, run_id, _ in results}) == len(results)
    for case, run_id, fills in results:
        events = [row for row in rows if row["correlation"].get("run_id") == run_id]
        emitted = [row["fields"] for row in events if row["event"] == "execution.filled"]
        assert len(emitted) == len(fills)
        assert sorted((row["qty"], row["fill_price"], row["fee_amount"]) for row in emitted) == sorted(
            (qty, price, fee) for _, qty, price, fee in fills)
        names = {row["event"] for row in events}
        if case == "risk":
            assert "risk.rejected" in names
        if case == "basket_failure":
            assert "backtest.failed" in names and "execution.basket_committed" not in names
        if case == "missing_open":
            assert "execution.rejected" in names
        assert len({row["correlation"]["operation_id"] for row in events}) == 1
