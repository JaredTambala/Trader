"""Canonical research execution-policy admission.

Subject: Explicit recorded-open policy in immutable research assumptions.
Level: Unit contract with the real core policy constructor.
Collaborators: No stores, workers or brokers.
Guarantees: Required clocks and conventions are validated without fallback.
Non-goals: Actual fill accounting, covered by the PostgreSQL authoring journey.
"""

import pytest
from trader_research.experiments.specifications.common import normalize_assumptions, recorded_open_policy


@pytest.mark.parametrize("policy", [None, {}, {"convention": "full_minute_delay"},
    {"convention": "wrong", "delay_intervals": 1},
    {"convention": "full_minute_delay", "delay_intervals": 0},
    {"convention": "full_minute_delay", "delay_intervals": True},
    {"convention": "full_minute_delay", "delay_intervals": 1, "fallback": "close"}])
def test_invalid_recorded_open_policies_fail_closed(policy):
    """Malformed or ambiguous policies cannot fall back to close-price execution."""
    with pytest.raises(ValueError):
        normalize_assumptions({"recorded_open_policy": policy})


def test_explicit_policy_preserves_delay_and_optional_legacy_close_model():
    """An explicit delayed-open policy retains its exact interval count."""
    assumptions = normalize_assumptions({"recorded_open_policy": {"convention": "full_minute_delay", "delay_intervals": 2}})
    assert recorded_open_policy(assumptions).delay_intervals == 2
    assert recorded_open_policy({}) is None
