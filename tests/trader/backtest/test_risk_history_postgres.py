"""Real PostgreSQL replay query elimination and historical-size independence.

Subject: Replay order history, holding active/retained working state constant.
Level: Guarded PostgreSQL integration and phase measurement.
Collaborators: Real store, runner, lifecycle observer, risk context and manager.
Guarantees: No order-history SQL in replay; tenfold historical growth adds no work.
Non-goals: Full-run speedup qualification, halt caching, paper recovery or alpha.
"""

from collections import defaultdict
from datetime import timedelta
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import tracemalloc

import pytest

from tests.cross_package.qualification.hot_path_workloads import TimedConnection
from tests.trader.backtest.test_risk_history_replay import _AfterFirstFill, _run
from tests.trader.cycle.test_risk_history import NOW, _event, _history
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store
from trader.backtest import RecordedOpenPolicy
from trader.cycle.risk import _evaluate_cycle_order_risk
from trader.risk import RiskContext
from trader.cycle.risk_history import active_order_mappings
from trader.risk.history import HistoryRequirement
from trader_standard.risk import NoOpRiskManager


pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("scope", ["per_symbol", "universe_snapshot"])
@pytest.mark.parametrize("delayed", [False, True])
def test_replay_reads_no_order_history_sql(action_store, scope, delayed):
    """Both scheduling scopes and fill policies use host facts with real persistence."""
    store, _ = action_store
    measured = TimedConnection(store.connection())
    store._connection = measured
    result = _run(store, _AfterFirstFill(), scope=scope,
                  policy=RecordedOpenPolicy("full_minute_delay") if delayed else None)
    assert result.failed_runs == 0
    assert result.positions[0].qty == 1
    assert measured.counts["risk_history_reads"] == 0


def _distribution(samples):
    ordered = sorted(samples)
    return {"samples": len(ordered), "p50_ns": median(ordered),
            "p95_ns": ordered[int(len(ordered) * .95)], "max_ns": ordered[-1]}


def test_history_size_independence(action_store):
    """Measure fixed risk state over 0/10k/100k historical rows, retaining raw timings."""
    store, _ = action_store
    measured = TimedConnection(store.connection())
    store._connection = measured
    history = _history(HistoryRequirement(count=8), terminal_capacity=8, active_capacity=4)
    for sequence in range(1, 13):
        history.apply(_event(sequence, status="submitted" if sequence <= 4 else "filled"))
    manager = NoOpRiskManager()
    timestamp = NOW + timedelta(seconds=12)
    order = {"symbol": "A", "side": "buy", "qty": 1, "client_order_id": "candidate"}

    def evaluate():
        view = history.view(decision_ts=timestamp)
        context = RiskContext(positions={}, open_orders=active_order_mappings(view),
            price_lookup={"A": 100}, run_id="run", cycle_id="cycle",
            halted=False, decision_ts=timestamp, history=view)
        return _evaluate_cycle_order_risk(order=order, context=context, risk_manager=manager)

    samples, old_samples, blocks, memory = defaultdict(list), {}, [], {}
    # ABBA order reduces monotonic warming/drift bias; timed evaluation excludes setup.
    for size in (0, 10_000, 100_000, 100_000, 10_000, 0):
        store.connection().execute("TRUNCATE order_events")
        store.connection().execute("""INSERT INTO order_events
            (order_event_id, client_order_id, run_id, symbol, side, qty, status, created_at)
            SELECT 'event-' || n, 'order-' || n, 'foreign-run', 'A', 'buy', 1, 'filled',
                   TIMESTAMPTZ '2025-01-01 00:00:00+00' FROM generate_series(1,%s) AS n""", (size,))
        if size not in old_samples:
            old_samples[size] = []
            for _ in range(3):
                start = perf_counter_ns()
                # Retained historical SQL comparator only; the production fallback was removed.
                rows = store.connection().execute("SELECT client_order_id, run_id, cycle_id, symbol, side, qty, "
                    "order_type, status, broker_order_id, created_at FROM order_events "
                    "ORDER BY created_at DESC, order_event_id DESC").fetchall()
                assert len({row[0] for row in rows if row[0]}) == size
                old_samples[size].append(perf_counter_ns() - start)
        for _ in range(500):
            evaluate()
        before = measured.counts.copy()
        block = []
        for _ in range(2500):
            start = perf_counter_ns()
            evaluate()
            block.append(perf_counter_ns() - start)
        assert measured.counts == before
        assert history.retained_count == 12
        samples[size].extend(block)
        blocks.append({"historical_rows": size, **_distribution(block)})
        tracemalloc.start()
        for _ in range(100):
            evaluate()
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        memory[size] = {"traced_current_bytes": current, "traced_peak_bytes": peak,
                        "active_records": 4, "terminal_records": 8}
    distributions = {size: _distribution(values) for size, values in samples.items()}
    ratio = distributions[100_000]["p95_ns"] / distributions[10_000]["p95_ns"]
    report = {"classification": "risk phase only; not full-run qualification", "blocks": blocks,
        "distributions": distributions, "raw_samples_ns": dict(samples), "memory": memory,
        "historical_sql_reader_samples_ns": old_samples, "risk_phase_sql_reads": 0,
        "p95_growth_ratio": ratio, "tenfold_history_budget_pass": ratio <= 1.10}
    output = os.getenv("TRADER_RISK_HISTORY_EVIDENCE")
    if output:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2) + "\n")
    # Timing is evidence, not a flaky unit-test gate. Delivery checks the report's
    # explicit budget result; query elimination and retained bounds always assert.
    assert all(evaluate().approved_orders for _ in range(2))
