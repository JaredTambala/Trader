"""Immutable reusable component meaning and independent formal review.

Subject: Component definition/application boundary.
Level: Domain and deterministic application tests.
Collaborators: Real definitions/oracle, in-memory canonical artifact adapter.
Guarantees: Exact lineage, scope, failed proposals, immutable retries and no implicit adoption.
Non-goals: Postgres durability, generated-code conformance or real-model quality.
"""

from copy import deepcopy
from dataclasses import replace

import pytest

from trader_research.foundation import ArtifactReference, json_payload_hash
from trader_research.foundation.artifacts import InMemoryResearchArtifactStore, ResearchArtifactConflict
from trader_research.methodology import ComponentDefinition, ComponentServices, component_formal_blockers
from tests.trader_research.methodology.component_fixtures import definition_payload


def _services(store=None, **changes):
    return ComponentServices(store or InMemoryResearchArtifactStore(),
                             **({"requested_by": "researcher", "scope_id": "workspace", "actor": "methods"} | changes))


def _ref(result, key="definition"):
    return ArtifactReference(**result.artifacts[key])


def test_definition_detaches_input_and_retained_identity():
    """Later caller mutation cannot edit retained meaning or reuse its content identity."""
    payload = definition_payload()
    definition = ComponentDefinition.from_request(payload, requested_by="researcher", scope_id="workspace")
    payload["parameters"]["lookback_sessions"] = 5
    assert definition.parameters["lookback_sessions"] == 63
    with pytest.raises(TypeError):
        definition.parameters["lookback_sessions"] = 5
    assert ComponentDefinition.from_dict(definition.to_dict()) == definition
    changed = definition.to_dict()
    changed["parameters"]["lookback_sessions"] = 5
    with pytest.raises(ValueError, match="identity"):
        ComponentDefinition.from_dict(changed)


@pytest.mark.parametrize("change", [
    {"requested_by": "spoof"}, {"schema_version": "old"}, {"kind": []}, {"children": None},
    {"unresolved_fields": None}, {"operation": {}}, {"parameters": {"lookback_sessions": float("nan")}},
    {"field_origins": {"parameters": {"origin": [], "reference": "brief"}}},
])
def test_boundary_rejects_malformed_or_caller_owned_identity(change):
    """Malformed input fails before persistence, including ownership and schema overrides."""
    service = _services()
    result = service.define(definition_payload(**change))
    assert not result.ok
    assert service.store.list_artifacts() == ()


def test_unresolved_and_source_claims_remain_retained_but_blocked():
    """A plausible explanation or claimed citation cannot make a definition formally ready."""
    service = _services()
    proposal = service.define({"name": "Idea", "kind": "signal", "purpose": "Needs a rule",
                               "unresolved_fields": ["parameters.lookback_sessions"]})
    assert proposal.ok
    report = service.validate(_ref(proposal))
    assert not report.ok
    assert "unresolved: parameters.lookback_sessions" in report.data["formal_report"]["blockers"]
    sourced = definition_payload()
    sourced["field_origins"]["parameters"] = {"origin": "source_supported", "reference": "invented citation"}
    report = service.validate(_ref(service.define(sourced)))
    assert not report.ok
    assert any("source field binding" in entry for entry in report.data["formal_report"]["blockers"])


def test_replay_successor_and_brief_keep_exact_meaning():
    """A successor leaves its predecessor and evidence intact; a brief never authorizes code."""
    service = _services()
    first = service.define(definition_payload())
    replay = service.define(definition_payload())
    assert first.to_dict() == replay.to_dict()
    validated = service.validate(_ref(first))
    assert validated.ok
    brief = service.get_brief(_ref(first), _ref(validated, "formal_report"))
    assert brief.ok and brief.data["authoring_allowed"] is False
    assert brief.data["reference_cases"]["provenance"] == "synthetic_engineering_fixture"
    meaning = brief.data["operation_meaning"]
    assert meaning["operation"] == brief.data["definition"]["operation"] == "ranked_session_return"
    assert "average normalized rank" in meaning["tie_handling"]
    assert "partially tied group can have a nonzero score" in meaning["tie_handling"]
    meaning["calculation"] = "consumer-local annotation"
    reread = service.get_brief(_ref(first), _ref(validated, "formal_report"))
    assert reread.data["operation_meaning"]["calculation"] != meaning["calculation"]
    assert reread.data["definition"] == brief.data["definition"]
    assert reread.data["reference_cases"] == brief.data["reference_cases"]
    successor_payload = definition_payload(name="Reversal", predecessor=_ref(first).to_dict())
    successor_payload["parameters"] = {"lookback_sessions": 5, "negate": True}
    successor_payload["input_contract"]["history_sessions"] = 6
    successor = service.define(successor_payload)
    assert successor.ok and _ref(successor).uri != _ref(first).uri
    assert not service.get_brief(_ref(successor), _ref(validated, "formal_report")).ok
    assert service.get(_ref(first)).data["definition"]["parameters"]["lookback_sessions"] == 63


def test_owner_scope_and_digest_fail_closed():
    """Guessed identities, forged digests and cross-scope children cannot expose or mutate meaning."""
    service = _services()
    result = service.define(definition_payload())
    reference = _ref(result)
    assert not _services(service.store, requested_by="other").get(reference).ok
    assert not _services(service.store, scope_id="other").get(reference).ok
    assert not service.get(replace(reference, metadata={"payload_sha256": "0" * 64})).ok
    assert not _services(service.store, requested_by="other").define(
        definition_payload(predecessor=reference.to_dict())
    ).ok


@pytest.mark.parametrize("unresolved", [False, True])
def test_recheck_preserves_original_evidence_and_attribution(unresolved):
    """A second actor can reproduce passed or blocked evidence but cannot claim the proposal."""
    methods = _services()
    human = _services(methods.store, actor="researcher")
    payload = definition_payload(unresolved_fields=["parameters.lookback_sessions"] if unresolved else [])
    proposal = methods.define(payload)
    first = methods.validate(_ref(proposal))
    assert first.ok is not unresolved
    original = methods.store.list_artifacts()
    assert human.validate(_ref(proposal)).to_dict() == first.to_dict()
    assert not human.define(payload).ok
    assert methods.store.list_artifacts() == original


def test_composite_pins_children_and_rejects_incompatible_horizon():
    """Only independently resolvable compatible child meanings can pass formal composition."""
    service = _services()
    first = service.define(definition_payload())
    payload = definition_payload(name="Reversal")
    payload["parameters"] = {"lookback_sessions": 5, "negate": True}
    payload["input_contract"]["history_sessions"] = 6
    second = service.define(payload)
    composite = definition_payload("allocation", kind="composite", operation="weighted_score_sum",
                                   parameters={"weights": ["0.6", "0.4"]},
                                   children=[_ref(first).to_dict(), _ref(second).to_dict()],
                                   output_contract={"kind": "signed_score_snapshot", "units": "dimensionless"})
    result = service.define(composite)
    assert result.ok and service.validate(_ref(result)).ok
    composite["input_contract"]["horizon_sessions"] = 5
    incompatible = service.validate(_ref(service.define(composite)))
    assert not incompatible.ok
    assert any("incompatible horizon" in entry for entry in incompatible.data["formal_report"]["blockers"])


def test_immutable_writer_prevents_upsert_and_changed_replay():
    """Even the existing mutable writer cannot replace a retained immutable artifact."""
    service = _services()
    service.define(definition_payload())
    record, = service.store.list_artifacts()
    assert service.store.save_immutable_artifact(record).created_at == record.created_at
    changed = deepcopy(dict(record.payload))
    changed["purpose"] = "Replacement"
    with pytest.raises(ResearchArtifactConflict):
        service.store.save_immutable_artifact(replace(record, payload=changed, source_hash=json_payload_hash(changed)))
    with pytest.raises(ResearchArtifactConflict):
        service.store.save_artifact(artifact_type=record.artifact_type, artifact_id=record.artifact_id,
                                    domain_owner=record.domain_owner, producer_tool=record.producer_tool,
                                    payload=changed)


def test_exact_decimal_weight_sum_is_not_context_rounded_to_one():
    """Formal weighting rejects a tiny excess that ordinary Decimal context could hide."""
    service = _services()
    first = service.define(definition_payload())
    second = service.define(definition_payload(name="Other"))
    payload = definition_payload("allocation", kind="composite", operation="weighted_score_sum",
                                 children=[_ref(first).to_dict(), _ref(second).to_dict()],
                                 parameters={"weights": ["1", "0." + "0" * 29 + "1"]},
                                 output_contract={"kind": "signed_score_snapshot", "units": "dimensionless"})
    definition = ComponentDefinition.from_request(payload, requested_by="researcher", scope_id="workspace")
    assert "composite weights must be nonnegative and sum exactly to one" in component_formal_blockers(definition)


@pytest.mark.parametrize("cap", ["0.1234567890123", " 0.4", "4e-1", "NaN", "Infinity"])
def test_formal_cap_rejects_unrepresentable_or_noncanonical_values(cap):
    """A definition cannot pass formal validation with a cap the concrete policy cannot represent."""
    payload = definition_payload("allocation")
    payload["parameters"]["cap"] = cap
    definition = ComponentDefinition.from_request(payload, requested_by="researcher", scope_id="workspace")
    assert component_formal_blockers(definition)


def test_formal_definition_cannot_exceed_declared_core_identity_bound():
    """A passed meaning must be representable by the core input contract it declares."""
    service = _services()
    payload = definition_payload()
    payload["input_contract"]["universe"] = ["X" * 2049, "Y"]
    proposal = service.define(payload)
    assert proposal.ok
    result = service.validate(_ref(proposal))
    assert not result.ok
    assert "reference_cases" not in result.artifacts


def test_successor_history_is_not_limited_by_execution_graph_depth():
    """Many human revisions remain reopenable without consuming the executable child-depth budget."""
    service = _services()
    first = service.define(definition_payload())
    previous = first
    for revision in range(40):
        previous = service.define(definition_payload(name=f"Revision {revision}", predecessor=_ref(previous).to_dict()))
        assert previous.ok
    assert service.get(_ref(first)).ok
    assert service.validate(_ref(previous)).ok


def test_nested_composite_evidence_must_fit_the_core_stage_budget():
    """A formally ready nested graph cannot require more output evidence than its core contract allows."""
    service = _services()
    leaves = [service.define(definition_payload(name=f"Signal {i}")) for i in range(32)]

    def composite(name, children, weights):
        return service.define(definition_payload(
            "allocation", kind="composite", name=name, operation="weighted_score_sum",
            parameters={"weights": weights}, children=[_ref(child).to_dict() for child in children],
            output_contract={"kind": "signed_score_snapshot", "units": "dimensionless"},
        ))

    inners = [composite(f"Inner {i}", leaves, ["0.03125"] * 32) for i in range(3)]
    outer = composite("Too much evidence", inners, ["0.5", "0.25", "0.25"])
    report = service.validate(_ref(outer))
    assert not report.ok
    assert any("64 score stages" in blocker for blocker in report.data["formal_report"]["blockers"])
    valid = composite("Two inner components", inners[:2], ["0.5", "0.5"])
    valid_report = service.validate(_ref(valid))
    assert valid_report.ok
    brief = service.get_brief(_ref(valid), _ref(valid_report, "formal_report"))
    assert len(brief.data["reference_cases"]["cases"][0]["expected"]["raw_values"]) == 64
