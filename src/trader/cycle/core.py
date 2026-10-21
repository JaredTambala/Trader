"""Production decision-cycle orchestration.

This module coordinates market-data ingestion, strategy order generation, risk
validation, broker submission, portfolio updates, metrics, and append-only audit
events for one trading or backtest decision timestamp.
"""

from __future__ import annotations

from trader.operational import operational_event, operational_logging

from dataclasses import dataclass
from contextlib import ExitStack
from trader.diagnostics import fact
from datetime import datetime, timezone
from typing import Mapping

from ..broker import Broker
from ..control import ControlState
from ..config import Config
from ..event_store import EventStore, build_event_store
from ..market_data import MarketDataSource, RecentBarReader
from ..portfolio import Portfolio, PortfolioState
from ..strategies.base import _StrategyRuntime as Strategy
from ..strategies import Strategy as PortableStrategy, StrategyHost as PortableStrategyHost
from ..risk.history import RiskHistory
from .admission import AccountAdmissionState, SessionAdmissionCounter
from ..risk import RiskManager
from .coordinator import CycleCoordinator, PreparedCycle
from .adapters import _apply_event_filters, _build_broker
from .risk_history import RiskHistoryEventStore
from .lifecycle import (
    CycleExecutionPlan,
    CycleIdentity,
    CycleResult,
    CycleWorkflowResult,
    _build_cycle_identity,
    _build_cycle_run_session_outcome,
    _resolve_decision_ts,
)
from .pipeline import _run_market_data_pipeline_for_plan
from .portfolio_state import (
    _load_cycle_portfolio,
    _record_cycle_metrics_snapshot_if_enabled,
    _record_post_order_portfolio_snapshot,
)
from .recording import (
    _record_failed_cycle_finish,
    _record_halted_cycle_finish,
    _record_owned_run_session_finish,
    _record_owned_run_session_start,
    _record_risk_composition,
    _record_successful_cycle_finish,
)


@dataclass(frozen=True)
class CycleRuntimeSetup:
    """Runtime dependencies and identities prepared before executing a cycle."""

    event_store: EventStore
    owns_event_store: bool
    broker: Broker
    decision_ts: datetime
    execution_plan: CycleExecutionPlan
    started_at: datetime
    cycle_identity: CycleIdentity


def _initialize_cycle_runtime(
    *,
    config: Config,
    event_store: EventStore | None,
    broker: Broker | None,
    decision_ts: datetime | None,
    run_type: str | None,
    run_id: str | None,
    strategy_id: str,
    prepared: PreparedCycle,
) -> CycleRuntimeSetup:
    """Prepare runtime dependencies and deterministic identities for a cycle."""
    owns_event_store = False
    if event_store is None:
        event_store = build_event_store(config)
        owns_event_store = True
        operational_event(
            'trader.cycle.core.event_store_initialized',
            'Event store initialized',
            level='INFO',
            fields={
                'backend': config.event_store.lower(),
            },
            replay_detail=True,
        )

    resolved_broker = broker or _build_broker(config, event_store)
    resolved_decision_ts = _resolve_decision_ts(
        decision_ts,
        current_ts=datetime.now(timezone.utc),
    )

    filtered_event_store = _apply_event_filters(event_store, config)
    if filtered_event_store.working_evidence is None:
        filtered_event_store.flush()

    execution_plan = prepared.execution_plan
    started_at = datetime.now(timezone.utc)
    cycle_identity = _build_cycle_identity(
        strategy_id=strategy_id,
        decision_ts=resolved_decision_ts,
        run_type=execution_plan.run_type,
        started_at=started_at,
        run_id=run_id,
        symbols=config.market_data_symbols,
    )
    return CycleRuntimeSetup(
        event_store=filtered_event_store,
        owns_event_store=owns_event_store,
        broker=resolved_broker,
        decision_ts=resolved_decision_ts,
        execution_plan=execution_plan,
        started_at=started_at,
        cycle_identity=cycle_identity,
    )


def _execute_cycle_workflow(
    *,
    event_store: EventStore,
    coordinator: CycleCoordinator,
    close_coordinator: bool,
    strategy: Strategy,
    risk_manager: RiskManager,
    broker: Broker,
    config: Config,
    execution_plan: CycleExecutionPlan,
    strategy_id: str,
    run_id: str,
    cycle_id: str,
    decision_ts: datetime,
    started_at: datetime,
    market_data_source: MarketDataSource | None,
    portfolio: Portfolio | None,
    ingest_market_data: bool,
    recent_bar_reader: RecentBarReader | None,
    control: ControlState,
    risk_history: RiskHistory | None = None,
    admission_state: AccountAdmissionState | None = None,
    admission_counter: SessionAdmissionCounter | None = None,
) -> CycleWorkflowResult:
    """Run the side-effecting cycle workflow after setup is complete."""
    event_store.record_cycle_start(
        run_id=run_id,
        cycle_id=cycle_id,
        strategy_id=strategy_id,
        mode=config.mode,
        decision_ts=decision_ts,
        started_at=started_at,
    )
    fact("decision.started", "Strategy decision started", detail=True,
         identities={"run_id": run_id, "cycle_id": cycle_id}, decision_ts=decision_ts.isoformat(),
         scope=strategy.evaluation_scope, symbol_count=len(config.market_data_symbols))
    authority = control.snapshot()
    if authority.reason is not None:
        operational_event(
            'trader.cycle.core.cycle_halted_by_global_halt',
            'Cycle blocked by control authority',
            level='WARNING',
            fields={
                'run_id': run_id,
                'cycle_id': cycle_id, 'code': authority.reason, 'control_version': authority.version,
                'age_seconds': authority.age_seconds,
            },
        )
        _record_halted_cycle_finish(
            event_store=event_store,
            run_id=run_id,
            cycle_id=cycle_id,
            strategy_id=strategy_id,
            mode=config.mode,
            decision_ts=decision_ts,
            started_at=started_at,
            reason=authority.reason,
        )
        return CycleWorkflowResult(
            cycle_result=CycleResult(run_id=run_id, cycle_id=cycle_id, status="halted"),
            run_session_outcome=_build_cycle_run_session_outcome("halted", authority.reason),
        )

    if admission_state is not None and admission_state.paper_execution:
        if portfolio is None or PortfolioState(dict(portfolio.positions), portfolio.cash_balance) != (
                admission_state.book.portfolio):
            raise ValueError("Paper portfolio and account owner differ; reconcile before admission")
    loaded_portfolio = _load_cycle_portfolio(
        broker=broker,
        event_store=event_store,
        run_id=run_id,
        cycle_id=cycle_id,
        decision_ts=decision_ts,
        config=config,
        execution_plan=execution_plan,
        portfolio=portfolio,
        paper_account_owned=bool(admission_state and admission_state.paper_execution),
    )

    if admission_state is None:
        admission_state = AccountAdmissionState.start(portfolio=loaded_portfolio, run_id=run_id,
                                                       timestamp=decision_ts,
                                                       account_id=risk_history.account_id if risk_history else None,
                                                       counter=admission_counter or SessionAdmissionCounter(),
                                                       authority="reserved_account" if execution_plan.run_type == "backtest" else "scoped_history")
        if isinstance(event_store, RiskHistoryEventStore):
            event_store.admission_state = admission_state
    market_data_result = _run_market_data_pipeline_for_plan(
        coordinator=coordinator,
        event_store=event_store,
        strategy=strategy,
        risk_manager=risk_manager,
        broker=broker,
        config=config,
        execution_plan=execution_plan,
        portfolio=loaded_portfolio,
        run_id=run_id,
        cycle_id=cycle_id,
        decision_ts=decision_ts,
        market_data_source=market_data_source,
        ingest_market_data=ingest_market_data,
        recent_bar_reader=recent_bar_reader,
        risk_history=risk_history,
        admission_state=admission_state,
        control=control,
    )
    if close_coordinator:
        coordinator.close()
    processed_orders = market_data_result.processed_orders
    market_data_events = market_data_result.market_data_events
    price_lookup = _record_cycle_metrics_snapshot_if_enabled(
        event_store=event_store,
        portfolio=loaded_portfolio,
        price_lookup=market_data_result.price_lookup,
        market_data_events=market_data_events,
        metrics_enabled=config.metrics_enable_snapshots,
        mode=config.mode,
        decision_ts=decision_ts,
        run_id=run_id,
        cycle_id=cycle_id,
        asset_class=config.market_data_asset_class,
        symbols=config.market_data_symbols,
    )

    _record_post_order_portfolio_snapshot(
        event_store=event_store,
        portfolio=loaded_portfolio,
        processed_orders=processed_orders,
        sync_portfolio_on_fill=execution_plan.sync_portfolio_on_fill,
        broker_kind=execution_plan.broker_kind,
        mode=config.mode,
        decision_ts=decision_ts,
        run_id=run_id,
        cycle_id=cycle_id,
        price_lookup=price_lookup,
    )
    _record_successful_cycle_finish(
        event_store=event_store,
        run_id=run_id,
        cycle_id=cycle_id,
        strategy_id=strategy_id,
        mode=config.mode,
        decision_ts=decision_ts,
        started_at=started_at,
    )
    return CycleWorkflowResult(
        cycle_result=CycleResult(run_id=run_id, cycle_id=cycle_id, status="success"),
        run_session_outcome=_build_cycle_run_session_outcome("success"),
    )


def run_cycle(
    strategy: Strategy,
    risk_manager: RiskManager,
    event_store: EventStore | None = None,
    broker: Broker | None = None,
    config: Config | None = None,
    config_snapshot: Mapping[str, object] | None = None,
    decision_ts: datetime | None = None,
    market_data_source: MarketDataSource | None = None,
    portfolio: Portfolio | None = None,
    ingest_market_data: bool = True,
    run_id: str | None = None,
    run_type: str | None = None,
    recent_bar_reader: RecentBarReader | None = None,
    control: ControlState | None = None,
    risk_history: RiskHistory | None = None,
    admission_state: AccountAdmissionState | None = None,
    admission_counter: SessionAdmissionCounter | None = None,
    coordinator: CycleCoordinator | None = None,
) -> CycleResult:
    """Execute a cycle and record run events.

    Args:
        coordinator: Optional run-owned compute resources; omission owns one standalone cycle.
        event_store: Optional event store; defaults to the configured backend.
        strategy: Strategy used to generate signals.
        risk_manager: Risk manager pipeline used to validate candidate orders.
        broker: Broker used to submit orders.
        config: Configuration for the cycle.
        config_snapshot: Optional YAML configuration snapshot for run auditing.
        decision_ts: Optional decision timestamp for deterministic run IDs.
        market_data_source: Optional market data source override.
        portfolio: Optional in-memory portfolio override.
        ingest_market_data: Whether to persist fetched market data events.
        run_id: Optional run session identifier (backtest or trading).
        run_type: Optional run type override (backtest/trading).
        recent_bar_reader: Optional typed reader for replay strategy history.
        control: Host-owned authority; replay defaults local, standalone trading loads once.
        risk_history: Host-owned scoped order state. Replay can start fresh; recovered
            paper sessions supply their bounded account history explicitly.
        admission_counter: Session-owned final admission count, preserved across paper recovery.
        admission_state: Session-owned account reservations. Replay runner shares this
            across cycles; standalone omission labels unconstrained research admission.

    Returns:
        CycleResult describing the run outcome.

    Raises:
        Exception: Propagates any unexpected errors after recording a failed run.
    """
    if config is None:
        raise ValueError("config is required; load it from YAML and pass it in")
    if isinstance(strategy, PortableStrategy):
        strategy = PortableStrategyHost(
            strategy,
            symbols=config.market_data_symbols,
            asset_class=config.market_data_asset_class,
            timeframe=config.strategy_timeframe,
        )
    owns_coordinator = coordinator is None
    with ExitStack() as resources:
        if coordinator is None:
            coordinator = resources.enter_context(CycleCoordinator())
        prepared = coordinator.prepare(strategy, risk_manager, config, run_type)
        strategy_id = prepared.strategy_id
        strategy_type = prepared.strategy_type
        operational_event(
            'trader.cycle.core.cycle_start',
            'Cycle start',
            level='INFO',
            fields={
                'mode': config.mode,
                'strategy_type': strategy_type,
                'strategy_id': strategy_id,
                'event_store': config.event_store,
                'market_data_source': config.market_data_source,
                'asset_class': config.market_data_asset_class,
                'symbols_count': len(config.market_data_symbols),
                'timeframe': config.strategy_timeframe,
            },
            replay_detail=True,
        )
        runtime_setup = _initialize_cycle_runtime(
            config=config,
            event_store=event_store,
            broker=broker,
            decision_ts=decision_ts,
            run_type=run_type,
            run_id=run_id,
            strategy_id=strategy_id,
            prepared=prepared,
        )
        event_store = runtime_setup.event_store
        broker = runtime_setup.broker
        decision_ts = runtime_setup.decision_ts
        execution_plan = runtime_setup.execution_plan
        run_type = execution_plan.run_type
        started_at = runtime_setup.started_at
        cycle_identity = runtime_setup.cycle_identity
        run_id = cycle_identity.run_id
        cycle_id = cycle_identity.cycle_id
        if admission_state is not None:
            if admission_state.book.run_id != run_id:
                raise ValueError("Cycle and admission account run identities differ")
            if risk_history is not None and admission_state.book.account_id != risk_history.account_id:
                raise ValueError("Admission account and risk history account identities differ")
        if control is None:
            control = ControlState(replay=run_type == "backtest", max_age_seconds=config.trader_service_control_max_age_seconds)
            if not control.replay:
                from ..control import ControlRefresher, read_halt
                ControlRefresher(control, lambda: read_halt(getattr(event_store, "connection", lambda: None)()),
                                 interval_seconds=config.trader_service_control_refresh_interval_seconds).refresh()
        if control.replay != (run_type == "backtest"):
            raise ValueError("Cycle and control authority scopes differ")
        if run_type != "backtest" and execution_plan.broker_kind == "alpaca" and risk_history is None:
            raise ValueError("External paper cycle requires recovered account-scoped RiskHistory; start through TraderService recovery")
        if run_type != "backtest" and execution_plan.broker_kind == "alpaca" and (
                admission_state is None or not admission_state.paper_execution):
            raise ValueError("External paper cycle requires a recovered execution account owner; start through TraderService recovery")
        risk_history = risk_history or RiskHistory(
            account_id=run_id, run_id=run_id, inception=decision_ts,
            requirements=risk_manager.history_requirements(),
        )
        if risk_history.run_id != run_id:
            raise ValueError("Cycle and risk history run identities differ")
        observed_at = decision_ts if run_type == "backtest" else max(datetime.now(timezone.utc), risk_history.decision_time)
        event_store = RiskHistoryEventStore(event_store, risk_history, strategy_id=strategy_id, effective_at=observed_at,
                                            admission_state=admission_state)
        with operational_logging(identities={'run_id': run_id, 'cycle_id': cycle_id}):
            owns_run_session = cycle_identity.owns_run_session
            owns_event_store = runtime_setup.owns_event_store
            run_session_outcome = _build_cycle_run_session_outcome("success")
            _record_owned_run_session_start(
                event_store=event_store,
                owns_run_session=owns_run_session,
                run_id=run_id,
                run_type=run_type,
                started_at=started_at,
                strategy_id=strategy_id,
                config_snapshot=config_snapshot,
                mode=config.mode,
                symbols=config.market_data_symbols,
                timeframe=config.strategy_timeframe,
            )
            risk_composition = prepared.risk_composition
            _record_risk_composition(
                event_store,
                risk_composition,
                run_id=run_id,
                session_id=run_id,
            )

            workflow_result: CycleWorkflowResult | None = None
            try:
                workflow_result = _execute_cycle_workflow(
                    coordinator=coordinator,
                    close_coordinator=owns_coordinator,
                    event_store=event_store,
                    strategy=strategy,
                    risk_manager=risk_manager,
                    broker=broker,
                    config=config,
                    execution_plan=execution_plan,
                    strategy_id=strategy_id,
                    run_id=run_id,
                    cycle_id=cycle_id,
                    decision_ts=decision_ts,
                    started_at=started_at,
                    market_data_source=market_data_source,
                    portfolio=portfolio,
                    ingest_market_data=ingest_market_data,
                    recent_bar_reader=recent_bar_reader,
                    risk_history=risk_history,
                    admission_state=admission_state,
                    admission_counter=admission_counter,
                    control=control,
                )
                run_session_outcome = workflow_result.run_session_outcome
            except BaseException as exc:
                fact("decision.failed", "Decision cycle failed", level="ERROR",
                     identities={"run_id": run_id, "cycle_id": cycle_id}, decision_ts=decision_ts.isoformat(),
                     error_code="cycle_failed")
                _record_failed_cycle_finish(
                    event_store=event_store,
                    run_id=run_id,
                    cycle_id=cycle_id,
                    strategy_id=strategy_id,
                    mode=config.mode,
                    decision_ts=decision_ts,
                    started_at=started_at,
                    error_message=str(exc),
                )
                run_session_outcome = _build_cycle_run_session_outcome("failed", str(exc))
                raise
            finally:
                _record_owned_run_session_finish(
                    event_store=event_store,
                    owns_run_session=owns_run_session,
                    run_id=run_id,
                    run_type=run_type,
                    started_at=started_at,
                    outcome=run_session_outcome,
                    strategy_id=strategy_id,
                    mode=config.mode,
                    symbols=config.market_data_symbols,
                    timeframe=config.strategy_timeframe,
                )
                if owns_event_store:
                    event_store.close()

            if workflow_result is None:
                raise RuntimeError("cycle workflow did not produce a result")
            if workflow_result.cycle_result.status == "success":
                operational_event(
                    'trader.cycle.core.completed_cycle',
                    'Completed cycle',
                    level='INFO',
                    fields={
                        'run_id': run_id,
                        'cycle_id': cycle_id,
                    },
                    replay_detail=True,
                )
            return workflow_result.cycle_result
