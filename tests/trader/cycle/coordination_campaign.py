"""Bounded coordinator qualification using frozen sources and the existing economic oracle.

No trading implementation lives here. The control is explicitly non-durable;
real cohorts use PostgreSQL, complete publication and fresh-process readback.
"""

import argparse
from contextlib import ExitStack
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
from statistics import median
import subprocess
import sys
from time import perf_counter, process_time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
QUALIFICATION = ROOT / 'tests/cross_package/qualification'
sys.path.insert(0, str(QUALIFICATION))
BASELINE = '5bda01a724e7eda313092c1b92c51f621999ccab'
COUNTS = {'control': 5000, 'orders': 2000, 'signals': 1000, 'universe': 1000, 'managed': 512}


def source_hashes(root):
    """Capture imported production Python contents independently of Git working-tree status."""
    return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((root / 'src').rglob('*.py'))}


def control(count, output):
    """Measure the same real pipeline boundary plus lifetime/setup costs without database I/O."""
    from trader.broker import InternalPaperBroker
    from trader.config import Config
    from trader.control import ControlState
    from trader.cycle import core, pipeline
    from trader.event_store import NoOpEventStore
    from trader.market_data import StaticMarketDataSource
    from trader.portfolio import Portfolio
    from trader.risk.history import RiskHistory
    from trader_standard.risk import NoOpRiskManager
    from trader_standard.strategies.noop import NoOpStrategy
    from trader_logging import LogConfig, RuntimeLogger
    from trader.operational import operational_logging
    from tests.trader.cycle.factories import build_cycle_config, stock_event
    from hot_path_workloads import START

    strategy, manager = NoOpStrategy(), NoOpRiskManager()
    config: Config = replace(build_cycle_config('unused'), mode='backtest', broker_type='internal',
                            market_data_max_age_seconds=count + 60)
    store, portfolio = NoOpEventStore(), Portfolio.empty(cash_balance=1000)
    source = StaticMarketDataSource([stock_event(ts=START)])
    broker, authority = InternalPaperBroker(sleep_on_fill_delay=False), ControlState(replay=True)
    history = RiskHistory(account_id='control', run_id='control', inception=START,
                          requirements=manager.history_requirements())
    durations, seconds = [], {'pipeline': 0.0, 'setup': 0.0}
    wall, cpu = perf_counter(), process_time()
    with ExitStack() as resources:
        def instrument(owner, name, phase):
            original = getattr(owner, name)
            def measured(*args, **kwargs):
                start = perf_counter()
                try:
                    return original(*args, **kwargs)
                finally:
                    seconds[phase] += perf_counter() - start
            resources.enter_context(patch.object(owner, name, measured))
        instrument(pipeline, '_run_market_event_stream_pipeline', 'pipeline')
        instrument(core, '_initialize_cycle_runtime', 'setup')
        kwargs = {}
        if hasattr(core, 'CycleCoordinator'):
            for name in ('__init__', 'prepare', 'close'):
                instrument(core.CycleCoordinator, name, 'setup')
            kwargs['coordinator'] = resources.enter_context(core.CycleCoordinator())
        else:
            instrument(core, 'build_risk_composition', 'setup')
        log = resources.enter_context(output.with_suffix('.jsonl').open('w'))
        resources.enter_context(operational_logging(RuntimeLogger('qualification.control', LogConfig('CRITICAL', 'json'), log)))
        for _ in range(count):
            start = perf_counter()
            result = core.run_cycle(strategy, manager, event_store=store, broker=broker, portfolio=portfolio,
                config=config, run_id='control', run_type='backtest', decision_ts=START,
                market_data_source=source, ingest_market_data=False, control=authority, risk_history=history, **kwargs)
            durations.append(perf_counter() - start)
            if result.status != 'success':
                raise AssertionError('Minimal control did not complete')
    durations.sort()
    return {'count': count, 'full_seconds': perf_counter() - wall, 'pipeline_seconds': seconds['pipeline'],
            'setup_seconds': seconds['setup'], 'coordination_seconds': sum(seconds.values()),
            'cycle_p50_seconds': durations[len(durations)//2], 'cycle_p95_seconds': durations[int(len(durations)*.95)],
            'cpu_seconds': process_time() - cpu, 'max_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            'python': sys.version, 'platform': platform.platform(), 'source_file': core.__file__,
            'classification': 'No-order/no-op evidence control. Includes run lifetime/preparation/close; no durability claim.'}


def sample(args):
    """Use actual selected-tree production code for one bounded control or durable workload."""
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.workload == 'control':
        args.output.write_text(json.dumps(control(args.count, args.output), indent=2) + '\n')
    else:
        from support.postgres_verification import assert_verification_database, load_test_settings
        assert_verification_database(load_test_settings(required=True))
        import hot_path_campaign as campaign
        campaign.BASELINE = BASELINE
        campaign.execute(args)
    report = json.loads(args.output.read_text())
    print(json.dumps({'workload': args.workload, 'seconds': report['full_seconds']}), flush=True)


def campaign(args):
    """Alternate five pairs on frozen trees and retain every sample and exact comparison."""
    from hot_path_evidence import assert_equivalent
    if args.output.exists():
        raise ValueError('Use a fresh evidence directory')
    args.output.mkdir(parents=True)
    roots = {'reference': args.reference_root.resolve(), 'candidate': ROOT}
    sources = {name: source_hashes(root) for name, root in roots.items()}
    harness_paths = [Path(__file__), *QUALIFICATION.glob('hot_path*.py')]
    harness = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in harness_paths}
    protocol = json.loads((ROOT / 'artifacts/qualification/cycle_coordinator/protocol.json').read_text())
    manifest = {'protocol': protocol, 'roots': {key: str(value) for key,value in roots.items()},
                'sources': sources, 'harness': harness,
                'lockfile_sha256': hashlib.sha256((ROOT/'uv.lock').read_bytes()).hexdigest()}
    (args.output/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    summary = {}
    for workload in args.workloads:
        samples = {name: [] for name in roots}
        for repetition in range(-1, 5):
            order = tuple(roots) if repetition % 2 == 0 else tuple(reversed(roots))
            for name in order:
                label = 'warmup' if repetition < 0 else str(repetition)
                output = args.output/f'{workload}-{name}-{label}.json'
                env = {**os.environ, 'PYTHONPATH': str(roots[name]/'src')+':'+str(roots[name]),
                       'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1'}
                command = [sys.executable, str(Path(__file__).resolve()), 'sample', '--workload',workload,
                           '--count',str(COUNTS[workload]),'--output',str(output)]
                completed = subprocess.run(command, cwd=roots[name], env=env, capture_output=True, text=True)
                output.with_suffix('.stderr').write_text(completed.stderr)
                if completed.returncode:
                    raise RuntimeError(f'Sample failed: {output.with_suffix(".stderr")}')
                report = json.loads(output.read_text())
                print(json.dumps({'sample':output.name, 'seconds':report['full_seconds']}), flush=True)
                if repetition >= 0:
                    samples[name].append(report)
        before, after = samples['reference'], samples['candidate']
        if workload != 'control':
            for left, right in zip(before, after, strict=True):
                assert_equivalent(left, right)
        ratio = median(row['full_seconds'] for row in after)/median(row['full_seconds'] for row in before)
        ratios = [right['full_seconds']/left['full_seconds'] for left,right in zip(before,after,strict=True)]
        passed = ratio <= 1.05
        result = {'parity': workload != 'control', 'median_full_ratio': ratio, 'paired_ratios':ratios,
                  'paired_spread':max(ratios)-min(ratios),
                  'reference_median_seconds':median(row['full_seconds'] for row in before),
                  'candidate_median_seconds':median(row['full_seconds'] for row in after)}
        if workload == 'control':
            gain = 1-median(row['coordination_seconds'] for row in after)/median(row['coordination_seconds'] for row in before)
            result['coordination_reduction'] = gain
            passed = passed and gain >= .5
        result['status'] = 'pass' if passed and result['paired_spread'] <= .15 else 'inconclusive_or_failed'
        summary[workload] = result
        (args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    if any(source_hashes(root) != sources[name] for name, root in roots.items()):
        raise AssertionError('Source changed during measurement')
    if any(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=digest for path,digest in harness.items()):
        raise AssertionError('Harness changed during measurement')
    if any(row['status'] != 'pass' for row in summary.values()):
        raise SystemExit('Frozen performance acceptance was not established')


def main():
    """Run a retained campaign or one smoke sample without silently expanding scope."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('campaign','sample'))
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--reference-root',type=Path)
    parser.add_argument('--workloads',nargs='+',choices=tuple(COUNTS),default=list(COUNTS))
    parser.add_argument('--workload',choices=tuple(COUNTS),default='control')
    parser.add_argument('--count',type=int,default=5000)
    args=parser.parse_args()
    (campaign if args.operation=='campaign' else sample)(args)


if __name__ == '__main__':
    main()
