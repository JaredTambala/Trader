"""Compare bounded ledger batching with the preceding production sink.

Subject: Ledger statement count, durable row parity and direct-writer drain.
Level: Actual PostgreSQL source-revision performance qualification.
Collaborators: Existing mixed-event batch campaign and real driver traces.
Guarantees: Five alternating pairs, excluded warmups, unchanged row/digest oracle.
Non-goals: Whole-research throughput or scientific acceptance.
"""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys


def main():
    """Retain every sample and enforce ledger-count and drain gates on a frozen workload."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    roots = {'baseline': args.baseline_root.resolve(), 'candidate': root}
    manifest = {'pairs': 5, 'groups': 1700, 'event_count_mix': '31:1:1:1 for 1/2/3/4 writes', 'batch_size': 32,
                'drain_improvement': .20, 'ledger_statement_reduction': .95,
                'sources': {label: sha256((tree/'src/trader/event_store/evidence/postgres.py').read_bytes()).hexdigest()
                            for label, tree in roots.items()}}
    (output/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    samples = {label: [] for label in roots}
    counts = {}
    for index in range(6):
        for label in (list(roots) if index % 2 == 0 else list(reversed(roots))):
            tree = roots[label]
            target = output/f'{label}-{index}.json'
            command = [sys.executable, str(root/'tests/trader/event_store/ledger_batch_workload.py'),
                       '--output', str(target)]
            with target.with_suffix('.log').open('w') as log:
                subprocess.run(command, cwd=tree, env={**os.environ, 'PYTHONPATH': f'{tree}/src:{tree}'},
                               stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
            report = json.loads(target.read_text())
            counts[label] = report['ledger_insert_executions']
            if index:
                samples[label].append(report)
            print(index, label, report['drain_seconds'], flush=True)
    for key in ('rows_sha256', 'ledger_sha256'):
        assert len({r[key] for rows in samples.values() for r in rows}) == 1, key
    medians = {label: median(r['drain_seconds'] for r in rows) for label, rows in samples.items()}
    gain = 1 - medians['candidate']/medians['baseline']
    reduction = 1 - counts['candidate']/counts['baseline']
    result = {'medians_seconds': medians, 'drain_improvement': gain, 'ledger_inserts': counts,
              'ledger_statement_reduction': reduction, 'exact_rows_and_digests': True,
              'gates': {'drain': gain >= .20, 'ledger_statements': reduction >= .95}}
    (output/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2), flush=True)
    assert all(result['gates'].values()), 'Ledger batching gate failed'


if __name__ == '__main__':
    main()
