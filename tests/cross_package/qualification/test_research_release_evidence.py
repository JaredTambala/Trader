"""Contracts for the integrated release's economic and performance verdict.

Subject: Fail-closed comparison and frozen release budgets.
Level: Deterministic qualification-contract tests.
Collaborators: Real audit/verdict helpers with synthetic report inputs; no database.
Guarantees: Economic, provenance, durability, queue, SQL and timing drift cannot pass.
Non-goals: These cases do not establish any measured release improvement.
"""

from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from research_release_evidence import assert_parity, numeric_order  # noqa: E402
from research_release_suite import verdict  # noqa: E402


def _pair():
    common = {'input_digest': 'fixed', 'decisions': 100000, 'reopened': True, 'failed_runs': 0,
              'workload': 'orders', 'semantic': {'tables': {'fills': 'all-exact-fields'},
              'economics_sha256': 'exact-result', 'provenance': {'verified_research_intent_sha256': 'researcher-code'},
              'completion_verified': {'mode': 'ordered'}}, 'full_seconds': 100,
              'producer_db_wait_seconds': 80}
    candidate = {**deepcopy(common), 'full_seconds': 70, 'producer_db_wait_seconds': 10,
                 'cycle_sql_counts': {}, 'max_rss_kib': 100000, 'children_max_rss_kib': 100000,
                 'writer_health': {'peak_accounted_groups': 128, 'peak_accounted_bytes': 60000000,
                                   'accepted_sequence': 20, 'committed_sequence': 20,
                                   'pending_groups': 0, 'pending_bytes': 0}}
    return common, candidate


def test_declared_release_budgets_accept_five_parity_pairs():
    """Five consistent, durable samples must satisfy every declared performance gate."""
    old, new = _pair()
    assert verdict([old]*5, [new]*5)['status'] == 'pass'
    with pytest.raises(AssertionError):
        verdict([old]*4, [new]*4)


@pytest.mark.parametrize('field', ['tables', 'economics_sha256', 'provenance', 'completion_verified'])
def test_changed_economics_provenance_or_completion_cannot_pass(field):
    """The metadata crosswalk cannot excuse arbitrary changes to semantic evidence."""
    old, new = _pair()
    new['semantic'][field] = ({'fills': 'different'} if field == 'tables' else
                              {'verified_research_intent_sha256': 'changed-code'} if field == 'provenance' else
                              {'mode': 'synchronous'} if field == 'completion_verified' else 'changed')
    with pytest.raises(AssertionError):
        assert_parity(old, new)


@pytest.mark.parametrize(('field', 'value'), [('input_digest', 'other'), ('decisions', 99999),
                                             ('reopened', False), ('failed_runs', 1)])
def test_wrong_inputs_missing_decisions_or_false_completion_fail(field, value):
    """Completed timing alone cannot stand in for complete matching research evidence."""
    old, new = _pair()
    new[field] = value
    with pytest.raises(AssertionError):
        assert_parity(old, new)


@pytest.mark.parametrize('case', ['speed', 'wait', 'spread', 'history', 'groups', 'bytes', 'drain', 'rss'])
def test_each_resource_and_performance_gate_is_independent(case):
    """Parity cannot compensate for missed speed, SQL, memory or durable-drain budgets."""
    old, new = _pair()
    samples = [deepcopy(new) for _ in range(5)]
    for sample in samples:
        if case == 'speed':
            sample['full_seconds'] = 76
        if case == 'wait':
            sample['producer_db_wait_seconds'] = 17
        if case == 'history':
            sample['cycle_sql_counts']['risk_history_reads'] = 1
        if case == 'groups':
            sample['writer_health']['peak_accounted_groups'] = 129
        if case == 'bytes':
            sample['writer_health']['peak_accounted_bytes'] = 67108865
        if case == 'drain':
            sample['writer_health']['committed_sequence'] = 19
        if case == 'rss':
            sample['max_rss_kib'] = 2097153
    if case == 'spread':
        samples[-1]['full_seconds'] = 90
    assert verdict([old]*5, samples)['status'] == 'fail'


def test_quantity_mapping_is_lossless_and_leaves_all_other_fields_intact():
    """Only exactly representable quantity type changes are normalized; prices remain exact."""
    order = {'qty': 1, 'price': 99.123456789, 'symbol': 'DEMO'}
    assert numeric_order(order) == {'qty': 1.0, 'price': 99.123456789, 'symbol': 'DEMO'}
    with pytest.raises(AssertionError):
        numeric_order({'qty': 2**53+1})


def test_producer_write_wait_excludes_reads_and_writer_thread_sql():
    """History fetch latency cannot inflate the measured benefit of asynchronous writes."""
    from collections import Counter
    from types import SimpleNamespace
    from research_release_campaign import producer_write_wait
    producer = SimpleNamespace(seconds=Counter(write=4, read=100, fetch=200))
    worker = SimpleNamespace(seconds=Counter(write=300))
    health = SimpleNamespace(admission_wait_seconds=2, barrier_wait_seconds=3)
    assert producer_write_wait([(1, producer), (2, worker)], 1) == 4
    assert producer_write_wait([(1, producer), (2, worker)], 1, health) == 9


def test_large_result_shape_requires_explicit_publication_capacity():
    """Default atomic size rejects the entire large shape; a bounded larger profile admits it."""
    from research_publication_capacity import probe
    result = probe()
    assert result['default_limit'] == 'rejected_whole'
    assert 8388608 < result['encoded_probe_bytes'] < 33554432
