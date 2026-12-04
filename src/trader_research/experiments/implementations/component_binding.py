"""Exact meaning, oracle and authority pins for an authored implementation.

This binding contains references and identities only. The canonical Methodology
definition owns configuration, child dependencies and semantic meaning; the
Governance reservation owns human authorization and attempt accounting.
"""

from collections.abc import Callable, Mapping
import re
from typing import Any, TYPE_CHECKING

from trader_research.foundation import ArtifactReference, json_payload_hash
from trader_research.foundation.artifacts import (
    ResearchArtifactRecord, ResearchArtifactStore, parse_research_artifact_uri, research_artifact_uri,
)
from trader_research.governance.artifacts import (
    COMPONENT_DEFINITION, COMPONENT_FORMAL_REPORT, COMPONENT_REFERENCE_CASES,
    DOMAIN_OWNER_BY_ARTIFACT_TYPE,
)
from trader_research.governance.orchestration.component_decisions import ComponentBrief, ComponentMeaning

from .isolation.supervision import ExecutionLimits

if TYPE_CHECKING:
    from .domain import ImplementationVersion


def exact_component_reference(value: object, expected_type: str) -> ArtifactReference:
    """Require one canonical digest-only artifact pin, never a mutable file path."""
    if isinstance(value, ArtifactReference):
        value = value.to_dict()
    if not isinstance(value, Mapping) or set(value) != {"artifact_type", "path", "uri", "metadata"}:
        raise ValueError("component evidence requires a canonical ArtifactReference")
    if value["artifact_type"] != expected_type or value["path"] is not None or not isinstance(value["uri"], str):
        raise ValueError("component evidence has the wrong kind or a noncanonical location")
    kind, identity = parse_research_artifact_uri(value["uri"])
    metadata = value["metadata"]
    if kind != expected_type or value["uri"] != research_artifact_uri(kind, identity):
        raise ValueError("component evidence URI differs from its declared kind")
    if (not isinstance(metadata, Mapping) or set(metadata) != {"payload_sha256"}
            or not _digest(metadata["payload_sha256"])):
        raise ValueError("component evidence requires exactly its complete payload digest")
    return ArtifactReference(artifact_type=kind, uri=value["uri"], metadata=dict(metadata))


def normalize_component_binding(value: object) -> dict[str, Any]:
    """Validate the sole retained binding without reading stores or granting authority."""
    references = {"definition": COMPONENT_DEFINITION, "formal_report": COMPONENT_FORMAL_REPORT,
                  "reference_cases": COMPONENT_REFERENCE_CASES}
    texts = {"validator", "requested_by", "scope_id", "working_id", "authorization_receipt_id", "reservation_id"}
    digests = {"configuration_digest", "validator_sha256"}
    if not isinstance(value, Mapping) or set(value) != set(references) | texts | digests:
        raise ValueError("component binding fields differ from the current closed contract")
    result: dict[str, object] = {name: exact_component_reference(value[name], kind).to_dict() for name, kind in references.items()}
    for name in texts:
        item = value[name]
        if not isinstance(item, str) or not item.strip() or len(item) > 2048:
            raise ValueError(f"component binding {name} requires a bounded identity")
        result[name] = item
    for name in digests:
        if not _digest(value[name]):
            raise ValueError(f"component binding {name} requires an exact SHA256 digest")
        result[name] = value[name]
    return result


def _submission_digest(*, kind: str, name: str, version: str, source_code: str,
                       factory_name: str, bundle: Mapping[str, Any], resource_bounds: Mapping[str, Any],
                       binding: Mapping[str, Any], previous: Mapping[str, Any] | None) -> str:
    return json_payload_hash({
        "implementation_kind": kind, "name": name, "version": version, "source_code": source_code,
        "factory_name": factory_name, "python_bundle": dict(bundle),
        "resource_bounds": ExecutionLimits.from_dict(resource_bounds).to_dict(),
        "definition": binding["definition"], "formal_report": binding["formal_report"],
        "reference_cases": binding["reference_cases"], "requested_by": binding["requested_by"],
        "scope_id": binding["scope_id"], "previous_implementation_ref": previous,
    })


def retained_component_submission_digest(implementation: "ImplementationVersion") -> str:
    """Recompute the exact pre-reservation source request from retained implementation.

    Reservation IDs are deliberately excluded to avoid a circular identity. All
    source modules, environment, seeds, configured meaning/oracle references,
    resource limits, owner/scope and the exact predecessor are included.
    """
    binding = normalize_component_binding(implementation.runtime_requirements.get("component"))
    return _submission_digest(
        kind=implementation.implementation_kind, name=implementation.name, version=implementation.version,
        source_code=implementation.source_code, factory_name=implementation.entrypoint["factory_name"],
        bundle=implementation.runtime_requirements["python_bundle"], resource_bounds=implementation.resource_bounds,
        binding=binding, previous=implementation.metadata.get("previous_implementation_ref"),
    )


def component_record_reference(record: ResearchArtifactRecord) -> ArtifactReference:
    """Return a minimal full-payload pin, retaining source hashes in their owning record."""
    return ArtifactReference(artifact_type=record.artifact_type, uri=record.uri,
                             metadata={"payload_sha256": json_payload_hash(record.payload)})


def load_component_record(store: ResearchArtifactStore, reference: ArtifactReference, *,
                          expected_type: str, requested_by: str, scope_id: str) -> ResearchArtifactRecord:
    """Resolve exact component implementation evidence inside its authenticated scope."""
    reference = exact_component_reference(reference, expected_type)
    kind, identity = parse_research_artifact_uri(reference.uri)
    record = store.load_artifact_record(kind, identity)
    if (record.requested_by != requested_by or record.metadata.get("scope_id") != scope_id
            or record.domain_owner != DOMAIN_OWNER_BY_ARTIFACT_TYPE[kind]):
        raise ValueError("component implementation evidence is unavailable in this owner/scope")
    digest = json_payload_hash(record.payload)
    if digest != reference.metadata["payload_sha256"] or record.metadata.get("payload_sha256") != digest:
        raise ValueError("component implementation evidence differs from its exact payload pin")
    return record


def resolve_component_brief(binding: Mapping[str, Any], *,
                            brief_resolver: Callable[[ArtifactReference, ArtifactReference], ComponentBrief],
                            ) -> tuple[ComponentMeaning, Mapping[str, Any]]:
    """Resolve current independent meaning evidence without implying human authorization."""
    binding = normalize_component_binding(binding)
    brief = brief_resolver(ArtifactReference(**binding["definition"]), ArtifactReference(**binding["formal_report"]))
    definition, manifest = brief.definition, brief.reference_cases
    pins = {"definition": brief.pins.definition_ref.to_dict(), "formal_report": brief.pins.formal_report_ref.to_dict(),
            "reference_cases": brief.pins.case_set_ref.to_dict()}
    if any(binding[name] != pins[name] for name in pins):
        raise ValueError("implementation pins differ from the current exact component brief")
    if (binding["configuration_digest"] != definition.configuration_digest
            or binding["validator"] != manifest["validator"]
            or binding["validator_sha256"] != manifest["validator_sha256"]):
        raise ValueError("component configuration or independent validator identity changed")
    return definition, manifest


def _digest(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None
