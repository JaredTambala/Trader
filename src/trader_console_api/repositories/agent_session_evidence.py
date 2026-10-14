"""Canonical rereads for persisted public specialist receipt projections."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import hashlib
import json
from typing import Any

from .agent_sessions_schema import AgentSessionStorageUnavailable
from .resources import _row_dicts


_AVAILABLE_STATUSES = frozenset(
    {
        "captured",
        "registered",
        "passed",
        "validated",
        "ready",
        "complete",
        "completed",
        "approved",
        "accepted",
        "active",
        "terminal",
        "succeeded",
        "failed",
        "blocked",
        "partial",
        "rejected",
    }
)
_NEGATIVE_STATUSES = frozenset({"failed", "blocked", "rejected"})


def payload_hash(payload: Mapping[str, Any]) -> str:
    """Hash persisted JSON; parity with canonical research hashes is contract-tested."""
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(serialized.encode()).hexdigest()


async def _record(connection: Any, kind: str, identity: str) -> dict[str, Any] | None:
    """Load the exact named artifact; never substitute a newer identity."""
    cursor = await connection.execute(
        "SELECT * FROM research_artifacts WHERE artifact_type = %s AND artifact_id = %s",
        [kind, identity],
    )
    rows = _row_dicts(cursor, await cursor.fetchall())
    return rows[0] if rows else None


def verify_reference(
    reference: Mapping[str, Any],
    record: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Resolve provenance and hashes while keeping producer outcomes distinct."""
    result = deepcopy(dict(reference))
    original_metadata = result.get("metadata")
    metadata = dict(original_metadata) if isinstance(original_metadata, Mapping) else {}
    result["metadata"] = metadata
    metadata.pop("producer_status", None)
    metadata["status"] = "incompatible"
    if record is None:
        metadata["status"] = "missing"
        return result
    if not isinstance(original_metadata, Mapping) or not isinstance(
        record.get("payload"), Mapping
    ):
        return result
    identity = ("artifact_type", "artifact_id", "domain_owner")
    expected_uri = f"research://postgres/{reference.get('artifact_type')}/{reference.get('artifact_id')}"
    provenance = ("producer_tool", "requested_by", "actor")
    if (
        any(reference.get(key) != record.get(key) for key in identity)
        or reference.get("uri") != expected_uri
        or any(
            key not in metadata or metadata[key] != record.get(key)
            for key in provenance
        )
        or not metadata.get("payload_sha256")
        or "source_hash" not in metadata
    ):
        return result
    producer_status = record.get("status")
    if not isinstance(producer_status, str):
        return result
    metadata["producer_status"] = producer_status
    if metadata["payload_sha256"] != payload_hash(record["payload"]) or metadata[
        "source_hash"
    ] != record.get("source_hash"):
        metadata["status"] = "stale"
    elif producer_status in {"stale", "superseded"}:
        metadata["status"] = "stale"
    elif producer_status in {"unavailable", "missing"}:
        metadata["status"] = "unavailable"
    elif producer_status in _AVAILABLE_STATUSES:
        metadata["status"] = "available"
    return result


def _validate_receipt(
    row: Mapping[str, Any], canonical: Mapping[str, Any] | None
) -> Mapping[str, Any]:
    """Check canonical receipt identity before trusting its public projection."""
    payload = row.get("payload")
    if not isinstance(payload, Mapping):
        raise AgentSessionStorageUnavailable("agent receipt payload is incompatible")
    fields = (
        "receipt_id",
        "session_id",
        "branch_id",
        "sequence",
        "actor",
        "program_id",
        "model_profile_id",
        "action",
        "status",
        "decision_digest",
    )
    identity = {
        key: value
        for key, value in payload.items()
        if key not in {"artifact_type", "schema_version", "decision_digest"}
    }
    if (
        canonical is None
        or canonical.get("payload") != payload
        or any(row.get(key) != payload.get(key) for key in fields)
        or canonical.get("producer_tool") != "research_record_agent_decision"
        or canonical.get("domain_owner") != "Orchestration"
        or canonical.get("requested_by") != payload.get("session_id")
        or canonical.get("actor") != payload.get("actor")
        or canonical.get("source_hash") != payload.get("decision_digest")
        or payload_hash(identity) != payload.get("decision_digest")
    ):
        raise AgentSessionStorageUnavailable(
            "agent receipt canonical identity is incompatible"
        )
    if (
        not isinstance(payload.get("metadata"), Mapping)
        or not isinstance(payload.get("evidence_refs"), list)
        or not isinstance(payload.get("blockers"), list)
    ):
        raise AgentSessionStorageUnavailable(
            "agent receipt evidence shape is incompatible"
        )
    return payload


def _apply_availability(payload: dict[str, Any], refs: list[dict[str, Any]]) -> None:
    """Retain artifact availability and block contradictory ready branch claims."""
    payload["evidence_refs"] = refs
    states = {ref["metadata"]["status"] for ref in refs}
    negative = any(
        ref["metadata"].get("producer_status") in _NEGATIVE_STATUSES for ref in refs
    )
    degraded = (
        "blocked"
        if "incompatible" in states or negative
        else "stale"
        if "stale" in states
        else "unavailable"
        if states & {"missing", "unavailable"}
        else None
    )
    if degraded:
        payload["metadata"] = {**payload["metadata"], "specialist_status": degraded}
        message = (
            "Canonical specialist evidence has a failed or blocked producer outcome."
            if negative
            else "Exact canonical specialist evidence is missing, stale or incompatible."
        )
        payload["blockers"] = [
            *payload["blockers"],
            {
                "code": "canonical_evidence_unavailable",
                "message": message,
            },
        ]


async def resolve_receipts(
    connection: Any,
    rows: list[dict[str, Any]],
) -> tuple[Mapping[str, Any], ...]:
    """Reject altered receipt projections and resolve every cited canonical artifact."""
    resolved: list[Mapping[str, Any]] = []
    for row in rows:
        canonical = await _record(
            connection, "agent_decision_receipt", str(row.get("receipt_id") or "")
        )
        payload = _validate_receipt(row, canonical)
        refs = []
        for reference in payload["evidence_refs"]:
            if not isinstance(reference, Mapping) or any(
                not isinstance(reference.get(key), str) or not reference[key]
                for key in ("artifact_type", "artifact_id", "domain_owner", "uri")
            ):
                raise AgentSessionStorageUnavailable(
                    "agent receipt reference shape is incompatible"
                )
            record = await _record(
                connection, reference["artifact_type"], reference["artifact_id"]
            )
            refs.append(verify_reference(reference, record))
        public_payload = deepcopy(dict(payload))
        _apply_availability(public_payload, refs)
        resolved.append({**row, "payload": public_payload})
    return tuple(resolved)
