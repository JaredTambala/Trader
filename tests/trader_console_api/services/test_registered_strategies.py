"""Exact registered strategy selection and bounded managed initialization.

Subject: Console adapter over existing canonical managed admission.
Level: Component tests with real representative admission and isolated initialization.
Collaborators: In-memory canonical artifacts, existing repository example and real Bubblewrap.
Guarantees: Exact source/identity, canonical parameter validation and no fallback when isolation is unavailable.
Non-goals: Database persistence, replay profitability or replacement of managed worker qualification.
"""

import pytest

from examples.register_console_strategy import register_example_strategy
from trader_console_api.services.registered_strategies import (
    load_registered_strategy, registered_lineage, registered_parameters, resolve_registered_profile,
)
from trader_research.experiments.implementations import load_passed_implementation
from trader_research.foundation import InMemoryResearchArtifactStore


@pytest.fixture(scope="module")
def admitted():
    """Admit the actual repository strategy once through its supported representative workflow."""
    store = InMemoryResearchArtifactStore()
    result = register_example_strategy(store)
    assert result.ok, result.errors
    implementation, report = load_passed_implementation(store, result.data["implementation_validation_report"]["validation_id"], expected_kind="strategy")
    return store, implementation, registered_lineage(implementation, report)


def test_registered_profile_uses_actual_managed_declarations_and_normalized_parameters(admitted):
    """Only the admitted source produces the profile, scope/lookback and configured scalar parameters."""
    store, implementation, lineage = admitted
    profile, parameters = resolve_registered_profile(store, lineage, parameters={"qty": 2},
        symbols=("DEMO",), asset_class="stock", timeframe="1Min")
    assert profile.profile_id == lineage.profile_id and profile.lookback_bars == 1
    assert "per_symbol" in profile.description and parameters == {"qty": 2}
    assert registered_parameters(implementation, {}) == {"qty": 4}


@pytest.mark.parametrize("change", [{"profile_id": "registered:invented"}, {"source_hash": "f" * 64}])
def test_forged_registered_identity_and_source_fail_before_instantiation(admitted, monkeypatch, change):
    """A client prefix or plausible passed projection cannot replace canonical source/version identity."""
    from unittest.mock import Mock
    store, _, lineage = admitted
    constructor = Mock()
    monkeypatch.setattr("trader_console_api.services.registered_strategies.instantiate_strategy", constructor)
    with pytest.raises(ValueError):
        resolve_registered_profile(store, lineage.model_copy(update=change), parameters={"qty": 2},
            symbols=("DEMO",), asset_class="stock", timeframe="1Min")
    constructor.assert_not_called()


@pytest.mark.parametrize("parameters", [{"qty": -1}, {"qty": 1001}, {"qty": "2"}, {"unknown": 1}, {"qty": float("nan")}])
def test_registered_schema_and_finite_values_remain_authoritative(admitted, parameters):
    """Canonical bounds, types, unknown fields and finite JSON values reject invalid configuration."""
    _, implementation, _ = admitted
    with pytest.raises(ValueError):
        registered_parameters(implementation, parameters)


def test_unavailable_isolation_has_no_trusted_execution_fallback(admitted, monkeypatch):
    """A passed admission cannot override the required OS isolation profile at preflight."""
    from trader_research.experiments.implementations.isolation.process import IsolationUnavailable
    store, _, lineage = admitted
    monkeypatch.setattr("trader_research.experiments.implementations.isolation.process.shutil.which", lambda name: None)
    with pytest.raises(IsolationUnavailable):
        resolve_registered_profile(store, lineage, parameters={"qty": 2}, symbols=("DEMO",), asset_class="stock", timeframe="1Min")


def test_trusted_local_registered_version_is_not_admitted_to_the_console_path():
    """Existing trusted maintained discovery cannot be relabelled into managed browser selection."""
    from tests.trader_console_api.services.test_implementation_lineage import admitted_profile
    profile, store = admitted_profile()
    implementation, report = load_passed_implementation(store, profile.lineage.implementation_validation_id, expected_kind="strategy")
    with pytest.raises(ValueError, match="linux_bwrap"):
        load_registered_strategy(store, registered_lineage(implementation, report))


def test_unsupported_parameter_schema_does_not_silently_become_a_scalar_form(admitted):
    """A passed generic registration cannot bypass the Console scalar parameter boundary."""
    from dataclasses import replace
    _, implementation, _ = admitted
    unsupported = replace(implementation, parameter_schema={"properties": {"config": {"type": "object"}}})
    with pytest.raises(ValueError, match="declared scalar"):
        registered_parameters(unsupported, {"config": {}})


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "invalid"])
def test_registration_cli_rejects_invalid_threshold_before_opening_storage(value, monkeypatch):
    """Nonfinite or malformed example source parameters stop at the CLI boundary."""
    import os
    import subprocess
    import sys
    monkeypatch.delenv("TRADER_CONSOLE_DATABASE_URL", raising=False)
    result = subprocess.run([sys.executable, "-m", "examples.register_console_strategy", "--threshold=" + value],
                            env=os.environ, capture_output=True, text=True, timeout=15)
    assert result.returncode == 2 and "threshold must be a finite number" in result.stderr
