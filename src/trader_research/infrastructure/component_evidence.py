"""Join human component decisions to actual independent implementation evidence.

The join reuses Experiments' canonical source-request identity and Methodology's
retained cases. Caller-supplied success flags cannot satisfy this boundary.
"""

from __future__ import annotations

from collections.abc import Mapping

from trader_research.foundation import ArtifactReference, json_payload_hash, stable_research_id
from trader_research.foundation.artifacts import ResearchArtifactStore
from trader_research.foundation.bar_scores import bar_score_matches
from trader_research.foundation.signal_callers import BAR_VALIDATOR
from trader_research.governance.orchestration.component_decisions import (
    AuthoringReservation, ComponentBrief, ComponentDecisionDenied, ComponentDecisionNotFound,
    ComponentPins, ComponentWorkingState,
)
from trader_research.methodology import ComponentDefinition, ComponentServices


class CanonicalComponentEvidence:
    """Compose actual Methodology and Experiments reads for one trusted owner/scope.

    This is an outer adapter: neither bounded context imports the other, and
    Governance owns only the resolver port and decision state machine.
    """

    def __init__(self, artifacts: ResearchArtifactStore, *, requested_by: str, scope_id: str, actor: str) -> None:
        """Bind authenticated composition identity without allowing body overrides."""
        self.artifacts = artifacts
        self.requested_by = requested_by
        self.scope_id = scope_id
        self._methods = ComponentServices(artifacts, requested_by=requested_by, scope_id=scope_id, actor=actor)

    def get_definition(self, reference: ArtifactReference) -> ComponentDefinition:
        """Read exact scoped meaning, verifying canonical content and ownership."""
        result = self._methods.get(reference)
        if not result.ok:
            raise ComponentDecisionNotFound("exact component definition is unavailable or has changed")
        return ComponentDefinition.from_dict(result.data["definition"])

    def get_formal_report(self, reference: ArtifactReference) -> Mapping:
        """Resolve the formal result through the same scoped reader as the Engineering brief."""
        return self._methods.get_formal_report(reference)

    def get_brief(self, definition_ref: ArtifactReference, formal_report_ref: ArtifactReference) -> ComponentBrief:
        """Resolve current independent formal cases without granting human acceptance."""
        result = self._methods.get_brief(definition_ref, formal_report_ref)
        if not result.ok:
            raise ComponentDecisionDenied("meaning acceptance requires current passed formal checks and exact independent cases")
        return ComponentBrief(
            definition=ComponentDefinition.from_dict(result.data["definition"]),
            reference_cases=result.data["reference_cases"],
            pins=ComponentPins(definition_ref=definition_ref, formal_report_ref=formal_report_ref,
                               case_set_ref=ArtifactReference(**result.artifacts["reference_cases"])),
        )

    def check(self, state: ComponentWorkingState, implementation_ref: ArtifactReference,
              report_ref: ArtifactReference, *, passed: bool) -> AuthoringReservation:
        """Rejoin complete independent outputs to actual source and reserved inputs."""
        return resolve_component_check(self, state, implementation_ref, report_ref, passed=passed)

    def implementation(self, state: ComponentWorkingState,
                       implementation_ref: ArtifactReference) -> AuthoringReservation:
        """Recover known exact source independently of a missing report acknowledgement."""
        return resolve_component_implementation(self, state, implementation_ref)


def resolve_component_check(evidence: CanonicalComponentEvidence, state: ComponentWorkingState,
                            implementation_ref: ArtifactReference, report_ref: ArtifactReference, *,
                            passed: bool) -> AuthoringReservation:
    """Resolve source, environment, oracle and reserved authority as one exact chain.

    Args:
        evidence: Actual canonical implementation/report resolver.
        state: Already authorized working record containing the reservation.
        implementation_ref: Exact submitted source/environment identity.
        report_ref: Exact independent complete-output report identity.
        passed: Whether this operation requires technical success (adoption or completion).

    Returns:
        The original scoped reservation, without changing or adopting it.

    Raises:
        ComponentDecisionDenied: If any identity, scope or complete-output evidence differs.
    """
    from trader_research.experiments.implementations.component_binding import load_component_record

    try:
        reservation, implementation, manifest = _implementation_chain(evidence, state, implementation_ref)
        report_record = load_component_record(
            evidence.artifacts, report_ref, expected_type="implementation_validation_report",
            requested_by=state.requested_by, scope_id=state.scope_id,
        )
        report = report_record.payload
        if report_record.actor != reservation.actor:
            raise ValueError("technical report was not retained by the reserved executor")
        if (report.get("implementation_version_id") != implementation.implementation_version_id
                or report.get("implementation_kind") != implementation.implementation_kind
                or report.get("source_hash") != implementation.source_hash):
            raise ValueError("technical report belongs to another source implementation")
        identity = stable_research_id("implementation_validation", {
            "implementation_version_id": report["implementation_version_id"],
            "source_hash": report["source_hash"], "fixture_parameters": report["fixture_parameters"],
            "fixture": report["fixture"], "blockers": report["blockers"],
        })
        if identity != report.get("validation_id") or identity != report_record.artifact_id:
            raise ValueError("technical report content differs from its retained identity")
        valid = report.get("valid") is True
        if report.get("status") not in {"passed", "blocked"} or (report["status"] == "passed") != valid:
            raise ValueError("technical report has contradictory validity and status")
        if passed and not valid:
            raise ValueError("adoption/completion requires independently passed technical checks")
        fixture = report["fixture"]
        if (fixture.get("kind") != "component_reference"
                or fixture.get("reference_cases") != reservation.pins.case_set_ref.to_dict()
                or fixture.get("validator") != manifest["validator"]
                or fixture.get("validator_sha256") != manifest["validator_sha256"]):
            raise ValueError("technical fixture does not bind the independent case set and validator")
        if valid:
            if implementation.implementation_kind == "signal":
                from trader_research.foundation.signal_callers import BAR
                from trader_research.methodology.signal_interfaces import NUMERICAL

                contract = implementation.entrypoint["runtime_contract"]
                # Original sector reports contain complete typed outputs but predate
                # the separate verdict. Subsequent contracts always carry one.
                if contract in {BAR, NUMERICAL} or "caller_check" in fixture or "runtime_contract" in fixture:
                    if fixture.get("runtime_contract") != contract or fixture.get("caller_check") != "passed":
                        raise ValueError("passed signal report requires a matching caller check")
            _complete_results(report, fixture, manifest)
        return reservation
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ComponentDecisionDenied(f"component technical evidence is not eligible: {exc}") from exc


def resolve_component_implementation(evidence: CanonicalComponentEvidence, state: ComponentWorkingState,
                                     implementation_ref: ArtifactReference) -> AuthoringReservation:
    """Resolve retained source and reserved inputs when a report acknowledgement is missing."""
    reservation, _, _ = _implementation_chain(evidence, state, implementation_ref)
    return reservation


def _implementation_chain(evidence: CanonicalComponentEvidence, state: ComponentWorkingState,
                          implementation_ref: ArtifactReference):
    from trader_research.experiments.implementations import ImplementationVersion
    from trader_research.experiments.implementations.component_binding import (
        load_component_record, resolve_component_brief, retained_component_submission_digest,
    )

    try:
        implementation_record = load_component_record(
            evidence.artifacts, implementation_ref, expected_type="implementation_version",
            requested_by=state.requested_by, scope_id=state.scope_id,
        )
        implementation = ImplementationVersion.from_dict(implementation_record.payload)
        binding = implementation.runtime_requirements["component"]
        definition, manifest = resolve_component_brief(binding, brief_resolver=evidence.get_brief)
        reservation = next((item for item in state.attempts if item.reservation_id == binding["reservation_id"]), None)
        if reservation is None:
            raise ValueError("technical evidence has no scoped authoring reservation")
        if implementation_record.actor != reservation.actor:
            raise ValueError("implementation was not retained by the reserved executor")
        expected = {
            "working_id": state.working_id, "requested_by": state.requested_by, "scope_id": state.scope_id,
            "authorization_receipt_id": reservation.authorization_receipt_id,
            "definition": reservation.pins.definition_ref.to_dict(),
            "formal_report": reservation.pins.formal_report_ref.to_dict(),
            "reference_cases": reservation.pins.case_set_ref.to_dict(),
        }
        if any(binding[key] != value for key, value in expected.items()):
            raise ValueError("implementation does not match its reserved meaning and authority")
        if implementation.implementation_kind != definition.kind:
            raise ValueError("implementation kind differs from accepted component meaning")
        if retained_component_submission_digest(implementation) != reservation.request_digest:
            raise ValueError("source, environment or resource request differs from its reservation")
        return reservation, implementation, manifest
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ComponentDecisionDenied(f"component source evidence is not eligible: {exc}") from exc


def _complete_results(report: Mapping, fixture: Mapping, manifest: Mapping) -> None:
    if report["blockers"] or fixture.get("status") != "passed":
        raise ValueError("passed report retains failed or incomplete fixture evidence")
    expected = {case["name"]: case for case in manifest["cases"]}
    rejected = {case["name"]: case for case in manifest["rejections"]}
    results = fixture.get("case_results")
    if (not isinstance(results, list)
            or [row.get("name") for row in results] != manifest["required_case_names"]
            or len(results) != len(expected) + len(rejected)):
        raise ValueError("technical report omits required independent cases")
    seen = set()
    for result in results:
        name = result["name"]
        if name in seen or name not in expected | rejected:
            raise ValueError("technical report repeats or invents an independent case")
        seen.add(name)
        case = (expected | rejected)[name]
        answer = case["expected"] if name in expected else {"expected_error": case["expected_error"]}
        if result["input_digest"] != json_payload_hash(case["input"]) or result["expected_digest"] != json_payload_hash(answer):
            raise ValueError("technical report changes independent inputs or expected answers")
        actual = result.get("actual")
        failures = result.get("failure_receipts")
        if result.get("status") != "passed" or result.get("blockers"):
            raise ValueError("technical report retains a failed independent case")
        if name in rejected:
            if (actual != [] or not isinstance(failures, list) or len(failures) != 2
                    or len({item.get("attempt_id") for item in failures}) != 2
                    or any(item.get("code") != "user_exception"
                           or item.get("status") != "failed" or not item.get("attempt_id")
                           or not str(item.get("message", "")).startswith("ValueError:") for item in failures)):
                raise ValueError("technical report lacks two actual invalid-input rejections")
        elif (failures or not isinstance(actual, list) or len(actual) != 2
                or actual[0] != actual[1]
                or not all(bar_score_matches(value, case["expected"], manifest["score_comparison"])
                           if manifest["validator"] == BAR_VALIDATOR else value == case["expected"]
                           for value in actual)):
            raise ValueError("technical report lacks two complete matching independent outputs")
