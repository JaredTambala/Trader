"""Execute canonical backtest specifications and expose persisted results.

Execution revalidates passed strategy, risk, Data, and optional prediction
evidence before constructing runtime objects. Successful runs and comparisons
are stored as Experiments-owned artifacts; invalid lineage or unavailable
runtime dependencies fail before producing accepted evidence.
"""

from __future__ import annotations

from trader_research.experiments.diagnostics import observed, phase, emit, current_logger

from trader_research.foundation import (
    ApplicationResult,
    PredictionDeploymentReader,
    PredictionMapperCatalog,
    error_result,
    json_payload_hash,
    ReplayDataIdentityMismatch,
    success_result,
    validate_replay_data_identity,
)
from trader_research.foundation.artifacts import ArtifactReference, SCHEMA_VERSION

from collections.abc import Callable, Iterable
from dataclasses import asdict
from datetime import datetime
from typing import Any, Mapping, Sequence

from trader.backtest import BacktestResult, BacktestSpec, build_backtest_assumptions
from trader.backtest.completion import BacktestCompletion, require_backtest_completion
from trader.backtest.invocation import BacktestExecutionInterrupted, ResolvedBacktest, execute_resolved_backtest
from trader.backtest.export_payloads import _build_equity_curve_csv_rows, _build_trade_csv_rows, serialize_backtest_result
from trader.config import Config
from trader.event_store import EventStore
from trader.market_data.queries.stored import BarQuery, fetch_all_bars
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader.market_data.equity.snapshots import EquitySnapshot
from trader.predictions import PredictionRuntimeResolver
from trader.portfolio import Position
from trader.risk import RiskContext, RiskManager
from trader_standard.risk import NoOpRiskManager
from trader_research.foundation.artifacts import (
    ResearchArtifactNotFound,
    ResearchArtifactRecord,
    ResearchArtifactStore,
    ResearchArtifactStoreError,
    load_artifact_ref,
)
from trader_research.foundation import stable_research_id
from trader_research.governance.artifacts import (
    BACKTEST_RUN,
    COMPARISON_REPORT,
    DOMAIN_OWNER_BY_ARTIFACT_TYPE,
    IMPLEMENTATION_VERSION,
)
from trader_research.experiments.implementations import close_runtime_instance, ImplementationVersion, instantiate_risk_manager, instantiate_strategy
from trader_research.experiments.specifications import (
    load_passed_backtest_specification,
    load_passed_risk_stack_specification,
    load_passed_strategy_specification,
)
from trader_research.experiments.specifications.common import parse_datetime, recorded_open_policy
from trader_research.experiments.specifications.account_policy import retained_reservation_policy


RESEARCH_RUN_BACKTEST_SPECIFICATION = "research_run_backtest_specification"
RESEARCH_GET_BACKTEST_RESULTS = "research_get_backtest_results"
RESEARCH_COMPARE_BACKTEST_RESULTS = "research_compare_backtest_results"


class RecordedRiskManager(RiskManager):
    """Attribute one implementation while retaining research's bounded telemetry."""

    def __init__(self, manager, implementation_id, index, decisions, *, attribution_id=None):
        self.manager, self.implementation_id = manager, implementation_id
        self.index, self.decisions = index, decisions
        self.attribution_id = attribution_id or implementation_id

    def history_requirements(self):
        """Expose the child's declared bounded history."""
        return self.manager.history_requirements()

    def risk_descriptor(self):
        """Preserve child type/parameters with its admitted implementation identity."""
        return {**self.manager.risk_descriptor(), "manager_id": self.attribution_id}

    def validate(self, orders, context):
        """Return approved outcomes from the same recorded evaluation."""
        return self.evaluate(orders, context)[0]

    def evaluate(self, orders, context):
        """Record each individual manager rather than hiding it behind a pipeline."""
        orders = tuple(orders)
        approved, rejected = self.manager.evaluate(orders, context)
        approved, rejected = tuple(approved), tuple(rejected)
        self.decisions.append({"manager_index": self.index, "implementation_version_id": self.implementation_id,
            "manager_class": self.manager.__class__.__name__, "run_id": context.run_id,
            "cycle_id": context.cycle_id, "decision_ts": context.decision_ts.isoformat(),
            "input_count": len(orders), "approved_count": len(approved), "rejected_count": len(rejected),
            "rejected_orders": [_order_evidence(order) for order in rejected]})
        return approved, rejected


class RecordingRiskPipeline(RiskManager):
    """Research-only ordered risk pipeline with bounded decision evidence."""

    def __init__(self, managers: Sequence[tuple[str, RiskManager]]) -> None:
        self._managers = tuple(managers)
        self._decisions: list[dict[str, Any]] = []
        components: list[RiskManager] = []
        for identity, manager in self._managers:
            leaves = manager.components()
            for position, leaf in enumerate(leaves):
                attribution = identity if len(leaves) == 1 else f"{identity}:component:{position}"
                components.append(RecordedRiskManager(leaf, identity, len(components), self._decisions,
                                                      attribution_id=attribution))
        self._components = tuple(components)

    def components(self) -> tuple[RiskManager, ...]:
        """Expose leaves to the host's ordered validation and durable evidence boundary."""
        return self._components

    def close(self) -> None:
        """Release managed child workers while retaining the host decision evidence."""
        for _, manager in self._managers:
            close_runtime_instance(manager)

    def history_requirements(self):
        """Retain the complete union of child manager terminal-history declarations."""
        return tuple(requirement for _, manager in self._managers for requirement in manager.history_requirements())

    @property
    def decisions(self) -> tuple[Mapping[str, Any], ...]:
        """Return recorded decisions in execution order."""
        return tuple(self._decisions)

    def validate(self, orders: Iterable[Mapping[str, object]], context: RiskContext) -> Sequence[Mapping[str, object]]:
        """Return orders that survive the complete pipeline."""
        approved, _ = self.evaluate(orders, context)
        return approved

    def evaluate(
        self,
        orders: Iterable[Mapping[str, object]],
        context: RiskContext,
    ) -> tuple[Sequence[Mapping[str, object]], Sequence[Mapping[str, object]]]:
        """Evaluate ordered managers and retain bounded rejection telemetry.

        Each manager receives only orders approved by its predecessors. Decisions
        record implementation identity, counts, run/cycle context, and normalized
        rejected orders; evaluation stops once no orders remain.

        Returns:
            Final approved orders and all rejections in manager execution order.
        """
        approved: Sequence[Mapping[str, object]] = tuple(orders)
        rejected_all: list[Mapping[str, object]] = []
        for manager in self.components():
            next_approved, rejected = manager.evaluate(approved, context.for_history(manager.history_requirements()))
            approved = tuple(next_approved)
            rejected_all.extend(rejected)
            if not approved:
                break
        return approved, tuple(rejected_all)


@observed("research.execution")
def run_backtest_specification(
    *,
    event_store: EventStore,
    config: Config,
    backtest_specification_validation_ref: str,
    artifact_store: ResearchArtifactStore | None,
    prediction_deployment_reader: PredictionDeploymentReader | None = None,
    prediction_mapper_catalog: PredictionMapperCatalog | None = None,
    prediction_runtime_resolver: PredictionRuntimeResolver | None = None,
    run_id: str | None = None,
    progress_callback: Callable[[int, int, datetime | None], None] | None = None,
    snapshot_store: PostgresEquitySnapshotStore | None = None,
) -> ApplicationResult:
    """Execute a passed backtest specification and persist its complete result.

    The service reloads and revalidates all strategy, risk, Data, and prediction
    lineage before constructing runtime objects. Run identity is deterministic;
    an existing complete run with matching provenance is returned idempotently,
    while drifted persisted evidence fails closed. New executions store summary,
    trades, equity, positions, risk decisions, and provenance in one canonical
    backtest artifact.

    Args:
        run_id: Optional stable identity supplied by the admitted durable worker.
            The persisted specification lineage is checked before identity reuse.
        progress_callback: Optional synchronous lease/progress callback invoked
            by the core runner; a callback failure makes execution uncertain.
        snapshot_store: Retained equity input repository, required when the
            dataset manifest pins an equity snapshot. Missing retention fails closed.

    Returns:
        A result containing the canonical run and summary. ``ok`` is false when
        validation, runtime construction, replay, or persistence is blocked. An
        admitted durable worker may supply its stable run identity and lease
        progress callback; retained specification provenance is still revalidated.
    """
    command = RESEARCH_RUN_BACKTEST_SPECIFICATION
    if artifact_store is None:
        return _error(command, "research_artifact_store_required", "A ResearchArtifactStore is required.")
    strategy = None
    risk_manager = None
    try:
        with phase("specification_resolution"):
            specification, validation = load_passed_backtest_specification(
                artifact_store,
                backtest_specification_validation_ref,
                prediction_deployment_reader=prediction_deployment_reader,
                prediction_mapper_catalog=prediction_mapper_catalog,
            )
            strategy_specification, _ = load_passed_strategy_specification(
                artifact_store,
                str(specification["strategy_specification_validation_id"]),
                prediction_deployment_reader=prediction_deployment_reader,
                prediction_mapper_catalog=prediction_mapper_catalog,
            )
            strategy_implementation = ImplementationVersion.from_dict(
                load_artifact_ref(
                    artifact_store,
                    IMPLEMENTATION_VERSION,
                    str(strategy_specification["implementation_version_id"]),
                )
            )
        dataset = dict(specification["dataset"]["payload"])
        with phase("snapshot_resolution"):
            retained_snapshot = None
            if dataset.get("equity_snapshot_id") is not None:
                if snapshot_store is None:
                    raise ValueError("Retained equity snapshot repository is required")
                retained_snapshot = snapshot_store.load(str(dataset["equity_snapshot_id"]))
            replay_identity, replay_validation = _validate_replay_data_identity(
                event_store,
                dataset,
                retained_snapshot=retained_snapshot,
            )
        emit("research.inputs_resolved", "Pinned research inputs resolved",
             specification_id=specification["backtest_specification_id"],
             implementation_id=strategy_implementation.implementation_version_id,
             snapshot_id=dataset.get("equity_snapshot_id"), symbol_count=len(dataset["symbols"]))
        binding_evidence = list(strategy_specification.get("prediction_bindings") or [])
        if binding_evidence and prediction_runtime_resolver is None:
            raise ValueError("prediction runtime resolver is required for model-backed backtests")
        runtime_bindings = (
            tuple(
                prediction_runtime_resolver.resolve(
                    binding=binding,
                    symbols=list(dataset["symbols"]),
                    asset_class=str(dataset["asset_class"]),
                    timeframe=str(dataset["timeframe"]),
                )
                for binding in binding_evidence
            )
            if prediction_runtime_resolver is not None
            else ()
        )
        risk_components, risk_lineage = _load_risk_components(artifact_store, specification)
        positions = [
            Position(symbol=str(row["symbol"]), qty=float(row["qty"]), avg_price=row.get("avg_price"))
            for row in specification.get("initial_positions", [])
        ]
        run_id = run_id or stable_research_id(
            "backtest_run",
            {
                "backtest_specification_id": specification["backtest_specification_id"],
                "backtest_specification_validation_id": validation["validation_id"],
                "strategy_source_hash": strategy_implementation.source_hash,
                "risk_source_hashes": [item["source_hash"] for item in risk_lineage],
                "prediction_binding_digest": (
                    f"sha256:{json_payload_hash({'bindings': binding_evidence})}"
                    if binding_evidence
                    else None
                ),
            },
        )
        persisted = _load_persisted_backtest_run(
            artifact_store,
            run_id=run_id,
            specification=specification,
            validation=validation,
            strategy_specification=strategy_specification,
            strategy_implementation=strategy_implementation,
            risk_lineage=risk_lineage,
        )
        if persisted is not None:
            if persisted.payload["status"] == "passed":
                require_backtest_completion(event_store, run_id, BacktestCompletion.from_dict(
                    persisted.payload["bundle"]["result"].get("completion")))
            emit("research.run_reused", "Matching retained run reused",
                 artifact_uri=persisted.reference().to_dict()["uri"], run_id=run_id)
            return _backtest_application_result(
                command=command,
                payload=persisted.payload,
                artifact_reference=persisted.reference().to_dict(),
            )
        connect = getattr(event_store, "connection", None)
        if not callable(connect):
            raise ValueError("Backtest execution requires a store with a readable run history")
        existing = connect().execute(
            "SELECT status FROM runs WHERE run_id=%s", [run_id]
        ).fetchone()
        if existing is not None:
            raise BacktestExecutionInterrupted(
                f"Run {run_id} already has {existing[0]} execution evidence without a complete result; "
                "inspect retained partial evidence and explicitly choose a new run_id to retry"
            )
        with phase("runtime_construction"):
            strategy = instantiate_strategy(
                strategy_implementation,
                symbols=list(dataset["symbols"]),
                asset_class=str(dataset["asset_class"]),
                timeframe=str(dataset["timeframe"]),
                parameters=dict(strategy_specification.get("parameters") or {}),
                sizing=dict(strategy_specification.get("sizing") or {}),
                prediction_bindings=runtime_bindings if binding_evidence else None,
            )
            risk_manager = _build_risk_pipeline(risk_components)
        window = dataset["time_range"]
        request = ResolvedBacktest(
            spec=BacktestSpec(
                start=parse_datetime(window["start"], "dataset.start"),
                end=parse_datetime(window["end"], "dataset.end"),
                timeframe=str(dataset["timeframe"]),
                max_runs=specification.get("max_runs"),
            ),
            strategy=strategy,
            risk_manager=risk_manager,
            symbols=tuple(dataset["symbols"]),
            asset_class=str(dataset["asset_class"]),
            initial_positions=tuple(positions),
            initial_cash=float(specification["initial_cash"]),
            config_snapshot=_config_snapshot(config),
            assumptions=build_backtest_assumptions(dict(specification.get("assumptions") or {})),
            run_id=run_id,
            started_at=parse_datetime(window["start"], "dataset.start"),
            data_snapshot=retained_snapshot,
            execution_policy=recorded_open_policy(specification.get("assumptions") or {}),
            reservation_policy=retained_reservation_policy(specification),
        )
        with phase("replay", run_id=run_id):
            backtest_result = execute_resolved_backtest(
                request, config=config, event_store=event_store,
                log_cycle_details=bool(specification.get("log_cycle_details")),
                progress_callback=progress_callback, runtime_logger=current_logger(),
            )
            if backtest_result.total_runs > 0 and backtest_result.failed_runs == 0:
                require_backtest_completion(event_store, run_id, backtest_result.completion)
    except BacktestExecutionInterrupted as exc:
        return _error(command, "backtest_specification_execution_ambiguous", str(exc))
    except ReplayDataIdentityMismatch as exc:
        return _error(command, f"replay_data_identity_{exc.code}", str(exc))
    except (ValueError, KeyError, ResearchArtifactStoreError, RuntimeError) as exc:
        code = "backtest_specification_execution_failed"
        return _error(command, code, str(exc))
    except Exception as exc:
        code = "backtest_specification_execution_failed"
        return _error(command, code, f"backtest failed: {exc}")
    finally:
        close_runtime_instance(strategy)
        if isinstance(risk_manager, RecordingRiskPipeline):
            risk_manager.close()
        else:
            close_runtime_instance(risk_manager)

    status = (
        "passed"
        if backtest_result.total_runs > 0 and backtest_result.failed_runs == 0
        else "blocked"
    )
    summary = _result_summary(backtest_result)
    symbol_metrics = _symbol_metrics(backtest_result)
    exposure_summary = _exposure_summary(backtest_result, symbol_metrics)
    risk_decisions = _risk_decisions(risk_manager)
    risk_limit_breaches = _risk_breaches(risk_decisions)
    risk_measure_summary = {
        "available_telemetry": _available_risk_telemetry(
            backtest_result, symbol_metrics
        ),
        "missing_required_telemetry": [],
        "var": None,
        "cvar": None,
    }
    backtest_kind = "portfolio" if risk_lineage else "baseline"
    payload = {
        "artifact_type": BACKTEST_RUN,
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "backtest_kind": backtest_kind,
        "status": status,
        "backtest_specification_id": specification["backtest_specification_id"],
        "backtest_specification_validation_id": validation["validation_id"],
        "strategy_specification_id": strategy_specification["strategy_specification_id"],
        "strategy_implementation_version_id": strategy_implementation.implementation_version_id,
        "risk_stack_specification_id": specification.get("risk_stack_specification_id"),
        "risk_lineage": risk_lineage,
        "prediction_bindings": binding_evidence,
        "dataset_id": dataset["dataset_id"],
        "dataset_hash": specification["dataset"]["sha256"],
        "quality_hash": specification["data_quality"]["sha256"],
        "replay_data_identity": replay_identity,
        "replay_data_identity_validation": replay_validation,
        "selection_origin_ref": specification.get("selection_origin_ref"),
        "parent_specification_ref": specification.get("parent_specification_ref"),
        "variant_reason": specification.get("variant_reason"),
        "summary": summary,
        "warnings": list(backtest_result.warnings),
        "blockers": [] if status == "passed" else ["backtest did not complete all replay cycles"],
        "bundle": {
            "result": serialize_backtest_result(backtest_result),
            "metrics": summary,
            "equity_curve": _build_equity_curve_csv_rows(backtest_result),
            "trades": _build_trade_csv_rows(backtest_result.trades),
            "positions": [asdict(position) for position in backtest_result.positions],
            "symbol_metrics": symbol_metrics,
            "exposure_summary": exposure_summary,
            "risk_decisions": risk_decisions,
            "risk_limit_breaches": risk_limit_breaches,
            "risk_measure_summary": risk_measure_summary,
            "provenance": {
                "backtest_specification": specification,
                "backtest_specification_validation": validation,
                "strategy_source_hash": strategy_implementation.source_hash,
                "risk_lineage": risk_lineage,
                "prediction_bindings": binding_evidence,
                "replay_data_identity": replay_identity,
                "replay_data_identity_validation": replay_validation,
            },
        },
    }
    try:
        with phase("persistence", run_id=run_id):
            record = artifact_store.save_artifact(
                domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[BACKTEST_RUN],
                producer_tool=command,
                artifact_type=BACKTEST_RUN,
                artifact_id=run_id,
                payload=payload,
                status=status,
                metadata={
                    "backtest_kind": backtest_kind,
                    "dataset_id": dataset["dataset_id"],
                    "backtest_specification_id": specification["backtest_specification_id"],
                },
            )
    except ResearchArtifactStoreError as exc:
        return _error(command, "backtest_run_persistence_failed", str(exc))
    emit("research.run_persisted", "Canonical run result persisted",
         artifact_uri=record.reference().to_dict()["uri"], status=status, run_id=run_id)
    return _backtest_application_result(
        command=command,
        payload=record.payload,
        artifact_reference=record.reference().to_dict(),
    )


def _validate_replay_data_identity(
    event_store: EventStore,
    dataset: Mapping[str, Any],
    *,
    retained_snapshot: EquitySnapshot | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Re-read qualified bars and return the execution receipt identity pair."""
    raw_expected = dataset.get("replay_data_identity")
    if raw_expected is None:
        if dataset.get("equity_snapshot_id") is not None:
            raise ValueError("Retained equity inputs require qualified replay identity")
        return None, None
    if not isinstance(raw_expected, Mapping):
        raise ReplayDataIdentityMismatch("identity_malformed", "qualified replay identity is not an object")
    raw_semantics = raw_expected.get("source_semantics")
    if not isinstance(raw_semantics, Mapping):
        raise ReplayDataIdentityMismatch("identity_missing_source_semantics", "qualified replay identity has no source semantics")
    window = dataset.get("time_range") or dataset.get("requested_window")
    if not isinstance(window, Mapping):
        raise ReplayDataIdentityMismatch("identity_scope_mismatch", "qualified replay identity has no replay window")
    if retained_snapshot is not None:
        if retained_snapshot.snapshot_id != dataset.get("equity_snapshot_id"):
            raise ValueError("Retained equity snapshot does not match the dataset manifest")
        if retained_snapshot.source.to_dict() != dataset.get("equity_snapshot_source"):
            raise ValueError("Retained equity source does not match the dataset manifest")
        start = parse_datetime(window.get("start"), "dataset.start")
        end = parse_datetime(window.get("end"), "dataset.end")
        retained_snapshot.replay_bars(symbols=dataset["symbols"], timeframe=dataset["timeframe"],
                                      start=start, end=end)
        records = tuple(row for row in retained_snapshot.bars
                        if row.symbol in dataset["symbols"] and start <= row.ts <= end)
    elif dataset.get("equity_snapshot_id") is not None:
        raise ValueError("Retained equity snapshot is required; mutable data cannot substitute")
    else:
        records = fetch_all_bars(
            event_store,
            BarQuery(
                symbols=tuple(str(symbol) for symbol in dataset.get("symbols", ())),
                asset_class=str(dataset.get("asset_class") or ""),
                timeframe=str(dataset.get("timeframe") or ""),
                start=parse_datetime(window.get("start"), "dataset.start"),
                end=parse_datetime(window.get("end"), "dataset.end"),
            ),
        )
    actual = validate_replay_data_identity(
        raw_expected,
        records,
        provider=(str(raw_semantics.get("provider")) if raw_semantics.get("provider") is not None else None),
        source_policy=str(raw_semantics.get("source_policy") or "observed"),
        asset_class=str(dataset.get("asset_class") or ""),
        symbols=tuple(str(symbol) for symbol in dataset.get("symbols", ())),
        timeframe=str(dataset.get("timeframe") or ""),
        bar_type=str(raw_semantics.get("bar_type") or "trade_bar"),
    )
    expected_digest = str(raw_expected.get("content_digest") or "")
    return (
        dict(raw_expected),
        {
            "status": "passed",
            "algorithm": actual.algorithm,
            "qualified_content_digest": expected_digest,
            "observed_content_digest": actual.content_digest,
            "qualified_row_count": raw_expected.get("row_count"),
            "observed_row_count": actual.row_count,
            "observed_source_semantics": actual.source_semantics.to_dict(),
            "validated_at": actual.inspected_at.isoformat(),
        },
    )


def _load_persisted_backtest_run(
    store: ResearchArtifactStore,
    *,
    run_id: str,
    specification: Mapping[str, Any],
    validation: Mapping[str, Any],
    strategy_specification: Mapping[str, Any],
    strategy_implementation: ImplementationVersion,
    risk_lineage: Sequence[Mapping[str, Any]],
) -> ResearchArtifactRecord | None:
    """Return a complete canonical run or fail closed when persisted evidence drifted."""
    try:
        record = store.load_artifact_record(BACKTEST_RUN, run_id)
    except ResearchArtifactNotFound:
        return None

    payload = record.payload
    expected = {
        "artifact_type": BACKTEST_RUN,
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "backtest_kind": "portfolio" if risk_lineage else "baseline",
        "backtest_specification_id": specification["backtest_specification_id"],
        "backtest_specification_validation_id": validation["validation_id"],
        "strategy_specification_id": strategy_specification["strategy_specification_id"],
        "strategy_implementation_version_id": strategy_implementation.implementation_version_id,
        "risk_stack_specification_id": specification.get("risk_stack_specification_id"),
        "risk_lineage": list(risk_lineage),
        "prediction_bindings": list(strategy_specification.get("prediction_bindings") or []),
        "dataset_id": specification["dataset"]["payload"]["dataset_id"],
        "dataset_hash": specification["dataset"]["sha256"],
        "quality_hash": specification["data_quality"]["sha256"],
        "replay_data_identity": specification["dataset"]["payload"].get("replay_data_identity"),
        "selection_origin_ref": specification.get("selection_origin_ref"),
        "parent_specification_ref": specification.get("parent_specification_ref"),
        "variant_reason": specification.get("variant_reason"),
    }
    if record.artifact_type != BACKTEST_RUN or record.artifact_id != run_id:
        raise ValueError("persisted backtest run record identity drifted")
    if record.domain_owner != DOMAIN_OWNER_BY_ARTIFACT_TYPE[BACKTEST_RUN]:
        raise ValueError("persisted backtest run domain authority drifted")
    if record.producer_tool != RESEARCH_RUN_BACKTEST_SPECIFICATION:
        raise ValueError("persisted backtest run producer tool drifted")
    for key, value in expected.items():
        if payload.get(key) != value:
            raise ValueError(f"persisted backtest run {key} drifted")

    status = str(payload.get("status") or "")
    blockers = payload.get("blockers")
    warnings = payload.get("warnings")
    if status not in {"passed", "blocked"} or record.status != status:
        raise ValueError("persisted backtest run status drifted")
    if not isinstance(blockers, list) or not isinstance(warnings, list):
        raise ValueError("persisted backtest run warnings or blockers are malformed")
    if (status == "passed" and blockers) or (status == "blocked" and not blockers):
        raise ValueError("persisted backtest run blockers do not match its status")

    summary = payload.get("summary")
    bundle = payload.get("bundle")
    if not isinstance(summary, Mapping) or summary.get("run_id") != run_id:
        raise ValueError("persisted backtest run summary identity drifted")
    if not isinstance(bundle, Mapping):
        raise ValueError("persisted backtest run bundle is malformed")
    required_bundle_fields = {
        "result",
        "metrics",
        "equity_curve",
        "trades",
        "positions",
        "symbol_metrics",
        "exposure_summary",
        "risk_decisions",
        "risk_limit_breaches",
        "risk_measure_summary",
        "provenance",
    }
    if not required_bundle_fields.issubset(bundle):
        raise ValueError("persisted backtest run bundle is incomplete")
    result = bundle.get("result")
    if not isinstance(result, Mapping) or result.get("run_id") != run_id:
        raise ValueError("persisted backtest result identity drifted")
    if bundle.get("metrics") != summary:
        raise ValueError("persisted backtest metrics drifted from its summary")
    provenance = bundle.get("provenance")
    expected_provenance: dict[str, Any] = {
        "backtest_specification": specification,
        "backtest_specification_validation": validation,
        "strategy_source_hash": strategy_implementation.source_hash,
        "risk_lineage": list(risk_lineage),
        "prediction_bindings": list(strategy_specification.get("prediction_bindings") or []),
    }
    if specification["dataset"]["payload"].get("replay_data_identity") is not None:
        receipt = payload.get("replay_data_identity_validation")
        if not isinstance(receipt, Mapping) or receipt.get("status") != "passed":
            raise ValueError("persisted backtest replay identity receipt is missing or blocked")
        expected_receipt = bundle.get("provenance", {}).get("replay_data_identity_validation")
        if receipt != expected_receipt:
            raise ValueError("persisted backtest replay identity receipt drifted")
        expected_provenance["replay_data_identity"] = payload.get("replay_data_identity")
        expected_provenance["replay_data_identity_validation"] = receipt
    if not isinstance(provenance, Mapping) or dict(provenance) != expected_provenance:
        raise ValueError("persisted backtest run provenance drifted")
    return record


def _backtest_application_result(
    *,
    command: str,
    payload: Mapping[str, Any],
    artifact_reference: Mapping[str, Any],
) -> ApplicationResult:
    """Build the same service result for newly executed and recovered runs."""
    warnings = tuple(str(item) for item in payload.get("warnings", []))
    application_result = success_result(
        command=command,
        data={"backtest_run": payload, "summary": payload.get("summary") or {}},
        artifacts={"backtest_run": artifact_reference},
        warnings=warnings,
    )
    if payload.get("status") == "passed":
        return application_result
    blockers = list(payload.get("blockers") or [])
    return ApplicationResult(
        ok=False,
        operation=application_result.operation,
        data=application_result.data,
        artifacts=application_result.artifacts,
        warnings=application_result.warnings,
        errors=(
            {
                "code": "backtest_run_blocked",
                "message": str(blockers[0] if blockers else "backtest run is blocked"),
            },
        ),
    )


def _require_saved_completion(payload: Mapping[str, Any]) -> None:
    if payload.get("status") == "passed":
        result = (payload.get("bundle") or {}).get("result") or {}
        completion = result.get("completion")
        if not isinstance(completion, Mapping):
            raise ValueError("Canonical result is missing its completion receipt")
        receipt = BacktestCompletion.from_dict(completion)
        if receipt.run_id != payload.get("run_id") or result.get("run_id") != receipt.run_id:
            raise ValueError("Canonical result completion identity mismatch")


@observed("research.reopen")
def get_backtest_results(
    *,
    run_id: str | None = None,
    backtest_run_uri: str | None = None,
    artifact_store: ResearchArtifactStore | None,
) -> ApplicationResult:
    """Read one canonical backtest run by ID or canonical URI.

    Exactly one reference form is required. The read returns the stored summary
    and complete result bundle without re-executing the backtest or consulting a
    provider.

    Returns:
        A successful result with the run payload, summary, bundle, and canonical
        reference, or a structured lookup/reference failure.
    """
    command = RESEARCH_GET_BACKTEST_RESULTS
    if artifact_store is None:
        return _error(command, "research_artifact_store_required", "A ResearchArtifactStore is required.")
    if bool(run_id) == bool(backtest_run_uri):
        return _error(command, "backtest_run_ref_required", "Exactly one run_id or backtest_run_uri is required.")
    try:
        payload = load_artifact_ref(artifact_store, BACKTEST_RUN, str(backtest_run_uri or run_id or ""))
        _require_saved_completion(payload)
    except (ValueError, ResearchArtifactStoreError) as exc:
        return _error(command, "backtest_result_lookup_failed", str(exc))
    return success_result(
        command=command,
        data={"backtest_run": payload, "summary": payload.get("summary") or {}, "bundle": payload.get("bundle") or {}},
        artifacts={
            "backtest_run": ArtifactReference(
                artifact_type=BACKTEST_RUN,
                uri=f"research://postgres/{BACKTEST_RUN}/{payload['run_id']}",
                metadata={"run_id": payload["run_id"], "status": payload.get("status")},
            ).to_dict()
        },
        warnings=tuple(str(item) for item in payload.get("warnings", [])),
    )


def compare_backtest_results(
    *,
    backtest_run_refs: Sequence[str],
    ranking_metric: str = "sharpe",
    sort_order: str = "descending",
    artifact_store: ResearchArtifactStore | None,
) -> ApplicationResult:
    """Rank canonical backtest runs by one numeric summary metric.

    Between two and fifty runs are loaded from the artifact store, checked for
    the requested metric, and ordered deterministically with run ID as the tie
    breaker. The comparison is content-addressed and persisted as an
    Experiments-owned report; it does not rerun or alter any backtest.

    Returns:
        A result containing the persisted ranking report, or a structured
        failure for invalid bounds, missing metrics, bad references, or storage
        errors.
    """
    command = RESEARCH_COMPARE_BACKTEST_RESULTS
    if artifact_store is None:
        return _error(command, "research_artifact_store_required", "A ResearchArtifactStore is required.")
    try:
        if not 2 <= len(backtest_run_refs) <= 50:
            raise ValueError("backtest_run_refs must contain between 2 and 50 refs")
        if sort_order not in {"ascending", "descending"}:
            raise ValueError("sort_order must be ascending or descending")
        runs = [load_artifact_ref(artifact_store, BACKTEST_RUN, ref) for ref in backtest_run_refs]
        rows = []
        for run in runs:
            _require_saved_completion(run)
            value = (run.get("summary") or {}).get(ranking_metric)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"run {run.get('run_id')} lacks numeric metric {ranking_metric}")
            rows.append({"run_id": run["run_id"], "status": run.get("status"), "value": float(value)})
        rows.sort(key=lambda row: (row["value"], row["run_id"]), reverse=sort_order == "descending")
        ranked = [{**row, "rank": index + 1} for index, row in enumerate(rows)]
        report_id = stable_research_id(
            "backtest_comparison", {"run_ids": sorted(row["run_id"] for row in rows), "metric": ranking_metric, "order": sort_order}
        )
        payload = {
            "artifact_type": COMPARISON_REPORT,
            "schema_version": SCHEMA_VERSION,
            "comparison_id": report_id,
            "status": "passed",
            "ranking_metric": ranking_metric,
            "sort_order": sort_order,
            "ranked_runs": ranked,
        }
        record = artifact_store.save_artifact(
            domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[COMPARISON_REPORT],
            producer_tool=command,
            artifact_type=COMPARISON_REPORT,
            artifact_id=report_id,
            payload=payload,
            status="passed",
        )
    except (ValueError, ResearchArtifactStoreError) as exc:
        return _error(command, "backtest_comparison_failed", str(exc))
    return success_result(
        command=command,
        data={"comparison_report": payload},
        artifacts={"comparison_report": record.reference().to_dict()},
    )


def _load_risk_components(
    store: ResearchArtifactStore,
    specification: Mapping[str, Any],
) -> tuple[list[tuple[ImplementationVersion, dict[str, Any]]], list[dict[str, Any]]]:
    validation_id = specification.get("risk_stack_specification_validation_id")
    if not validation_id:
        return [], []
    risk_specification, _ = load_passed_risk_stack_specification(store, str(validation_id))
    components = []
    lineage = []
    for row in risk_specification.get("risk_managers", []):
        implementation = ImplementationVersion.from_dict(
            load_artifact_ref(store, IMPLEMENTATION_VERSION, str(row["implementation_version_id"]))
        )
        parameters = dict(row.get("parameters") or {})
        components.append((implementation, parameters))
        lineage.append({"order": row["order"], "implementation_version_id": implementation.implementation_version_id,
            "implementation_validation_id": row["implementation_validation_id"],
            "source_hash": implementation.source_hash, "parameters": parameters})
    return components, lineage


def _build_risk_pipeline(components: Sequence[tuple[ImplementationVersion, dict[str, Any]]]) -> RiskManager:
    if not components:
        return NoOpRiskManager()
    managers: list[tuple[str, RiskManager]] = []
    try:
        for implementation, parameters in components:
            managers.append((implementation.implementation_version_id,
                             instantiate_risk_manager(implementation, parameters=parameters)))
    except Exception:
        for _, manager in managers:
            close_runtime_instance(manager)
        raise
    return RecordingRiskPipeline(managers)


def _result_summary(result: BacktestResult) -> dict[str, Any]:
    return {
        "run_id": result.run_id,
        "total_runs": result.total_runs,
        "failed_runs": result.failed_runs,
        "total_return": result.strategy_performance.total_return,
        "sharpe": result.strategy_performance.sharpe,
        "max_drawdown": result.strategy_performance.max_drawdown,
        "turnover": result.strategy_performance.turnover,
        "fees": result.total_fees,
        "slippage": result.total_slippage,
        "alpha": result.alpha,
        "beta": result.beta,
        "warnings_count": len(result.warnings),
        "trade_count": len(result.trades),
    }


def _symbol_metrics(result: BacktestResult) -> dict[str, Any]:
    rows: dict[str, dict[str, Any]] = {symbol: _empty_symbol_metrics() for symbol in result.symbols}
    for trade in result.trades:
        row = rows.setdefault(trade.symbol, _empty_symbol_metrics())
        qty = abs(float(trade.fill_qty or 0.0))
        notional = abs(float(trade.notional or 0.0))
        row["trade_count"] += 1
        row["gross_notional"] += notional
        row["fees"] += float(trade.fee_amount or 0.0)
        row["slippage"] += float(trade.slippage_amount or 0.0)
        row["realized_pnl"] += float(trade.realized_pnl or 0.0)
        side = str(trade.side).lower()
        if side == "buy":
            row["buy_qty"] += qty
        elif side == "sell":
            row["sell_qty"] += qty
    end_equity = result.strategy_performance.end_equity
    for position in result.positions:
        row = rows.setdefault(position.symbol, _empty_symbol_metrics())
        market_value = position.market_value
        row.update(
            {
                "final_qty": position.qty,
                "final_notional": market_value,
                "final_weight": market_value / end_equity if market_value is not None and end_equity else None,
            }
        )
    return {symbol: rows[symbol] for symbol in sorted(rows)}


def _empty_symbol_metrics() -> dict[str, Any]:
    return {
        "trade_count": 0,
        "buy_qty": 0.0,
        "sell_qty": 0.0,
        "gross_notional": 0.0,
        "fees": 0.0,
        "slippage": 0.0,
        "realized_pnl": 0.0,
        "final_qty": 0.0,
        "final_notional": None,
        "final_weight": None,
    }


def _exposure_summary(result: BacktestResult, symbol_metrics: Mapping[str, Any]) -> dict[str, Any]:
    weights = [abs(float(row["final_weight"])) for row in symbol_metrics.values() if row.get("final_weight") is not None]
    performance = result.strategy_performance
    return {
        "position_count": result.position_count,
        "long_positions": result.long_positions,
        "short_positions": result.short_positions,
        "final_net_notional": result.net_notional,
        "final_gross_notional": result.gross_notional,
        "avg_net_exposure": performance.avg_net_exposure,
        "avg_gross_exposure": performance.avg_gross_exposure,
        "avg_invested_pct": performance.avg_invested_pct,
        "final_concentration": max(weights) if weights else None,
    }


def _risk_decisions(manager: RiskManager) -> dict[str, Any]:
    decisions = manager.decisions if isinstance(manager, RecordingRiskPipeline) else ()
    return {
        "decision_count": len(decisions),
        "rejected_order_count": sum(int(item.get("rejected_count") or 0) for item in decisions),
        "decisions": list(decisions),
    }


def _risk_breaches(summary: Mapping[str, Any]) -> dict[str, Any]:
    breaches = [
        {
            "source": "risk_manager_rejection",
            "implementation_version_id": decision.get("implementation_version_id"),
            "run_id": decision.get("run_id"),
            "cycle_id": decision.get("cycle_id"),
            "decision_ts": decision.get("decision_ts"),
            **dict(order),
        }
        for decision in summary.get("decisions", [])
        for order in decision.get("rejected_orders", [])
    ]
    return {"breach_count": len(breaches), "breaches": breaches}


def _available_risk_telemetry(result: BacktestResult, symbol_metrics: Mapping[str, Any]) -> list[str]:
    names = {"portfolio_value", "gross_exposure", "per_symbol_exposure"}
    if result.equity_curve:
        names.add("equity_curve")
    if len(result.equity_curve) > 1:
        names.add("portfolio_returns")
    if result.strategy_performance.max_drawdown is not None:
        names.add("drawdown")
    if not symbol_metrics:
        names.discard("per_symbol_exposure")
    return sorted(names)


def _order_evidence(order: Mapping[str, object]) -> dict[str, Any]:
    return {
        key: order.get(key)
        for key in ("client_order_id", "symbol", "side", "qty", "order_type", "rejection_reason")
        if order.get(key) is not None
    }


def _config_snapshot(config: Config) -> dict[str, Any]:
    payload = asdict(config)
    for key in ("alpaca_api_key", "alpaca_secret_key", "pg_dsn", "pg_password"):
        payload.pop(key, None)
    return payload


def _error(command: str, code: str, message: str) -> ApplicationResult:
    return error_result(
        command=command,
        code=code,
        message=message,
    )
