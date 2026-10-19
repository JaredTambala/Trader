"""Authenticate release evidence, separating approved contract changes from economics.

Subject: Exact SQL/result parity across the original and integrated research runtime.
Level: Fresh-process release readback. Collaborators: Real PostgreSQL and bundle loaders.
Guarantees: Original hashes retained; only enumerated, authenticated metadata is mapped.
Non-goals: Equating changed financial outcomes or silently discarding new fields.
"""

from copy import deepcopy
from dataclasses import asdict
import hashlib
import json

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from hot_path_campaign import managed_provenance, test_dsn
from hot_path_evidence import TABLES, encoded, evidence_order, fingerprint_rows, result_economics

BASELINE = '0da86ec'
DEFAULT_ADDITIONS = {
    'buffer_max_bytes': 67108864, 'buffer_max_group_bytes': 8388608,
    'buffer_max_batch_bytes': 8388608, 'buffer_max_age_seconds': 5.0,
    'buffer_admission_timeout_seconds': 30.0, 'buffer_drain_timeout_seconds': 30.0,
    'buffer_stall_timeout_seconds': 30.0, 'buffer_batch_delay_seconds': 0.0,
    'trader_service_control_max_age_seconds': 5.0,
    'trader_service_control_refresh_interval_seconds': 1.0,
}


def digest(value):
    """Hash complete canonical content without financial rounding."""
    return hashlib.sha256(encoded(value)).hexdigest()


def scope_payload(scope):
    """Reconstruct the documented review identity from all its economic inputs."""
    fields = ('asset_class', 'symbols', 'timeframe', 'replay_start', 'replay_end',
              'data_scope_id', 'assumptions', 'account_action_policy', 'execution_policy',
              'cash_financing_policy', 'terminal_position_policy', 'rebalance_execution_policy',
              'short_borrow_policy')
    value = {key: scope[key] for key in fields}
    value['benchmark'] = {key: scope['benchmark_' + key] for key in ('id', 'method', 'allocation')}
    value['initial_state'] = {'cash': scope['initial_cash'], 'positions': scope['initial_positions']}
    if 'reservation_policy' in scope:
        value['reservation_policy'] = scope['reservation_policy']
    return value


def normalize_result(result, candidate):
    """Verify the new unconstrained policy and both original scope identities."""
    result = deepcopy(result_economics(result))
    scope = result['review_scope']
    assert scope['scope_fingerprint'] == 'sha256:' + digest(scope_payload(scope))
    if candidate:
        assert scope.pop('reservation_policy') == {
            'capital': 'unconstrained', 'credit_limit': 0, 'max_gross_notional': None,
            'allow_unborrowed_shorts': True, 'short_borrow': None}
        result.pop('completion')  # Independently verified against durable stream prefix below.
    scope['scope_fingerprint'] = 'sha256:' + digest(scope_payload(scope))
    return result


def provenance(connection, schema, candidate):
    """Revalidate bundles and map only source identities and empty added fixture context."""
    original = managed_provenance(connection, schema)
    if not original['admissions']:
        return original, None
    from trader_research.foundation import stable_research_id
    documents = connection.execute('SELECT payload FROM research_implementation_versions '
                                   "ORDER BY payload->>'implementation_kind'").fetchall()
    validations = connection.execute('SELECT payload FROM research_implementation_validations '
                                     "ORDER BY payload->>'implementation_kind'").fetchall()
    intents, risk_id = [], None
    for document, validation in zip(documents, validations, strict=True):
        payload, checked = deepcopy(document['payload']), deepcopy(validation['payload'])
        identity = payload.pop('implementation_version_id')
        assert identity == checked.pop('implementation_version_id')
        assert any(a['implementation_id'] == identity and a['validation_id'] == checked['validation_id']
                   for a in original['admissions'])
        checked.pop('validation_id')
        if payload['implementation_kind'] == 'risk_manager':
            risk_id = identity
        bundle = payload['runtime_requirements']['python_bundle']
        for key in ('bundle_id', 'environment_digest'):
            bundle.pop(key)
        bundle['environment'].pop('trader_code_digest')
        for case in checked['fixture']['behavior_cases']:
            assert case['case_id'] == stable_research_id('behavior_case', case['input'])
            if candidate and case['input']['kind'] == 'risk_manager':
                context = case['input']['context']
                assert context.pop('history') is None and context.pop('account') is None
                assert context.pop('admitted_count') == 0
            case['case_id'] = stable_research_id('behavior_case', case['input'])
        intents.append({'implementation': payload, 'validation': checked})
    return {**original, 'verified_research_intent_sha256': digest(intents)}, risk_id


def configuration(config, result, candidate, managed):
    """Require exact new defaults and execution-cost metadata before comparing old config."""
    config = deepcopy(config)
    if not candidate:
        return config
    assert config.pop('evidence_completion') == result['completion']
    receipt = result['completion']
    assert config.pop('evidence_binding') == {k: receipt[k] for k in ('mode', 'stream_id', 'after_sequence')}
    assert config.pop('risk_history') == {
        'requirements': [{'count': 0, 'strategy_id': None, 'required_since': None, 'horizon_seconds': 0.0}],
        'active_capacity': 10000, 'terminal_capacity': 10000, 'max_horizon_seconds': 31536000.0}
    fees, slippage = result['assumptions']['fees'], result['assumptions']['slippage']
    assert config.pop('account_admission') == {
        'capital': 'unconstrained', 'fee_bps': fees['bps'], 'fee_fixed': fees['fixed_per_order'],
        'fee_minimum': fees['minimum_fee'], 'credit_limit': 0, 'short_borrow': None,
        'slippage_bps': slippage['bps'], 'complete_basket': False, 'max_gross_notional': None,
        'pending_sale_proceeds': 'unavailable', 'allow_unborrowed_shorts': True}
    if managed:
        for key, expected in DEFAULT_ADDITIONS.items():
            assert config.pop(key) == expected, key
        return config
    assert not config, config
    return None


def composition(row, candidate, risk_id, intent):
    """Authenticate the original ordered manager descriptor before mapping wrapper attribution."""
    row = deepcopy(row)
    assert row['manager_count'] == len(row['managers']) == 1
    fingerprint = digest({'catalogue_version': row['catalogue_version'], 'managers': row['managers']})
    assert row['composition_fingerprint'] == fingerprint
    assert row['risk_composition_record_id'] == 'riskcomp_' + digest({'run_id': row['run_id'], 'composition': fingerprint})
    original_manager = deepcopy(row['managers'][0])
    if risk_id:
        expected = {'manager_id': risk_id, 'manager_type': 'managed_python', 'catalogue_version': 'linux_bwrap', 'parameters': {}}
        if not candidate:
            expected = {'manager_id': 'RecordingRiskPipeline', 'manager_type':
                        'trader_research.experiments.backtests.execution.RecordingRiskPipeline',
                        'catalogue_version': 'runtime-1', 'parameters': {}}
        assert original_manager == expected
        row['managers'][0] = {'manager_id': 'verified-risk-intent:' + intent,
                              'manager_type': 'verified-managed-risk', 'catalogue_version': 'qualified', 'parameters': {}}
    row['composition_fingerprint'] = digest({'catalogue_version': row['catalogue_version'], 'managers': row['managers']})
    row['risk_composition_record_id'] = 'riskcomp_' + digest({'run_id': row['run_id'], 'composition': row['composition_fingerprint']})
    return row, original_manager, fingerprint


def numeric_order(order):
    """Normalize int/float quantity representation only when the value is exactly equal."""
    if order is not None and 'qty' in order:
        value = order['qty']
        assert type(value) in (int, float) and value == float(value)
        order['qty'] = float(value)
    return order


def readback(schema, revision, journal_order):
    """Return exact semantic hashes plus authenticated original identity/metadata receipts."""
    from trader.risk.evidence import build_risk_decision_id
    candidate = revision != BASELINE
    tables, identities, admissions, proposals = {}, {}, {}, {}
    completion = None
    if candidate:
        from trader.backtest import BacktestCompletion, require_backtest_completion
        from trader.event_store import PostgresEventStore
        store = PostgresEventStore(dsn=test_dsn(schema))
        try:
            persisted = store.connection().execute('SELECT payload FROM metrics_snapshots ORDER BY ts DESC LIMIT 1').fetchone()[0]
            persisted = json.loads(persisted) if isinstance(persisted, str) else persisted
            receipt = BacktestCompletion(**persisted['completion'])
            require_backtest_completion(store, 'hot_path_run', receipt)
            completion = asdict(receipt)
        finally:
            store.close()
    with psycopg.connect(test_dsn(schema), row_factory=dict_row) as connection:
        result = connection.execute('SELECT payload FROM metrics_snapshots ORDER BY ts DESC LIMIT 1').fetchone()['payload']
        if isinstance(result, str):
            result = json.loads(result)
        provenance_report, risk_id = provenance(connection, schema, candidate)
        intent = provenance_report.get('verified_research_intent_sha256')
        raw_composition = connection.execute('SELECT * FROM risk_compositions').fetchone()
        normalized_composition, manager, fingerprint = composition(raw_composition, candidate, risk_id, intent)
        for table in TABLES:
            columns = connection.execute('''SELECT a.attname FROM pg_index i JOIN pg_attribute a
                ON a.attrelid=i.indrelid AND a.attnum=ANY(i.indkey)
                WHERE i.indrelid=%s::regclass AND i.indisprimary ORDER BY a.attnum''', (table,)).fetchall()
            order = evidence_order(table, [row['attname'] for row in columns])
            if table == 'risk_decisions':
                order = ['decision_ts', 'cycle_id', 'client_order_id', 'manager_position']
            parameters = ()
            if table in journal_order:
                recorded = journal_order[table]
                assert len(recorded) == len(set(recorded)), 'Duplicate producer journal identity'
                total = connection.execute(sql.SQL('SELECT COUNT(*) AS total FROM {}').format(sql.Identifier(table))).fetchone()['total']
                assert total == len(recorded), 'Persisted journal has missing or extra rows'
                identity = 'order_event_id' if table == 'order_events' else 'snapshot_id'
                query = sql.SQL('SELECT e.* FROM {} e JOIN jsonb_array_elements_text(%s::jsonb) '
                    'WITH ORDINALITY captured(identity, ordinal) ON e.{}=captured.identity ORDER BY captured.ordinal').format(
                    sql.Identifier(table), sql.Identifier(identity))
                parameters = (json.dumps(recorded),)
            else:
                query = sql.SQL('SELECT * FROM {} ORDER BY {}').format(sql.Identifier(table),
                    sql.SQL(',').join(map(sql.Identifier, order)) if order else sql.SQL('ctid'))

            def rows(cursor):
                for raw in cursor:
                    row = deepcopy(raw)
                    if table == 'runs':
                        row['config_snapshot'] = configuration(row['config_snapshot'], result, candidate, bool(risk_id))
                    elif table == 'risk_compositions':
                        row = normalized_composition
                    elif table == 'risk_decisions':
                        keys = ('run_id', 'cycle_id', 'client_order_id', 'manager_position', 'before_order')
                        assert row['risk_decision_id'] == build_risk_decision_id(**{k: row[k] for k in keys})
                        assert row['composition_fingerprint'] == fingerprint
                        assert row['manager_id'] == manager['manager_id'] and row['manager_type'] == manager['manager_type']
                        assert row['manager_position'] == 0
                        row['manager_id'] = normalized_composition['managers'][0]['manager_id']
                        row['manager_type'] = normalized_composition['managers'][0]['manager_type']
                        row['composition_fingerprint'] = normalized_composition['composition_fingerprint']
                        for key in ('before_order', 'after_order'):
                            numeric_order(row[key])
                        row['risk_decision_id'] = build_risk_decision_id(**{k: row[k] for k in keys})
                    elif table == 'order_events' and candidate:
                        if row['status'] == 'created':
                            proposals.setdefault(row['cycle_id'], []).append(row['client_order_id'])
                        if row['decision_evidence'] is None:
                            yield row
                            continue
                        evidence = json.loads(row['decision_evidence']) if isinstance(row['decision_evidence'], str) else row['decision_evidence']
                        admission = evidence.pop('admission')
                        assert set(admission) == {'account_version', 'admitted_version', 'allow_unborrowed_shorts',
                            'capital_policy', 'complete_basket', 'control_version', 'fee_bound', 'ordinal',
                            'price_bound', 'proposal_id', 'proposal_order_count', 'proposal_ordinal', 'reserved_qty'}
                        proposed_ids = proposals[row['cycle_id']]
                        assert admission['proposal_order_count'] == len(proposed_ids)
                        assert proposed_ids[admission['proposal_ordinal']] == row['client_order_id']
                        assert admission['proposal_id'] == digest([row['run_id'], row['cycle_id'],
                                                                  admission['account_version'], proposed_ids])
                        assert admission['control_version'] == 0
                        assert admission['fee_bound'] == result['assumptions']['fees']['fixed_per_order']
                        assert admission['price_bound'] > 0
                        assert admission['capital_policy'] == 'unconstrained'
                        assert admission['allow_unborrowed_shorts'] and not admission['complete_basket']
                        assert admission['reserved_qty'] == row['qty']
                        assert admission['admitted_version'] > admission['account_version']
                        assert admission['ordinal'] > 0 and admission['proposal_order_count'] >= 1
                        assert 0 <= admission['proposal_ordinal'] < admission['proposal_order_count']
                        if row['client_order_id'] not in admissions:
                            assert admission['ordinal'] == len(admissions) + 1
                        prior = admissions.setdefault(row['client_order_id'], admission)
                        assert prior == admission
                        row['decision_evidence'] = json.dumps(evidence, sort_keys=True) if evidence else None
                    yield row
            with connection.cursor(name='release_' + table) as cursor:
                cursor.execute(query, parameters)
                tables[table] = fingerprint_rows(table, rows(cursor), identities)
                if table in journal_order:
                    assert tables[table]['count'] == len(journal_order[table]), 'Unmatched producer journal identity'
    normalized = normalize_result(result, candidate)
    return {'tables': tables, 'economics_sha256': digest(normalized), 'provenance': provenance_report,
            'completion_verified': completion, 'admission_count': len(admissions),
            'admission_sha256': digest(admissions), 'original_manager': manager,
            'scope_fingerprint_verified': result['review_scope']['scope_fingerprint']}


def assert_parity(before, after):
    """Reject any economic drift or unexplained evidence change, independent of timings."""
    assert before['input_digest'] == after['input_digest']
    assert before['decisions'] == after['decisions']
    for sample in (before, after):
        assert sample['reopened'] and sample['failed_runs'] == 0
    a, b = before['semantic'], after['semantic']
    for key in ('tables', 'economics_sha256'):
        assert a[key] == b[key], (key, [k for k in a[key] if a[key][k] != b[key][k]] if key == 'tables' else '')
    assert a['provenance'].get('verified_research_intent_sha256') == b['provenance'].get('verified_research_intent_sha256')
    assert b['completion_verified']['mode'] == 'ordered'
