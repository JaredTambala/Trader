"""Public Python revision submission and representative managed behavior admission."""

from dataclasses import dataclass
import json
from typing import Any, Mapping, Sequence

from trader_research.experiments.diagnostics import observed, phase, emit
from trader.risk import RiskContext
from trader.strategies import StrategyContext
from trader_research.foundation import (
    ApplicationResult,
    ArtifactReference,
    error_result,
    stable_research_id,
)
from trader_research.foundation.artifacts import (
    ResearchArtifactStore,
    ResearchArtifactStoreError,
    load_artifact_ref,
)
from .bundles import PythonSourceBundle
from .domain import ImplementationVersion, PURE_COMPONENT_KINDS
from .isolation.codec import strategy_context, strategy_payload, json_default, risk_context, risk_payload
from .isolation.adapters import ManagedStrategyWorker, ManagedRiskManager
from .isolation.process import ManagedProcess
from trader.strategies.host import validate_strategy_output


@dataclass(frozen=True)
class BehaviorCase:
    """One bounded input and exact order oracle supplied by a researcher.

    Attributes:
        name: Unique, human-readable case name.
        context: Closed strategy or risk input facts; never a reader or connection.
        expected_orders: Exact candidate or approved orders expected from this case.
        orders: Candidate orders supplied to a risk manager; empty for strategies.
    """

    name: str
    context: StrategyContext | RiskContext
    expected_orders: Sequence[Mapping[str, Any]]
    orders: Sequence[Mapping[str, Any]] = ()

    def to_dict(self) -> dict[str, Any]:
        """Detach finite JSON evidence, rejecting oversized or mismatched inputs."""
        if (
            not isinstance(self.name, str)
            or not self.name.strip()
            or len(self.name) > 128
        ):
            raise ValueError(
                "Behavior case requires a nonempty name of at most 128 characters"
            )
        if isinstance(self.context, StrategyContext):
            if self.orders:
                raise ValueError("Strategy cases cannot supply risk input orders")
            kind, context = "strategy", strategy_payload(self.context)
        elif isinstance(self.context, RiskContext):
            kind, context = "risk_manager", risk_payload(self.context)
        else:
            raise ValueError("Behavior case requires StrategyContext or RiskContext")
        if any(
            not isinstance(order, Mapping)
            for order in (*self.orders, *self.expected_orders)
        ):
            raise ValueError("Behavior orders must be mappings")
        payload = {
            "name": self.name,
            "kind": kind,
            "context": context,
            "orders": list(self.orders),
            "expected_orders": list(self.expected_orders),
        }
        encoded = json.dumps(
            payload, default=json_default, allow_nan=False, sort_keys=True
        )
        if len(encoded.encode()) > 1_000_000:
            raise ValueError("Behavior case exceeds 1000000 bytes")
        return json.loads(encoded)


def normalize_behavior_cases(
    cases: Sequence[BehaviorCase], kind: str
) -> list[dict[str, Any]]:
    """Require a small, named set of representative cases of exactly the admitted kind."""
    if not 1 <= len(cases) <= 16:
        raise ValueError("Supply between 1 and 16 representative behavior cases")
    values = [case.to_dict() for case in cases]
    if any(case["kind"] != kind for case in values):
        raise ValueError("Behavior case kind differs from implementation kind")
    if len({case["name"] for case in values}) != len(values):
        raise ValueError("Behavior case names must be unique")
    return values


def check_behavior_cases(
    implementation: ImplementationVersion,
    parameters: Mapping[str, Any],
    cases: Sequence[BehaviorCase],
) -> tuple[dict[str, Any], list[str]]:
    """Run each case twice in fresh managed workers and retain actual, expected and input identities."""
    if implementation.runtime_requirements.get("execution_profile") != "linux_bwrap":
        raise ValueError("Representative admission requires linux_bwrap execution")
    values = normalize_behavior_cases(cases, implementation.implementation_kind)
    results: list[dict[str, Any]] = []
    blockers: list[str] = []
    for case, value in zip(cases, values, strict=True):
        result: dict[str, Any] = {
            "case_id": stable_research_id("behavior_case", value),
            "input": value,
            "status": "blocked",
            "actual": [],
            "blockers": [],
        }
        try:
            context = (strategy_context(value["context"]) if value["kind"] == "strategy"
                       else risk_context(value["context"]))
            for _ in range(2):
                if isinstance(context, StrategyContext):
                    args = {
                        "symbols": list(context.symbols),
                        "asset_class": context.asset_class,
                        "timeframe": context.timeframe,
                        "parameters": dict(parameters),
                        "sizing": {},
                    }
                else:
                    args = {"parameters": dict(parameters)}
                worker = ManagedProcess(implementation.to_dict(), args)
                try:
                    if isinstance(context, StrategyContext):
                        strategy = ManagedStrategyWorker(worker)
                        if strategy.required_lookback > context.lookback:
                            raise ValueError(
                                "Case lookback is smaller than the strategy requirement"
                            )
                        actual = validate_strategy_output(
                            strategy.evaluate(context),
                            context,
                            evaluation_scope=strategy.evaluation_scope,
                        ).to_dict()
                    else:
                        risk = ManagedRiskManager(
                            worker, implementation.implementation_version_id
                        )
                        approved, rejected = risk.evaluate(
                            value["orders"], context
                        )
                        actual = {
                            "approved": list(approved),
                            "rejected": list(rejected),
                        }
                    encoded = json.dumps(actual, default=json_default, allow_nan=False)
                    if len(encoded.encode()) > 1_000_000:
                        raise ValueError("Behavior output exceeds 1000000 bytes")
                    actual = json.loads(encoded)
                    orders = (
                        actual["orders"]
                        if isinstance(context, StrategyContext)
                        else actual["approved"]
                    )
                    result["actual"].append(actual)
                    if list(orders) != value["expected_orders"]:
                        result["blockers"].append(
                            "Actual orders differ from expected_orders; inspect retained actual and input evidence"
                        )
                finally:
                    worker.close()
            if result["actual"][0] != result["actual"][1]:
                result["blockers"].append(
                    "Fresh worker attempts produced different results"
                )
        except Exception as exc:
            result["blockers"].append(str(exc)[:4096])
        result["status"] = "passed" if not result["blockers"] else "blocked"
        blockers.extend(f"{case.name}: {reason}" for reason in result["blockers"])
        results.append(result)
    return {
        "status": "passed" if not blockers else "blocked",
        "behavior_cases": results,
    }, blockers


@observed("research.admission")
def submit_python_revision(
    *,
    name: str,
    version: str,
    implementation_kind: str,
    bundle: PythonSourceBundle,
    factory_name: str,
    behavior_cases: Sequence[BehaviorCase] | None = None,
    artifact_store: ResearchArtifactStore,
    parameter_schema: Mapping[str, Any] | None = None,
    fixture_parameters: Mapping[str, Any] | None = None,
    resource_bounds: Mapping[str, Any] | None = None,
    previous_implementation_ref: str | ArtifactReference | None = None,
    component_authority: Any = None,
    definition_ref: ArtifactReference | None = None,
    formal_report_ref: ArtifactReference | None = None,
    working_id: str | None = None,
    expected_revision: int | None = None,
    operation_key: str | None = None,
    authorization_receipt_id: str | None = None,
    timeout_seconds: int | None = None,
) -> ApplicationResult:
    """Retain and admit a researcher-written revision without a catalogue entry or host execution.

    Failed admission retains the exact source/environment and representative input
    evidence. Editing means submitting another immutable revision, optionally
    linked to a prior registered revision (including one that failed admission).
    Passed reports are ordinary implementation validation references consumed by
    strategy/risk specifications and Console's research lineage resolver.
    """
    from .services import register_implementation, validate_implementation

    command = "research_submit_python_revision"
    try:
        if implementation_kind in PURE_COMPONENT_KINDS:
            from .component_authoring import submit_component_revision
            if behavior_cases is not None or fixture_parameters is not None or parameter_schema is not None:
                raise ValueError("component authoring uses its exact retained definition and independent case set")
            if (definition_ref is None or formal_report_ref is None or working_id is None
                    or expected_revision is None or operation_key is None
                    or authorization_receipt_id is None or timeout_seconds is None):
                raise ValueError("component authoring requires exact evidence, authorization and a bounded attempt")
            if isinstance(previous_implementation_ref, str):
                raise ValueError("component predecessor must be an exact artifact reference")
            return submit_component_revision(
                name=name, version=version, implementation_kind=implementation_kind, bundle=bundle,
                factory_name=factory_name, artifact_store=artifact_store, authority=component_authority,
                definition_ref=definition_ref, formal_report_ref=formal_report_ref,
                working_id=working_id, expected_revision=expected_revision, operation_key=operation_key,
                authorization_receipt_id=authorization_receipt_id, timeout_seconds=timeout_seconds,
                resource_bounds=resource_bounds, previous_implementation_ref=previous_implementation_ref,
            )
        if implementation_kind not in {"strategy", "risk_manager"}:
            raise ValueError("Python authoring supports strategy, risk_manager or pure components")
        if any(item is not None for item in (component_authority, definition_ref, formal_report_ref, working_id,
                                             expected_revision, operation_key, authorization_receipt_id, timeout_seconds)):
            raise ValueError("component authority fields cannot be used for strategy/risk authoring")
        if behavior_cases is None:
            raise ValueError("strategy/risk authoring requires representative BehaviorCase values")
        normalize_behavior_cases(behavior_cases, implementation_kind)
        metadata = {}
        if previous_implementation_ref is not None and not isinstance(previous_implementation_ref, str):
            raise ValueError("strategy or risk predecessor must be an implementation ID or URI")
        if previous_implementation_ref:
            previous = ImplementationVersion.from_dict(
                load_artifact_ref(
                    artifact_store,
                    "implementation_version",
                    previous_implementation_ref,
                )
            )
            if (
                previous.implementation_kind != implementation_kind
                or previous.name != name
            ):
                raise ValueError(
                    "Previous revision must belong to the same named implementation kind"
                )
            metadata["previous_implementation_version_id"] = (
                previous.implementation_version_id
            )
        with phase("revision_registration"):
            registered = register_implementation(
                command=command,
                implementation_kind=implementation_kind,
                name=name,
                version=version,
                source_code=bundle.sources[bundle.entry_module],
                factory_name=factory_name,
                runtime_requirements={
                    "execution_profile": "linux_bwrap",
                    "python_bundle": bundle.to_dict(),
                },
                parameter_schema=parameter_schema,
                resource_bounds=resource_bounds,
                metadata=metadata,
                artifact_store=artifact_store,
            )
        if not registered.ok:
            return registered
        emit("research.revision_registered", "Immutable source revision registered",
             implementation_id=registered.data["implementation_version"]["implementation_version_id"],
             behavior_case_count=len(behavior_cases))
        with phase("behavior_admission"):
            admitted = validate_implementation(
                command=command,
                expected_kind=implementation_kind,
                implementation_version_id=registered.data["implementation_version"][
                    "implementation_version_id"
                ],
                fixture_parameters=fixture_parameters,
                behavior_cases=behavior_cases,
                artifact_store=artifact_store,
            )
        return ApplicationResult(
            ok=admitted.ok,
            operation=command,
            data={**registered.data, **admitted.data},
            artifacts={**registered.artifacts, **admitted.artifacts},
            warnings=admitted.warnings,
            errors=admitted.errors,
        )
    except (ValueError, KeyError, TypeError, ResearchArtifactStoreError) as exc:
        return error_result(
            command=command, code="python_revision_invalid", message=str(exc)
        )
