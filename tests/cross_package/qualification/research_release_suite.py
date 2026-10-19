"""Run the frozen, serial, five-pair research release campaign.

Subject: Release-scale economic parity and full-drain performance gates.
Level: Source-revision qualification. Collaborators: Real PostgreSQL and managed workers.
Guarantees: Every sample retained, alternating order, immutable sources and explicit gates.
Non-goals: Production deployments, scientific acceptance, or tuning after measurements.
"""

import argparse
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter
import subprocess
import sys

from hot_path_evidence import WORKLOADS, paired_report
from hot_path_suite import source_manifest
from research_release_campaign import BASELINE, CANDIDATE
from research_release_evidence import assert_parity


BUDGETS = {'pairs': 5, 'orders_improvement': .25, 'representative_regression': .05,
           'paired_spread': .15, 'producer_db_wait_improvement': .80, 'risk_history_reads': 0,
           'max_pending_groups': 128, 'max_pending_bytes': 67108864,
           'max_group_bytes': 33554432, 'max_batch_bytes': 33554432,
           'parent_rss_kib': 2097152, 'child_rss_kib': 2097152}


def hashes():
    """Pin the shared qualification adapters as well as imported production files."""
    directory = Path(__file__).parent
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(directory.glob('*.py'))
            if p.name.startswith(('hot_path', 'research_release'))}


def verdict(before, after):
    """Apply fixed performance budgets only after all economic and durability checks pass."""
    assert len(before) == len(after) == BUDGETS['pairs']
    for old, new in zip(before, after, strict=True):
        assert_parity(old, new)
    old_time, new_time = (median(s['full_seconds'] for s in samples) for samples in (before, after))
    ratios = [b['full_seconds']/a['full_seconds'] for a, b in zip(before, after, strict=True)]
    wait_ratio = median(s['producer_db_wait_seconds'] for s in after) / median(s['producer_db_wait_seconds'] for s in before)
    order = before[0]['workload'] == 'orders'
    checks = {
        'exact_economics_and_authenticated_metadata': True,
        'full_drain_speed': new_time/old_time <= (1-BUDGETS['orders_improvement'] if order else 1+BUDGETS['representative_regression']),
        'paired_spread': max(ratios)-min(ratios) <= BUDGETS['paired_spread'],
        'zero_risk_history_sql': all(s['cycle_sql_counts'].get('risk_history_reads', 0) == 0 for s in after),
        'bounded_writer': all(s['writer_health']['peak_accounted_groups'] <= BUDGETS['max_pending_groups']
                             and s['writer_health']['peak_accounted_bytes'] <= BUDGETS['max_pending_bytes'] for s in after),
        'complete_drain': all(s['writer_health']['accepted_sequence'] == s['writer_health']['committed_sequence']
                              and s['writer_health']['pending_groups'] == 0 and s['writer_health']['pending_bytes'] == 0 for s in after),
        'bounded_rss': all(s['max_rss_kib'] <= BUDGETS['parent_rss_kib']
                          and s['children_max_rss_kib'] <= BUDGETS['child_rss_kib'] for s in after),
    }
    if order:
        checks['producer_db_wait_reduction'] = wait_ratio <= 1-BUDGETS['producer_db_wait_improvement']
    return {'status': 'pass' if all(checks.values()) else 'fail', 'checks': checks,
            'baseline_median_seconds': old_time, 'candidate_median_seconds': new_time,
            'full_improvement': 1-new_time/old_time, 'producer_wait_improvement': 1-wait_ratio,
            'paired_ratios': ratios, 'paired_spread': max(ratios)-min(ratios)}


def run_sample(root, revision, output, workload, count=None):
    """Run one fresh process and retain its diagnostics even when the sample fails."""
    script = Path(__file__).with_name('research_release_campaign.py').resolve()
    if workload == 'phase':
        script = script.with_name('hot_path_campaign.py')
        command = [sys.executable, str(script), 'signals', '--output', str(output)]
    else:
        command = [sys.executable, str(script), 'sample', '--revision', revision,
                   '--workload', workload, '--output', str(output)]
    if count is not None:
        command += ['--count', str(count)]
    env = {**os.environ, 'PYTHONPATH': str(root/'src')+os.pathsep+str(root),
           'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1'}
    print(json.dumps({'started': str(output), 'utc': datetime.now(UTC).isoformat()}), flush=True)
    launched = perf_counter()
    with output.with_suffix('.log').open('w') as log:
        completed = subprocess.run(command, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT)
    if completed.returncode:
        raise RuntimeError(f'Sample failed: inspect {output.with_suffix(".log")}')
    report = json.loads(output.read_text())
    report['cold_process_wall_seconds'] = perf_counter() - launched
    report['cold_process_overhead_seconds'] = report['cold_process_wall_seconds'] - report['full_seconds'] - report.get('setup_seconds', 0)
    output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({'completed': str(output), 'full_seconds': report['full_seconds']}), flush=True)
    return report


def main():
    """Exclude warmups, alternate five pairs, and keep failures as release evidence."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-root', type=Path, required=True)
    parser.add_argument('--candidate-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    roots = {'candidate': args.candidate_root.resolve(), 'baseline': args.baseline_root.resolve()}
    sources = {key: source_manifest(root) for key, root in roots.items()}
    harness = hashes()
    revisions = {'baseline': BASELINE, 'candidate': CANDIDATE}
    workloads = ('orders', 'managed', 'universe', 'signals', 'phase')
    manifest = {'roots': {k: str(v) for k, v in roots.items()}, 'revisions': revisions,
                'sources': sources, 'harness': harness, 'budgets': BUDGETS, 'counts': WORKLOADS,
                'workloads': workloads, 'warmup_decisions': 1000,
                'cold_processes': 'Every retained sample starts fresh; database caches warm after excluded warmups.',
                'measurement': 'Construction, managed admission, replay, result publication, complete drain, fresh-process readback.',
                'ordering': 'candidate/baseline then baseline/candidate; alternate five pairs',
                'time_utc': datetime.now(UTC).isoformat()}
    (output/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    reports = {}
    for workload in workloads:
        if workload != 'phase':
            for key, root in roots.items():
                run_sample(root, revisions[key], output/f'{workload}-{key}-warmup.json', workload, 1000)
        samples = {key: [] for key in roots}
        for index in range(BUDGETS['pairs']):
            for key in (list(roots) if index % 2 == 0 else list(reversed(roots))):
                assert source_manifest(roots[key]) == sources[key], 'Production source changed'
                assert hashes() == harness, 'Qualification harness changed'
                samples[key].append(run_sample(roots[key], revisions[key], output/f'{workload}-{key}-{index+1}.json', workload))
            if workload != 'phase':
                assert_parity(samples['baseline'][-1], samples['candidate'][-1])
        reports[workload] = (paired_report(samples['baseline'], samples['candidate'], signal_phase=True)
                             if workload == 'phase' else verdict(samples['baseline'], samples['candidate']))
        (output/'summary.json').write_text(json.dumps(reports, indent=2)+'\n')
        print(json.dumps({'workload': workload, 'verdict': reports[workload]['status']}), flush=True)
    assert all(r['status'] == 'pass' for r in reports.values()), 'Release performance gate failed; retained evidence is authoritative'


if __name__ == '__main__':
    main()
