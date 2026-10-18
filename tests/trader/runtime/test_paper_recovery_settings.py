"""Explicit paper recovery configuration boundary.

Subject: Account identity, coverage and budget normalization.
Level: Unit. Collaborators: Real immutable settings/policy values only.
Guarantees: No implicit remote account, unbounded history or unconstrained paper capital.
Non-goals: Broker reads, SQL hydration and strategy execution.
"""

from datetime import UTC, datetime

import pytest

from trader.portfolio.reservations import ReservationPolicy
from trader.runtime.account_recovery import PaperRecoveryError, PaperRecoverySettings, resolve_paper_recovery_settings


def test_configuration_requires_explicit_account_coverage():
    """Missing paper configuration cannot fall back to inferred account authority."""
    with pytest.raises(PaperRecoveryError, match="configuration_required"):
        resolve_paper_recovery_settings({})


@pytest.mark.parametrize("changes", [
    {"account_id": ""}, {"coverage_start": datetime(2026, 1, 1)}, {"max_order_events": True},
    {"max_open_orders": 500}, {"query_timeout_ms": 0}, {"fee_bound": float("nan")},
    {"price_buffer_fraction": -1}, {"policy": ReservationPolicy(capital="unconstrained")},
])
def test_invalid_recovery_settings_fail_before_side_effects(changes):
    """Malformed identities, dates and budgets are rejected at the typed boundary."""
    with pytest.raises(ValueError):
        PaperRecoverySettings(**({"account_id": "paper", "coverage_start": datetime(2026, 1, 1, tzinfo=UTC)} | changes))


def test_yaml_boundary_normalizes_explicit_settings_and_rejects_unknown_fields():
    """The service accepts documented settings and refuses misspelled policy keys."""
    raw = {"trader_service": {"paper_recovery": {"account_id": "paper", "coverage_start": "2026-01-01T00:00:00Z",
            "capital": "credit", "credit_limit": 100, "active_capacity": 20}}}
    value = resolve_paper_recovery_settings(raw)
    assert value.policy.credit_limit == 100
    assert value.limits.active_capacity == 20
    raw["trader_service"]["paper_recovery"]["account_label"] = "other"
    with pytest.raises(ValueError, match="Unknown"):
        resolve_paper_recovery_settings(raw)


@pytest.mark.parametrize("path", ["configs/example.yaml", "configs/library_example.yaml"])
def test_documented_service_examples_load_explicit_recovery_environment(path, monkeypatch):
    """Both executable paper-service examples carry actual account scope into their snapshot."""
    from trader.config import load_yaml_config
    monkeypatch.setenv("ALPACA_ACCOUNT_ID", "paper-example-account")
    monkeypatch.setenv("PAPER_HISTORY_COVERAGE_START", "2026-01-01T00:00:00Z")
    settings = resolve_paper_recovery_settings(load_yaml_config(path))
    assert settings.account_id == "paper-example-account"
    assert settings.coverage_start == datetime(2026, 1, 1, tzinfo=UTC)
