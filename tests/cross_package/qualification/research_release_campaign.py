"""Measure the integrated research release against the frozen original runtime.

Subject: Real PostgreSQL full-drain research execution and independent readback.
Level: Source-revision release qualification, not a unit benchmark.
Collaborators: Actual strategy, risk, broker, writer, managed workers and database.
Guarantees: Frozen inputs, imported-source identity, complete timing and retained evidence.
Non-goals: Scientific validity, external trading, or changing execution algorithms.
"""

from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict
import hashlib
import argparse
import importlib
import json
import os
from pathlib import Path
import resource
from statistics import median
import subprocess
import sys
from threading import get_ident
from time import perf_counter, process_time
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql

from hot_path_campaign import environment, reopen, test_dsn
from hot_path_evidence import WORKLOADS, json_value
from hot_path_workloads import START, TimedConnection, managed_trial, runner, snapshot
from trader.backtest import serialize_backtest_result
from trader.event_store import PostgresEventStore
from trader_logging import LogConfig, RuntimeLogger


BASELINE = '0da86ec'
CANDIDATE = '72a12ac'


class ObservedConnection(TimedConnection):
    """Count real transaction waits as well as execute calls on the owning thread."""

    @contextmanager
    def transaction(self):
        manager = self.raw.transaction()
        started = perf_counter()
        manager.__enter__()
        self.seconds['write'] += perf_counter() - started
        try:
            yield
        except BaseException:
            started = perf_counter()
            try:
                if not manager.__exit__(*sys.exc_info()):
                    raise
            finally:
                self.seconds['write'] += perf_counter() - started
        else:
            started = perf_counter()
            try:
                manager.__exit__(None, None, None)
            finally:
                self.seconds['write'] += perf_counter() - started


@contextmanager
def phases(revision):
    """Instrument the actual risk owner in each explicitly supported source revision."""
    from trader_research.experiments.implementations.isolation import adapters, process
    risk_owner = importlib.import_module('trader.cycle.stream_pipeline' if revision == BASELINE
                                        else 'trader.cycle.proposals')
    seconds, calls, patches = Counter(), Counter(), []
    def observe(owner, name, label):
        original = getattr(owner, name)
        def measured(*args, **kwargs):
            start = perf_counter()
            try:
                return original(*args, **kwargs)
            finally:
                seconds[label] += perf_counter() - start
                calls[label] += 1
        replacement = patch.object(owner, name, measured)
        replacement.start()
        patches.append(replacement)
    observe(risk_owner, '_evaluate_cycle_order_risk', 'risk_evaluation_and_trace')
    observe(adapters, 'decision_payload', 'decision_payload_construction')
    observe(adapters, 'risk_payload', 'risk_payload_construction')
    observe(process.ManagedProcess, '__init__', 'managed_startup')
    observe(process.ManagedProcess, 'request', 'managed_roundtrip')
    try:
        yield seconds, calls
    finally:
        for replacement in reversed(patches):
            replacement.stop()


def producer_write_wait(connections, owner, health=None):
    """Count only producer writes/transactions and writer backpressure/barrier waits."""
    value = sum(connection.seconds['write'] for thread, connection in connections if thread == owner)
    if health is not None:
        value += health.admission_wait_seconds + health.barrier_wait_seconds
    return value


def sample(args):
    """Time actual construction/admission, replay, drain, publication and process reopen."""
    from support.postgres_verification import assert_verification_database, load_test_settings
    import trader.backtest.core as core
    assert_verification_database(load_test_settings(required=True))
    selected = Path(os.environ['PYTHONPATH'].split(os.pathsep)[0]).resolve()
    assert Path(core.__file__).resolve().is_relative_to(selected)
    count = args.count or WORKLOADS[args.workload]
    symbols = ('DEMO', 'OTHER') if args.workload == 'universe' else ('DEMO',)
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    schema = 'hot_path_' + uuid4().hex
    setup = perf_counter()
    with psycopg.connect(test_dsn(), autocommit=True) as connection:
        connection.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    connections, owner = [], get_ident()
    def factory():
        value = PostgresEventStore(dsn=test_dsn(schema))
        measured = ObservedConnection(value.connection())
        value._connection = measured
        if hasattr(value, '_write_target'):
            value._write_target = measured
        connections.append((get_ident(), measured))
        return value
    events = reader = factory()
    settings = environment(reader.connection())
    buffered = args.revision == CANDIDATE
    if buffered:
        from trader.event_store import BufferedEventStore
        from trader.event_store.evidence.postgres import PostgresGroupSink
        from trader.event_store.evidence.policy import WriterLimits
        events = BufferedEventStore(reader, writer_factory=lambda stream, owner: PostgresGroupSink(factory, stream, owner),
                                    max_queue_size=128, max_batch_size=32,
                                    limits=WriterLimits(max_group_bytes=33554432, max_batch_bytes=33554432))
        events.flush()
    journal = {'order_events': [], 'portfolio_snapshots': []}
    original_event = events.record_event
    capture_depth = 0
    def record_event(kind, payload):
        nonlocal capture_depth
        if capture_depth == 0 and kind in journal:
            identity = 'order_event_id' if kind == 'order_events' else 'snapshot_id'
            journal[kind].append(str(payload[identity]))
        capture_depth += 1
        try:
            return original_event(kind, payload)
        finally:
            capture_depth -= 1
    events.record_event = record_event
    data = snapshot(count, symbols)
    setup_seconds = perf_counter() - setup
    durations, waits, queries = [], [], Counter()
    peaks = {'pending_groups': 0, 'pending_bytes': 0, 'oldest_age_seconds': 0}
    original = core.run_cycle
    def producer_wait():
        return producer_write_wait(connections, owner, events.health() if buffered else None)
    def cycle(*a, **kw):
        start, wait, before = perf_counter(), producer_wait(), reader.connection().counts.copy()
        try:
            return original(*a, **kw)
        finally:
            durations.append(perf_counter() - start)
            waits.append(producer_wait() - wait)
            queries.update(reader.connection().counts - before)
            if buffered:
                health = events.health()
                for key in peaks:
                    peaks[key] = max(peaks[key], getattr(health, key))
    core.run_cycle = cycle
    wall, cpu = perf_counter(), process_time()
    try:
        with phases(args.revision) as (seconds, calls), output.with_suffix('.jsonl').open('w') as log:
            sink = RuntimeLogger('qualification.release', LogConfig('INFO', 'json'), log)
            if args.workload == 'managed':
                from trader_research.experiments.diagnostics import research_logging
                with research_logging(sink):
                    result = managed_trial(events, test_dsn(schema), data)
            else:
                result = serialize_backtest_result(runner(events, data, args.workload).run(runtime_logger=sink))
            journal_path = output.with_suffix('.order.json')
            journal_path.write_text(json.dumps(journal)+'\n')
            events.record_event('metrics_snapshots', {'ts': START, 'run_id': 'hot_path_run',
                'session_id': 'hot_path_run', 'cycle_id': None, 'payload': json.dumps(result)})
            draining = perf_counter()
            events.flush()
            health = asdict(events.health()) if buffered else None
            events.close()
            drain_seconds = perf_counter() - draining
        execution_seconds = perf_counter() - wall
        child = subprocess.run([sys.executable, str(Path(__file__).resolve()), 'reopen', '--schema', schema, '--revision', args.revision, '--journal-order', str(journal_path)],
            cwd=selected.parent, env=os.environ.copy(), capture_output=True, text=True, check=False)
        output.with_suffix('.reopen.log').write_text(child.stderr)
        child.check_returncode()
        evidence = json.loads(child.stdout)
        full_seconds = perf_counter() - wall
        assert evidence['decisions'] == count and evidence['failed_runs'] == 0
        if args.workload in ('orders', 'universe'):
            assert evidence['tables']['fill_events']['count'] == ((count + 9) // 10) * len(symbols)
        durations.sort()
        report = {**evidence, 'revision': args.revision, 'workload': args.workload, 'input_digest': data.snapshot_id,
            'imported_source': str(core.__file__), 'schema': schema, 'full_seconds': full_seconds,
            'execution_seconds': execution_seconds, 'setup_seconds': setup_seconds,
            'readback_seconds': full_seconds - execution_seconds, 'post_result_drain_seconds': drain_seconds,
            'cycle_p50_seconds': median(durations), 'cycle_p95_seconds': durations[int(len(durations)*.95)],
            'inclusive_phase_seconds': dict(seconds), 'phase_calls': dict(calls),
            'cpu_seconds': process_time() - cpu, 'max_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            'children_max_rss_kib': resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            'producer_db_wait_seconds': sum(waits), 'cycle_sql_counts': dict(queries),
            'writer_limits': {'max_pending_groups': 128, 'max_bytes': 67108864, 'max_group_bytes': 33554432, 'max_batch_bytes': 33554432} if buffered else None,
            'result_json_bytes': len(json.dumps(result).encode()),
            'writer_health': health, 'sampled_writer_peaks': peaks,
            'sql_connections': [{'producer': thread == owner, 'counts': dict(c.counts), 'seconds': dict(c.seconds)}
                                for thread, c in connections], 'environment': settings,
            'producer_journal_order_sha256': hashlib.sha256(journal_path.read_bytes()).hexdigest(),
            'classification': 'Synthetic engineering release workload; not scientific E1 acceptance'}
        output.write_text(json.dumps(report, default=json_value, indent=2)+'\n')
        print(json.dumps({'output': str(output), 'full_seconds': full_seconds}), flush=True)
    finally:
        core.run_cycle = original
        events.close()


def main():
    """Run one source-pinned sample or independently reopen its retained evidence."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('sample', 'reopen'))
    parser.add_argument('--revision', choices=(BASELINE, CANDIDATE), default=CANDIDATE)
    parser.add_argument('--workload', choices=tuple(WORKLOADS), default='orders')
    parser.add_argument('--count', type=int)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--schema')
    parser.add_argument('--journal-order', type=Path)
    args = parser.parse_args()
    if args.operation == 'reopen':
        from research_release_evidence import readback
        print(json.dumps({**reopen(args.schema), 'semantic': readback(args.schema, args.revision, json.loads(args.journal_order.read_text()))}, default=json_value))
    else:
        sample(args)


if __name__ == '__main__':
    main()
