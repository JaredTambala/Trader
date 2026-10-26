"""Concrete adapter from frozen Console definitions to ``BacktestRunner``.

This module is intentionally separate from API startup. A local worker
composition can inject a configured core ``Config`` here; the HTTP process does
not load runtime configuration, construct brokers, or execute producer code.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal, cast

from psycopg.conninfo import conninfo_to_dict, make_conninfo

from trader.backtest import BacktestResult, BacktestSpec, build_backtest_assumptions
from trader.backtest.invocation import BacktestExecutionInterrupted, ResolvedBacktest, execute_resolved_backtest
from trader.backtest.persistence import persist_backtest_result
from trader.config import Config
from trader.event_store import build_event_store
from trader.market_data.diagnostics import data_logging
from trader.portfolio import Position
from trader.strategies import StrategyHost as Strategy
from trader_standard.catalogue import Catalogue, maintained_catalogue

from .execution_progress import thread_progress_sink
from .diagnostics import current_logger
from .contracts import BacktestDefinition
from .named_experiment_contracts import NamedExperiment
from .equity_snapshot_replay import load_qualified_equity_snapshot
from .worker import AmbiguousExecutionError, ExecutionOutcome, ProgressSink

if TYPE_CHECKING:
    from trader_research.experiments.implementations import ImplementationVersion


@dataclass(frozen=True)
class BacktestDefinitionExecutor:
    """Resolve one immutable definition and run it through the core engine."""

    config: Config
    catalogue: Catalogue

    @classmethod
    def from_config(cls, config: Config) -> "BacktestDefinitionExecutor":
        """Bind the maintained catalogue to one worker-owned core config."""
        return cls(config=config, catalogue=maintained_catalogue())

    async def execute(
        self,
        definition: BacktestDefinition,
        *,
        run_id: str,
        progress: ProgressSink,
        experiment: NamedExperiment | None = None,
    ) -> ExecutionOutcome:
        """Execute the frozen definition in a worker thread with durable progress."""
        _require_allowlisted_lineage(definition)
        registered_implementation = await asyncio.to_thread(_revalidate_implementation_admission, self.config, definition)
        data_snapshot = None
        if definition.data_scope.source_policy.equity_snapshot_id is not None:
            _require_exact_replay_scope(definition)
            data_snapshot = await asyncio.to_thread(
                load_qualified_equity_snapshot, _database_dsn(self.config), definition.data_scope,
            )
        if registered_implementation is not None:
            from trader_research.experiments.implementations import instantiate_strategy
            strategy = await asyncio.to_thread(
                instantiate_strategy, registered_implementation, symbols=list(definition.symbols),
                asset_class=definition.asset_class, timeframe=definition.timeframe,
                parameters=definition.strategy_parameters,
            )
        else:
            strategy = self.catalogue.build_strategy(
                definition.strategy_profile_id,
                version=definition.strategy_catalogue_version,
                parameters=definition.strategy_parameters,
                symbols=definition.symbols,
                asset_class=definition.asset_class,
                timeframe=definition.timeframe,
            )
        try:
            risk_manager = self.catalogue.build_risk_manager(
                definition.risk_profile_id,
                version=definition.risk_catalogue_version,
                parameters=definition.risk_parameters,
            )
            assumptions = build_backtest_assumptions(_assumption_mapping(definition))
            positions = tuple(
                Position(position.symbol, position.qty, position.avg_price)
                for position in definition.initial_positions
            )
            emit_progress = thread_progress_sink(progress)

            request = ResolvedBacktest(
                spec=BacktestSpec(
                    start=definition.start,
                    end=definition.end,
                    timeframe=definition.timeframe,
                    max_runs=definition.resource_limits.max_cycles,
                ),
                strategy=cast(Strategy, strategy),
                risk_manager=risk_manager,
                symbols=definition.symbols,
                asset_class="stocks" if definition.asset_class == "stock" else definition.asset_class,
                initial_positions=positions,
                initial_cash=definition.initial_cash,
                assumptions=assumptions,
                run_id=run_id,
                config_snapshot=_canonical_config_snapshot(definition, self.config),
                data_snapshot=data_snapshot,
            )
            if experiment is not None:
                try:
                    await asyncio.to_thread(_publish_experiment_start, self.config, experiment, definition, run_id)
                except Exception as exc:
                    raise AmbiguousExecutionError("Experiment membership publication could not be reconciled") from exc
            try:
                with data_logging(current_logger()):
                    result = await asyncio.to_thread(execute_resolved_backtest, request, config=self.config, progress_callback=emit_progress, runtime_logger=current_logger())
            except Exception as exc:
                ambiguous = isinstance(exc, BacktestExecutionInterrupted)
                if experiment is not None:
                    try:
                        await asyncio.to_thread(_publish_experiment_finish, self.config, experiment, run_id,
                                                status="reconciliation_required" if ambiguous else "failed",
                                                error_message=str(exc))
                    except Exception as publication_exc:
                        raise AmbiguousExecutionError("Producer failure publication could not be reconciled") from publication_exc
                if ambiguous:
                    raise AmbiguousExecutionError("The producer run could not be reconciled") from exc
                raise
            try:
                await asyncio.to_thread(_persist_result_for_durable_store, self.config, run_id=run_id, result=result)
            except Exception as exc:
                raise AmbiguousExecutionError(
                    "The producer run or its durable result could not be reconciled"
                ) from exc
            warnings = tuple(result.warnings)
            if experiment is not None:
                try:
                    await asyncio.to_thread(_publish_experiment_finish, self.config, experiment, run_id,
                                            status="partial" if result.failed_runs else "completed", result=result)
                except Exception as exc:
                    # The canonical metrics snapshot is already committed. Keep the
                    # run completed while exposing the ancillary membership gap; a
                    # retry must never replay the 4,560-second producer.
                    logger = current_logger()
                    if logger is not None:
                        logger.warning("Experiment terminal publication unavailable after durable result",
                                       run_id=run_id, error_type=type(exc).__name__)
                    warnings = (*warnings, "Experiment terminal publication was unavailable after the durable result committed.")
            status: Literal["partial", "completed"] = (
                "partial" if result.failed_runs else "completed"
            )
            return ExecutionOutcome(
                status=status,
                processed_cycles=result.total_runs,
                total_cycles=result.total_runs,
                warnings=warnings,
            )
        finally:
            if registered_implementation is not None:
                from trader_research.experiments.implementations import close_runtime_instance
                await asyncio.to_thread(close_runtime_instance, strategy)


def _publish_experiment_start(config: Config, experiment: NamedExperiment, definition: BacktestDefinition, run_id: str) -> None:
    """Publish retained membership before producer execution can expose a standalone run."""
    store = build_event_store(config)
    try:
        store.upsert_experiment(experiment_id=str(experiment.experiment_id), name=experiment.name,
                                description=experiment.question,
                                created_at=experiment.created_at, updated_at=experiment.updated_at,
                                metadata={"publisher": "trader_console_api", "scope_id": experiment.scope_id})
        store.record_experiment_run_start(
            experiment_run_id=run_id, experiment_id=str(experiment.experiment_id), run_id=run_id,
            created_at=datetime.now(UTC), strategy_id=definition.strategy_profile_id,
            strategy_name=definition.display_name or definition.strategy_profile_id,
            strategy_version=definition.strategy_catalogue_version, symbols=definition.symbols,
            asset_class=definition.asset_class, timeframe=definition.timeframe,
            start_ts=definition.start, end_ts=definition.end,
            parameters=definition.strategy_parameters, assumptions=definition.assumptions.model_dump(mode="json"),
            provenance={"console_scope_id": experiment.scope_id,
                        "saved_scope_id": str(definition.data_scope.saved_scope_id)},
        )
        store.flush()
    finally:
        store.close()


def _publish_experiment_finish(config: Config, experiment: NamedExperiment, run_id: str, *,
                               status: str, result: BacktestResult | None = None,
                               error_message: str | None = None) -> None:
    """Publish actual terminal producer evidence without inventing Research artifacts."""
    store = build_event_store(config)
    try:
        store.record_experiment_run_finish(
            experiment_run_id=run_id, experiment_id=str(experiment.experiment_id), run_id=run_id,
            status=status, finished_at=datetime.now(UTC), error_message=error_message,
            result_summary={"run_id": run_id, "total_runs": result.total_runs,
                            "failed_runs": result.failed_runs, "warnings": list(result.warnings)} if result else None,
        )
        store.flush()
    finally:
        store.close()


def _require_exact_replay_scope(definition: BacktestDefinition) -> None:
    scope = definition.data_scope
    if (
        definition.asset_class != scope.asset_class
        or set(definition.symbols) != set(scope.symbols)
        or definition.timeframe != scope.timeframe
        or definition.start != scope.start
        or definition.end != scope.end
    ):
        raise ValueError("Frozen equity replay definition differs from its saved data scope")


def _database_dsn(config: Config) -> str:
    """Normalize the explicit or split worker database configuration once per use."""
    return config.pg_dsn or make_conninfo(
        host=config.pg_host, port=config.pg_port, dbname=config.pg_db,
        user=config.pg_user, password=config.pg_password,
    )


def _revalidate_implementation_admission(config: Config, definition: BacktestDefinition) -> ImplementationVersion | None:
    """Re-read current Research admission before building executable profiles.

    This runs off the event loop, opens only bounded read-only connections and
    never installs storage. Missing evidence or source drift aborts execution
    before the producer starts.
    """
    from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
    from .services.implementation_lineage import resolve_console_lineage

    dsn = _database_dsn(config)
    options = conninfo_to_dict(dsn).get("options", "")
    read_dsn = make_conninfo(
        dsn, connect_timeout=5,
        options=f"{options} -c default_transaction_read_only=on -c statement_timeout=10000",
    )
    store = PostgresResearchArtifactStore(dsn=read_dsn, ensure_schema=False)
    try:
        strategy_lineage = resolve_console_lineage(store,
            definition.strategy_implementation_lineage,
            profile_id=definition.strategy_profile_id,
            expected_kind="strategy",
        )
        risk_lineage = resolve_console_lineage(store,
            definition.risk_implementation_lineage,
            profile_id=definition.risk_profile_id,
            expected_kind="risk_manager",
        )
        if strategy_lineage != definition.strategy_implementation_lineage:
            raise ValueError("Strategy implementation lineage differs from current canonical admission")
        if risk_lineage != definition.risk_implementation_lineage:
            raise ValueError("Risk implementation lineage differs from current canonical admission")
        if definition.strategy_profile_id.startswith("registered:"):
            from .services.registered_strategies import REGISTERED_CATALOGUE_VERSION, load_registered_strategy, registered_parameters
            if definition.strategy_catalogue_version != REGISTERED_CATALOGUE_VERSION:
                raise ValueError("Registered strategy selection version is unsupported")
            implementation = load_registered_strategy(store, strategy_lineage)
            if registered_parameters(implementation, definition.strategy_parameters) != definition.strategy_parameters:
                raise ValueError("Registered strategy parameters differ from the frozen normalized definition")
            return implementation
        return None
    finally:
        store.close()


def _require_allowlisted_lineage(definition: BacktestDefinition) -> None:
    """Fail closed if a worker receives a definition outside preflight."""
    strategy_lineage = definition.strategy_implementation_lineage
    if (
        strategy_lineage.profile_id != definition.strategy_profile_id
        or strategy_lineage.implementation_kind != "strategy"
        or strategy_lineage.validation_report.status != "passed"
    ):
        raise ValueError("strategy implementation lineage is not an admitted allowlisted record")
    risk_lineage = definition.risk_implementation_lineage
    if (
        risk_lineage.profile_id != definition.risk_profile_id
        or risk_lineage.implementation_kind != "risk_manager"
        or risk_lineage.validation_report.status != "passed"
    ):
        raise ValueError("risk implementation lineage is not an admitted allowlisted record")


def _assumption_mapping(definition: BacktestDefinition) -> dict[str, object]:
    """Translate flattened HTTP fields; core alone normalizes assumption values."""
    assumptions = definition.assumptions
    return {
        "fill_model": assumptions.fill_model, "latency_ms": assumptions.latency_ms,
        "fees": {"fixed_per_order": assumptions.fee_fixed_per_order,
                 "bps": assumptions.fee_bps, "minimum_fee": assumptions.fee_minimum},
        "slippage": {"bps": assumptions.slippage_bps},
        "data": {"allow_latest_prior_bar": assumptions.allow_latest_prior_bar,
                 "allow_price_carry_forward": assumptions.allow_price_carry_forward},
    }


def _canonical_config_snapshot(definition: BacktestDefinition, config: Config) -> dict[str, object]:
    """Build the producer config shape consumed by runtime evidence views.

    Console definitions are immutable API contracts, while the core event
    store expects the same nested ``strategy``, ``market_data``, ``logging``
    and ``backtest`` paths used by normal runtime configuration.  Keeping this
    translation at the worker boundary gives standalone runs one canonical
    snapshot without asking the read contract to understand Console payloads.
    """
    scope = definition.data_scope.model_dump(mode="json")
    assumptions = definition.assumptions.model_dump(mode="json")
    initial_positions = [position.model_dump(mode="json") for position in definition.initial_positions]
    return {
        "strategy": {
            "id": definition.strategy_profile_id,
            "version": definition.strategy_catalogue_version,
            "parameters": definition.strategy_parameters,
        },
        "risk": {
            "id": definition.risk_profile_id,
            "version": definition.risk_catalogue_version,
            "parameters": definition.risk_parameters,
        },
        "market_data": {
            "asset_class": definition.asset_class,
            "symbols": list(definition.symbols),
            "timeframe": definition.timeframe,
            "source": definition.data_scope.source_policy.source
            or definition.data_scope.source_policy.provider,
            "provider": definition.data_scope.source_policy.provider,
            "source_policy": scope["source_policy"],
        },
        "logging": {
            "persist": {
                "signals": bool(getattr(config, "log_signal_events", True)),
                "indicators": bool(getattr(config, "log_indicator_events", True)),
                "orders": bool(getattr(config, "log_order_events", True)),
                "fills": bool(getattr(config, "log_fill_events", True)),
                "positions": bool(getattr(config, "log_position_snapshots", True)),
            }
        },
        "backtest": {
            "asset_class": definition.asset_class,
            "symbols": list(definition.symbols),
            "timeframe": definition.timeframe,
            "start": definition.start.isoformat(),
            "end": definition.end.isoformat(),
            "initial_cash": definition.initial_cash,
            "initial_positions": initial_positions,
            "assumptions": assumptions,
            "benchmark_id": definition.benchmark_id,
            "benchmark": {
                "id": definition.benchmark_id,
                "method": "buy_and_hold" if definition.benchmark_id == "buy_hold" else "none",
                "allocation": "equal_weight" if definition.benchmark_id == "buy_hold" else "none",
            },
            "data_scope": scope,
            "resource_limits": definition.resource_limits.model_dump(mode="json"),
        },
    }


def _persist_result_for_durable_store(
    config: object,
    *,
    run_id: str,
    result: BacktestResult,
) -> None:
    """Persist a typed result only when the worker uses PostgreSQL.

    Unit and adapter tests inject lightweight config/runner fakes.  Checking the
    explicit backend setting keeps those tests side-effect free while ensuring a
    real Console worker leaves one durable metrics snapshot after completion.
    """
    if str(getattr(config, "event_store", "")).strip().lower() != "postgres":
        return
    persist_backtest_result(run_id, result, cast(Config, config))


__all__ = ["BacktestDefinitionExecutor"]
