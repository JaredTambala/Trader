"""Canonical reference provenance at the specialist Console read boundary.

Subject: Exact artifact identity and provenance projection.
Level: Unit contract tests.
Collaborators: Plain canonical rows and references; no database or runtime.
Guarantees: Missing identities, drift and absent pins fail closed without changing refs.
Non-goals: Scientific validity, persistence, authentication or browser behavior.
"""

from copy import deepcopy

import pytest

from trader_console_api.repositories.agent_session_evidence import (
    payload_hash,
    verify_reference,
)


def _inputs():
    """Return a pinned reference and its matching canonical record."""
    record = {
        "artifact_type": "dataset_manifest",
        "artifact_id": "data-1",
        "domain_owner": "Data",
        "producer_tool": "data_create_research_snapshot",
        "requested_by": "session-1",
        "actor": "Data Agent",
        "source_hash": "a" * 64,
        "payload": {"revision": 1},
        "status": "passed",
    }
    ref = {key: record[key] for key in ("artifact_type", "artifact_id", "domain_owner")}
    ref["uri"] = "research://postgres/dataset_manifest/data-1"
    ref["metadata"] = {
        key: record[key]
        for key in ("producer_tool", "requested_by", "actor", "source_hash")
    }
    ref["metadata"]["payload_sha256"] = payload_hash(record["payload"])
    return ref, record


@pytest.mark.parametrize(
    "field",
    [
        "artifact_type",
        "artifact_id",
        "domain_owner",
        "producer_tool",
        "requested_by",
        "actor",
    ],
)
def test_changed_canonical_attribution_is_incompatible(field: str) -> None:
    """An unrelated record cannot inherit an otherwise matching reference identity."""
    ref, record = _inputs()
    original = deepcopy(ref)
    record[field] = "unrelated"
    assert verify_reference(ref, record)["metadata"]["status"] == "incompatible"
    assert ref == original


@pytest.mark.parametrize(
    "field", ["producer_tool", "requested_by", "actor", "source_hash", "payload_sha256"]
)
def test_omitted_reference_pin_is_not_available(field: str) -> None:
    """Incomplete receipt references cannot be upgraded into verified evidence."""
    ref, record = _inputs()
    del ref["metadata"][field]
    assert verify_reference(ref, record)["metadata"]["status"] == "incompatible"


def test_missing_and_changed_payloads_remain_distinct() -> None:
    """Missing artifacts and changed payloads retain separate degraded evidence states."""
    ref, record = _inputs()
    assert verify_reference(ref, record)["metadata"]["status"] == "available"
    assert verify_reference(ref, None)["metadata"]["status"] == "missing"
    record["payload"] = {"revision": 2}
    assert verify_reference(ref, record)["metadata"]["status"] == "stale"


def test_persisted_hash_matches_canonical_research_json_digest() -> None:
    """Console hashing matches canonical numeric, tuple and Unicode serialization exactly."""
    from trader_research.foundation import json_payload_hash

    payload = {
        "metadata": {
            "tuple": (1, 2.5, None),
            "unicode": "évidence",
            "nested": {"valid": True},
        },
        "number": -0.0,
    }
    assert payload_hash(payload) == json_payload_hash(payload)


@pytest.mark.parametrize("value", [None, [], "malformed", 12])
def test_malformed_metadata_or_payload_never_becomes_available(value: object) -> None:
    """Corrupt JSON shapes yield explicit incompatibility instead of unchecked indexing."""
    ref, record = _inputs()
    malformed_ref = {**ref, "metadata": value}
    assert (
        verify_reference(malformed_ref, record)["metadata"]["status"] == "incompatible"
    )
    record["payload"] = value
    assert verify_reference(ref, record)["metadata"]["status"] == "incompatible"


def test_negative_producer_status_is_separate_from_record_availability() -> None:
    """An available negative report remains negative and cannot imply readiness."""
    ref, record = _inputs()
    record["status"] = "failed"
    result = verify_reference(ref, record)
    assert result["metadata"]["status"] == "available"
    assert result["metadata"]["producer_status"] == "failed"
    record["status"] = "unrecognized"
    assert verify_reference(ref, record)["metadata"]["status"] == "incompatible"
