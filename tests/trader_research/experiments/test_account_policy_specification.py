"""Retained account policy at canonical experiment boundaries.

Subject: Request normalization, immutable specification identity and optimisation inheritance.
Level: Application contracts with real core policy validation and canonical services.
Collaborators: In-memory artifacts and admitted bounded strategy; execution is trapped for cloning.
Guarantees: No omitted/drifted/unsupported policy can acquire execution authority.
Non-goals: Financial arithmetic and PostgreSQL/worker execution, qualified separately.
"""

from copy import deepcopy
from dataclasses import replace

import pytest

from tests.trader_research.experiments.optimization_fixtures import _base_validations
from trader.config import build_config
from trader.portfolio.reservations import ReservationPolicy
from trader_research.experiments import create_backtest_specification, validate_backtest_specification
from trader_research.experiments.specifications import load_passed_backtest_specification
from trader_research.experiments.specifications.account_policy import normalize_reservation_policy
from trader_research.experiments.specifications.common import normalize_assumptions
from trader_research.experiments.optimization.executor import BacktestOptimizationTrialExecutor
from trader_research.foundation import InMemoryResearchArtifactStore


@pytest.mark.parametrize('value', [{}, {'capital':'wrong'}, {'capital':'credit','credit_limit':float('inf')},
    {'capital':'funded','credit_limit':1}, {'capital':'funded','allow_unborrowed_shorts':True},
    {'capital':'funded','max_gross_notional':-1}, {'capital':'funded','short_borrow':{}},
    {'capital':'credit','credit_limit':True}, {'capital':'funded','fallback':'unconstrained'}, {'capital':[]}, {'capital':{}}, []])
def test_policy_request_rejects_unsupported_or_ambiguous_values(value):
    """Unsupported finance and malformed limits never silently select another convention."""
    with pytest.raises(ValueError):
        normalize_reservation_policy(value)


def test_default_is_explicit_and_cash_unconstrained_does_not_imply_short_authority():
    """Only omitted policy retains the prior unconstrained/unborrowed-short research convention."""
    assert normalize_reservation_policy(None)['allow_unborrowed_shorts'] is True
    assert normalize_reservation_policy({'capital':'unconstrained'})['allow_unborrowed_shorts'] is False
    assert normalize_reservation_policy(ReservationPolicy(capital='credit', credit_limit=50))['credit_limit'] == 50
    with pytest.raises(ValueError, match='explicit specification argument'):
        normalize_assumptions({'reservation_policy': {'capital':'funded'}})


def new_spec(store, base, policy, **kwargs):
    """Create the same experiment with only its explicit capital assumption changed."""
    return create_backtest_specification(
        strategy_specification_validation_ref=base['strategy_specification_validation_id'],
        dataset_manifest=base['dataset']['payload'], data_quality_report=base['data_quality']['payload'],
        reservation_policy=policy, artifact_store=store, **kwargs)


def test_policy_identity_validation_and_execution_drift_guards():
    """Policy edits produce new IDs; changing or deleting a sealed policy invalidates authority."""
    store = InMemoryResearchArtifactStore()
    validation, _ = _base_validations(store)
    base, _ = load_passed_backtest_specification(store, validation)
    ids = {base['backtest_specification_id']}
    for policy in ({'capital':'funded'}, {'capital':'credit','credit_limit':50}):
        created = new_spec(store, base, policy)
        assert created.ok
        payload = created.data['backtest_specification']
        ids.add(payload['backtest_specification_id'])
        check = validate_backtest_specification(backtest_specification=payload, artifact_store=store)
        assert check.ok
        original = store.load_artifact_record('backtest_specification', payload['backtest_specification_id'])
        for altered in (dict(payload, reservation_policy={**payload['reservation_policy'], 'max_gross_notional':100}),
                        {key:value for key,value in payload.items() if key != 'reservation_policy'}):
            assert not validate_backtest_specification(backtest_specification=altered, artifact_store=store).ok
            store._records[('backtest_specification', original.artifact_id)] = replace(original, payload=altered)
            with pytest.raises(ValueError):
                load_passed_backtest_specification(store, check.data['backtest_specification_validation_report']['validation_id'])
            store._records[('backtest_specification', original.artifact_id)] = original
    assert len(ids) == 3
    for capital in ('funded', 'credit', 'unconstrained'):
        rejected = new_spec(store, base, {'capital':capital}, initial_positions=[{'symbol':'DEMO','qty':-1,'avg_price':100}])
        assert not rejected.ok and 'Initial short positions' in rejected.errors[0]['message']
    assert new_spec(store, base, None, initial_positions=[{'symbol':'DEMO','qty':-1,'avg_price':100}]).ok


def test_optimization_child_retains_exact_selected_account_policy(monkeypatch):
    """A parameter trial inherits capacity assumptions instead of reverting to omission defaults."""
    store = InMemoryResearchArtifactStore()
    validation, _ = _base_validations(store)
    base, _ = load_passed_backtest_specification(store, validation)
    created = new_spec(store, base, {'capital':'credit','credit_limit':60,'max_gross_notional':500})
    spec = created.data['backtest_specification']
    check = validate_backtest_specification(backtest_specification=spec, artifact_store=store)
    captured = []
    def stop_after_child(**kwargs):
        child, _ = load_passed_backtest_specification(store, kwargs['backtest_specification_validation_ref'])
        captured.append(deepcopy(child))
        raise ValueError('stop after inspecting real child specification')
    monkeypatch.setattr('trader_research.experiments.optimization.executor.run_backtest_specification', stop_after_child)
    executor = BacktestOptimizationTrialExecutor(event_store=None, config=build_config({}), artifact_store=store)
    executor.execute(plan={'base_backtest_specification_validation_id':check.data['backtest_specification_validation_report']['validation_id']},
                     parameters={'/strategy/parameters/period':3}, trial_id='trial', optimization_run_id='optimisation')
    assert len(captured) == 1
    assert captured[0]['reservation_policy'] == spec['reservation_policy']
    assert captured[0]['parent_specification_ref'] == spec['backtest_specification_id']
