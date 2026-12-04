"""Scoped component branch of the existing Python revision/admission lifecycle.

Human decisions and reservation accounting remain in Governance. This module
resolves exact Methodology evidence, binds source to the fresh reservation and
delegates registration/technical validation to the existing implementation services.
"""

from collections.abc import Mapping
import time
from typing import Any, TYPE_CHECKING

from trader_research.foundation import ApplicationResult, ArtifactReference, error_result, success_result
from trader_research.foundation.artifacts import ResearchArtifactStore, ResearchArtifactStoreError
from trader_research.governance.artifacts import IMPLEMENTATION_VERSION, IMPLEMENTATION_VALIDATION_REPORT
from trader_research.governance.orchestration.component_decisions import ComponentDecisionError, ReservationOutcome

from .bundles import PythonSourceBundle
from .component_binding import (
    _submission_digest, component_record_reference, exact_component_reference, load_component_record,
    normalize_component_binding, resolve_component_brief, retained_component_submission_digest,
)
from .domain import ImplementationVersion
from .isolation.supervision import ExecutionLimits

if TYPE_CHECKING:
    from trader_research.governance.orchestration.component_decision_services import ComponentDecisionService


def validate_component_attempt(implementation: ImplementationVersion, artifact_store: ResearchArtifactStore, *,
                               authority: "ComponentDecisionService", attempt: ReservationOutcome | None = None):
    """Verify exact scoped meaning/source against a real retained budget reservation."""
    from trader_research.governance.orchestration.component_decision_services import ComponentDecisionService

    if not isinstance(authority, ComponentDecisionService) or authority.artifacts is not artifact_store:
        raise ValueError("component authoring requires its trusted scoped decision service and artifact store")
    binding = normalize_component_binding(implementation.runtime_requirements.get("component"))
    if binding["requested_by"] != authority.requested_by or binding["scope_id"] != authority.scope_id:
        raise ValueError("component implementation belongs to a different owner/scope")
    definition, manifest = resolve_component_brief(binding, brief_resolver=authority.evidence.get_brief)
    if definition.kind != implementation.implementation_kind:
        raise ValueError("component meaning differs from its implementation kind")
    if definition.kind == "signal":
        from trader_research.methodology.signal_interfaces import signal_contract

        if signal_contract(definition.to_dict()) != implementation.entrypoint["runtime_contract"]:
            raise ValueError("implementation caller differs from the accepted signal definition")
    reservation = authority.get_attempt(binding["working_id"], binding["reservation_id"])
    expected_pins = {"definition_ref": binding["definition"], "formal_report_ref": binding["formal_report"],
                     "case_set_ref": binding["reference_cases"]}
    if (reservation.pins.model_dump(mode="json") != expected_pins
            or reservation.authorization_receipt_id != binding["authorization_receipt_id"]
            or reservation.request_digest != retained_component_submission_digest(implementation)):
        raise ValueError("component source/meaning/oracle differs from its reserved authorization")
    limits = ExecutionLimits.from_dict(implementation.resource_bounds)
    if max(limits.wall_time_seconds, limits.request_timeout_seconds) > reservation.timeout_seconds:
        raise ValueError("worker budgets exceed the authorized aggregate attempt deadline")
    if attempt is not None:
        if (not isinstance(attempt, ReservationOutcome) or attempt.replayed or reservation.status != "reserved"
                or attempt.reservation != reservation or reservation.actor != authority.actor):
            raise ValueError("component execution requires a fresh exact reserved attempt")
    return definition, manifest, reservation


def submit_component_revision(
    *, name: str, version: str, implementation_kind: str, bundle: PythonSourceBundle, factory_name: str,
    artifact_store: ResearchArtifactStore, authority: "ComponentDecisionService",
    definition_ref: ArtifactReference, formal_report_ref: ArtifactReference,
    working_id: str, expected_revision: int, operation_key: str, authorization_receipt_id: str,
    timeout_seconds: int, resource_bounds: Mapping[str, Any] | None,
    previous_implementation_ref: ArtifactReference | None,
) -> ApplicationResult:
    """Reserve once, retain exact code and delegate independent managed admission.

    This is the component branch called by submit_python_revision. Replayed
    reservations return retained outcomes and never launch another worker.
    Failed/ambiguous publication preserves the consumed budget for reconciliation.
    """
    from trader_research.governance.orchestration.component_decision_services import ComponentDecisionService
    from .services import register_implementation, validate_implementation

    command = "research_submit_python_revision"
    reservation = None
    registered = None
    try:
        if not isinstance(authority, ComponentDecisionService) or authority.artifacts is not artifact_store:
            raise ValueError("component authoring requires a trusted human-decision service")
        if not isinstance(bundle, PythonSourceBundle):
            raise ValueError("component authoring requires a pinned PythonSourceBundle")
        if any(not isinstance(item, str) or not item.strip() for item in (name, version, factory_name)):
            raise ValueError("component name, revision and factory must be nonempty text")
        name, version, factory_name = name.strip(), version.strip(), factory_name.strip()
        brief = authority.evidence.get_brief(definition_ref, formal_report_ref)
        definition, manifest = brief.definition, brief.reference_cases
        pins = {"definition": brief.pins.definition_ref.to_dict(), "formal_report": brief.pins.formal_report_ref.to_dict(),
                "reference_cases": brief.pins.case_set_ref.to_dict()}
        if implementation_kind != definition.kind:
            raise ValueError("component source kind differs from the proposed meaning")
        previous = None
        if previous_implementation_ref is not None:
            previous_ref = exact_component_reference(previous_implementation_ref, IMPLEMENTATION_VERSION)
            previous_record = load_component_record(artifact_store, previous_ref, expected_type=IMPLEMENTATION_VERSION,
                                                     requested_by=authority.requested_by, scope_id=authority.scope_id)
            old = ImplementationVersion.from_dict(previous_record.payload)
            old_binding = normalize_component_binding(old.runtime_requirements.get("component"))
            if (old.name != name or old.implementation_kind != implementation_kind
                    or any(old_binding[key] != pins[key] for key in pins)):
                raise ValueError("a repair successor must preserve exact meaning/oracle and named implementation kind")
            previous = previous_ref.to_dict()
        bounds = ExecutionLimits.from_dict(resource_bounds or {}).to_dict()
        if type(timeout_seconds) is not int or max(bounds["wall_time_seconds"], bounds["request_timeout_seconds"]) > timeout_seconds:
            raise ValueError("worker budgets must fit inside the authorized aggregate timeout")
        binding = {**pins, "configuration_digest": definition.configuration_digest,
                   "validator": manifest["validator"], "validator_sha256": manifest["validator_sha256"],
                   "requested_by": authority.requested_by, "scope_id": authority.scope_id,
                   "working_id": working_id, "authorization_receipt_id": authorization_receipt_id}
        digest = _submission_digest(kind=implementation_kind, name=name, version=version,
                                     source_code=bundle.sources[bundle.entry_module], factory_name=factory_name,
                                     bundle=bundle.to_dict(), resource_bounds=bounds, binding=binding, previous=previous)
        outcome = authority.reserve_attempt(
            working_id=working_id, expected_revision=expected_revision, operation_key=operation_key,
            authorization_receipt_id=authorization_receipt_id, definition_ref=definition_ref,
            formal_report_ref=formal_report_ref, case_set_ref=brief.pins.case_set_ref,
            request_digest=digest, timeout_seconds=timeout_seconds,
        )
        reservation = outcome.reservation
        if outcome.replayed:
            return _replayed_outcome(reservation, artifact_store, authority)
        deadline = time.monotonic() + reservation.timeout_seconds
        binding["reservation_id"] = reservation.reservation_id
        registered = register_implementation(
            command=command, implementation_kind=implementation_kind, name=name, version=version,
            source_code=bundle.sources[bundle.entry_module], factory_name=factory_name,
            runtime_requirements={"execution_profile": "linux_bwrap", "python_bundle": bundle.to_dict(),
                                  "component": binding}, resource_bounds=bounds,
            metadata={"previous_implementation_ref": previous}, artifact_store=artifact_store,
            component_authority=authority, component_attempt=outcome,
        )
        if not registered.ok:
            authority.finish_attempt(working_id, reservation.reservation_id, status="failed", reason=str(registered.errors)[:4000])
            return registered
        admitted = validate_implementation(
            command=command, expected_kind=implementation_kind,
            implementation_version_id=registered.data["implementation_version"]["implementation_version_id"],
            artifact_store=artifact_store, component_authority=authority, component_attempt=outcome,
            component_deadline=deadline,
        )
        report_ref = admitted.artifacts.get("implementation_validation_report")
        if report_ref is None:
            authority.finish_attempt(working_id, reservation.reservation_id, status="ambiguous",
                                     implementation_ref=ArtifactReference(**registered.artifacts["implementation_version"]),
                                     reason="registered component " + registered.artifacts["implementation_version"]["uri"]
                                     + " has no retained technical result: " + str(admitted.errors)[:3000])
        else:
            authority.finish_attempt(working_id, reservation.reservation_id,
                                     status="completed" if admitted.ok else "failed",
                                     implementation_ref=ArtifactReference(**registered.artifacts["implementation_version"]),
                                     report_ref=ArtifactReference(**report_ref),
                                     reason=None if admitted.ok else str(admitted.errors)[:4000])
        return ApplicationResult(ok=admitted.ok, operation=command, data={**registered.data, **admitted.data},
                                  artifacts={**registered.artifacts, **admitted.artifacts},
                                  warnings=admitted.warnings, errors=admitted.errors)
    except (ValueError, TypeError, KeyError, ComponentDecisionError, ResearchArtifactStoreError) as exc:
        if reservation is not None and reservation.status == "reserved":
            try:
                known = None if registered is None else registered.artifacts.get("implementation_version")
                authority.finish_attempt(working_id, reservation.reservation_id, status="ambiguous",
                                         implementation_ref=None if known is None else ArtifactReference(**known),
                                         reason=str(exc)[:4000])
            except (ComponentDecisionError, ResearchArtifactStoreError):
                pass
        return error_result(command=command, code="component_revision_invalid", message=str(exc))


def _replayed_outcome(reservation, artifact_store, authority) -> ApplicationResult:
    command = "research_submit_python_revision"
    if reservation.status not in {"completed", "failed"} or reservation.report_ref is None or reservation.implementation_ref is None:
        return error_result(command=command, code="component_attempt_reconciliation_required",
                            message="the retained reservation cannot be relaunched; reconcile its existing outcome",
                            data={"reservation": reservation.model_dump(mode="json")})
    implementation = load_component_record(artifact_store, reservation.implementation_ref,
                                            expected_type=IMPLEMENTATION_VERSION,
                                            requested_by=authority.requested_by, scope_id=authority.scope_id)
    report = load_component_record(artifact_store, reservation.report_ref, expected_type=IMPLEMENTATION_VALIDATION_REPORT,
                                    requested_by=authority.requested_by, scope_id=authority.scope_id)
    result = success_result(command=command, data={"implementation_version": dict(implementation.payload),
                                                   "implementation_validation_report": dict(report.payload)},
                            artifacts={"implementation_version": component_record_reference(implementation).to_dict(),
                                       "implementation_validation_report": component_record_reference(report).to_dict()})
    if report.payload.get("valid") is True:
        return result
    return ApplicationResult(ok=False, operation=command, data=result.data, artifacts=result.artifacts,
                              errors=({"code": "implementation_validation_failed", "message": "retained component check is blocked"},))
