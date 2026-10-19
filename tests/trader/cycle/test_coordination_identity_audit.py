"""Narrow admission identity normalization for coordinator evidence qualification.

Subject: Verification before substituting source-derived managed-risk identities.
Level: Unit. Collaborators: Actual risk evidence constructors, no DB or worker.
Guarantees: Derived IDs are verified and financial/configuration changes remain visible.
Non-goals: Performance measurement, admission authority or PostgreSQL durability.
"""

from copy import deepcopy
import json

import pytest

from trader.risk.evidence import RiskManagerDescriptor, build_risk_composition, build_risk_decision_id
from tests.trader.cycle.coordination_identity_audit import normalized_rows, fingerprint_rows


def evidence(manager_id, quantity=2, parameters=None):
    """Create correctly derived identities with independently variable economic/configuration facts."""
    class Manager:
        def risk_descriptor(self):
            return RiskManagerDescriptor(manager_id, 'managed_python', 'linux_bwrap', parameters or {})
    composition = build_risk_composition([Manager()]).to_record(run_id='run', session_id='run')
    composition['managers'] = json.loads(composition['managers'])
    decision = {'run_id':'run','cycle_id':'cycle','client_order_id':'order','manager_position':0,
                'before_order':{'qty':4,'symbol':'DEMO','side':'buy'}}
    decision['risk_decision_id'] = build_risk_decision_id(**decision)
    decision.update(manager_id=manager_id, manager_type='managed_python',
                    composition_fingerprint=composition['composition_fingerprint'], after_qty=quantity)
    return {'risk_compositions':[composition], 'risk_decisions':[decision]}


def hashes(rows, identity):
    """Hash every retained field after the narrowly validated identity crosswalk."""
    return {key:fingerprint_rows(key, values) for key,values in normalized_rows(rows,identity,'same-intent').items()}


def test_verified_admission_identity_changes_compare_equal():
    """Only source-derived admission/composition identities may differ for identical risk facts."""
    assert hashes(evidence('old'), 'old') == hashes(evidence('new'), 'new')


@pytest.mark.parametrize('table,field', [('risk_compositions','composition_fingerprint'),
    ('risk_compositions','risk_composition_record_id'),('risk_decisions','risk_decision_id'),
    ('risk_decisions','manager_id'),('risk_decisions','composition_fingerprint')])
def test_invalid_producer_identity_is_rejected(table, field):
    """No identity is normalized until its admitted origin and deterministic derivation validate."""
    rows = deepcopy(evidence('old'))
    rows[table][0][field] = 'tampered'
    with pytest.raises(AssertionError):
        normalized_rows(rows,'old','same-intent')


@pytest.mark.parametrize('changed', [{'quantity':3}, {'parameters':{'limit':3}}])
def test_changed_risk_economics_or_configuration_remain_different(changed):
    """Crosswalking a valid ID must not erase changes to risk decisions or manager parameters."""
    assert hashes(evidence('old'), 'old') != hashes(evidence('new', **changed), 'new')
