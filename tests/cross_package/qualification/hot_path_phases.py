"""Isolated compute/history measurements supporting the real replay campaign.

These measurements explain a full-run result; they never replace durable replay
or the independent E1–E8 known-answer campaign.
"""

from __future__ import annotations

import hashlib
from time import perf_counter

import psycopg
from psycopg import sql

from hot_path_evidence import encoded, fingerprint_rows
from hot_path_workloads import START, maintained_signals, snapshot
from trader.event_store import NoOpEventStore, PostgresEventStore
from trader.signals import Bar
from trader_standard.bar_signals import compute_signal_evaluations


class EvidenceDigest(NoOpEventStore):
    """Hash every constructed observation without pretending to persist it."""

    def __init__(self):
        self.digest = hashlib.sha256()
        self.count = 0

    def record_event(self, kind, payload):
        """Retain exact event construction including identity, value and display metadata."""
        self.digest.update(encoded((kind, payload)))
        self.count += 1


def signal_phase(count=10_000):
    """Time calculation plus evidence construction with fixed 257-bar windows."""
    data = snapshot(1)
    bars = tuple(Bar(b.ts, b.open, b.high, b.low, b.close, b.volume, b.vwap, b.trade_count)
                 for b in reversed(data.bars[:-1]))
    signals = maintained_signals()
    store = EvidenceDigest()
    values = hashlib.sha256()
    # Warm every implementation before starting the retained measurement.
    for _ in range(100):
        compute_signal_evaluations(signals=signals, bars=bars)
    start = perf_counter()
    for _ in range(count):
        result = compute_signal_evaluations(signals=signals, bars=bars, symbol="DEMO")
        values.update(encoded({name: {
            "value": evaluation.value,
            "observations": [observation.to_payload() for observation in evaluation.observations],
        } for name, evaluation in result.items()}))
        for evaluation in result.values():
            for observation in evaluation.observations:
                store.record_event("indicator_events", {
                    "indicator_name": observation.indicator_name,
                    "value": observation.scalar_value,
                    "bar_ts": observation.ts,
                })
    elapsed = perf_counter() - start
    return {"full_seconds": elapsed, "signal_phase_seconds": elapsed, "reopened": False,
        "failed_runs": 0, "decisions": count, "input_digest": data.snapshot_id,
        "economics_sha256": values.hexdigest(), "tables": {"indicator_events": {
            "count": store.count, "sha256": store.digest.hexdigest()}},
        "classification": "pure compute/evidence serialization microbenchmark; no database durability claim"}


def history_phase(dsn, schema):
    """Measure the unmodified risk-history loader against actual terminal rows."""
    from trader.cycle.state import _load_latest_order_events
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    from psycopg.conninfo import make_conninfo
    store = PostgresEventStore(dsn=make_conninfo(dsn, options=f"-c search_path={schema}"))
    samples = []
    try:
        for count in (0, 10_000, 100_000):
            store.connection().execute("TRUNCATE order_events")
            with store.connection().cursor() as cursor:
                with cursor.copy("COPY order_events (order_event_id,client_order_id,run_id,cycle_id,symbol,side,qty,order_type,status,created_at) FROM STDIN") as copy:
                    for index in range(count):
                        copy.write_row((f"event-{index}", f"order-{index}", "history", "history", "DEMO",
                                        "buy", 1, "market", "filled", START))
            _load_latest_order_events(store)
            durations = []
            for _ in range(5):
                start = perf_counter()
                rows = _load_latest_order_events(store)
                durations.append(perf_counter() - start)
                if len(rows) != count:
                    raise AssertionError("History loader lost terminal records")
            samples.append({"terminal_rows": count, "seconds": durations,
                            "evidence": fingerprint_rows("risk_history", rows)})
    finally:
        store.close()
    return {"samples": samples, "classification": "current SQL loader baseline; no in-memory refactor claim"}
