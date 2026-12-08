"""Application services for implementation registration and admission.

Registration persists content-addressed source and declared runtime metadata.
Validation loads an exact version, applies safety and interface checks, runs the
bounded fixture for its kind, and persists a separate validation report.
"""

from __future__ import annotations

from trader_research.foundation import ApplicationResult, error_result, success_result
from trader_research.foundation.artifacts import SCHEMA_VERSION

from datetime import datetime, timezone
from dataclasses import dataclass
from typing import Any, Mapping, Sequence, TYPE_CHECKING

if TYPE_CHECKING:
    from .authoring import BehaviorCase
    from trader_research.governance.orchestration.component_decision_services import ComponentDecisionService
    from trader_research.governance.orchestration.component_decisions import ReservationOutcome

from trader.event_store import NoOpEventStore
from trader.portfolio import Portfolio
from trader.strategies import StrategyInputs
from trader_research.foundation.artifacts import ResearchArtifactRecord, ResearchArtifactStore, ResearchArtifactStoreError, load_artifact_ref
from trader_research.foundation import json_payload_hash, stable_research_id
from trader_research.governance.orchestration.component_decisions import ComponentDecisionError
from trader_research.governance.artifacts import (
    DOMAIN_OWNER_BY_ARTIFACT_TYPE,
    IMPLEMENTATION_VALIDATION_REPORT,
    IMPLEMENTATION_VERSION,
)

from .domain import PURE_COMPONENT_KINDS, ImplementationVersion, build_implementation_version, parameter_defaults, validate_parameters
from .component_binding import component_record_reference, load_component_record
from .runtime import (
    evaluate_objective,
    close_runtime_instance,
    instantiate_risk_manager,
    instantiate_strategy,
    smoke_risk_manager,
    source_safety_blockers,
)


RESEARCH_REGISTER_STRATEGY_IMPLEMENTATION = "research_register_strategy_implementation"
RESEARCH_VALIDATE_STRATEGY_IMPLEMENTATION = "research_validate_strategy_implementation"
RESEARCH_REGISTER_RISK_MANAGER_IMPLEMENTATION = "research_register_risk_manager_implementation"
RESEARCH_VALIDATE_RISK_MANAGER_IMPLEMENTATION = "research_validate_risk_manager_implementation"
RESEARCH_REGISTER_OPTIMIZATION_OBJECTIVE = "research_register_optimization_objective"
RESEARCH_VALIDATE_OPTIMIZATION_OBJECTIVE = "research_validate_optimization_objective"


def register_implementation(
    *,
    command: str,
    implementation_kind: str,
    name: str,
    version: str,
    source_code: str,
    factory_name: str,
    class_name: str | None = None,
    parameter_schema: Mapping[str, Any] | None = None,
    dependencies: Sequence[str] | None = None,
    authoring_origin: str = "supplied",
    capabilities: Sequence[str] | None = None,
    runtime_requirements: Mapping[str, Any] | None = None,
    resource_bounds: Mapping[str, Any] | None = None,
    provenance_refs: Sequence[Mapping[str, Any]] | None = None,
    metadata: Mapping[str, Any] | None = None,
    artifact_store: ResearchArtifactStore | None = None,
    component_authority: "ComponentDecisionService | None" = None,
    component_attempt: "ReservationOutcome | None" = None,
) -> ApplicationResult:
    """Normalize and persist one content-addressed implementation version.

    Registration records supplied source and declarative metadata under
    Experiments ownership but does not mark the implementation executable. The
    caller must run the kind-specific validation service and use its passed
    report before any specification can reference the implementation.

    Returns:
        A result containing the canonical implementation and reference, or a
        structured registration/persistence failure.
    """
    if artifact_store is None:
        return _error(command, "research_artifact_store_required", "A ResearchArtifactStore is required.")
    try:
        implementation = build_implementation_version(
            implementation_kind=implementation_kind,
            name=name,
            version=version,
            source_code=source_code,
            class_name=class_name,
            factory_name=factory_name,
            parameter_schema=parameter_schema,
            dependencies=dependencies,
            authoring_origin=authoring_origin,
            capabilities=capabilities,
            runtime_requirements=runtime_requirements,
            resource_bounds=resource_bounds,
            provenance_refs=provenance_refs,
            metadata=metadata,
        )
        if implementation_kind in PURE_COMPONENT_KINDS:
            from .component_authoring import validate_component_attempt
            if component_authority is None or component_attempt is None:
                raise ValueError("component registration requires a fresh human-authorized attempt")
            validate_component_attempt(implementation, artifact_store, authority=component_authority, attempt=component_attempt)
            record = _save_component_artifact(artifact_store, implementation, artifact_type=IMPLEMENTATION_VERSION,
                                               artifact_id=implementation.implementation_version_id,
                                               payload=implementation.to_dict(), command=command,
                                               status=implementation.status, actor=component_authority.actor)
        else:
            record = artifact_store.save_artifact(
                domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[IMPLEMENTATION_VERSION],
                producer_tool=command,
                artifact_type=IMPLEMENTATION_VERSION,
                artifact_id=implementation.implementation_version_id,
                payload=implementation.to_dict(),
                status=implementation.status,
                source_hash=implementation.source_hash,
                metadata={"implementation_kind": implementation.implementation_kind, "name": implementation.name},
            )
    except (ValueError, ComponentDecisionError, ResearchArtifactStoreError) as exc:
        return _error(command, "implementation_registration_failed", str(exc))
    return success_result(
        command=command,
        data={"implementation_version": implementation.to_dict()},
        artifacts={"implementation_version": (component_record_reference(record) if implementation_kind in PURE_COMPONENT_KINDS
                                                 else record.reference()).to_dict()},
    )


def validate_implementation(
    *,
    command: str,
    expected_kind: str,
    implementation_version_id: str | None = None,
    implementation_version_uri: str | None = None,
    implementation_version: Mapping[str, Any] | None = None,
    fixture_parameters: Mapping[str, Any] | None = None,
    behavior_cases: Sequence["BehaviorCase"] | None = None,
    artifact_store: ResearchArtifactStore | None = None,
    component_authority: "ComponentDecisionService | None" = None,
    component_attempt: "ReservationOutcome | None" = None,
    component_deadline: float | None = None,
) -> ApplicationResult:
    """Validate source safety, interface conformance, and fixture behavior.

    Exactly one inline, ID, or URI implementation is resolved and checked against
    ``expected_kind``. Default and supplied fixture parameters are validated,
    static blockers are collected, and the kind-specific bounded runtime fixture
    runs only when static checks pass. Supplied behavior_cases replace the generic
    smoke fixture with bounded managed input/oracle checks. A canonical validation report is persisted
    for both passed and blocked outcomes.

    Returns:
        A result containing the validation report and reference. ``ok`` is false
        for blocked evidence as well as resolution or persistence failures.
    """
    if artifact_store is None:
        return _error(command, "research_artifact_store_required", "A ResearchArtifactStore is required.")
    try:
        resolved = _resolve_implementation(
            implementation_version_id=implementation_version_id,
            implementation_version_uri=implementation_version_uri,
            implementation_version=implementation_version,
            artifact_store=artifact_store,
        )
        if resolved.implementation_kind != expected_kind:
            raise ValueError(f"implementation_kind must be {expected_kind}")
        component = expected_kind in PURE_COMPONENT_KINDS
        if component:
            from .component_authoring import validate_component_attempt
            from .component_checks import check_component_cases, validate_component_cases
            if component_authority is None or component_attempt is None or component_deadline is None:
                raise ValueError("component validation requires a fresh reservation and aggregate deadline")
            if fixture_parameters is not None or behavior_cases is not None:
                raise ValueError("component configuration and oracle cannot be overridden by caller fixtures")
            definition, manifest, _ = validate_component_attempt(
                resolved, artifact_store, authority=component_authority, attempt=component_attempt)
            component_actor = component_authority.actor
            parameters = ({"window": definition.input_contract["history_sessions"]} if definition.operation == "bar_signal_v1"
                          else definition.to_dict()["parameters"])
            validate_component_cases(manifest, expected_kind)
            blockers = []
        else:
            parameters = {**parameter_defaults(resolved.parameter_schema), **dict(fixture_parameters or {})}
            blockers = list(validate_parameters(resolved.parameter_schema, parameters))
        blockers.extend(source_safety_blockers(resolved))
        fixture: dict[str, Any] = {"status": "not_run"}
        if component:
            fixture.update(kind="component_reference", reference_cases=resolved.runtime_requirements["component"]["reference_cases"],
                           validator=manifest["validator"], validator_sha256=manifest["validator_sha256"], case_results=[])
        if behavior_cases is not None:
            from .authoring import normalize_behavior_cases, check_behavior_cases
            fixture["behavior_cases"] = normalize_behavior_cases(behavior_cases, expected_kind)
        if not blockers:
            if component:
                fixture, runtime_blockers = check_component_cases(resolved, parameters, manifest, deadline=component_deadline)
                fixture["reference_cases"] = resolved.runtime_requirements["component"]["reference_cases"]
            else:
                fixture, runtime_blockers = (_runtime_fixture(resolved, parameters) if behavior_cases is None
                    else check_behavior_cases(resolved, parameters, behavior_cases))
            blockers.extend(runtime_blockers)
    except (ValueError, ComponentDecisionError, ResearchArtifactStoreError) as exc:
        return _error(command, "implementation_resolution_failed", str(exc))

    status = "passed" if not blockers else "blocked"
    validation_id = stable_research_id(
        "implementation_validation",
        {
            "implementation_version_id": resolved.implementation_version_id,
            "source_hash": resolved.source_hash,
            "fixture_parameters": parameters,
            "fixture": fixture,
            "blockers": blockers,
        },
    )
    report = {
        "artifact_type": IMPLEMENTATION_VALIDATION_REPORT,
        "schema_version": SCHEMA_VERSION,
        "validation_id": validation_id,
        "implementation_version_id": resolved.implementation_version_id,
        "implementation_kind": resolved.implementation_kind,
        "source_hash": resolved.source_hash,
        "status": status,
        "valid": not blockers,
        "fixture_parameters": parameters,
        "fixture": fixture,
        "warnings": [],
        "blockers": blockers,
    }
    try:
        if component:
            record = _save_component_artifact(artifact_store, resolved, artifact_type=IMPLEMENTATION_VALIDATION_REPORT,
                                               artifact_id=validation_id, payload=report, command=command,
                                               status=status, actor=component_actor)
        else:
            record = artifact_store.save_artifact(
                domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[IMPLEMENTATION_VALIDATION_REPORT],
                producer_tool=command,
                artifact_type=IMPLEMENTATION_VALIDATION_REPORT,
                artifact_id=validation_id,
                payload=report,
                status=status,
                source_hash=resolved.source_hash,
                metadata={
                    "implementation_version_id": resolved.implementation_version_id,
                    "implementation_kind": resolved.implementation_kind,
                },
            )
    except ResearchArtifactStoreError as exc:
        return _error(command, "implementation_validation_persistence_failed", str(exc))
    result = success_result(
        command=command,
        data={"implementation_validation_report": report},
        artifacts={"implementation_validation_report": (component_record_reference(record) if component else record.reference()).to_dict()},
    )
    if not blockers:
        return result
    return ApplicationResult(
        ok=False,
        operation=result.operation,
        data=result.data,
        artifacts=result.artifacts,
        errors=({"code": "implementation_validation_failed", "message": blockers[0]},),
    )


def register_strategy_implementation(**kwargs: Any) -> ApplicationResult:
    """Register supplied source as a content-addressed strategy implementation.

    Keyword inputs are delegated to the shared registration boundary with stable
    strategy operation and kind metadata; registration does not validate runtime use.
    """
    return register_implementation(
        command=RESEARCH_REGISTER_STRATEGY_IMPLEMENTATION,
        implementation_kind="strategy",
        **kwargs,
    )


def validate_strategy_implementation(**kwargs: Any) -> ApplicationResult:
    """Run strategy-specific admission over one registered implementation.

    The shared validator requires strategy kind and records static, interface, and
    deterministic fixture evidence in a canonical validation report.
    """
    return validate_implementation(
        command=RESEARCH_VALIDATE_STRATEGY_IMPLEMENTATION,
        expected_kind="strategy",
        **kwargs,
    )


def register_risk_manager_implementation(**kwargs: Any) -> ApplicationResult:
    """Register supplied source as a content-addressed risk-manager implementation.

    Keyword inputs are delegated with stable risk-manager operation and kind
    metadata; the resulting registered version is not yet executable evidence.
    """
    return register_implementation(
        command=RESEARCH_REGISTER_RISK_MANAGER_IMPLEMENTATION,
        implementation_kind="risk_manager",
        **kwargs,
    )


def validate_risk_manager_implementation(**kwargs: Any) -> ApplicationResult:
    """Run risk-manager admission over one registered implementation.

    The shared validator requires risk-manager kind and persists source-safety,
    interface, parameter, and bounded risk-fixture evidence.
    """
    return validate_implementation(
        command=RESEARCH_VALIDATE_RISK_MANAGER_IMPLEMENTATION,
        expected_kind="risk_manager",
        **kwargs,
    )


def register_optimization_objective(**kwargs: Any) -> ApplicationResult:
    """Register source for a closed-input optimization objective.

    Keyword inputs are delegated with the objective kind and stable operation
    metadata. Registration stores source but does not prove the closed-input policy.
    """
    return register_implementation(
        command=RESEARCH_REGISTER_OPTIMIZATION_OBJECTIVE,
        implementation_kind="optimization_objective",
        **kwargs,
    )


def validate_optimization_objective(**kwargs: Any) -> ApplicationResult:
    """Run closed-input admission over a registered optimization objective.

    The shared validator applies the narrower objective safety policy and bounded
    numeric-output fixture before persisting passed or blocked evidence.
    """
    return validate_implementation(
        command=RESEARCH_VALIDATE_OPTIMIZATION_OBJECTIVE,
        expected_kind="optimization_objective",
        **kwargs,
    )


def load_passed_implementation(
    artifact_store: ResearchArtifactStore,
    validation_ref: str,
    *,
    expected_kind: str,
    component_authority: "ComponentDecisionService | None" = None,
) -> tuple[ImplementationVersion, Mapping[str, Any]]:
    """Load a passed validation and its exact implementation dependency.

    The validation status, kind, content-derived ID, implementation identity, and
    source hash are recomputed before returning either payload. This function is
    the fail-closed read boundary used by specification services.

    Returns:
        The validated implementation value and canonical validation payload.

    Raises:
        ValueError: If the report is blocked, has drifted, targets another kind,
            or no longer matches the implementation source.
        ResearchArtifactStoreError: If a referenced artifact cannot be loaded.
    """
    report = load_artifact_ref(artifact_store, IMPLEMENTATION_VALIDATION_REPORT, validation_ref)
    if report.get("status") != "passed" or report.get("valid") is not True or report.get("blockers"):
        raise ValueError("implementation validation report must be passed, valid, and blocker-free")
    if str(report.get("implementation_kind") or "") != expected_kind:
        raise ValueError(f"implementation validation kind must be {expected_kind}")
    expected_validation_id = stable_research_id(
        "implementation_validation",
        {
            "implementation_version_id": report.get("implementation_version_id"),
            "source_hash": report.get("source_hash"),
            "fixture_parameters": report.get("fixture_parameters") or {},
            "fixture": report.get("fixture") or {},
            "blockers": report.get("blockers") or [],
        },
    )
    if expected_validation_id != report.get("validation_id"):
        raise ValueError("implementation validation ID does not match its canonical evidence")
    implementation_id = str(report.get("implementation_version_id") or "")
    implementation = ImplementationVersion.from_dict(
        load_artifact_ref(artifact_store, IMPLEMENTATION_VERSION, implementation_id)
    )
    from .maintained import verify_maintained_implementation
    verify_maintained_implementation(implementation)
    if implementation.implementation_kind != expected_kind:
        raise ValueError(f"implementation kind must be {expected_kind}")
    if implementation.source_hash != str(report.get("source_hash") or ""):
        raise ValueError("implementation source hash does not match validation report")
    if expected_kind in PURE_COMPONENT_KINDS:
        from .component_authoring import validate_component_attempt
        if component_authority is None:
            raise ValueError("component authoring requires its trusted scoped decision service and artifact store")
        _, _, reservation = validate_component_attempt(implementation, artifact_store, authority=component_authority)
        if reservation.status != "completed" or reservation.implementation_ref is None or reservation.report_ref is None:
            raise ValueError("component admission requires a completed exact reserved attempt")
        for ref, kind, payload in ((reservation.implementation_ref, IMPLEMENTATION_VERSION, implementation.to_dict()),
                                   (reservation.report_ref, IMPLEMENTATION_VALIDATION_REPORT, report)):
            record = load_component_record(artifact_store, ref, expected_type=kind,
                                            requested_by=component_authority.requested_by, scope_id=component_authority.scope_id)
            if dict(record.payload) != payload:
                raise ValueError("component admission differs from its completed reserved evidence")
        checked = component_authority.evidence.check(
            component_authority.read(reservation.working_id), reservation.implementation_ref,
            reservation.report_ref, passed=True,
        )
        if checked != reservation:
            raise ValueError("component checked evidence differs from its completed reserved attempt")
    return implementation, report


def _save_component_artifact(store: ResearchArtifactStore, implementation: ImplementationVersion, *,
                             artifact_type: str, artifact_id: str, payload: Mapping[str, Any],
                             command: str, status: str, actor: str) -> ResearchArtifactRecord:
    binding = implementation.runtime_requirements["component"]
    return store.save_immutable_artifact(ResearchArtifactRecord(
        artifact_type=artifact_type, artifact_id=artifact_id, payload=payload,
        domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[artifact_type], producer_tool=command,
        requested_by=binding["requested_by"], actor=actor, status=status, source_hash=json_payload_hash(payload),
        metadata={"scope_id": binding["scope_id"], "payload_sha256": json_payload_hash(payload),
                  "implementation_kind": implementation.implementation_kind,
                  "implementation_version_id": implementation.implementation_version_id},
    ))


def _resolve_implementation(
    *,
    implementation_version_id: str | None,
    implementation_version_uri: str | None,
    implementation_version: Mapping[str, Any] | None,
    artifact_store: ResearchArtifactStore,
) -> ImplementationVersion:
    selected = [bool(implementation_version_id), bool(implementation_version_uri), implementation_version is not None]
    if sum(selected) != 1:
        raise ValueError("exactly one implementation version input is required")
    if implementation_version is not None:
        return ImplementationVersion.from_dict(implementation_version)
    ref = str(implementation_version_uri or implementation_version_id or "")
    return ImplementationVersion.from_dict(load_artifact_ref(artifact_store, IMPLEMENTATION_VERSION, ref))


def _runtime_fixture(
    implementation: ImplementationVersion,
    parameters: Mapping[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    blockers: list[str] = []
    fixture: dict[str, Any]
    instances: list[object] = []

    def create(factory, **kwargs):
        instance = factory(implementation, **kwargs)
        instances.append(instance)
        return instance

    try:
        if implementation.implementation_kind == "strategy":
            prediction_requirements = list(
                implementation.runtime_requirements.get("prediction_requirements") or []
            )
            fixture_bindings = tuple(
                _FixturePredictionBinding(
                    binding_name=str(item["name"]),
                    decision_scope=(
                        "per_symbol"
                        if item.get("inference_scopes") == ["per_symbol"]
                        else "universe_snapshot"
                    ),
                )
                for item in prediction_requirements
            )
            strategy = create(instantiate_strategy,
                symbols=["SYNTH"],
                asset_class="stocks",
                timeframe="1Min",
                parameters=parameters,
                prediction_bindings=fixture_bindings if prediction_requirements else None,
            )
            if prediction_requirements:
                second = create(instantiate_strategy,
                    symbols=["SYNTH"],
                    asset_class="stocks",
                    timeframe="1Min",
                    parameters=parameters,
                    prediction_bindings=fixture_bindings,
                )
                if strategy.strategy_id != second.strategy_id:
                    blockers.append("model-backed strategy fixture identity is not deterministic")
                fixture = {
                    "status": "passed" if not blockers else "blocked",
                    "orders_emitted": 0,
                    "prediction_requirement_count": len(prediction_requirements),
                }
                return fixture, blockers
            orders_a = tuple(
                strategy.generate_orders(
                    run_id="implementation-validation",
                    cycle_id="fixture",
                    decision_ts=datetime(2026, 1, 1, tzinfo=timezone.utc),
                    event_store=NoOpEventStore(),
                    portfolio=Portfolio.empty(cash_balance=100_000.0),
                )
            )
            strategy_b = create(instantiate_strategy,
                symbols=["SYNTH"],
                asset_class="stocks",
                timeframe="1Min",
                parameters=parameters,
            )
            orders_b = tuple(
                strategy_b.generate_orders(
                    run_id="implementation-validation",
                    cycle_id="fixture",
                    decision_ts=datetime(2026, 1, 1, tzinfo=timezone.utc),
                    event_store=NoOpEventStore(),
                    portfolio=Portfolio.empty(cash_balance=100_000.0),
                )
            )
            if orders_a != orders_b:
                blockers.append("strategy fixture output is not deterministic")
            fixture = {"status": "passed" if not blockers else "blocked", "orders_emitted": len(orders_a)}
        elif implementation.implementation_kind == "risk_manager":
            first_decisions = smoke_risk_manager(create(instantiate_risk_manager, parameters=parameters))
            second_decisions = smoke_risk_manager(create(instantiate_risk_manager, parameters=parameters))
            if first_decisions != second_decisions:
                blockers.append("risk-manager fixture output is not deterministic")
            fixture = {
                "status": "passed" if not blockers else "blocked",
                "decision_count": len(first_decisions),
            }
        else:
            observation = {
                "schema_version": SCHEMA_VERSION,
                "status": "passed",
                "metrics": {"sharpe": 1.0, "total_return": 0.1, "max_drawdown": 0.05},
                "counts": {"trade_count": 10},
                "costs": {"fees": 1.0, "slippage": 0.5},
                "exposure": {},
                "risk": {},
                "quality": {"complete": True, "blockers": []},
                "constraints": {},
                "lineage": {"fixture": True},
            }
            first_value, _ = evaluate_objective(implementation, observation)
            second_value, _ = evaluate_objective(implementation, observation)
            if first_value != second_value:
                blockers.append("optimization objective fixture output is not deterministic")
            fixture = {"status": "passed" if not blockers else "blocked", "objective_value": first_value}
    except Exception as exc:
        return {"status": "blocked"}, [f"runtime fixture failed: {exc}"]
    finally:
        for instance in instances:
            close_runtime_instance(instance)
    return fixture, blockers


@dataclass(frozen=True)
class _FixturePredictionBinding:
    """Constructor-only placeholder for model-backed implementation validation."""

    binding_name: str
    decision_scope: str
    required_lookback: int = 1
    deployment_id: str = "fixture_deployment"
    deployment_validation_id: str = "fixture_deployment_validation"
    mapper: object = None

    def __post_init__(self) -> None:
        if self.mapper is None:
            object.__setattr__(self, "mapper", _FixturePredictionMapper())

    @property
    def provider_id(self) -> str:
        """Expose the canonical provider identity used by validation hosts."""
        return self.binding_name

    @property
    def evaluation_scope(self) -> str:
        """Expose the canonical strategy input scope used by validation hosts."""
        return self.decision_scope

    def build(self, *, context: object) -> StrategyInputs:
        """Return no values; validation only exercises construction and identity."""
        del context
        return StrategyInputs()


@dataclass(frozen=True)
class _FixturePredictionMapper:
    mapper_id: str = "fixture_mapper:v1"


def _error(command: str, code: str, message: str) -> ApplicationResult:
    return error_result(command=command, code=code, message=message)
