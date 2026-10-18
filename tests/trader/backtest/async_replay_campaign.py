"""Frozen paired actual-PostgreSQL replay admission qualification.

Use the selected checkout on PYTHONPATH, with the existing full economic oracle.
Only a disposable PG_TEST database and unique campaign-owned schemas are used.
"""

from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
import argparse
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from threading import get_ident
from time import perf_counter
from uuid import uuid4

# Share the evidence oracle; import production code only from the selected checkout.
SELECTED = Path(os.environ['PYTHONPATH'].split(os.pathsep)[1])
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tests/cross_package/qualification'))
from hot_path_campaign import environment, reopen, test_dsn  # noqa: E402
from hot_path_evidence import assert_equivalent, json_value  # noqa: E402
from hot_path_workloads import START, TimedConnection, runner, snapshot  # noqa: E402
import psycopg  # noqa: E402
from psycopg import sql  # noqa: E402
from trader.backtest import serialize_backtest_result  # noqa: E402
from trader.event_store import BufferedEventStore, PostgresEventStore  # noqa: E402
from trader.event_store.evidence.postgres import PostgresGroupSink  # noqa: E402
from trader_logging import LogConfig, RuntimeLogger  # noqa: E402


class ObservedConnection(TimedConnection):
    """Include actual transaction enter/exit waits without counting the transaction body twice."""

    @contextmanager
    def transaction(self):
        manager = self.raw.transaction()
        start = perf_counter()
        manager.__enter__()
        self.seconds['write'] += perf_counter() - start
        try:
            yield
        except BaseException:
            start = perf_counter()
            try:
                if not manager.__exit__(*sys.exc_info()):
                    raise
            finally:
                self.seconds['write'] += perf_counter() - start
        else:
            start = perf_counter()
            try:
                manager.__exit__(None, None, None)
            finally:
                self.seconds['write'] += perf_counter() - start


def sample(output: Path, *, buffered: bool, count: int = 2000):
    """Time full completion and capture hot-loop SQL, admission waits and exact reopened evidence."""
    import trader.backtest.core as core
    assert Path(core.__file__).resolve().is_relative_to(SELECTED / "src"), core.__file__
    schema = 'hot_path_' + uuid4().hex
    output.parent.mkdir(parents=True, exist_ok=True)
    with psycopg.connect(test_dsn(), autocommit=True) as admin:
        admin.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    connections = []
    main_thread = get_ident()
    setup = perf_counter()
    def factory():
        store = PostgresEventStore(dsn=test_dsn(schema))
        observed = ObservedConnection(store.connection())
        # Both public write routing and explicit transaction/read routing must be observed.
        store._connection = store._write_target = observed
        connections.append((get_ident(), observed))
        return store
    store = reader = factory()
    settings = environment(reader.connection())
    if buffered:
        store = BufferedEventStore(reader, writer_factory=lambda stream, owner: PostgresGroupSink(factory, stream, owner),
                                   max_batch_size=32, max_queue_size=128)
        store.flush()
    data = snapshot(count)
    execution = runner(store, data, 'orders')
    setup_seconds = perf_counter() - setup
    original_cycle = core.run_cycle
    cycles, waits = [], []
    sql_counts = Counter()
    def producer_wait():
        seconds = sum(c.seconds['write'] for thread, c in connections if thread == main_thread)
        if buffered:
            health = store.health()
            seconds += health.admission_wait_seconds + health.barrier_wait_seconds
        return seconds
    def timed_cycle(*args, **kwargs):
        before = producer_wait()
        counts = Counter(reader.connection().counts)
        start = perf_counter()
        try:
            return original_cycle(*args, **kwargs)
        finally:
            cycles.append(perf_counter() - start)
            waits.append(producer_wait() - before)
            sql_counts.update(reader.connection().counts - counts)
    core.run_cycle = timed_cycle
    started = perf_counter()
    try:
        with output.with_suffix('.jsonl').open('w') as log:
            result = serialize_backtest_result(execution.run(runtime_logger=RuntimeLogger('qualification.replay', LogConfig('INFO', 'json'), log)))
        replay_seconds = perf_counter() - started
        store.record_event('metrics_snapshots', {'ts': START, 'run_id': 'hot_path_run',
            'session_id': 'hot_path_run', 'cycle_id': None, 'payload': json.dumps(result)})
        drain_start = perf_counter()
        store.flush()
        health = asdict(store.health()) if buffered else None
        store.close()
        final_drain = perf_counter() - drain_start
        child = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--reopen', schema],
                               env=os.environ.copy(), capture_output=True, text=True, check=True, timeout=60)
        evidence = json.loads(child.stdout)
        full = perf_counter() - started
        assert evidence['decisions'] == count
        assert evidence['tables']['fill_events']['count'] == count // 10
        report = {**evidence, 'count': count, 'mode': 'buffered' if buffered else 'synchronous',
            'full_seconds': full, 'replay_seconds': replay_seconds, 'setup_seconds': setup_seconds,
            'producer_db_wait_seconds': sum(waits), 'cycle_sql_counts': dict(sql_counts),
            'cycle_p50_seconds': median(cycles), 'cycle_p95_seconds': sorted(cycles)[int(len(cycles)*.95)],
            'post_result_drain_seconds': final_drain, 'writer_health': health,
            'sql_connections': [{'producer': thread == main_thread, 'seconds': dict(c.seconds), 'counts': dict(c.counts)}
                                for thread, c in connections], 'environment': settings,
            'input_digest': data.snapshot_id, 'schema': schema}
        output.write_text(json.dumps(report, indent=2, default=json_value)+'\n')
        print(json.dumps({k: report[k] for k in ('mode','full_seconds','producer_db_wait_seconds')}), flush=True)
    finally:
        core.run_cycle = original_cycle
        store.close()
        with psycopg.connect(test_dsn(), autocommit=True) as admin:
            admin.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))


def campaign(baseline: Path, output: Path):
    """Run all frozen pairs serially and enforce wait, full-drain and exact parity gates."""
    root = Path(__file__).resolve().parents[3]
    output.mkdir(parents=True, exist_ok=True)
    samples = {'baseline': [], 'candidate': []}
    for pair in range(6):
        for label in (('baseline','candidate') if pair % 2 == 0 else ('candidate','baseline')):
            tree = baseline.resolve() if label == 'baseline' else root
            target = output / f'pair-{pair}-{label}.json'
            command = [sys.executable, str(Path(__file__).resolve()), '--output', str(target)]
            if label == 'candidate':
                command.append('--buffered')
            subprocess.run(command, cwd=tree, env={**os.environ,'PYTHONPATH':f'{tree}/src:{tree}'}, check=True, timeout=300)
            sample_value = json.loads(target.read_text())
            if pair:
                samples[label].append(sample_value)
        if pair:
            assert_equivalent(samples['baseline'][-1], samples['candidate'][-1])
    fields = ('full_seconds','replay_seconds','producer_db_wait_seconds','cycle_p50_seconds','cycle_p95_seconds','post_result_drain_seconds')
    medians = {label: {key: median(item[key] for item in values) for key in fields} for label, values in samples.items()}
    before, after = medians['baseline'], medians['candidate']
    paired_ratios = [a['full_seconds'] / b['full_seconds']
                     for b, a in zip(samples['baseline'], samples['candidate'], strict=True)]
    gates = {'repeatable': max(paired_ratios) - min(paired_ratios) <= .15,
             'producer_wait': after['producer_db_wait_seconds'] <= before['producer_db_wait_seconds']*.2,
             'full_completion': after['full_seconds'] <= before['full_seconds']*1.05,
             'hot_loop_reads': all(item['cycle_sql_counts'].get('read',0)==0 for item in samples['candidate'])}
    paths = list(root.glob('src/trader/**/*.py')) + [Path(__file__).resolve()] + list(root.glob('tests/cross_package/qualification/hot_path_*.py'))
    summary = {'baseline':'5254183d046ae29e1e77c182e2c59e42a30918a1', 'pairs':5, 'decisions':2000,
               'medians':medians,'gates':gates,'paired_full_ratios':paired_ratios,
               'economic_parity':'exact','economics_sha256':samples['candidate'][0]['economics_sha256'],
               'source_sha256':{str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in paths}}
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary['medians'],indent=2))
    assert all(gates.values()), gates


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-root',type=Path)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--buffered',action='store_true')
    parser.add_argument('--count',type=int,default=2000)
    parser.add_argument('--reopen')
    args=parser.parse_args()
    if args.reopen:
        print(json.dumps(reopen(args.reopen)))
    elif args.baseline_root:
        campaign(args.baseline_root,args.output.resolve())
    else:
        sample(args.output.resolve(),buffered=args.buffered,count=args.count)
