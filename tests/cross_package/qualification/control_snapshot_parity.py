"""Compare short control-snapshot replays to retained pre-change evidence.

This uses the exact oracle, separately verifying the two new control configuration
fields in managed run provenance before comparing every unchanged field.
It also compares log event counts and the E1–E8 engineering economic digests.
Timings remain development observations, not a paired full-release speedup claim.
"""

from collections import Counter
import json
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from hot_path_campaign import test_dsn
from hot_path_evidence import assert_equivalent, fingerprint_rows


def verify_control_configuration(before: dict, after: dict) -> dict:
    """Check only the explicit added defaults; retain exact comparison of other run facts."""
    rows = []
    for sample in (before, after):
        with psycopg.connect(test_dsn(sample['schema']), row_factory=dict_row) as connection:
            rows.append(connection.execute('SELECT * FROM runs ORDER BY run_id').fetchall())
    expected = {'trader_service_control_max_age_seconds': 5.0,
                'trader_service_control_refresh_interval_seconds': 1.0}
    for old, new in zip(*rows, strict=True):
        a, b = old['config_snapshot'], new['config_snapshot']
        if isinstance(a, str):
            a = json.loads(a)
        if isinstance(b, str):
            b = json.loads(b)
        assert not set(expected) & set(a)
        assert {key: b.pop(key) for key in expected} == expected
        assert a == b
        new['config_snapshot'] = old['config_snapshot']
    assert fingerprint_rows('runs', rows[0]) == fingerprint_rows('runs', rows[1])
    return expected


def compare(root: Path) -> dict:
    """Verify retained evidence exactly and report observed query-count reductions."""
    previous = root / 'risk_history'
    current = root / 'control_snapshots'
    reports = {}
    for name in ('orders', 'universe', 'managed'):
        before = json.loads((previous / f'candidate-{name}.json').read_text())
        after = json.loads((current / f'{name}.json').read_text())
        additions = {}
        if name == 'managed':
            additions = verify_control_configuration(before, after)
            comparable = {**after, 'tables': {**after['tables'], 'runs': before['tables']['runs']}}
        else:
            comparable = after
        assert_equivalent(before, comparable)
        old_logs = [json.loads(line) for line in (previous / f'candidate-{name}.jsonl').read_text().splitlines()]
        new_logs = [json.loads(line) for line in (current / f'{name}.jsonl').read_text().splitlines()]
        assert Counter(row['event'] for row in old_logs) == Counter(row['event'] for row in new_logs)
        reports[name] = {'parity': 'exact unchanged semantics', 'verified_config_additions': additions, 'economics_sha256': after['economics_sha256'],
                         'decisions': after['decisions'], 'log_events_preserved': len(new_logs),
                         'sql_reads_before': before['sql_counts']['read'],
                         'sql_reads_after': after['sql_counts']['read']}
    old_equity = json.loads((previous / 'equity-parity.json').read_text())
    new_equity = json.loads((current / 'equity-candidate.json').read_text())
    old_digests = {row['profile']: row['economic_digest'] for row in old_equity['profiles']}
    new_digests = {row['profile']: row['economic_digest'] for row in new_equity['profiles']}
    assert old_digests == new_digests
    return {'status': 'passed', 'reference_commit': '04498d2', 'workloads': reports,
            'equity_profiles': new_digests, 'classification': 'development parity/query evidence; not release timing qualification'}


if __name__ == '__main__':
    root = Path('artifacts/qualification')
    result = compare(root)
    (root / 'control_snapshots/parity.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
