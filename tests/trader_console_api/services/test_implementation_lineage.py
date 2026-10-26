"""Subject: current maintained source and canonical Console lineage revalidation.

Level: Application adapter tests with actual Research registration and validation.
Collaborators: In-memory canonical artifacts, real maintained strategy/risk factories.
Guarantees: Actual reports are reused, invented identities and installed-source
changes fail closed, and independent specification identity may remain absent.
Non-goals: PostgreSQL persistence, browser rendering and scientific efficacy.
"""

import pytest

from trader_console_api.services.implementation_admissions import _admit, _profile
from trader_console_api.repositories.strategy_candidates import CandidateSnapshot
from trader_console_api.services.implementation_lineage import ResearchArtifactLineageResolver
from trader_research.experiments.implementations import maintained_implementation, load_passed_implementation


def admitted_profile(kind="strategy", profile="bollinger_band"):
    """Produce an actual canonical admission rather than a prepared passed report."""
    implementation = maintained_implementation(kind, profile)
    store = _admit(implementation, "human:jared")
    snapshot = CandidateSnapshot({(row.artifact_type, row.artifact_id): row for row in store.list_artifacts()})
    return _profile(implementation, snapshot), snapshot


@pytest.mark.parametrize("kind,profile", [("strategy", "bollinger_band"), ("risk_manager", "max_position_usd_per_symbol")])
def test_resolver_rehydrates_actual_canonical_admission(kind, profile):
    """Actual strategy and risk reports become exact source-free authoring lineage."""
    selected, snapshot = admitted_profile(kind, profile)
    assert selected.status == "admitted"
    assert selected.lineage.specification_id is None
    assert selected.validation_report["fixture"]["status"] == "passed"
    assert ResearchArtifactLineageResolver(snapshot).resolve(selected.lineage, profile_id=profile, expected_kind=kind) == selected.lineage


def test_resolver_fails_closed_on_client_source_hash_drift():
    """A stale browser digest cannot replace actual admitted source identity."""
    profile, snapshot = admitted_profile()
    lineage = profile.lineage.model_copy(update={"source_hash": "c" * 64})
    with pytest.raises(ValueError, match="source hash drifted"):
        ResearchArtifactLineageResolver(snapshot).resolve(lineage, profile_id="bollinger_band", expected_kind="strategy")


def test_canonical_reader_rejects_installed_dependency_drift(monkeypatch):
    """Stable wrapper source cannot conceal a changed maintained dependency manifest."""
    profile, snapshot = admitted_profile()
    from trader_research.experiments.implementations import maintained
    manifest = maintained.maintained_source_manifest()
    monkeypatch.setattr(maintained, "maintained_source_manifest", lambda: {**manifest, "trader_standard/changed.py": "c" * 64})
    with pytest.raises(ValueError, match="current server-owned source"):
        load_passed_implementation(snapshot, profile.lineage.implementation_validation_id, expected_kind="strategy")
    assert maintained_implementation("strategy", "bollinger_band").implementation_version_id != profile.implementation_version_id
