"""Audit source-derived managed-risk identities against untouched measured SQL evidence.

This readback-only supplement never changes production, measured reports or the
frozen timing harness. All admission validation uses the original imported tree.
"""

import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tests/cross_package/qualification'))
from hot_path_evidence import encoded, fingerprint_rows, json_value  # noqa: E402


def normalized_rows(rows, admitted_id, intent):
    """Verify producer identities, replacing only a proven source-derived risk identity."""
    from trader.risk.evidence import build_risk_decision_id
    compositions, decisions = deepcopy(rows['risk_compositions']), deepcopy(rows['risk_decisions'])
    assert len(compositions) == 1, 'This audit only admits the frozen single-manager workload'
    composition = compositions[0]
    assert composition['manager_count'] == 1 and len(composition['managers']) == 1
    manager = composition['managers'][0]
    assert manager['manager_id'] == admitted_id and manager['manager_type'] == 'managed_python'
    def digest(value):
        return hashlib.sha256(encoded(value)).hexdigest()
    def composition_hash():
        return digest({'catalogue_version': composition['catalogue_version'], 'managers': composition['managers']})
    old_fingerprint = composition_hash()
    assert composition['composition_fingerprint'] == old_fingerprint
    assert composition['risk_composition_record_id'] == 'riskcomp_' + digest(
        {'run_id': composition['run_id'], 'composition': old_fingerprint})
    manager['manager_id'] = 'verified-risk-intent:' + intent
    composition['composition_fingerprint'] = composition_hash()
    composition['risk_composition_record_id'] = 'riskcomp_' + digest(
        {'run_id': composition['run_id'], 'composition': composition['composition_fingerprint']})
    for row in decisions:
        assert row['manager_id'] == admitted_id and row['manager_position'] == 0
        assert row['manager_type'] == 'managed_python' and row['composition_fingerprint'] == old_fingerprint
        assert row['risk_decision_id'] == build_risk_decision_id(**{
            key: row[key] for key in ('run_id', 'cycle_id', 'client_order_id', 'manager_position', 'before_order')})
        row['manager_id'] = manager['manager_id']
        row['composition_fingerprint'] = composition['composition_fingerprint']
    return {'risk_compositions': compositions, 'risk_decisions': decisions}


def sample(report_path, output):
    """Reopen the original schema, authenticate original hashes and retain every risk row."""
    import psycopg
    from psycopg.rows import dict_row
    from hot_path_campaign import reopen, test_dsn
    from support.postgres_verification import assert_verification_database, load_test_settings
    assert_verification_database(load_test_settings(required=True))
    original = json.loads(report_path.read_text())
    current = reopen(original['schema'])
    for key in ('tables', 'economics_sha256', 'provenance', 'decisions', 'failed_runs', 'reopened'):
        assert current[key] == original[key], f'Measured evidence changed: {key}'
    with psycopg.connect(test_dsn(original['schema']), row_factory=dict_row) as connection:
        rows = {table: connection.execute('SELECT * FROM ' + table + ' ORDER BY ' + primary).fetchall()
                for table, primary in [('risk_compositions', 'risk_composition_record_id'),
                                       ('risk_decisions', 'risk_decision_id')]}
        risk = connection.execute("SELECT payload FROM research_implementation_validations "
                                  "WHERE payload->>'implementation_kind'='risk_manager'").fetchall()
    assert len(risk) == 1
    risk = risk[0]['payload']
    admission = next(item for item in current['provenance']['admissions']
                     if item['implementation_id'] == risk['implementation_version_id'])
    assert admission['validation_id'] == risk['validation_id']
    for table, values in rows.items():
        assert fingerprint_rows(table, values) == original['tables'][table]
    normalized = normalized_rows(rows, admission['implementation_id'], current['provenance']['intent_sha256'])
    output.write_text(json.dumps({'measured_report': str(report_path), 'measured_sha256': hashlib.sha256(report_path.read_bytes()).hexdigest(),
        'original_evidence_reauthenticated': True, 'admission_crosswalk': admission,
        'intent_sha256': current['provenance']['intent_sha256'], 'raw_rows': rows,
        'normalized_hashes': {table: fingerprint_rows(table, values) for table, values in normalized.items()}},
        indent=2, default=json_value) + '\n')


def audit(directory):
    """Supplement all five original pairs without changing or rerunning their measurements."""
    from coordination_campaign import source_hashes
    manifest = json.loads((directory/'manifest.json').read_text())
    for name, root in manifest['roots'].items():
        assert source_hashes(Path(root)) == manifest['sources'][name], 'Production source changed'
    for path, digest in manifest['harness'].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest() == digest, 'Timing harness changed'
    reports = {'reference': [], 'candidate': []}
    for index in range(5):
        audits = {}
        for name, root in manifest['roots'].items():
            report_path = directory/f'managed-{name}-{index}.json'
            output = directory/f'managed-{name}-{index}-identity-audit.json'
            env = {**os.environ, 'PYTHONPATH': str(Path(root)/'src') + ':' + root}
            subprocess.run([sys.executable, str(Path(__file__).resolve()), '--sample', str(report_path),
                            '--output', str(output)], cwd=root, env=env, check=True)
            reports[name].append(json.loads(report_path.read_text()))
            audits[name] = json.loads(output.read_text())
        for key in ('intent_sha256', 'normalized_hashes'):
            assert audits['reference'][key] == audits['candidate'][key], f'Managed parity mismatch: {key}'
        before, after = reports['reference'][-1], reports['candidate'][-1]
        for key in ('input_digest', 'decisions', 'economics_sha256'):
            assert before[key] == after[key]
        assert {k:v for k,v in before['tables'].items() if k not in audits['reference']['normalized_hashes']} == {
            k:v for k,v in after['tables'].items() if k not in audits['candidate']['normalized_hashes']}
    before, after = reports['reference'], reports['candidate']
    ratios = [b['full_seconds']/a['full_seconds'] for a,b in zip(before,after,strict=True)]
    ratio = median(b['full_seconds'] for b in after)/median(a['full_seconds'] for a in before)
    result = {'all_five_pairs_exact_after_verified_admission_identity_crosswalk': True,
        'reference_median_seconds': median(a['full_seconds'] for a in before),
        'candidate_median_seconds': median(a['full_seconds'] for a in after),
        'median_full_ratio':ratio, 'paired_ratios':ratios, 'paired_spread':max(ratios)-min(ratios),
        'status':'pass' if ratio <= 1.05 and max(ratios)-min(ratios) <= .15 else 'inconclusive_or_failed',
        'audit_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'scope':'Readback-only supplement; original raw reports, timing harness and measurements unchanged.'}
    (directory/'managed-identity-audit-summary.json').write_text(json.dumps(result,indent=2)+'\n')
    assert result['status'] == 'pass'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path)
    parser.add_argument('--sample', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.sample:
        sample(args.sample, args.output)
    else:
        audit(args.directory.resolve())
