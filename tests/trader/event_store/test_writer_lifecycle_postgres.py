"""Database faults and process interruption at the bounded writer boundary.

Subject: Retry ownership, terminal SQL failure and incomplete durable attempts.
Level: Guarded PostgreSQL integration with a killed child process.
Collaborators: Real worker, ledger, connections, server termination and statement timeout.
Guarantees: One retry after disconnection; no partial group or false completion after failure.
Non-goals: Replay/account async adoption, live broker mutation or resumable crash tails.
"""

from contextlib import contextmanager
from io import StringIO
import json
import selectors
import subprocess
import sys
from threading import Event

import pytest
from trader_logging import LogConfig, RuntimeLogger

from trader.event_store import BufferedEventStore, NoOpEventStore, PostgresEventStore
from trader.event_store.evidence import PersistenceFailure
from trader.event_store.evidence.postgres import PostgresGroupSink
from trader.operational import operational_logging
from tests.trader.event_store.test_evidence_groups_postgres import _counts, _group
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store

pytestmark = pytest.mark.postgres


def test_server_disconnect_retries_identical_group_once(action_store):
    """Terminate the owned backend after domain writes; rollback/reconnect yields exactly one group."""
    reader, dsn = action_store
    opened = []

    class DisconnectStore(PostgresEventStore):
        @contextmanager
        def transaction(self):
            with super().transaction():
                yield
                if len(opened) == 1 and self is opened[0]:
                    pid = self.connection().info.backend_pid
                    assert reader.connection().execute("SELECT pg_terminate_backend(%s)", (pid,)).fetchone()[0]

    def factory():
        store = DisconnectStore(dsn=dsn)
        opened.append(store)
        return store

    output = StringIO()
    logger = RuntimeLogger("test.writer.retry", LogConfig("DEBUG", "json"), stream=output)
    with operational_logging(logger):
        sink = PostgresGroupSink(factory, "stream", "owner")
        try:
            sink.commit((_group(),))
            assert _counts(reader) == (1, 1, 1, 1, 1)
            assert len(opened) == 2
        finally:
            sink.close()
    retries = [json.loads(line) for line in output.getvalue().splitlines()
               if json.loads(line)["event"] == "storage.writer.retry"]
    assert len(retries) == 1 and retries[0]["fields"]["retry_count"] == 1
    assert "password" not in output.getvalue()


def test_statement_timeout_is_terminal_without_connection_retry(action_store):
    """A server-cancelled transaction rolls back domain rows and latches failure on every entry point."""
    reader, dsn = action_store
    opened = []
    closed = Event()

    class SlowStore(PostgresEventStore):
        @contextmanager
        def transaction(self):
            with super().transaction():
                yield
                if self in opened:
                    self.connection().execute("SELECT pg_sleep(1)")

        def close(self):
            super().close()
            closed.set()

    def factory():
        store = SlowStore(dsn=dsn, statement_timeout_ms=30)
        opened.append(store)
        return store

    output = StringIO()
    logger = RuntimeLogger("test.writer.timeout", LogConfig("DEBUG", "json"), stream=output)
    with operational_logging(logger):
        store = BufferedEventStore(NoOpEventStore(), writer_factory=lambda stream, owner: PostgresGroupSink(factory, stream, owner))
        with store.group():
            for write in _group().writes:
                store.record_event(write.event_type, write.thaw())
        assert closed.wait(3)
    failures = [json.loads(line) for line in output.getvalue().splitlines()
                if json.loads(line)["event"] == "storage.batch.failed"]
    assert failures[0]["fields"]["code"] == "57014"
    for operation in (store.flush, store.close, lambda: store.record_event("fill_events", {})):
        with pytest.raises(PersistenceFailure, match="writer_error"):
            operation()
    assert len(opened) == 1 and _counts(reader) == (0, 0, 0, 0, 0)
    assert store.health().pending_groups == 1  # Failed evidence remains bounded and retained.


def test_process_interruption_leaves_started_run_and_only_committed_prefix(action_store):
    """Kill a writer inside its completion transaction; a new process sees an incomplete run and no partial fill."""
    reader, dsn = action_store
    script = '''
from contextlib import contextmanager
from datetime import datetime, timezone
import json, sys
from threading import Event
from trader.event_store import BufferedEventStore, NoOpEventStore, PostgresEventStore
from trader.event_store.evidence.postgres import PostgresGroupSink
from tests.trader.event_store.test_evidence_groups_postgres import _group
request = json.loads(sys.stdin.readline())
gate = Event()
class HeldStore(PostgresEventStore):
    @contextmanager
    def transaction(self):
        with super().transaction():
            yield
            if gate.is_set():
                print("inflight", flush=True)
                Event().wait(60)
store = BufferedEventStore(NoOpEventStore(), writer_factory=lambda stream, owner:
    PostgresGroupSink(lambda: HeldStore(dsn=request["dsn"]), stream, owner))
now = datetime(2026, 1, 1, tzinfo=timezone.utc)
store.record_run_session_start("run", "backtest", now)
store.flush()
gate.set()
with store.group():
    for write in _group().writes:
        store.record_event(write.event_type, write.thaw())
    store.record_run_session_finish("run", "backtest", now, now, "success", None)
store.flush()
'''
    child = subprocess.Popen([sys.executable, "-c", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True)
    try:
        child.stdin.write(json.dumps({"dsn": dsn}) + "\n")
        child.stdin.flush()
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            assert selector.select(15), "Child did not reach the held transaction"
            assert child.stdout.readline().strip() == "inflight"
        assert _counts(reader) == (0, 0, 0, 0, 1)
        child.kill()
        child.wait(5)
    finally:
        if child.poll() is None:
            child.kill()
        child.communicate(timeout=5)
    reopen = '''
import json, sys, psycopg
with psycopg.connect(json.load(sys.stdin)["dsn"]) as conn:
    print(json.dumps([conn.execute("SELECT status FROM runs WHERE run_id='run'").fetchone()[0],
                      conn.execute("SELECT committed_sequence FROM evidence_streams").fetchone()[0],
                      conn.execute("SELECT count(*) FROM fill_events").fetchone()[0]]))
'''
    result = subprocess.run([sys.executable, "-c", reopen], input=json.dumps({"dsn": dsn}),
                            text=True, capture_output=True, check=True, timeout=15)
    assert json.loads(result.stdout) == ["started", 1, 0]
    assert _counts(reader) == (0, 0, 0, 0, 1)
