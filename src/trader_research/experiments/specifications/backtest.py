"""Create, validate, and load canonical backtest specifications.

Backtest specifications bind passed strategy and risk evidence to an exact Data
manifest, quality report, costs, initial state, and deterministic runtime policy.
Validation detects changed upstream artifacts before a run can execute.
"""

from __future__ import annotations

from trader_research.foundation import (
    ApplicationResult,
    PredictionDeploymentReader,
    PredictionMapperCatalog,
    success_result,
)
from trader_research.foundation.artifacts import SCHEMA_VERSION

from typing import Any, Mapping, Sequence

from trader_research.foundation.artifacts import (
    ResearchArtifactStore,
    ResearchArtifactStoreError,
)
from trader_research.foundation import json_payload_hash
from trader_research.foundation import stable_research_id
from trader_research.governance.artifacts import (
    DOMAIN_OWNER_BY_ARTIFACT_TYPE,
    BACKTEST_SPECIFICATION,
    BACKTEST_SPECIFICATION_VALIDATION_REPORT,
)

from .common import (
    artifact_snapshot,
    normalize_assumptions,
    normalize_positions,
    normalized_dataset_manifest,
    number,
    resolve_exactly_one,
    specification_error,
    validate_quality_report,
)
from trader_research.experiments.studies import validate_study_binding

from trader.portfolio.reservations import ReservationPolicy
from .account_policy import normalize_reservation_policy, retained_reservation_policy, validate_initial_policy_positions

from .risk import load_passed_risk_stack_specification
from .strategy import load_passed_strategy_specification


RESEARCH_CREATE_BACKTEST_SPECIFICATION = "research_create_backtest_specification"
RESEARCH_VALIDATE_BACKTEST_SPECIFICATION = "research_validate_backtest_specification"


def specification_identity(specification: Mapping[str, Any]) -> dict[str, Any]:
    """Select the single canonical content identity used by creation and all admission paths."""
    return {
        key: specification.get(key)
        for key in (
            "strategy_specification_id",
            "strategy_specification_validation_id",
            "risk_stack_specification_id",
            "risk_stack_specification_validation_id",
            "dataset",
            "data_quality",
            "assumptions",
            "reservation_policy",
            "initial_cash",
            "initial_positions",
            "benchmark",
            "deterministic_seed",
            "max_runs",
            "log_cycle_details",
            "runtime_limits",
            "parent_specification_ref",
            "selection_origin_ref",
            "variant_reason",
        )
    }


def create_backtest_specification(
    *,
    strategy_specification_validation_ref: str,
    dataset_manifest: Mapping[str, Any],
    data_quality_report: Mapping[str, Any],
    risk_stack_specification_validation_ref: str | None = None,
    assumptions: Mapping[str, Any] | None = None,
    reservation_policy: ReservationPolicy | Mapping[str, Any] | None = None,
    initial_cash: float = 100_000.0,
    initial_positions: Sequence[Mapping[str, Any]] | None = None,
    benchmark: Mapping[str, Any] | None = None,
    deterministic_seed: int = 0,
    max_runs: int | None = None,
    log_cycle_details: bool = False,
    runtime_limits: Mapping[str, Any] | None = None,
    parent_specification_ref: str | None = None,
    selection_origin_ref: str | None = None,
    variant_reason: str | None = None,
    prediction_deployment_reader: PredictionDeploymentReader | None = None,
    prediction_mapper_catalog: PredictionMapperCatalog | None = None,
    artifact_store: ResearchArtifactStore | None = None,
) -> ApplicationResult:
    """Bind passed behavior to exact Data, cost, and execution assumptions.

    The function resolves passed strategy and optional risk validations,
    normalizes the manifest and matching quality report, snapshots both Data
    inputs, validates portfolio state and runtime limits, and derives an immutable
    backtest specification ID. Reservation policy is retained explicitly; omission
    selects the labelled unconstrained research convention. Funded/credit limits
    reuse the core policy; conditional short financing is not supported here.
    It creates evidence but does not execute a run.

    Returns:
        A result containing the persisted specification and canonical reference,
        or a structured input, lineage, or persistence failure.
    """
    command = RESEARCH_CREATE_BACKTEST_SPECIFICATION
    if artifact_store is None:
        return specification_error(command, "research_artifact_store_required", "A ResearchArtifactStore is required.")
    try:
        strategy_specification, strategy_validation = load_passed_strategy_specification(
            artifact_store,
            strategy_specification_validation_ref,
            prediction_deployment_reader=prediction_deployment_reader,
            prediction_mapper_catalog=prediction_mapper_catalog,
        )
        risk_specification = None
        risk_validation = None
        if risk_stack_specification_validation_ref:
            risk_specification, risk_validation = load_passed_risk_stack_specification(
                artifact_store, risk_stack_specification_validation_ref
            )
        manifest = normalized_dataset_manifest(dataset_manifest)
        quality = validate_quality_report(data_quality_report, manifest)
        normalized_assumptions = normalize_assumptions(assumptions)
        account_policy = normalize_reservation_policy(reservation_policy)
        if "recorded_open_policy" in normalized_assumptions and not manifest.get("equity_snapshot_id"):
            raise ValueError("Recorded-open execution requires a retained timed equity snapshot")
        normalized_cash = number(initial_cash, "initial_cash")
        if normalized_cash < 0:
            raise ValueError("initial_cash must be non-negative")
        positions = normalize_positions(initial_positions)
        validate_initial_policy_positions(ReservationPolicy(**account_policy), positions)
        validate_study_binding(assumptions=normalized_assumptions, manifest=manifest,
            strategy_validation_ref=strategy_specification_validation_ref,
            risk_validation_ref=risk_stack_specification_validation_ref,
            initial_cash=normalized_cash, initial_positions=positions, artifact_store=artifact_store)
        if isinstance(deterministic_seed, bool) or not isinstance(deterministic_seed, int):
            raise ValueError("deterministic_seed must be an integer")
        if max_runs is not None and (isinstance(max_runs, bool) or not isinstance(max_runs, int) or max_runs <= 0):
            raise ValueError("max_runs must be a positive integer")
        identity = {
            "strategy_specification_id": strategy_specification["strategy_specification_id"],
            "strategy_specification_validation_id": strategy_validation["validation_id"],
            "risk_stack_specification_id": (
                risk_specification["risk_stack_specification_id"] if risk_specification else None
            ),
            "risk_stack_specification_validation_id": risk_validation["validation_id"] if risk_validation else None,
            "dataset": artifact_snapshot(manifest),
            "data_quality": artifact_snapshot(quality),
            "assumptions": normalized_assumptions,
            "reservation_policy": account_policy,
            "initial_cash": normalized_cash,
            "initial_positions": positions,
            "benchmark": dict(benchmark or {}),
            "deterministic_seed": deterministic_seed,
            "max_runs": max_runs,
            "log_cycle_details": bool(log_cycle_details),
            "runtime_limits": dict(runtime_limits or {}),
            "parent_specification_ref": parent_specification_ref,
            "selection_origin_ref": selection_origin_ref,
            "variant_reason": variant_reason,
        }
        specification_id = stable_research_id("backtest_specification", specification_identity(identity))
        payload = {
            "artifact_type": BACKTEST_SPECIFICATION,
            "schema_version": SCHEMA_VERSION,
            "backtest_specification_id": specification_id,
            **identity,
            "status": "created",
        }
        record = artifact_store.save_artifact(
            domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[BACKTEST_SPECIFICATION],
            producer_tool=RESEARCH_CREATE_BACKTEST_SPECIFICATION,
            artifact_type=BACKTEST_SPECIFICATION,
            artifact_id=specification_id,
            payload=payload,
            status="created",
            metadata={
                "dataset_id": manifest["dataset_id"],
                "strategy_specification_id": strategy_specification["strategy_specification_id"],
            },
        )
    except (ValueError, ResearchArtifactStoreError) as exc:
        return specification_error(command, "backtest_specification_creation_failed", str(exc))
    return success_result(
        command=command,
        data={"backtest_specification": payload},
        artifacts={"backtest_specification": record.reference().to_dict()},
    )


def validate_backtest_specification(
    *,
    backtest_specification_id: str | None = None,
    backtest_specification_uri: str | None = None,
    backtest_specification: Mapping[str, Any] | None = None,
    prediction_deployment_reader: PredictionDeploymentReader | None = None,
    prediction_mapper_catalog: PredictionMapperCatalog | None = None,
    artifact_store: ResearchArtifactStore | None = None,
) -> ApplicationResult:
    """Validate a backtest specification and all sealed dependencies.

    Exactly one inline, ID, or URI input is resolved. Strategy, optional risk,
    prediction, manifest, and quality evidence are reloaded or recomputed and
    compared with the embedded snapshots and content-derived specification ID.
    Both passed and blocked validation reports are persisted.

    Returns:
        A result containing the canonical validation report. ``ok`` is false
        when any blocker is present or the input cannot be resolved or stored.
    """
    command = RESEARCH_VALIDATE_BACKTEST_SPECIFICATION
    if artifact_store is None:
        return specification_error(command, "research_artifact_store_required", "A ResearchArtifactStore is required.")
    try:
        payload = resolve_exactly_one(
            artifact_store,
            BACKTEST_SPECIFICATION,
            artifact_id=backtest_specification_id,
            artifact_uri=backtest_specification_uri,
            inline=backtest_specification,
            label="backtest specification",
        )
        if payload.get("artifact_type") != BACKTEST_SPECIFICATION:
            raise ValueError(f"artifact_type must be {BACKTEST_SPECIFICATION}")
        blockers: list[str] = []
        retained_reservation_policy(payload)
        if stable_research_id("backtest_specification", specification_identity(payload)) != payload.get("backtest_specification_id"):
            blockers.append("backtest specification ID does not match its canonical content")
        load_passed_strategy_specification(
            artifact_store,
            str(payload.get("strategy_specification_validation_id") or ""),
            prediction_deployment_reader=prediction_deployment_reader,
            prediction_mapper_catalog=prediction_mapper_catalog,
        )
        risk_validation = payload.get("risk_stack_specification_validation_id")
        if risk_validation:
            load_passed_risk_stack_specification(artifact_store, str(risk_validation))
        for key in ("dataset", "data_quality"):
            snapshot = dict(payload.get(key) or {})
            embedded = dict(snapshot.get("payload") or {})
            if json_payload_hash(embedded) != snapshot.get("sha256"):
                blockers.append(f"backtest specification {key} snapshot hash drifted")
        manifest = normalized_dataset_manifest(dict(payload["dataset"]["payload"]))
        validate_quality_report(dict(payload["data_quality"]["payload"]), manifest)
        assumptions = normalize_assumptions(dict(payload.get("assumptions") or {}))
        validate_study_binding(assumptions=assumptions, manifest=manifest,
            strategy_validation_ref=payload["strategy_specification_validation_id"],
            risk_validation_ref=payload.get("risk_stack_specification_validation_id"),
            initial_cash=payload["initial_cash"], initial_positions=payload["initial_positions"], artifact_store=artifact_store)
        if "recorded_open_policy" in assumptions and not manifest.get("equity_snapshot_id"):
            raise ValueError("Recorded-open execution requires a retained timed equity snapshot")
    except (ValueError, KeyError, ResearchArtifactStoreError) as exc:
        return specification_error(command, "backtest_specification_resolution_failed", str(exc))
    identity = {
        "backtest_specification_id": payload["backtest_specification_id"],
        "dataset_hash": payload["dataset"]["sha256"],
        "quality_hash": payload["data_quality"]["sha256"],
        "blockers": blockers,
    }
    report = {
        "artifact_type": BACKTEST_SPECIFICATION_VALIDATION_REPORT,
        "schema_version": SCHEMA_VERSION,
        "validation_id": stable_research_id("backtest_specification_validation", identity),
        **identity,
        "status": "passed" if not blockers else "blocked",
        "valid": not blockers,
        "warnings": [],
    }
    try:
        record = artifact_store.save_artifact(
            domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[BACKTEST_SPECIFICATION_VALIDATION_REPORT],
            producer_tool=RESEARCH_VALIDATE_BACKTEST_SPECIFICATION,
            artifact_type=BACKTEST_SPECIFICATION_VALIDATION_REPORT,
            artifact_id=report["validation_id"],
            payload=report,
            status=report["status"],
            metadata={"backtest_specification_id": payload["backtest_specification_id"]},
        )
    except ResearchArtifactStoreError as exc:
        return specification_error(command, "backtest_specification_validation_persistence_failed", str(exc))
    if blockers:
        return ApplicationResult(
            ok=False,
            operation=command,
            data={"backtest_specification_validation_report": report},
            artifacts={"backtest_specification_validation_report": record.reference().to_dict()},
            errors=({"code": "backtest_specification_validation_failed", "message": blockers[0]},),
        )
    return success_result(
        command=command,
        data={"backtest_specification_validation_report": report},
        artifacts={"backtest_specification_validation_report": record.reference().to_dict()},
    )


def load_passed_backtest_specification(
    store: ResearchArtifactStore,
    validation_ref: str,
    *,
    prediction_deployment_reader: PredictionDeploymentReader | None = None,
    prediction_mapper_catalog: PredictionMapperCatalog | None = None,
) -> tuple[Mapping[str, Any], Mapping[str, Any]]:
    """Load and revalidate a passed backtest specification pair.

    The report must be passed, valid, and blocker-free; its content-derived ID
    must match the requested specification. The specification is then validated
    again against current canonical strategy, risk, Data, and prediction evidence.

    Returns:
        The exact specification and its passed validation payload.

    Raises:
        ValueError: If status, identity, content, or upstream lineage has drifted.
        ResearchArtifactStoreError: If a required artifact cannot be loaded.
    """
    validation_id = str(validation_ref).rstrip("/").rsplit("/", 1)[-1]
    report = store.load_artifact(BACKTEST_SPECIFICATION_VALIDATION_REPORT, validation_id)
    if report.get("status") != "passed" or report.get("valid") is not True or report.get("blockers"):
        raise ValueError("backtest specification validation must be passed, valid, and blocker-free")
    specification = store.load_artifact(
        BACKTEST_SPECIFICATION, str(report.get("backtest_specification_id") or "")
    )
    specification_id = str(specification.get("backtest_specification_id") or "")
    retained_reservation_policy(specification)
    identity = specification_identity(specification)
    if stable_research_id("backtest_specification", identity) != specification_id:
        raise ValueError("backtest specification ID does not match its canonical content")
    if specification["dataset"]["sha256"] != report.get("dataset_hash"):
        raise ValueError("backtest specification dataset hash does not match validation")
    if specification["data_quality"]["sha256"] != report.get("quality_hash"):
        raise ValueError("backtest specification quality hash does not match validation")
    for key in ("dataset", "data_quality"):
        snapshot = dict(specification.get(key) or {})
        if json_payload_hash(dict(snapshot.get("payload") or {})) != snapshot.get("sha256"):
            raise ValueError(f"backtest specification {key} snapshot drifted after validation")
    if stable_research_id(
        "backtest_specification_validation",
        {
            "backtest_specification_id": specification_id,
            "dataset_hash": report.get("dataset_hash"),
            "quality_hash": report.get("quality_hash"),
            "blockers": report.get("blockers") or [],
        },
    ) != report.get("validation_id"):
        raise ValueError("backtest specification validation ID does not match its evidence")
    strategy, _ = load_passed_strategy_specification(
        store,
        str(specification.get("strategy_specification_validation_id") or ""),
        prediction_deployment_reader=prediction_deployment_reader,
        prediction_mapper_catalog=prediction_mapper_catalog,
    )
    if strategy.get("strategy_specification_id") != specification.get("strategy_specification_id"):
        raise ValueError("backtest strategy specification drifted after validation")
    risk_validation = specification.get("risk_stack_specification_validation_id")
    if risk_validation:
        risk, _ = load_passed_risk_stack_specification(store, str(risk_validation))
        if risk.get("risk_stack_specification_id") != specification.get("risk_stack_specification_id"):
            raise ValueError("backtest risk-stack specification drifted after validation")
    validate_study_binding(assumptions=specification["assumptions"], manifest=specification["dataset"]["payload"],
        strategy_validation_ref=specification["strategy_specification_validation_id"],
        risk_validation_ref=specification.get("risk_stack_specification_validation_id"),
        initial_cash=specification["initial_cash"], initial_positions=specification["initial_positions"], artifact_store=store)
    return specification, report
