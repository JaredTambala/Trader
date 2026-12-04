"""Create canonical Data evidence for resumable research workflows.

A snapshot binds one inventory manifest to quality evidence computed for the
same normalized request scope. The service persists both artifacts with Data
ownership so later workflow steps can revalidate exact inputs instead of
repeating discovery.
"""

from __future__ import annotations

from .diagnostics import observed
from trader.market_data.diagnostics import emit

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any, Protocol

from trader.event_store import EventStore
from trader.market_data.equity.snapshots import EquitySnapshot
from trader.market_data.queries.domain import BarRecord
from trader.market_data.equity.sessions import ExchangeCalendar
from trader.market_data.equity.quality import EquityQualityPolicy

from trader_research.foundation import (
    ApplicationResult,
    DATA_DOMAIN_OWNER,
    ResearchArtifactStore,
    ResearchArtifactStoreError,
    ReplayDataIdentity,
    SCHEMA_VERSION,
    error_result,
    build_replay_data_identity as _build_replay_data_identity,
    stable_research_id,
    success_result,
    validate_replay_data_identity as _validate_replay_data_identity,
)

from .domain import (
    DataInventoryRequest,
    DataQualityRequest,
)
from .inventory import get_data_inventory
from .quality import data_summarize_quality


DATA_CREATE_RESEARCH_SNAPSHOT = "data_create_research_snapshot"
_DATASET_MANIFEST_ARTIFACT_TYPE = "dataset_manifest"
_DATA_QUALITY_REPORT_ARTIFACT_TYPE = "data_quality_report"


def build_replay_data_identity(*args: Any, **kwargs: Any) -> ReplayDataIdentity:
    """Build the Data-owned canonical identity for a qualified replay scope."""
    return _build_replay_data_identity(*args, **kwargs)


def validate_replay_data_identity(*args: Any, **kwargs: Any) -> ReplayDataIdentity:
    """Validate the Data-owned identity before a replay starts."""
    return _validate_replay_data_identity(*args, **kwargs)


class SnapshotRetention(Protocol):
    """Retention required when qualifying a frozen equity snapshot."""

    def save(self, snapshot: EquitySnapshot) -> str:
        """Retain or verify the exact snapshot and return its identity."""
        ...


@observed("research.data.snapshot")
def create_data_research_snapshot(
    *,
    event_store: EventStore | None,
    inventory_request: DataInventoryRequest,
    quality_request: DataQualityRequest,
    requested_by: str,
    actor: str,
    artifact_store: ResearchArtifactStore | None,
    retained_snapshot: EquitySnapshot | None = None,
    snapshot_store: SnapshotRetention | None = None,
    records: Sequence[BarRecord] | None = None,
    equity_calendar: ExchangeCalendar | None = None,
    equity_policy: EquityQualityPolicy | None = None,
    require_equity_source: bool = False,
) -> ApplicationResult:
    """Persist one exact inventory and quality pair as canonical Data evidence.

    The inventory and quality requests must describe the same normalized scope.
    The function runs both read-only services, verifies their dataset identity,
    and saves two content-derived artifacts whose identity and payload record
    ``requested_by`` and ``actor``. Neither artifact is written when an upstream
    service fails.

    An optional retained_snapshot must match the qualified observations exactly.
    Its source-aware identity is pinned into the manifest after retention in the
    explicitly supplied snapshot_store. Retention does not promote quality status.

    ``records`` supplies already-fetched exact observations to both services;
    the caller owns transaction isolation and resource bounds. An optional
    exchange calendar is retained with frozen source identity. ``equity_policy``
    requests real session/decision eligibility findings and makes exclusions
    incomplete; omitting it makes no study-specific eligibility claim.
    ``require_equity_source`` fails quality closed for equity ingestion rows
    lacking an explicit frozen source, without fabricating missing feed facts.

    Returns:
        A successful result containing both payloads and canonical references,
        or a structured failure for unavailable storage, mismatched evidence, or
        persistence errors. Upstream warnings are preserved.
    """
    if artifact_store is None:
        return error_result(
            command=DATA_CREATE_RESEARCH_SNAPSHOT,
            code="research_artifact_store_required",
            message="A ResearchArtifactStore is required.",
        )
    inventory = get_data_inventory(event_store, inventory_request, records=records)
    if not inventory.ok:
        return _upstream_error(inventory)
    quality = data_summarize_quality(event_store, quality_request, records=records)
    if not quality.ok:
        return _upstream_error(quality)
    manifest = dict(inventory.data["dataset_manifest"])
    report = dict(quality.data["data_quality_report"])
    try:
        requested_by = str(requested_by or "").strip()
        if not requested_by:
            raise ValueError("requested_by is required")
        actor = str(actor or "").strip()
        if not actor:
            raise ValueError("actor is required")
        _validate_matching_requests(inventory_request, quality_request)
        _validate_matching_snapshot(manifest, report)
        if require_equity_source and manifest.get("asset_class") == "stocks" and retained_snapshot is None:
            report["complete"] = False
            report["warnings"] = [*report.get("warnings", ()),
                                  "Equity source/feed/adjustment/calendar identity is unavailable; select a frozen capture."]
        if retained_snapshot is not None:
            if snapshot_store is None:
                raise ValueError("Retained equity inputs require a snapshot repository")
            manifest = bind_retained_equity_snapshot(manifest, retained_snapshot)
            snapshot_store.save(retained_snapshot)
            manifest["corporate_actions_status"] = "unqualified"
            manifest["corporate_action_policy"] = retained_snapshot.source.corporate_action_policy
            if equity_calendar is not None or str(inventory_request.timeframe) != "1Min":
                if equity_calendar is not None:
                    manifest["calendar"] = equity_calendar.to_dict()
                    manifest["calendar_id"] = equity_calendar.calendar_id
                from .equity_coverage import summarize_equity_session_coverage
                selected_rows = tuple(row for row in retained_snapshot.bars if row.symbol in inventory_request.symbols
                                      and inventory_request.start <= row.ts <= inventory_request.end)
                coverage = summarize_equity_session_coverage(
                    selected_rows, source=retained_snapshot.source, calendar=equity_calendar,
                    symbols=inventory_request.symbols, timeframe=inventory_request.timeframe,
                    start=inventory_request.start, end=inventory_request.end,
                )
                report["continuous_quality_report"] = dict(report)
                report["equity_session_coverage"] = coverage
                for field in ("complete", "warnings", "total_bars", "missing_bar_count", "missing_gap_count",
                              "expected_gap_count", "session_gap_count", "max_gap_seconds", "classification_counts",
                              "symbols_detail", "coverage_basis"):
                    report[field] = coverage[field]
                manifest["continuous_inventory_warnings"] = list(inventory.warnings)
                manifest["coverage_basis"] = coverage["coverage_basis"]
                manifest["complete"] = report["complete"]
            if equity_policy is not None:
                if equity_calendar is None:
                    raise ValueError("Equity eligibility requires an explicit exchange calendar")
                from .equity_quality import assessment_sessions, create_equity_observation_quality
                selected_rows = tuple(row for row in retained_snapshot.bars if row.symbol in inventory_request.symbols
                                      and inventory_request.start <= row.ts <= inventory_request.end)
                selected_source = replace(retained_snapshot.source, security_ids=tuple(
                    pair for pair in retained_snapshot.source.security_ids if pair[0] in inventory_request.symbols))
                eligibility = create_equity_observation_quality(
                    rows=selected_rows, source=selected_source,
                    calendar=equity_calendar, policy=equity_policy, artifact_store=artifact_store,
                )
                report["equity_observation_quality"] = eligibility["report"]
                report["equity_observation_quality_ref"] = eligibility["artifact_reference"]
                sessions = assessment_sessions(eligibility["report"])
                excluded = sum(not row["research_sample_eligible"] or not row["decision"]["new_trade_data_eligible"]
                               for row in sessions)
                if excluded:
                    report["complete"] = False
                    report["warnings"] = [*report.get("warnings", ()),
                                          f"Explicit equity policy excludes {excluded} symbol/session windows."]
        dataset_id = str(manifest["dataset_id"])
        manifest_id = stable_research_id(
            "dataset_manifest_snapshot",
            {
                "requested_by": requested_by,
                "actor": actor,
                "manifest": manifest,
            },
        )
        report_id = stable_research_id(
            "data_quality_snapshot",
            {
                "dataset_id": dataset_id,
                "requested_by": requested_by,
                "actor": actor,
                "manifest_artifact_id": manifest_id,
                "report": report,
            },
        )
        manifest_payload = {
            "artifact_type": _DATASET_MANIFEST_ARTIFACT_TYPE,
            "schema_version": SCHEMA_VERSION,
            **manifest,
            "snapshot_request_id": requested_by,
            "snapshot_actor": actor,
            "status": "captured",
        }
        quality_payload = {
            "artifact_type": _DATA_QUALITY_REPORT_ARTIFACT_TYPE,
            "schema_version": SCHEMA_VERSION,
            **report,
            "dataset_id": dataset_id,
            "report_id": report_id,
            "snapshot_request_id": requested_by,
            "snapshot_actor": actor,
            "status": "captured",
        }
        manifest_record = artifact_store.save_artifact(
            artifact_type=_DATASET_MANIFEST_ARTIFACT_TYPE,
            artifact_id=manifest_id,
            domain_owner=DATA_DOMAIN_OWNER,
            producer_tool=DATA_CREATE_RESEARCH_SNAPSHOT,
            payload=manifest_payload,
            status="captured",
            requested_by=requested_by,
            actor=actor,
            metadata={
                "symbols": list(manifest.get("symbols") or ()),
                "timeframe": manifest.get("timeframe"),
            },
        )
        quality_record = artifact_store.save_artifact(
            artifact_type=_DATA_QUALITY_REPORT_ARTIFACT_TYPE,
            artifact_id=report_id,
            domain_owner=DATA_DOMAIN_OWNER,
            producer_tool=DATA_CREATE_RESEARCH_SNAPSHOT,
            payload=quality_payload,
            status="captured",
            requested_by=requested_by,
            actor=actor,
            metadata={
                "dataset_id": dataset_id,
                "dataset_manifest_artifact_id": manifest_id,
                "complete": bool(report.get("complete")),
            },
        )
    except (KeyError, ValueError, ResearchArtifactStoreError) as exc:
        return error_result(
            command=DATA_CREATE_RESEARCH_SNAPSHOT,
            code="data_research_snapshot_failed",
            message=str(exc),
        )
    emit("research.data.snapshot.retained", "Dataset and quality evidence retained",
         dataset_id=manifest_id, report_id=report_id)
    return success_result(
        command=DATA_CREATE_RESEARCH_SNAPSHOT,
        data={
            "dataset_manifest": manifest_payload,
            "data_quality_report": quality_payload,
        },
        artifacts={
            "dataset_manifest": manifest_record.reference().to_dict(),
            "data_quality_report": quality_record.reference().to_dict(),
        },
        warnings=tuple(report.get("warnings", ())) if retained_snapshot is not None and equity_calendar is not None
                 else (*inventory.warnings, *quality.warnings),
    )


def bind_retained_equity_snapshot(
    manifest: Mapping[str, Any], snapshot: EquitySnapshot,
) -> dict[str, Any]:
    """Bind existing qualified observations to an exact retained equity capture.

    This does not create quality evidence or infer source facts from ingestion
    rows. The caller supplies source provenance and retains the resulting capture.
    """
    from datetime import datetime

    if manifest.get("asset_class") != "stocks":
        raise ValueError("Retained equity inputs require a stocks manifest")
    expected = manifest.get("replay_data_identity")
    if not isinstance(expected, Mapping):
        raise ValueError("Qualified replay identity is required to bind retained inputs")
    semantics = expected.get("source_semantics")
    if not isinstance(semantics, Mapping):
        raise ValueError("Qualified source semantics are required")
    window = manifest.get("time_range") or manifest.get("requested_window")
    if not isinstance(window, Mapping):
        raise ValueError("Qualified replay window is required")
    start = datetime.fromisoformat(str(window["start"]))
    end = datetime.fromisoformat(str(window["end"]))
    symbols = tuple(manifest["symbols"])
    snapshot.replay_bars(symbols=symbols, timeframe=str(manifest["timeframe"]), start=start, end=end)
    records = [row for row in snapshot.bars if row.symbol in symbols and start <= row.ts <= end]
    _validate_replay_data_identity(
        expected, records, provider=semantics.get("provider"),
        source_policy=semantics.get("source_policy"), asset_class="stocks",
        symbols=symbols, timeframe=str(manifest["timeframe"]),
        bar_type=str(semantics.get("bar_type") or "trade_bar"),
    )
    snapshot_id = snapshot.snapshot_id
    dataset_id = stable_research_id("retained_equity_dataset", {
        "snapshot_id": snapshot_id, "symbols": symbols,
        "timeframe": manifest["timeframe"], "start": start.isoformat(), "end": end.isoformat(),
    })
    return {**manifest, "dataset_id": dataset_id,
            "equity_snapshot_id": snapshot_id,
            "equity_snapshot_source": snapshot.source.to_dict()}


def _validate_matching_requests(
    inventory: DataInventoryRequest,
    quality: DataQualityRequest,
) -> None:
    fields = (
        "symbols",
        "asset_class",
        "timeframe",
        "start",
        "end",
        "source",
        "provider",
        "instrument_type",
        "bar_type",
    )
    for field in fields:
        if getattr(inventory, field) != getattr(quality, field):
            raise ValueError(
                f"inventory and quality requests differ for {field}"
            )


def _validate_matching_snapshot(
    manifest: dict[str, object],
    report: dict[str, object],
) -> None:
    for field in ("symbols", "asset_class", "timeframe"):
        if manifest.get(field) != report.get(field):
            raise ValueError(
                f"data quality report {field} does not match dataset manifest"
            )
    requested = _mapping(manifest.get("requested_window"))
    quality_window = _mapping(report.get("requested_window"))
    if requested.get("start") != quality_window.get("start"):
        raise ValueError(
            "data quality report start does not match dataset manifest"
        )
    if requested.get("end") != quality_window.get("end"):
        raise ValueError(
            "data quality report end does not match dataset manifest"
        )


def _upstream_error(result: ApplicationResult) -> ApplicationResult:
    error = result.errors[0] if result.errors else {}
    return error_result(
        command=DATA_CREATE_RESEARCH_SNAPSHOT,
        code=str(error.get("code") or "data_snapshot_upstream_failed"),
        message=str(error.get("message") or f"{result.operation} failed"),
        data=result.data,
    )


def _mapping(value: object) -> Mapping[str, object]:
    if isinstance(value, Mapping):
        return value
    return {}
