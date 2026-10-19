"""Direct writer workload matching the retained order-heavy release group sizes.

Subject: Ledger SQL consolidation with real ordered domain writes.
Level: Guarded PostgreSQL performance sample with durable readback.
Collaborators: Real sink, schema, transactions and protocol trace.
Guarantees: Frozen 31:1:1:1 mix of one/two/three/four-event groups; every row compared.
Non-goals: Full replay timing; the four-event stress benchmark remains separate evidence.
"""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryFile
from time import perf_counter
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from trader.event_store import PostgresEventStore
from trader.event_store.evidence import EvidenceGroup
from trader.event_store.evidence.postgres import PostgresGroupSink
from tests.trader.event_store.writer_batch_campaign import groups, TABLES


def ledger_executions(trace):
    """Count executions through both unnamed and driver-prepared statement bindings."""
    statements, portals = {}, {}
    count = 0
    for line in trace.splitlines():
        parts = line.split('\t')
        if len(parts) < 5 or parts[1] != 'F':
            continue
        kind, payload = parts[3], parts[4]
        quoted = re.findall(r'"([^"]*)"', payload)
        if kind == 'Parse':
            statements[quoted[0]] = 'INSERT INTO evidence_groups' in payload
        elif kind == 'Bind':
            portals[quoted[0]] = statements[quoted[1]]
        elif kind == 'Execute' and portals[quoted[0]]:
            count += 1
    return count


def sample(trace_path):
    """Commit 1,700 groups in bounded batches and reopen all economic and ledger rows."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'cross_package/qualification'))
    from support.postgres_verification import assert_verification_database, load_test_settings
    settings = load_test_settings(required=True)
    assert_verification_database(settings)
    settings = settings.connect_kwargs()
    selected = Path(os.environ['PYTHONPATH'].split(os.pathsep)[0]).resolve()
    from trader.event_store.evidence import postgres
    assert Path(postgres.__file__).resolve().is_relative_to(selected)
    schema = 'ledger_batch_' + uuid4().hex
    dsn = make_conninfo(**settings, options=f'-c search_path={schema}')
    batch = tuple(EvidenceGroup(g.stream_id, g.sequence, g.writes[:1 if i % 34 < 31 else i % 34 - 29])
                  for i, g in enumerate(groups('direct', 1700)))
    with psycopg.connect(**settings, autocommit=True) as admin:
        admin.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        try:
            store = PostgresEventStore(dsn=dsn)
            sink = PostgresGroupSink(lambda: store, 'direct', 'owner')
            started = perf_counter()
            try:
                for offset in range(0, len(batch), 32):
                    sink.commit(batch[offset:offset+32])
                sink.close()
                elapsed = perf_counter() - started
            finally:
                sink.close()
            with psycopg.connect(dsn) as fresh:
                rows = {table: [row[0] for row in fresh.execute(sql.SQL(
                    'SELECT to_jsonb(t) FROM {} t ORDER BY to_jsonb(t)::text').format(sql.Identifier(table)))]
                        for table in TABLES}
                ledger = fresh.execute('SELECT sequence, digest, event_count FROM evidence_groups ORDER BY sequence').fetchall()
                assert ledger == [(g.sequence, g.digest, len(g.writes)) for g in batch]
                for table, actual in rows.items():
                    assert len(actual) == sum(w.event_type == table for g in batch for w in g.writes)
                assert fresh.execute('SELECT committed_sequence FROM evidence_streams').fetchone() == (1700,)
                durability = {key: fresh.execute(sql.SQL('SHOW {}').format(sql.Identifier(key))).fetchone()[0]
                              for key in ('synchronous_commit', 'fsync', 'full_page_writes')}
                assert set(durability.values()) == {'on'}
            store = PostgresEventStore(dsn=dsn)
            sink = PostgresGroupSink(lambda: store, 'trace', 'owner')
            try:
                with TemporaryFile(mode='w+b') as trace:
                    store.connection().pgconn.trace(trace.fileno())
                    sink.commit(groups('trace', 32))
                    store.connection().pgconn.untrace()
                    trace.seek(0)
                    raw = trace.read()
                trace_path.write_bytes(raw)
            finally:
                sink.close()
            return {'drain_seconds': elapsed, 'groups': len(batch), 'batch_size': 32,
                    'event_counts': {str(n): sum(len(g.writes) == n for g in batch) for n in (1, 2, 3, 4)},
                    'ledger_insert_executions': ledger_executions(raw.decode()), 'durability': durability,
                    'rows_sha256': sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
                    'ledger_sha256': sha256(json.dumps(ledger).encode()).hexdigest()}
        finally:
            admin.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(sample(args.output.with_suffix('.trace')), indent=2)+'\n')
