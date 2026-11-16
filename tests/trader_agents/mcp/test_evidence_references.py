"""Exact payload pins at the canonical MCP-to-agent evidence boundary.

Subject: Normalizing canonical artifact references and verifying repeated reads.
Level: Boundary contract with actual artifact records and the production parser.
Collaborators: Real Research hashing/reference and Agent validation; no model or database.
Guarantees: Minimal and rich tool references retain identical content identity;
    missing pins and contradictory ownership cannot become specialist evidence.
Non-goals: Artifact admission, source-code validity and storage authorization.
"""

from copy import deepcopy

import pytest
from pydantic import ValidationError

from trader_agents.contracts.domain import CanonicalEvidenceRef
from trader_agents.mcp.runtime import _evidence_refs
from trader_research.foundation import ResearchArtifactRecord, json_payload_hash
from trader_research.governance import DOMAIN_OWNER_BY_ARTIFACT_TYPE


def record():
    """Supply a real reference whose source identity differs from full artifact content."""
    return ResearchArtifactRecord(artifact_type="component_definition", artifact_id="component_fixture",
        payload={"name": "Exact read fixture", "source_hash": "b" * 64},
        domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE["component_definition"], producer_tool="test_evidence_boundary",
        requested_by="human:fixture", actor="quant_methods_agent", source_hash="b" * 64,
        metadata={"payload_sha256": "incorrect caller supplied digest"})


def test_minimal_and_record_references_normalize_to_the_same_full_content_pin():
    """Repeated canonical reads preserve content identity regardless of additional descriptive record metadata."""
    artifact = record()
    rich = artifact.reference().to_dict()
    digest = json_payload_hash(artifact.payload)
    assert rich["metadata"]["payload_sha256"] == digest
    minimal = {**rich, "metadata": {"payload_sha256": digest}}
    first, = _evidence_refs({"definition": minimal})
    repeated, = _evidence_refs({"record": rich})
    assert first == repeated
    assert first.payload_sha256 == digest and digest != artifact.source_hash
    assert first.artifact_id == artifact.artifact_id and first.domain_owner == artifact.domain_owner


@pytest.mark.parametrize("metadata", [{}, {"payload_sha256": "z" * 64},
    {"payload_sha256": "a" * 64, "id": "different"},
    {"payload_sha256": "a" * 64, "domain_owner": "wrong owner"}])
def test_missing_or_contradictory_artifact_pins_fail_closed(metadata):
    """A source hash, guessed identifier or forged owner cannot substitute for canonical content evidence."""
    reference = deepcopy(record().reference().to_dict())
    reference["metadata"] = metadata
    with pytest.raises(RuntimeError):
        _evidence_refs({"definition": reference})


def test_replaced_agent_source_hash_shape_is_rejected_without_translation():
    """Old source-only evidence objects require a fresh canonical read after the hard cutover."""
    value, = _evidence_refs({"definition": record().reference().to_dict()})
    old = value.model_dump(exclude={"payload_sha256"}) | {"source_hash": "b" * 64}
    with pytest.raises(ValidationError):
        CanonicalEvidenceRef.model_validate(old)
