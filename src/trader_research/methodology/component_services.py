"""Retain and independently validate owner-scoped reusable component meanings.

These services consume the canonical definition and insert immutable artifacts.
Formal validity, human semantic acceptance and technical admission are separate.
No operation here executes generated code or grants authoring/trading authority.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from trader_research.foundation import (
    ApplicationResult, ArtifactReference, KNOWLEDGE_METHODOLOGY_DOMAIN_OWNER,
    error_result, json_payload_hash, stable_research_id, success_result,
)
from trader_research.foundation.artifacts import (
    ResearchArtifactActorConflict, ResearchArtifactNotFound, ResearchArtifactRecord, ResearchArtifactStore,
    ResearchArtifactStoreError, parse_research_artifact_uri,
)
from trader_research.governance.artifacts import (
    COMPONENT_DEFINITION, COMPONENT_FORMAL_REPORT, COMPONENT_REFERENCE_CASES,
)
from trader_research.knowledge import ComponentEvidenceService, KnowledgeStoreError

from .component_reference import REFERENCE_VALIDATOR, build_component_reference_cases, component_validator_digest
from . import bar_signal
from . import numerical_review as numerical
from . import numerical_conformance as conformance
from . import numerical_reference as reference_oracle
from .component_schema import component_operation_meaning
from .signal_interfaces import engineering_interface
from .components import ComponentDefinition, _pin, _text, component_formal_blockers


def _bar_window_diagnostics(definition: ComponentDefinition) -> list[str]:
    """Explain individual length failures after the frozen case validator rejects a definition."""
    window = definition.input_contract.get("history_sessions")
    if type(window) is not int or not 1 <= window <= 512:
        return []
    try:
        rule = bar_signal.BarRule.model_validate(definition.to_dict()["parameters"])
    except ValueError:
        return []  # The original validator error already describes malformed rows.
    return [
        f"OHLCV example {item.label!r} has {len(item.bars)} bars. The declared window requires {window}."
        for item in rule.examples if len(item.bars) != window
    ]


def _brief_data(definition: ComponentDefinition, report: Mapping, cases: Mapping) -> dict:
    meaning = definition.to_dict()
    interface = (engineering_interface(meaning, report["validator"])
                 if definition.kind == "signal" and report["validator"] != numerical.VALIDATOR else None)
    return {"definition": meaning, "formal_report": report, "signal_interface": interface,
            "operation_meaning": component_operation_meaning(definition.operation),
            "reference_cases": cases, "authoring_allowed": False}


class ComponentServices:
    """Apply trusted requester/scope to all component writes and exact reads.

    Attributes:
        store: Canonical artifact port; Postgres is the durable adapter.
        requested_by: Authenticated owning principal, never a request-body field.
        scope_id: Authorized workspace scope supplied by the application boundary.
        actor: Actual producing service or specialist identity.
    """

    def __init__(self, store: ResearchArtifactStore, *, requested_by: str,
                 scope_id: str, actor: str, evidence: ComponentEvidenceService | None = None) -> None:
        self.store = store
        self.requested_by = _text(requested_by, "requested_by")
        self.scope_id = _text(scope_id, "scope_id")
        self.actor = _text(actor, "actor")
        if evidence is not None and (evidence.requested_by, evidence.scope_id) != (requested_by, scope_id):
            raise ValueError("Component evidence must belong to the exact owner and scope.")
        self.evidence = evidence

    def define(self, payload: Mapping[str, Any]) -> ApplicationResult:
        """Retain a proposal or successor without mutating its predecessors.

        Incomplete mathematical meaning is permitted and remains explicit. Pins
        must resolve within the owner/scope before any write. Repeating the exact
        request returns the existing identity and its original receipt.
        """
        operation = "research_define_component"
        try:
            definition = ComponentDefinition.from_request(
                payload, requested_by=self.requested_by, scope_id=self.scope_id
            )
            if definition.operation == bar_signal.OPERATION:
                bar_signal.require_bounded_definition(definition)
                bar_signal.BarRule.model_validate(definition.to_dict()["parameters"])
            if definition.operation == numerical.OPERATION:
                numerical.numerical_review(definition)
            self._lineage(definition)
            record = self._save(COMPONENT_DEFINITION, definition.definition_id,
                                definition.to_dict(), operation, "proposed")
            return success_result(command=operation, data={"definition": definition.to_dict()},
                                  artifacts={"definition": self._reference(record).to_dict()})
        except (ValueError, ResearchArtifactStoreError) as exc:
            return self._failure(operation, exc)

    def get(self, reference: ArtifactReference) -> ApplicationResult:
        """Resolve only an exact owned definition and verify its retained digest."""
        operation = "research_get_component"
        try:
            definition = self._definition(reference)
            return success_result(command=operation, data={"definition": definition.to_dict()},
                                  artifacts={"definition": _pin(reference).to_dict()})
        except (ValueError, ResearchArtifactStoreError) as exc:
            return self._failure(operation, exc)

    def validate(self, reference: ArtifactReference) -> ApplicationResult:
        """Persist independent formal outcomes and synthetic full-output cases.

        Unsupported or unresolved meaning produces a retained failed report.
        Successful checks allow semantic review, not execution or adoption.
        Changing a child, configuration or origin requires a new definition and
        report; historical case evidence cannot silently move to a successor.
        """
        operation = "research_validate_component"
        try:
            definition = self._definition(reference)
            descendants = self._lineage(definition)
            review = numerical.numerical_review(definition) if definition.operation == numerical.OPERATION else None
            validator, digest = ((numerical.VALIDATOR, numerical.review_validator_digest()) if review is not None
                                 else (REFERENCE_VALIDATOR, component_validator_digest()))
            suite = conformance.matching_suite(definition, review) if review is not None else None
            if definition.operation == bar_signal.OPERATION:
                validator, digest = bar_signal.BAR_VALIDATOR, bar_signal.validator_digest()
                blockers = []  # Validated with the bar examples below.
            else:
                blockers = numerical.numerical_blockers(definition, review) if review is not None else list(component_formal_blockers(definition))
            blockers.extend(self._semantic_dependencies(definition, descendants))
            case_ref = None
            if not blockers:
                try:
                    if definition.operation == bar_signal.OPERATION:
                        cases = bar_signal.reference_cases(definition)
                    elif suite is not None:
                        cases = conformance.independent_cases(definition, suite)
                    elif review is not None:
                        cases = reference_oracle.build_cases(definition, review)
                    else:
                        cases = build_component_reference_cases(definition, dependencies=descendants)
                except ValueError as exc:
                    blockers.append(str(exc))
                    if definition.operation == bar_signal.OPERATION:
                        blockers.extend(_bar_window_diagnostics(definition))
                else:
                    validator, digest = cases["validator"], cases["validator_sha256"]
                    case_record = self._save(
                        COMPONENT_REFERENCE_CASES, stable_research_id("component_cases", cases),
                        cases, operation, "verified_reference",
                    )
                    case_ref = self._reference(case_record).to_dict()
            report = {
                "schema_version": "1", "definition": _pin(reference).to_dict(),
                "validator": validator, "valid": not blockers,
                "validator_sha256": digest,
                "blockers": blockers, "unresolved_fields": list(definition.unresolved_fields),
                "reference_cases": case_ref,
                "obligations": ["complete_output_conformance", "isolation_and_source_integrity",
                                "human_meaning_acceptance", "bounded_authoring_authority", "human_adoption"],
                "requested_by": self.requested_by, "scope_id": self.scope_id,
            }
            if definition.operation == bar_signal.OPERATION and not blockers:
                try:
                    bar_signal.compact_brief(_brief_data(definition, report, cases))
                except ValueError as exc:
                    blockers.append(str(exc))
                    report["valid"] = False
            record = self._save(COMPONENT_FORMAL_REPORT, stable_research_id("component_formal", report),
                                report, operation, "passed" if not blockers else "blocked")
            artifacts = {"formal_report": self._reference(record).to_dict()}
            if case_ref:
                artifacts["reference_cases"] = case_ref
            if blockers:
                return error_result(command=operation, code="formal_validation_failed",
                                    message="component meaning has unresolved formal obligations",
                                    data={"formal_report": report}, artifacts=artifacts)
            return success_result(command=operation, data={"formal_report": report}, artifacts=artifacts)
        except (ValueError, ResearchArtifactStoreError) as exc:
            return self._failure(operation, exc)

    def get_formal_report(self, reference: ArtifactReference) -> Mapping[str, Any]:
        """Read a passed or blocked formal report by its exact owned content pin."""
        return self._resolve(reference, COMPONENT_FORMAL_REPORT).payload

    def get_brief(self, definition_ref: ArtifactReference,
                  formal_report_ref: ArtifactReference) -> ApplicationResult:
        """Project exact meaning and formal evidence for human semantic review.

        The projection has no independent editable meaning and does not imply a
        human receipt. Engineering admission must require the subsequent exact
        human acceptance and bounded-work authorization contracts.
        """
        operation = "research_get_component_brief"
        try:
            definition = self._definition(definition_ref)
            report_record = self._resolve(formal_report_ref, COMPONENT_FORMAL_REPORT)
            report = report_record.payload
            if report.get("definition") != _pin(definition_ref).to_dict():
                raise ValueError("formal report belongs to a different exact definition")
            expected = ((numerical.VALIDATOR, numerical.review_validator_digest()) if definition.operation == numerical.OPERATION
                        else (REFERENCE_VALIDATOR, component_validator_digest()))
            if definition.operation == bar_signal.OPERATION:
                expected = bar_signal.BAR_VALIDATOR, bar_signal.validator_digest()
            if definition.operation == numerical.OPERATION and report.get("validator") == conformance.VALIDATOR:
                suite = conformance.matching_suite(definition, numerical.numerical_review(definition))
                digest = conformance.validator_digest(suite) if suite is not None else reference_oracle.validator_digest()
                expected = conformance.VALIDATOR, digest
            if (report.get("validator"), report.get("validator_sha256")) != expected or report.get("valid") is not True:
                raise ValueError("implementation brief requires passed current formal validation")
            case_ref = ArtifactReference(**report["reference_cases"])
            cases = self._resolve(case_ref, COMPONENT_REFERENCE_CASES).payload
            if (cases.get("definition_digest") != json_payload_hash(definition.to_dict())
                    or cases.get("validator_sha256") != report["validator_sha256"]):
                raise ValueError("independent cases belong to different meaning")
            return success_result(command=operation, data=_brief_data(definition, report, cases), artifacts={"definition": _pin(definition_ref).to_dict(),
                          "formal_report": _pin(formal_report_ref).to_dict(),
                          "reference_cases": case_ref.to_dict()})
        except (ValueError, ResearchArtifactStoreError) as exc:
            return self._failure(operation, exc)

    def _reference(self, record: ResearchArtifactRecord) -> ArtifactReference:
        return ArtifactReference(artifact_type=record.artifact_type, uri=record.uri,
                                 metadata={"payload_sha256": record.source_hash})

    def _save(self, artifact_type: str, identity: str, payload: Mapping[str, Any],
              producer: str, status: str) -> ResearchArtifactRecord:
        digest = json_payload_hash(payload)
        record = ResearchArtifactRecord(
            artifact_type=artifact_type, artifact_id=identity, payload=payload,
            domain_owner=KNOWLEDGE_METHODOLOGY_DOMAIN_OWNER, producer_tool=producer,
            requested_by=self.requested_by, actor=self.actor, status=status, source_hash=digest,
            metadata={"scope_id": self.scope_id, "payload_sha256": digest},
        )
        try:
            return self.store.save_immutable_artifact(record)
        except ResearchArtifactActorConflict:
            if artifact_type not in {COMPONENT_FORMAL_REPORT, COMPONENT_REFERENCE_CASES}:
                raise
            # Validation just recomputed this exact evidence. Its first producer owns the receipt.
            return self.store.load_artifact_record(artifact_type, identity)

    def _resolve(self, reference: ArtifactReference, expected_type: str) -> ResearchArtifactRecord:
        reference = _pin(reference)
        artifact_type, identity = parse_research_artifact_uri(reference.uri)
        if artifact_type != expected_type:
            raise ValueError("unexpected component artifact type")
        record = self.store.load_artifact_record(artifact_type, identity)
        if (record.requested_by != self.requested_by or record.metadata.get("scope_id") != self.scope_id
                or record.domain_owner != KNOWLEDGE_METHODOLOGY_DOMAIN_OWNER):
            raise ResearchArtifactNotFound("component reference is unavailable in this owner/scope")
        digest = json_payload_hash(record.payload)
        if digest != reference.metadata["payload_sha256"] or record.source_hash != digest:
            raise ValueError("component reference content digest mismatch")
        return record

    def _definition(self, reference: ArtifactReference) -> ComponentDefinition:
        record = self._resolve(reference, COMPONENT_DEFINITION)
        definition = ComponentDefinition.from_dict(record.payload)
        if (definition.definition_id != record.artifact_id or definition.requested_by != self.requested_by
                or definition.scope_id != self.scope_id):
            raise ValueError("component definition identity or ownership mismatch")
        return definition

    def _lineage(self, definition: ComponentDefinition) -> dict[str, ComponentDefinition]:
        visited: dict[str, ComponentDefinition] = {}

        def visit(current: ComponentDefinition, active: frozenset[str], depth: int) -> None:
            identity = current.definition_id
            if depth > 32 or identity in active:
                raise ValueError("component lineage is cyclic or exceeds 32 levels")
            if identity in visited:
                return
            if len(visited) >= 128:
                raise ValueError("component dependency graph exceeds 128 definitions")
            visited[identity] = current
            for pin in current.children:
                visit(self._definition(pin), active | {identity}, depth + 1)
            if current.predecessor:
                predecessor = self._definition(current.predecessor)
                if predecessor.kind != current.kind:
                    raise ValueError("successor cannot change component kind")
                if predecessor.definition_id in active | {identity}:
                    raise ValueError("component predecessor cannot be an active executable descendant")

        visit(definition, frozenset(), 0)
        descendants: dict[str, ComponentDefinition] = {}

        def collect(current: ComponentDefinition) -> None:
            for pin in current.children:
                _, identity = parse_research_artifact_uri(pin.uri)
                if identity not in descendants:
                    descendants[identity] = visited[identity]
                    collect(visited[identity])

        collect(definition)
        return descendants

    def _semantic_dependencies(self, definition: ComponentDefinition,
                               descendants: Mapping[str, ComponentDefinition]) -> list[str]:
        blockers = []
        stage_counts: dict[str, int] = {}

        def stages(current: ComponentDefinition) -> int:
            identity = current.definition_id
            if identity not in stage_counts:
                stage_counts[identity] = sum(stages(self._definition(pin)) for pin in current.children) or 1
            return stage_counts[identity]

        for current in (definition, *descendants.values()):
            if stages(current) > 64:
                blockers.append(f"{current.definition_id}: expanded child evidence exceeds 64 score stages")
            if current is not definition:
                blockers.extend(f"child {current.definition_id}: {message}"
                                for message in component_formal_blockers(current))
            for path, origin in current.field_origins.items():
                if origin["origin"] == "source_supported":
                    try:
                        if self.evidence is None:
                            raise ValueError("source field binding has not been verified")
                        self.evidence.verify_field(origin["reference"], kind=current.kind,
                            operation=current.operation, field_path=path, value=current.to_dict().get(path))
                    except (ValueError, KeyError, TypeError, KnowledgeStoreError) as exc:
                        blockers.append(f"{current.definition_id}.{path}: {exc}")
            for pin in current.children:
                child = self._definition(pin)
                if child.kind not in {"signal", "composite"}:
                    blockers.append("composite children must produce signed score snapshots")
                for key in ("universe", "horizon_sessions", "clock"):
                    if child.input_contract.get(key) != current.input_contract.get(key):
                        blockers.append(f"child {child.definition_id}: incompatible {key}")
                if child.numeric_policy != current.numeric_policy or child.missing_policy != current.missing_policy:
                    blockers.append(f"child {child.definition_id}: incompatible numerical or missingness policy")
        return list(dict.fromkeys(blockers))

    @staticmethod
    def _failure(operation: str, exc: Exception) -> ApplicationResult:
        code = "component_unavailable" if isinstance(exc, ResearchArtifactNotFound) else "component_validation_error"
        return error_result(command=operation, code=code, message=str(exc))
