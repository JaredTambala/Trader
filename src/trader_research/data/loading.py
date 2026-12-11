"""Coordinate policy-gated inspection and loading of market data.

The service distinguishes read-only evidence gathering from provider-backed
loading, enforces the configured mutation policy before writes, and returns
structured blockers when the requested operation is unavailable or forbidden.
"""

from __future__ import annotations

from .diagnostics import observed
from trader.market_data.diagnostics import emit

from collections.abc import Mapping
from dataclasses import dataclass
from math import ceil
from typing import Any
from uuid import uuid4

from yaml import YAMLError

from trader.config import Config, build_config, load_yaml_config
from trader.event_store import EventStore, PostgresEventStore
from trader.market_data.ingestion.backfill import BackfillSpec, MarketDataBackfillRunner
from trader.market_data.ingestion.backfill_receipts import (
    StockBackfillBatch, StockBackfillIdentityConflict, StockBackfillReceipt, StockBackfillReceiptUnavailable,
    read_stock_backfill_receipt,
)
from trader.market_data.ingestion.sample import load_sample_market_data_csv
from trader.timeframes import parse_timeframe

from trader_research.foundation import (
    ApplicationResult,
    DATA_DOMAIN_OWNER,
    ResearchArtifactNotFound,
    ResearchArtifactStore,
    ResearchArtifactStoreError,
    build_artifact_record,
    error_result,
    json_payload_hash,
    stable_research_id,
    success_result,
)
from trader_research.foundation.artifacts import ResearchArtifactConflict, is_coverage_derived_load_evidence

from .catalog import _provider_context_from_request, _provider_error_result
from .domain import (
    DATA_ENSURE_LOADED,
    _ENSURE_MODES,
    DataEnsureLoadedPolicy,
    DataEnsureLoadedRequest,
    DataInventoryRequest,
    DataProviderResolutionError,
    DataQualityRequest,
)
from .inventory import _bar_query_from_fields, get_data_inventory
from .quality import data_summarize_quality


_DATA_LOAD_OPERATION_ARTIFACT_TYPE = "data_load_operation"
_DATA_LOAD_EVIDENCE_ARTIFACT_TYPE = "data_load_evidence"


@observed("research.data.load")
def data_ensure_loaded(
    event_store: EventStore,
    request: DataEnsureLoadedRequest,
    *,
    policy: DataEnsureLoadedPolicy | None = None,
    artifact_store: ResearchArtifactStore | None = None,
) -> ApplicationResult:
    """Inspect or explicitly load bounded market data for the Data Agent.

    Args:
        event_store: Event store used for inspection and allowed local writes.
        request: Bounded ensure-loaded request.
        policy: Runtime policy controlling local mutation.
        artifact_store: Canonical store used to journal mutating operations.

    Returns:
        Data Agent tool result containing load evidence or structured errors.
    """
    runtime_policy = policy or DataEnsureLoadedPolicy()
    try:
        provider_context = _provider_context_from_request(request)
        query = _bar_query_from_fields(
            symbols=request.symbols,
            asset_class=provider_context.legacy_asset_class,
            timeframe=request.timeframe,
            start=request.start,
            end=request.end,
            source=request.source,
        )
        mode = _normalize_ensure_mode(request.mode)
    except DataProviderResolutionError as exc:
        return _provider_error_result(
            command=DATA_ENSURE_LOADED,
            error=exc,
        )
    except ValueError as exc:
        return error_result(
            command=DATA_ENSURE_LOADED,
            code="validation_error",
            message=str(exc),
        )
    normalized_request = DataEnsureLoadedRequest(
        symbols=query.symbols,
        asset_class=query.asset_class,
        timeframe=query.timeframe,
        start=query.start,
        end=query.end,
        mode=mode,
        source=query.source,
        dry_run=request.dry_run,
        provider=provider_context.resolved_provider,
        instrument_type=provider_context.instrument_type,
        bar_type=provider_context.bar_type,
        configured_provider=provider_context.configured_provider,
        configured_asset_class=provider_context.legacy_asset_class,
        acquisition_plan_id=request.acquisition_plan_id,
        operation_id=request.operation_id,
        requested_by=request.requested_by,
        actor=request.actor,
    )

    emit("research.data.load.request", "Inspecting bounded data load request",
         mode=mode, dry_run=request.dry_run,
         symbol_count=len(request.symbols), window_start=query.start.isoformat(), window_end=query.end.isoformat())

    if mode == "sample" and not runtime_policy.allow_data_loading:
        return _ensure_error("data_loading_not_allowed", "Sample data loading is not allowed by policy.")
    if mode == "backfill" and not request.dry_run and not runtime_policy.allow_data_loading:
        return _ensure_error("data_loading_not_allowed", "Non-dry-run backfill is not allowed by policy.")

    mutating = mode == "sample" or (mode == "backfill" and not request.dry_run)
    if mutating:
        operation_error = _validate_load_operation_context(
            normalized_request,
            artifact_store,
        )
        if operation_error is not None:
            return operation_error
        assert artifact_store is not None
        replay = _read_prior_load(
            event_store,
            normalized_request,
            artifact_store,
            runtime_policy,
        )
        if replay is not None:
            if "data_load_evidence" in replay.artifacts:
                emit("research.data.load.reused", "Terminal load evidence reused without provider retry", reused=True)
            return replay

    inspection = _inspect_data(event_store, normalized_request)
    if inspection.get("error") is not None:
        return inspection["error"]

    configured = None
    batch = None
    if mode == "backfill" and not request.dry_run and runtime_policy.backfill_runner is None and runtime_policy.backfill_config_path:
        try:
            configured = _ConfiguredBackfill.load(normalized_request, runtime_policy)
        except (OSError, ValueError) as exc:
            return _ensure_error("backfill_failed", str(exc))
        if isinstance(event_store, PostgresEventStore):
            batch = _stock_batch(normalized_request, configured.config.market_data_stock_feed)

    if mutating:
        assert artifact_store is not None
        prepared = _prepare_load_operation(
            event_store,
            normalized_request,
            inspection=inspection,
            artifact_store=artifact_store,
            policy=runtime_policy,
            batch=batch,
        )
        if isinstance(prepared, ApplicationResult):
            return prepared

    try:
        if mode == "existing":
            return _ensure_existing(normalized_request, inspection)
        if mode == "sample":
            result = _ensure_sample(
                event_store,
                normalized_request,
                runtime_policy,
                inspection,
            )
        else:
            result = _ensure_backfill(
                event_store,
                normalized_request,
                runtime_policy,
                inspection,
                configured=configured,
                batch=batch,
            )
    except ValueError as exc:
        return _ensure_error("data_loading_failed", str(exc))
    if not mutating or (batch is not None and result.errors and result.errors[0]["code"] in {
        "data_load_reconciliation_required", "data_load_journal_conflict",
    }):
        return result
    assert artifact_store is not None
    return _persist_terminal_operation(
        normalized_request,
        result=result,
        artifact_store=artifact_store,
        batch=batch,
    )


def _normalize_ensure_mode(mode: str) -> str:
    """Normalize and validate an ensure-loaded mode.

    Args:
        mode: Requested mode.

    Returns:
        Normalized mode.

    Raises:
        ValueError: If the mode is unsupported.
    """
    normalized = str(mode).strip().lower()
    if normalized not in _ENSURE_MODES:
        raise ValueError(f"Unsupported data ensure mode: {mode}")
    return normalized


def _validate_load_operation_context(
    request: DataEnsureLoadedRequest,
    artifact_store: ResearchArtifactStore | None,
) -> ApplicationResult | None:
    """Validate canonical lineage required before a Data mutation."""
    missing = []
    if not str(request.operation_id or "").strip():
        missing.append("operation_id")
    if not str(request.requested_by or "").strip():
        missing.append("requested_by")
    if not str(request.actor or "").strip():
        missing.append("actor")
    if missing:
        return _ensure_error(
            "data_load_lineage_required",
            "Mutating Data loading requires " + ", ".join(missing) + ".",
        )
    if artifact_store is None:
        return _ensure_error(
            "data_load_journal_required",
            "Mutating Data loading requires a canonical operation journal.",
        )
    return None


def _read_prior_load(
    event_store: EventStore,
    request: DataEnsureLoadedRequest,
    artifact_store: ResearchArtifactStore,
    policy: DataEnsureLoadedPolicy,
) -> ApplicationResult | None:
    """Resolve an existing journal entry before inspecting data or dispatching a provider."""
    operation_id = str(request.operation_id)
    try:
        record = artifact_store.load_artifact_record(
            _DATA_LOAD_EVIDENCE_ARTIFACT_TYPE,
            operation_id,
        )
    except ResearchArtifactNotFound:
        try:
            prepared = artifact_store.load_artifact_record(_DATA_LOAD_OPERATION_ARTIFACT_TYPE, operation_id)
            _validate_load_receipt_identity(prepared.payload, request)
        except ResearchArtifactNotFound:
            return None
        except ResearchArtifactStoreError as exc:
            return _ensure_error("data_load_journal_failed", str(exc))
        except ValueError as exc:
            return _ensure_error("data_load_journal_conflict", str(exc))
        return _recover_prepared(event_store, request, policy, prepared.payload)
    except ResearchArtifactStoreError as exc:
        return _ensure_error("data_load_journal_failed", str(exc))
    payload = dict(record.payload)
    try:
        _validate_load_receipt_identity(payload, request)
        _match_stock_batch(payload, request, policy)
        result_payload = payload.get("result")
        if not isinstance(result_payload, Mapping):
            raise ValueError("terminal Data load evidence has no result")
        result = _application_result_from_payload(result_payload)
    except (ValueError, OSError) as exc:
        return _ensure_error("data_load_journal_conflict", str(exc))
    if is_coverage_derived_load_evidence(payload):
        return _unresolved_load(event_store, request)
    return _with_load_evidence(
        result,
        reference=record.reference().to_dict(),
        idempotent_replay=True,
    )


def _prepare_load_operation(
    event_store: EventStore,
    request: DataEnsureLoadedRequest,
    *,
    inspection: Mapping[str, Any],
    artifact_store: ResearchArtifactStore,
    policy: DataEnsureLoadedPolicy,
    batch: StockBackfillBatch | None,
) -> ApplicationResult | None:
    """Claim a new mutation, resolving an existing claim if another caller wins."""
    plan = _backfill_plan(request, policy) if request.mode == "backfill" else None
    payload = {
        **_load_receipt_identity(request),
        "status": "prepared",
        "backfill_plan": plan,
        "pre_load_manifest": inspection["manifest"],
        "pre_load_quality_report": inspection["quality_report"],
    }
    if batch is not None:
        payload["stock_backfill_batch"] = batch.to_dict()
    # Different contenders must conflict even when they observed the same bars.
    claim = build_artifact_record(
        artifact_type=_DATA_LOAD_OPERATION_ARTIFACT_TYPE,
        artifact_id=str(request.operation_id),
        domain_owner=DATA_DOMAIN_OWNER,
        producer_tool=DATA_ENSURE_LOADED,
        payload=payload,
        requested_by=request.requested_by,
        actor=request.actor,
        status="prepared",
        metadata={"mode": request.mode, "prepare_claim": uuid4().hex},
        source_hash=json_payload_hash(payload),
    )
    try:
        artifact_store.save_immutable_artifact(claim)
    except ResearchArtifactConflict:
        prior = _read_prior_load(event_store, request, artifact_store, policy)
        if prior is None:
            return _ensure_error("data_load_journal_failed", "The conflicting Data load claim could not be read.")
        return prior
    except ResearchArtifactStoreError as exc:
        return _ensure_error("data_load_journal_failed", str(exc))
    return None


def _unresolved_load(event_store: EventStore, request: DataEnsureLoadedRequest) -> ApplicationResult:
    """Report current inventory separately from the unknown operation effect."""
    data: dict[str, Any] = {"operation_id": request.operation_id}
    inspection = _inspect_data(event_store, request)
    if inspection.get("error") is None:
        data["dataset_manifest"] = inspection["manifest"]
        data["data_quality_report"] = inspection["quality_report"]
    return _ensure_error(
        "data_load_reconciliation_required",
        "This operation has no attributable terminal result. Its provider effect and cost "
        "are unknown. Reconcile the operation before another provider call.",
        data=data,
    )


def _persist_terminal_operation(
    request: DataEnsureLoadedRequest,
    *,
    result: ApplicationResult,
    artifact_store: ResearchArtifactStore,
    batch: StockBackfillBatch | None,
) -> ApplicationResult:
    """Persist one immutable terminal mutation result and attach its ref."""
    operation_id = str(request.operation_id)
    payload = {
        **_load_receipt_identity(request),
        "status": "accepted" if result.ok else "failed",
        "result": result.to_dict(),
    }
    if batch is not None:
        payload["stock_backfill_batch"] = batch.to_dict()
    try:
        record = artifact_store.save_artifact(
            artifact_type=_DATA_LOAD_EVIDENCE_ARTIFACT_TYPE,
            artifact_id=operation_id,
            domain_owner=DATA_DOMAIN_OWNER,
            producer_tool=DATA_ENSURE_LOADED,
            payload=payload,
            requested_by=request.requested_by,
            actor=request.actor,
            status=str(payload["status"]),
            metadata={"mode": request.mode},
        )
    except ResearchArtifactStoreError as exc:
        return _ensure_error(
            "data_load_evidence_persistence_failed",
            str(exc),
            data=result.data,
        )
    return _with_load_evidence(
        result,
        reference=record.reference().to_dict(),
        idempotent_replay=False,
    )


def _load_receipt_identity(request: DataEnsureLoadedRequest) -> dict[str, Any]:
    """Return immutable request lineage shared by prepared and terminal rows."""
    identity = {
        "symbols": list(request.symbols),
        "asset_class": request.asset_class,
        "timeframe": request.timeframe,
        "start": request.start.isoformat(),
        "end": request.end.isoformat(),
        "mode": request.mode,
        "source": request.source,
        "provider": request.provider,
        "instrument_type": request.instrument_type,
        "bar_type": request.bar_type,
        "acquisition_plan_id": request.acquisition_plan_id,
    }
    return {
        "operation_id": request.operation_id,
        "request_hash": json_payload_hash(identity),
        "request": identity,
        "requested_by": request.requested_by,
        "actor": request.actor,
    }


def _validate_load_receipt_identity(
    payload: Mapping[str, Any],
    request: DataEnsureLoadedRequest,
) -> None:
    """Reject operation-ID reuse for another Data mutation request."""
    expected = _load_receipt_identity(request)
    for key in ("operation_id", "request_hash", "requested_by", "actor"):
        if payload.get(key) != expected[key]:
            raise ValueError(
                f"Data load operation {key} does not match the current request"
            )


def _application_result_from_payload(
    payload: Mapping[str, Any],
) -> ApplicationResult:
    """Normalize a persisted application result into its strict value object."""
    data = payload.get("data")
    artifacts = payload.get("artifacts")
    warnings = payload.get("warnings")
    errors = payload.get("errors")
    if not isinstance(data, Mapping) or not isinstance(artifacts, Mapping):
        raise ValueError("persisted Data load result has invalid mappings")
    if not isinstance(warnings, list) or not isinstance(errors, list):
        raise ValueError("persisted Data load result has invalid issues")
    if not all(isinstance(item, Mapping) for item in errors):
        raise ValueError("persisted Data load errors must be objects")
    return ApplicationResult(
        ok=payload.get("ok") is True,
        operation=str(payload.get("operation") or ""),
        data=dict(data),
        artifacts=dict(artifacts),
        warnings=tuple(str(item) for item in warnings),
        errors=tuple(dict(item) for item in errors),
        schema_version=str(payload.get("schema_version") or "1"),
    )


def _with_load_evidence(
    result: ApplicationResult,
    *,
    reference: Mapping[str, Any],
    idempotent_replay: bool,
) -> ApplicationResult:
    """Attach canonical mutation evidence and an explicit replay flag."""
    data = dict(result.data)
    load_result = data.get("load_result")
    if isinstance(load_result, Mapping):
        data["load_result"] = {
            **dict(load_result),
            "idempotent_replay": idempotent_replay,
        }
    return ApplicationResult(
        ok=result.ok,
        operation=result.operation,
        data=data,
        artifacts={**dict(result.artifacts), "data_load_evidence": dict(reference)},
        warnings=result.warnings,
        errors=result.errors,
        schema_version=result.schema_version,
    )


def _inspect_data(event_store: EventStore, request: DataEnsureLoadedRequest) -> dict[str, Any]:
    """Inspect current inventory and quality for ensure-loaded workflows.

    Args:
        event_store: Event store to inspect.
        request: Ensure-loaded request.

    Returns:
        Mapping containing manifest, quality report, warnings, or an error result.
    """
    inventory_result = get_data_inventory(
        event_store,
        DataInventoryRequest(
            symbols=request.symbols,
            asset_class=request.asset_class,
            timeframe=request.timeframe,
            start=request.start,
            end=request.end,
            source=request.source,
            provider=request.provider,
            instrument_type=request.instrument_type,
            bar_type=request.bar_type,
            configured_provider=request.configured_provider,
            configured_asset_class=request.configured_asset_class,
        ),
    )
    if not inventory_result.ok:
        return {"error": _retarget_error(inventory_result)}

    quality_result = data_summarize_quality(
        event_store,
        DataQualityRequest(
            symbols=request.symbols,
            asset_class=request.asset_class,
            timeframe=request.timeframe,
            start=request.start,
            end=request.end,
            source=request.source,
            provider=request.provider,
            instrument_type=request.instrument_type,
            bar_type=request.bar_type,
            configured_provider=request.configured_provider,
            configured_asset_class=request.configured_asset_class,
        ),
    )
    if not quality_result.ok:
        return {"error": _retarget_error(quality_result)}

    inventory_data = inventory_result.to_dict()["data"]
    quality_data = quality_result.to_dict()["data"]
    return {
        "manifest": inventory_data["dataset_manifest"],
        "quality_report": quality_data["data_quality_report"],
        "warnings": [*inventory_result.warnings, *quality_result.warnings],
    }


def _ensure_existing(request: DataEnsureLoadedRequest, inspection: Mapping[str, Any]) -> ApplicationResult:
    """Build an ensure-loaded result for inspect-only existing mode.

    Args:
        request: Ensure-loaded request.
        inspection: Current data inspection payload.

    Returns:
        Successful or failed ensure-loaded result.
    """
    quality_report = dict(inspection["quality_report"])
    load_result = {
        "mode": "existing",
        "status": "already_loaded" if quality_report["complete"] else "data_missing",
        "rows_loaded": 0,
        "dry_run": True,
        "provider_context": _provider_context_from_request(request).to_dict(),
        "post_load_manifest": inspection["manifest"],
        "post_load_quality_report": quality_report,
    }
    if not quality_report["complete"]:
        return _ensure_error(
            "data_missing",
            "Requested data is incomplete in existing mode.",
            data={"load_result": load_result},
        )
    return success_result(
        command=DATA_ENSURE_LOADED,
        data={"load_result": load_result},
        warnings=tuple(inspection.get("warnings", ())),
    )


def _ensure_sample(
    event_store: EventStore,
    request: DataEnsureLoadedRequest,
    policy: DataEnsureLoadedPolicy,
    inspection: Mapping[str, Any],
) -> ApplicationResult:
    """Load the checked-in sample CSV and inspect post-load coverage.

    Args:
        event_store: Event store that receives sample rows.
        request: Ensure-loaded request.
        policy: Runtime loading policy.
        inspection: Pre-load inspection payload.

    Returns:
        Ensure-loaded result with sample-load evidence.
    """
    if not request.operation_id:
        return _ensure_error(
            "data_operation_id_required",
            "Mutating sample loading requires a trusted operation_id.",
        )
    rows_loaded = load_sample_market_data_csv(event_store, policy.sample_csv_path)
    emit("research.data.load.sample_returned", "Sample load returned; checking stored coverage")
    post_load = _inspect_data(event_store, request)
    if post_load.get("error") is not None:
        return post_load["error"]
    quality_report = dict(post_load["quality_report"])
    load_result = {
        "mode": "sample",
        "status": "loaded" if quality_report["complete"] else "loaded_incomplete",
        "rows_loaded": rows_loaded,
        "dry_run": False,
        "operation_id": request.operation_id,
        "provider_context": _provider_context_from_request(request).to_dict(),
        "sample_csv_path": str(policy.sample_csv_path),
        "pre_load_manifest": inspection["manifest"],
        "post_load_manifest": post_load["manifest"],
        "post_load_quality_report": quality_report,
    }
    if not quality_report["complete"]:
        return _ensure_error(
            "data_missing",
            "Sample data was loaded but the requested data is still incomplete.",
            data={"load_result": load_result},
        )
    return success_result(
        command=DATA_ENSURE_LOADED,
        data={"load_result": load_result},
        warnings=tuple(post_load.get("warnings", ())),
    )


def _ensure_backfill(
    event_store: EventStore,
    request: DataEnsureLoadedRequest,
    policy: DataEnsureLoadedPolicy,
    inspection: Mapping[str, Any],
    *,
    configured: _ConfiguredBackfill | None,
    batch: StockBackfillBatch | None,
) -> ApplicationResult:
    """Plan or run bounded backfill behavior.

    Args:
        event_store: Event store used for allowed local writes.
        request: Ensure-loaded request.
        policy: Runtime loading policy.
        inspection: Pre-backfill inspection payload.

    Returns:
        Ensure-loaded result with a dry-run plan or backfill run evidence.
    """
    plan = _backfill_plan(request, policy)
    if not request.dry_run and request.acquisition_plan_id != plan["plan_id"]:
        return _ensure_error(
            "acquisition_plan_mismatch",
            "Non-dry-run backfill requires the exact matching dry-run plan ID.",
            data={"load_result": {"mode": "backfill", "backfill_plan": plan}},
        )
    if not request.dry_run and not request.operation_id:
        return _ensure_error(
            "data_operation_id_required",
            "Non-dry-run backfill requires a trusted operation_id.",
            data={"load_result": {"mode": "backfill", "backfill_plan": plan}},
        )
    if request.dry_run:
        return success_result(
            command=DATA_ENSURE_LOADED,
            data={
                "load_result": {
                    "mode": "backfill",
                    "status": "planned",
                    "rows_loaded": 0,
                    "dry_run": True,
                    "provider_context": _provider_context_from_request(request).to_dict(),
                    "backfill_plan": plan,
                    "pre_load_manifest": inspection["manifest"],
                    "pre_load_quality_report": inspection["quality_report"],
                }
            },
            warnings=tuple(inspection.get("warnings", ())),
        )
    if policy.backfill_runner is None and policy.backfill_config_path is None:
        return _ensure_error(
            "backfill_runner_required",
            "Non-dry-run backfill requires an injected runner or bounded config path.",
            data={
                "load_result": {
                    "mode": "backfill",
                    "status": "not_run",
                    "provider_context": _provider_context_from_request(request).to_dict(),
                    "backfill_plan": plan,
                }
            },
        )
    emit("research.data.load.provider_started", "Executing bounded provider load")
    try:
        if policy.backfill_runner is not None:
            runner_result = dict(policy.backfill_runner(request, event_store))
        else:
            assert configured is not None
            runner_result = configured.run(event_store, request, policy, batch)
    except StockBackfillIdentityConflict as exc:
        return _ensure_error("data_load_journal_conflict", str(exc))
    except Exception as exc:
        if batch is not None:
            return _recover_local_commit(event_store, request, batch, plan)
        return _ensure_error(
            "backfill_failed",
            str(exc),
            data={
                "load_result": {
                    "mode": "backfill",
                    "status": "failed",
                    "provider_context": _provider_context_from_request(request).to_dict(),
                    "backfill_plan": plan,
                }
            },
        )
    emit("research.data.load.provider_returned", "Provider load returned; checking stored coverage")
    if batch is not None:
        return _recover_local_commit(
            event_store, request, batch, plan, pre_load_manifest=inspection["manifest"], runner_result=runner_result,
        )
    post_load = _inspect_data(event_store, request)
    if post_load.get("error") is not None:
        return post_load["error"]
    return success_result(
        command=DATA_ENSURE_LOADED,
        data={
            "load_result": {
                "mode": "backfill",
                "status": "ran",
                "rows_loaded": int(runner_result.get("rows_loaded", runner_result.get("rows_written", 0)) or 0),
                "dry_run": False,
                "operation_id": request.operation_id,
                "provider_context": _provider_context_from_request(request).to_dict(),
                "backfill_plan": plan,
                "runner_result": runner_result,
                "pre_load_manifest": inspection["manifest"],
                "post_load_manifest": post_load["manifest"],
                "post_load_quality_report": post_load["quality_report"],
            }
        },
        warnings=tuple(post_load.get("warnings", ())),
    )


def _backfill_plan(
    request: DataEnsureLoadedRequest,
    policy: DataEnsureLoadedPolicy,
) -> dict[str, Any]:
    """Build a deterministic costed acquisition plan for one exact request."""
    timeframe = parse_timeframe(request.timeframe)
    seconds_by_unit = {
        "Min": 60,
        "Hour": 3_600,
        "Day": 86_400,
        "Week": 604_800,
        "Month": 2_592_000,
    }
    unit = str(timeframe.unit.value)
    try:
        step_seconds = int(timeframe.amount) * seconds_by_unit[unit]
    except KeyError as exc:
        raise ValueError(
            f"Unsupported timeframe unit for acquisition estimate: {unit}"
        ) from exc
    duration_seconds = max(0.0, (request.end - request.start).total_seconds())
    bars_per_symbol = int(duration_seconds // step_seconds) + 1
    requests_per_symbol = max(
        1,
        ceil(bars_per_symbol / policy.backfill_request_bar_limit),
    )
    estimated_requests = requests_per_symbol * len(request.symbols)
    estimated_cost = round(
        estimated_requests * policy.backfill_cost_per_request,
        8,
    )
    request_identity = {
        "symbols": list(request.symbols),
        "asset_class": request.asset_class,
        "provider_context": _provider_context_from_request(request).to_dict(),
        "timeframe": request.timeframe,
        "start": request.start.isoformat(),
        "end": request.end.isoformat(),
        "source": request.source,
    }
    request_hash = json_payload_hash(request_identity)
    plan_identity = {
        "request_hash": request_hash,
        "estimated_requests": estimated_requests,
        "request_bar_limit": policy.backfill_request_bar_limit,
        "cost_per_request": policy.backfill_cost_per_request,
        "cost_currency": policy.loading_cost_currency,
    }
    return {
        "plan_id": stable_research_id("data_acquisition_plan", plan_identity),
        "request_hash": request_hash,
        **request_identity,
        "estimated_bars_per_symbol": bars_per_symbol,
        "estimated_network_calls": estimated_requests,
        "estimated_cost": estimated_cost,
        "cost_currency": policy.loading_cost_currency,
        "network_calls": 0 if request.dry_run else None,
        "writes": 0 if request.dry_run else None,
        "request_bar_limit": policy.backfill_request_bar_limit,
        "cost_per_request": policy.backfill_cost_per_request,
        "config_path": (
            str(policy.backfill_config_path)
            if policy.backfill_config_path
            else None
        ),
    }


@dataclass(frozen=True)
class _ConfiguredBackfill:
    """Resolved provider configuration shared by the journal and its actual writer."""

    config: Config
    spec: BackfillSpec
    notify_channel: str | None

    @classmethod
    def load(cls, request: DataEnsureLoadedRequest, policy: DataEnsureLoadedPolicy) -> _ConfiguredBackfill:
        """Resolve the provider config, time window and notification channel without starting a client."""
        assert policy.backfill_config_path is not None
        try:
            settings = load_yaml_config(policy.backfill_config_path)
            config = build_config(settings)
        except FileNotFoundError:
            raise FileNotFoundError("Configured stock backfill file is unavailable.") from None
        except (OSError, TypeError, ValueError, YAMLError):
            # Parser and scalar conversion errors can include a source line containing credentials.
            raise ValueError("Unable to read or validate the configured stock backfill file.") from None
        service = settings.get("trader_service") or {}
        if not isinstance(service, Mapping):
            raise ValueError("trader_service section must be a mapping")
        channel = service.get("notify_channel")
        spec = BackfillSpec(request.start, request.end, parse_timeframe(request.timeframe), limit=None)
        return cls(config, spec, str(channel) if channel else None)

    def run(
        self, store: EventStore, request: DataEnsureLoadedRequest, policy: DataEnsureLoadedPolicy,
        batch: StockBackfillBatch | None,
    ) -> dict[str, Any]:
        """Dispatch the configured writer and preserve its accepted-row count."""
        runner = MarketDataBackfillRunner(
            self.config, self.spec, symbols=request.symbols, asset_class=request.asset_class,
            event_store=store, notify_channel=self.notify_channel,
        )
        accepted = runner.run(batch=batch)
        return {
            "runner": "MarketDataBackfillRunner", "config_path": str(policy.backfill_config_path),
            "rows_written": accepted, "rows_loaded": accepted, "source": "alpaca",
        }


def _stock_batch(request: DataEnsureLoadedRequest, feed: str) -> StockBackfillBatch:
    """Bind the writer's effective stock feed and scope to the complete journal lineage."""
    return StockBackfillBatch.from_request(
        str(request.operation_id), json_payload_hash(_load_receipt_identity(request)), feed=feed,
        symbols=request.symbols, timeframe=str(parse_timeframe(request.timeframe)),
        start=request.start, end=request.end, limit=None,
    )


def _match_stock_batch(
    payload: Mapping[str, Any], request: DataEnsureLoadedRequest, policy: DataEnsureLoadedPolicy,
) -> StockBackfillBatch | None:
    """Read durable writer identity and check a currently supplied writer configuration."""
    stored = payload.get("stock_backfill_batch")
    if stored is None:
        return None
    if not isinstance(stored, Mapping) or not isinstance(stored.get("feed"), str):
        raise StockBackfillIdentityConflict("Stock backfill journal has no valid writer binding.")
    batch = _stock_batch(request, stored["feed"])
    if stored != batch.to_dict():
        raise StockBackfillIdentityConflict("Stock backfill journal binding does not match the request.")
    if policy.backfill_runner is None and policy.backfill_config_path is not None:
        try:
            configured = _ConfiguredBackfill.load(request, policy)
        except FileNotFoundError:
            return batch
        if _stock_batch(request, configured.config.market_data_stock_feed) != batch:
            raise StockBackfillIdentityConflict("Configured stock backfill feed or scope differs from the journal.")
    return batch


def _recover_prepared(
    event_store: EventStore, request: DataEnsureLoadedRequest, policy: DataEnsureLoadedPolicy,
    prepared: Mapping[str, Any],
) -> ApplicationResult:
    """Resolve local counts only from this prepared operation's PostgreSQL writer."""
    try:
        batch = _match_stock_batch(prepared, request, policy)
    except (ValueError, OSError) as exc:
        return _ensure_error("data_load_journal_conflict", str(exc))
    if batch is None:
        return _unresolved_load(event_store, request)
    return _recover_local_commit(
        event_store, request, batch, prepared["backfill_plan"], pre_load_manifest=prepared["pre_load_manifest"],
    )


def _recover_local_commit(
    event_store: EventStore, request: DataEnsureLoadedRequest, batch: StockBackfillBatch,
    plan: Mapping[str, Any], *, pre_load_manifest: Mapping[str, Any] | None = None,
    runner_result: Mapping[str, Any] | None = None,
) -> ApplicationResult:
    """Report an attributable local write, independently of inventory and provider spend."""
    receipt: StockBackfillReceipt | None = None
    if isinstance(event_store, PostgresEventStore):
        try:
            receipt = read_stock_backfill_receipt(event_store, batch)
        except StockBackfillIdentityConflict as exc:
            return _ensure_error("data_load_journal_conflict", str(exc))
        except StockBackfillReceiptUnavailable:
            pass
    if receipt is None:
        return _unresolved_load(event_store, request)
    load = {
        "mode": "backfill", "dry_run": False, "operation_id": request.operation_id,
        "status": "ran" if runner_result is not None else "recovered_local_commit",
        "rows_loaded": receipt.accepted, "rows_inserted": receipt.inserted, "local_commit_receipt": receipt.to_dict(), "provider_cost": None,
        "provider_context": _provider_context_from_request(request).to_dict(), "backfill_plan": plan,
    }
    if pre_load_manifest is not None:
        load["pre_load_manifest"] = dict(pre_load_manifest)
    if runner_result is not None:
        load["runner_result"] = dict(runner_result)
    inspection = _inspect_data(event_store, request)
    if inspection.get("error") is None:
        load["post_load_manifest"] = inspection["manifest"]
        load["post_load_quality_report"] = inspection["quality_report"]
    return success_result(command=DATA_ENSURE_LOADED, data={"load_result": load}, warnings=tuple(inspection.get("warnings", ())))


def _retarget_error(result: ApplicationResult) -> ApplicationResult:
    """Return an ensure-loaded error from another Data Agent result.

    Args:
        result: Failed result from inventory or quality inspection.

    Returns:
        Failed ensure-loaded result preserving the first error code/message.
    """
    first_error = dict(result.errors[0]) if result.errors else {}
    return error_result(
        command=DATA_ENSURE_LOADED,
        code=str(first_error.get("code", "error")),
        message=str(first_error.get("message", "Data inspection failed.")),
        data=result.data,
    )


def _ensure_error(code: str, message: str, *, data: Mapping[str, Any] | None = None) -> ApplicationResult:
    """Build a failed ensure-loaded result.

    Args:
        code: Stable machine-readable error code.
        message: Human-readable error message.
        data: Optional error context.

    Returns:
        Failed Data Agent ensure-loaded result.
    """
    return error_result(
        command=DATA_ENSURE_LOADED,
        code=code,
        message=message,
        data=data,
    )
