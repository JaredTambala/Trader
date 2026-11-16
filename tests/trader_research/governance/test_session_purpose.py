"""Purpose-specific canonical sessions admit idea-first authoring without placeholders.

Subject: Explicit session purpose, implementation-input invariants and immutable identity.
Level: Unit/domain plus in-memory canonical service contract.
Collaborators: Actual ResearchSession and artifact service; no model, MCP or database.
Guarantees: Component sessions need no strategy/data, strategy sessions keep exact-one
    input, obsolete ambiguous payloads and invalid cross-purpose values are rejected.
Non-goals: Agent selection, component semantics, workflow execution or persistence durability.
"""

from dataclasses import replace

import pytest

from trader_research.foundation import InMemoryResearchArtifactStore
from trader_research.governance import ResearchSession, create_agent_session, get_agent_session
from tests.trader_research.governance.test_agent_session_governance import _session


def component_session():
    """Create an idea-first authority boundary with no inherited market-data or strategy input."""
    return replace(_session(), purpose="component_authoring", scope_envelope={},
        implementation_specification=None, implementation_ref=None)


def test_component_session_round_trip_has_no_strategy_or_market_data_prerequisite():
    """An explicit component session retains its exact authority without manufacturing a strategy."""
    session = component_session()
    store = InMemoryResearchArtifactStore()
    created = create_agent_session(session.to_dict(), artifact_store=store)
    assert created.ok
    record = store.load_artifact_record("research_session", session.session_id)
    assert record.schema_version == "2" and record.payload["purpose"] == "component_authoring"
    resolved = get_agent_session(session.session_id, artifact_store=store)
    assert ResearchSession.from_dict(resolved.data["research_session"]) == session
    assert session.scope_envelope == {} and session.implementation_specification is None
    assert session.implementation_ref is None


@pytest.mark.parametrize("purpose", [None, "", "research", True, 1, []])
def test_session_purpose_cannot_be_inferred_or_coerced(purpose):
    """Missing and unknown purpose values fail before any canonical record is written."""
    payload = component_session().to_dict()
    payload["purpose"] = purpose
    with pytest.raises(ValueError, match="purpose must explicitly"):
        ResearchSession.from_dict(payload)


def test_old_session_payload_is_rejected_without_fallback_reader():
    """Former strategy-shaped payloads require a new explicit session and cannot silently resume."""
    payload = _session().to_dict()
    del payload["purpose"]
    with pytest.raises(ValueError, match="purpose must explicitly"):
        ResearchSession.from_dict(payload)
    payload["schema_version"] = "1"
    with pytest.raises(ValueError, match="schema_version must be 2"):
        ResearchSession.from_dict(payload)


@pytest.mark.parametrize("fields", [{"implementation_specification": {"name": "placeholder"}},
    {"implementation_specification": {}}, {"implementation_ref": "existing-code"}, {"implementation_ref": ""}])
def test_component_sessions_reject_strategy_inputs_even_when_empty(fields):
    """Purpose is a real discriminant rather than permission to keep unused strategy placeholders."""
    with pytest.raises(ValueError, match="cannot contain strategy implementation"):
        replace(component_session(), **fields)


@pytest.mark.parametrize("spec,ref", [(None, None), ({"name": "strategy"}, "version"), ({}, None), (None, ""), (None, True)])
def test_strategy_sessions_retain_one_valid_implementation_input(spec, ref):
    """Existing strategy sessions still reject missing, competing and malformed implementation inputs."""
    with pytest.raises(ValueError):
        replace(_session(), implementation_specification=spec, implementation_ref=ref)


def test_purpose_is_part_of_immutable_session_identity_and_conflict_checks():
    """A same-ID component session cannot replace a previously retained strategy session."""
    strategy = _session()
    component = component_session()
    assert component.session_digest != strategy.session_digest
    store = InMemoryResearchArtifactStore()
    assert create_agent_session(strategy.to_dict(), artifact_store=store).ok
    assert not create_agent_session(component.to_dict(), artifact_store=store).ok
    reference = replace(strategy, implementation_specification=None, implementation_ref="exact-implementation")
    assert ResearchSession.from_dict(reference.to_dict()) == reference
