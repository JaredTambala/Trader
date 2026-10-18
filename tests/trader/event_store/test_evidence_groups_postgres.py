"""PostgreSQL evidence group transaction and identity contracts.

Subject: Atomic domain evidence, stream ownership, receipts and ambiguous-commit retry.
Level: Guarded actual PostgreSQL integration, including fresh-process reopen.
Collaborators: Real group sink, worker, schema and event statements; injected acknowledgment loss.
Guarantees: No partial order/fill/account publication or duplicate retry; contiguous ledger.
Non-goals: Process-kill chaos, age/byte limits, paper broker behavior or performance qualification.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
import json
import subprocess
import sys

import psycopg
import pytest

from trader.event_store import PostgresEventStore, build_event_store
from trader.event_store.evidence import EvidenceGroup, FrozenWrite
from trader.event_store.evidence.postgres import PostgresGroupSink
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store

pytestmark = pytest.mark.postgres
_NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _group(sequence=1, *, cash=99.0):
    """One simulated fill and its complete account, with stable domain identities."""
    return EvidenceGroup("stream", sequence, (
        FrozenWrite.freeze("order_events", {"client_order_id": "order", "order_event_id": "order-event",
                                           "run_id": "run", "status": "filled", "created_at": _NOW}),
        FrozenWrite.freeze("fill_events", {"client_order_id": "order", "fill_event_id": "fill",
                                          "run_id": "run", "fill_price": 1.0, "fill_qty": 1.0, "fill_ts": _NOW}),
        FrozenWrite.freeze("position_snapshots", {"snapshot_id": "account", "symbol": "SPY", "qty": 1.0,
                                                 "avg_price": 1.0, "asof_ts": _NOW, "run_id": "run"}),
        FrozenWrite.freeze("portfolio_snapshots", {"snapshot_id": "account", "asof_ts": _NOW,
                                                  "cash_balance": cash, "position_count": 1, "run_id": "run"}),
    ))


def _counts(store):
    tables = ("order_events", "fill_events", "position_snapshots", "portfolio_snapshots", "evidence_groups")
    return tuple(store.connection().execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in tables)


def test_exact_retry_after_lost_commit_acknowledgment_reopens_once(action_store):
    """Lost acknowledgment triggers a healthy-connection retry and retains each event once."""
    reader, dsn = action_store

    class LostAcknowledgment(PostgresGroupSink):
        lost = False

        def _commit(self, groups):
            super()._commit(groups)
            if not self.lost:
                self.lost = True
                raise psycopg.OperationalError("injected lost acknowledgment after COMMIT")

    sink = LostAcknowledgment(lambda: PostgresEventStore(dsn=dsn), "stream", "owner")
    try:
        sink.commit((_group(),))
        sink.commit((_group(),))
        assert _counts(reader) == (1, 1, 1, 1, 1)
        assert reader.connection().execute("SELECT committed_sequence FROM evidence_streams").fetchone() == (1,)
    finally:
        sink.close()
    script = '''
import json, sys
import psycopg
with psycopg.connect(json.load(sys.stdin)["dsn"]) as conn:
    print(json.dumps([conn.execute("SELECT committed_sequence FROM evidence_streams").fetchone()[0],
                      conn.execute("SELECT cash_balance FROM portfolio_snapshots").fetchone()[0],
                      conn.execute("SELECT count(*) FROM fill_events").fetchone()[0]]))
'''
    child = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn}),
                           text=True, capture_output=True, check=True, timeout=15)
    assert json.loads(child.stdout) == [1, 99.0, 1]


def test_failure_after_fill_before_account_rolls_back_whole_group(action_store):
    """A real constraint failure after order/fill writes leaves no account fragment or ledger."""
    reader, dsn = action_store
    group = _group()
    invalid = FrozenWrite.freeze("portfolio_snapshots", {"snapshot_id": "account", "asof_ts": _NOW,
                                                        "cash_balance": 99, "position_count": -1})
    group = EvidenceGroup("stream", 1, (*group.writes[:-1], invalid))
    sink = PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), "stream", "owner")
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            sink.commit((group,))
        assert _counts(reader) == (0, 0, 0, 0, 0)
        sink.commit((_group(),))
        assert _counts(reader) == (1, 1, 1, 1, 1)
    finally:
        sink.close()


def test_identity_conflict_sequence_gap_and_second_owner_are_rejected(action_store):
    """Neither changed content, skipped sequence nor a different writer can alter the prefix."""
    reader, dsn = action_store
    sink = PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), "stream", "owner")
    other = PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), "stream", "other")
    try:
        with pytest.raises(ValueError, match="gap"):
            sink.commit((_group(2),))
        sink.commit((_group(),))
        with pytest.raises(ValueError, match="conflict"):
            sink.commit((_group(cash=50),))
        with pytest.raises(ValueError, match="different writer"):
            other.commit((_group(),))
        assert _counts(reader) == (1, 1, 1, 1, 1)
        assert reader.connection().execute("SELECT cash_balance FROM portfolio_snapshots").fetchone() == (99.0,)
    finally:
        other.close()
        sink.close()


def test_batch_rollback_does_not_advance_a_partial_prefix(action_store):
    """A later failing group rolls back earlier new groups within the same SQL batch."""
    reader, dsn = action_store
    sink = PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), "stream", "owner")
    invalid = EvidenceGroup("stream", 2, (FrozenWrite.freeze("portfolio_snapshots", {"position_count": -1}),))
    try:
        with pytest.raises(psycopg.IntegrityError):
            sink.commit((_group(), invalid))
        assert _counts(reader) == (0, 0, 0, 0, 0)
    finally:
        sink.close()


def test_retry_after_rolled_back_connection_failure_writes_once(action_store):
    """A connection-class failure before commit retries the exact absent group safely."""
    reader, dsn = action_store
    fail = [True]

    class InterruptedStore(PostgresEventStore):
        @contextmanager
        def transaction(self):
            with super().transaction():
                yield
                if getattr(self, "armed", False) and fail[0]:
                    fail[0] = False
                    raise psycopg.OperationalError("injected connection failure before commit")

    def factory():
        store = InterruptedStore(dsn=dsn)
        store.armed = True
        return store

    sink = PostgresGroupSink(factory, "stream", "owner")
    try:
        sink.commit((_group(),))
        assert _counts(reader) == (1, 1, 1, 1, 1)
    finally:
        sink.close()


def test_worker_lifecycle_metadata_and_synchronous_transaction_share_one_order(action_store):
    """Lifecycle upserts and research metadata retain their real SQL behavior through the writer."""
    reader, dsn = action_store
    # A separate reader is owned by the facade; the fixture keeps its inspection connection.
    store = build_event_store(SimpleNamespace(pg_dsn=dsn, buffered_event_store=True))
    try:
        store.record_run_session_start("run", "backtest", _NOW)
        with store.transaction():
            for write in _group().writes:
                store.record_event(write.event_type, write.thaw())
        assert _counts(reader)[:4] == (1, 1, 1, 1)
        store.upsert_experiment(experiment_id="experiment", name="Experiment")
        store.record_experiment_run_start(experiment_run_id="trial", experiment_id="experiment", run_id="run",
                                          created_at=_NOW)
        store.record_run_session_finish("run", "backtest", _NOW, _NOW, "completed", None)
        store.record_experiment_run_finish(experiment_run_id="trial", experiment_id="experiment", run_id="run",
                                           status="completed", finished_at=_NOW)
        receipt = store.flush()
        assert receipt.sequence == 6
        assert reader.connection().execute("SELECT status FROM runs").fetchone() == ("completed",)
        assert store.list_experiment_runs("experiment")[0]["status"] == "completed"
        assert not store.supports_atomic_events(("fill_events",))
    finally:
        store.close()


def test_schema_bootstrap_is_additive_and_repeatable(action_store):
    """Re-running bootstrap preserves committed evidence and its group identity constraints."""
    reader, dsn = action_store
    sink = PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), "stream", "owner")
    try:
        sink.commit((_group(),))
        reader._ensure_schema()
        reader._ensure_schema()
        assert _counts(reader) == (1, 1, 1, 1, 1)
        with pytest.raises(psycopg.errors.UniqueViolation):
            reader.connection().execute("INSERT INTO evidence_groups SELECT * FROM evidence_groups")
        assert reader.connection().execute("SHOW synchronous_commit").fetchone()[0] == "on"
    finally:
        sink.close()


def test_reader_never_sees_half_a_group_in_flight(action_store):
    """A separate connection sees no order/fill/account prefix inside an uncommitted group."""
    reader, dsn = action_store
    filled, release = Event(), Event()

    class PausedStore(PostgresEventStore):
        def record_event(self, event_type, payload):
            super().record_event(event_type, payload)
            if event_type == "fill_events":
                filled.set()
                assert release.wait(5)

    def commit():
        sink = PostgresGroupSink(lambda: PausedStore(dsn=dsn), "stream", "owner")
        try:
            sink.commit((_group(),))
        finally:
            sink.close()

    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(commit)
        try:
            assert filled.wait(3)
            assert _counts(reader) == (0, 0, 0, 0, 0)
        finally:
            release.set()
        future.result(5)
    assert _counts(reader) == (1, 1, 1, 1, 1)
