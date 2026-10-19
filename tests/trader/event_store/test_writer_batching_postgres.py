"""PostgreSQL pipelined group ordering and commit-boundary contracts.

Subject: Mixed-family emission, same-stream replay identity, SQL failure and delayed COMMIT.
Level: Guarded actual PostgreSQL integration with the real sink and facade.
Collaborators: Real driver pipeline, trigger audit, foreign keys, transaction and separate reader.
Guarantees: Preserve statement order and atomic rollback; pipeline synchronization never issues a receipt.
Non-goals: External broker authority, account/replay integration or statistical research acceptance.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event

import psycopg
from psycopg import sql
import pytest

from trader.event_store import BufferedEventStore, NoOpEventStore, PostgresEventStore
from trader.event_store.evidence import EvidenceGroup, FrozenWrite
from trader.event_store.evidence.postgres import PostgresGroupSink
from tests.trader.event_store.writer_batch_campaign import groups, TABLES
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store

pytestmark = pytest.mark.postgres


def _install_order_probe(connection):
    connection.execute("ALTER TABLE order_events ADD CONSTRAINT order_identity UNIQUE (client_order_id)")
    connection.execute("ALTER TABLE fill_events ADD CONSTRAINT fill_order_fk FOREIGN KEY (client_order_id) REFERENCES order_events(client_order_id)")
    connection.execute("CREATE TABLE observed_writes (sequence bigserial, relation_name text)")
    connection.execute("""CREATE FUNCTION capture_write() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN INSERT INTO observed_writes(relation_name) VALUES (TG_TABLE_NAME); RETURN NEW; END $$""")
    for table in TABLES:
        connection.execute(sql.SQL("CREATE TRIGGER observe_write AFTER INSERT ON {} FOR EACH ROW EXECUTE FUNCTION capture_write()")
                           .format(sql.Identifier(table)))


def test_pipeline_preserves_mixed_write_order_and_retry_identity(action_store):
    """Interleaved order/fill/account groups satisfy foreign keys and trigger order, including duplicate retries."""
    reader, dsn = action_store
    _install_order_probe(reader.connection())
    sink = PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), "mixed", "owner")
    batch = groups("mixed", 3)
    try:
        sink.commit((batch[0], batch[0], *batch[1:]))
        sink.commit(batch)
        actual = reader.connection().execute("SELECT relation_name FROM observed_writes ORDER BY sequence").fetchall()
        assert [row[0] for row in actual] == list(TABLES) * 3
        assert reader.connection().execute("SELECT count(*) FROM evidence_groups").fetchone() == (3,)
        assert reader.connection().execute("SHOW synchronous_commit").fetchone() == ("on",)
    finally:
        sink.close()


def test_bad_statement_mid_pipeline_rolls_back_all_groups_and_audit(action_store):
    """A constraint failure after a valid group leaves no prior group, later statement or ledger committed."""
    reader, dsn = action_store
    _install_order_probe(reader.connection())
    sink = PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), "mixed", "owner")
    batch = list(groups("mixed", 3))
    bad = batch[1].writes[-1].thaw()
    bad["position_count"] = -1
    batch[1] = EvidenceGroup("mixed", 2, (*batch[1].writes[:-1], FrozenWrite.freeze("portfolio_snapshots", bad)))
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            sink.commit(tuple(batch))
        for table in (*TABLES, "observed_writes", "evidence_groups", "evidence_streams"):
            assert reader.connection().execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))).fetchone() == (0,)
    finally:
        sink.close()


def test_pipeline_sync_waits_for_real_commit_before_receipt(action_store):
    """After pipeline exit but before COMMIT, independent readers see nothing and flush remains blocked."""
    reader, dsn = action_store
    synced, release = Event(), Event()
    class HeldCommitStore(PostgresEventStore):
        armed = False
        @contextmanager
        def transaction(self):
            with super().transaction():
                yield
                if self.armed:
                    assert self.connection().info.pipeline_status == psycopg.pq.PipelineStatus.OFF
                    assert self.connection().execute("SELECT count(*) FROM fill_events").fetchone() == (1,)
                    synced.set()
                    assert release.wait(5)
    def factory():
        store = HeldCommitStore(dsn=dsn)
        store.armed = True
        return store
    store = BufferedEventStore(NoOpEventStore(), writer_factory=lambda stream, owner: PostgresGroupSink(factory, stream, owner))
    try:
        with store.group():
            for write in groups("held", 1)[0].writes:
                store.record_event(write.event_type, write.thaw())
        assert synced.wait(2)
        assert store.health().committed_sequence == 0
        assert reader.connection().execute("SELECT count(*) FROM fill_events").fetchone() == (0,)
        with ThreadPoolExecutor(1) as pool:
            waiting = pool.submit(store.flush)
            assert not waiting.done()
            release.set()
            assert waiting.result(2).sequence == 1
        assert reader.connection().execute("SELECT count(*) FROM fill_events").fetchone() == (1,)
    finally:
        release.set()
        store.close()


def test_backend_termination_inside_pipeline_retries_whole_frozen_batch(action_store):
    """A terminated backend after a fill but before its account restarts once with no partial or duplicate rows."""
    reader, dsn = action_store
    opened = []
    class InterruptedStore(PostgresEventStore):
        def record_event(self, event_type, payload):
            super().record_event(event_type, payload)
            if event_type == "fill_events" and len(opened) == 1:
                self.connection().execute("SELECT pg_terminate_backend(pg_backend_pid())")
    def factory():
        store = InterruptedStore(dsn=dsn)
        opened.append(store)
        return store
    sink = PostgresGroupSink(factory, "interrupted", "owner")
    try:
        sink.commit(groups("interrupted", 3))
        assert len(opened) == 2
        for table in (*TABLES, "evidence_groups"):
            assert reader.connection().execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))).fetchone() == (3,)
        assert reader.connection().execute("SELECT committed_sequence FROM evidence_streams").fetchone() == (3,)
    finally:
        sink.close()


def test_write_pipeline_scope_restores_direct_writes_after_failure(action_store):
    """Reject unowned scopes and restore ordinary writes after an aborted pipeline transaction."""
    store, _ = action_store
    with pytest.raises(RuntimeError, match="explicit transaction"):
        with store.pipeline_writes():
            pass
    with pytest.raises(psycopg.errors.CheckViolation):
        with store.transaction():
            with store.pipeline_writes():
                with pytest.raises(RuntimeError, match="one owner"):
                    with store.pipeline_writes():
                        pass
                for write in groups("rollback", 1)[0].writes:
                    payload = write.thaw()
                    if write.event_type == "portfolio_snapshots":
                        payload["position_count"] = -1
                    store.record_event(write.event_type, payload)
    assert store.connection().execute("SELECT count(*) FROM order_events").fetchone() == (0,)
    for write in groups("after", 1)[0].writes:
        store.record_event(write.event_type, write.thaw())
    assert store.connection().execute("SELECT count(*) FROM order_events").fetchone() == (1,)


@pytest.mark.parametrize('count', [1, 3, 32])
def test_ledger_batch_keeps_every_identity_with_one_insert(action_store, count):
    """Sparse and full batches retain individual digests using one ledger INSERT statement."""
    from tempfile import TemporaryFile

    reader, dsn = action_store
    store = PostgresEventStore(dsn=dsn)
    sink = PostgresGroupSink(lambda: store, 'ledger', 'owner')
    batch = groups('ledger', count)
    try:
        with TemporaryFile(mode='w+b') as trace:
            store.connection().pgconn.trace(trace.fileno())
            sink.commit(batch)
            store.connection().pgconn.untrace()
            trace.seek(0)
            statements = trace.read().decode()
        assert statements.count('INSERT INTO evidence_groups') == 1
        assert reader.connection().execute(
            'SELECT sequence, digest, event_count FROM evidence_groups ORDER BY sequence'
        ).fetchall() == [(g.sequence, g.digest, len(g.writes)) for g in batch]
    finally:
        sink.close()


def test_mixed_committed_and_pending_retries_preserve_exact_prefix(action_store):
    """A mixed retry batch deduplicates old and new groups without replaying domain writes."""
    reader, dsn = action_store
    sink = PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), 'mixed-retry', 'owner')
    batch = groups('mixed-retry', 4)
    try:
        sink.commit(batch[:2])
        sink.commit((batch[0], batch[2], batch[1], batch[2], batch[3]))
        for table in (*TABLES, 'evidence_groups'):
            assert reader.connection().execute(sql.SQL('SELECT count(*) FROM {}').format(sql.Identifier(table))).fetchone() == (4,)
        assert reader.connection().execute('SELECT committed_sequence FROM evidence_streams').fetchone() == (4,)
    finally:
        sink.close()


def test_conflicting_pending_duplicate_rolls_back_new_batch(action_store):
    """A changed same-batch digest rejects all new domain writes before ledger publication."""
    reader, dsn = action_store
    sink = PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), 'conflict', 'owner')
    batch = groups('conflict', 2)
    conflict = EvidenceGroup('conflict', 2, batch[1].writes[:-1])
    try:
        sink.commit(batch[:1])
        with pytest.raises(ValueError, match='conflict'):
            sink.commit((batch[1], conflict))
        for table in (*TABLES, 'evidence_groups'):
            assert reader.connection().execute(sql.SQL('SELECT count(*) FROM {}').format(sql.Identifier(table))).fetchone() == (1,)
        assert reader.connection().execute('SELECT committed_sequence FROM evidence_streams').fetchone() == (1,)
    finally:
        sink.close()
