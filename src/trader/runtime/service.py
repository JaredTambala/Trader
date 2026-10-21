"""Runtime service orchestration for live and realtime trading.

This module coordinates the long-running trading process: startup recovery,
portfolio seeding/sync, metrics sampling, broker construction, and once/loop/
Postgres NOTIFY-driven cycle dispatch. It sits in the runtime package because
it wires domain services to operational process concerns.
"""

from __future__ import annotations

from trader.operational import operational_event, operational_logging

import signal
import time
import sys
from datetime import datetime, timezone
from typing import Mapping

from ..control import ControlState, ControlRefresher, PostgresControlReader
from ..config import Config
from ..cycle import CycleCoordinator, SessionAdmissionCounter, run_cycle
from ..cycle.admission import AccountAdmissionState
from ..cycle.paper_events import PaperReconciliationRequired, apply_confirmed_paper_execution
from ..event_store import EventStore, build_event_store
from ..identifiers import deterministic_run_session_id
from ..market_data import NoOpMarketDataSource
from ..portfolio import Portfolio, persist_portfolio_snapshot
from ..broker import Broker
from ..strategies.base import _StrategyRuntime as Strategy
from ..risk import RiskManager
from ..risk.history import RiskHistory
from .broker_factory import build_runtime_broker
from .metrics import MetricsWorker
from .account_recovery import (
    PaperRecoverySettings, RecoveredPaperAccount, recover_paper_account, resolve_paper_recovery_settings,
)
from .orders import run_startup_recovery
from .operator_control import consume_pending_operator_commands
from .portfolio_sync import (
    build_initial_portfolio_seed,
    resolve_initial_portfolio_seed_config,
)
from .service_config import (
    build_notify_cycle_config,
    decide_order_reconciliation,
    decide_pending_realtime_cycle,
    deduplicate_market_data_notify,
    parse_market_data_notify,
    resolve_metrics_worker_settings,
    resolve_notify_channel,
    resolve_portfolio_source,
    resolve_runtime_execution_mode,
    validate_startup_recovery_mode,
)
from ..strategy_metadata import resolve_strategy_id


class TraderService:
    """Long-running coordinator for live trading cycle execution.

    The service owns one event store, one broker instance, startup recovery,
    optional portfolio seeding/sync, optional metrics sampling, and the selected
    runtime mode (`once`, fixed-cadence loop, or Postgres NOTIFY-driven realtime).
    """

    def __init__(
        self,
        config: Config,
        *,
        strategy: Strategy,
        risk_manager: RiskManager,
        event_store: EventStore | None = None,
        cadence_seconds: float | None = None,
        min_trigger_interval_ms: int | None = None,
        notify_channel: str | None = None,
        max_iterations: int | None = None,
        config_snapshot: Mapping[str, object] | None = None,
        paper_recovery: PaperRecoverySettings | None = None,
    ) -> None:
        """Create a trader service with injected strategy and risk dependencies.

        Args:
            config: Typed runtime configuration.
            strategy: Strategy instance used for every cycle.
            risk_manager: Risk manager or pipeline used for every cycle.
            event_store: Optional shared event store; otherwise built from config.
            cadence_seconds: Loop-mode sleep between cycles.
            min_trigger_interval_ms: Debounce interval for generic realtime
                notifications.
            notify_channel: Postgres channel used in realtime mode.
            max_iterations: Optional loop bound for tests and controlled runs.
            config_snapshot: Optional raw config persisted with run metadata.
            paper_recovery: Explicit scoped startup settings for external paper accounts.

        Raises:
            ValueError: If strategy or risk manager is missing.
        """
        self._config = config
        self._event_store = event_store or build_event_store(config)
        self._owns_event_store = event_store is None
        self._cadence_seconds = cadence_seconds if cadence_seconds is not None else 1.0
        self._min_trigger_interval_ms = min_trigger_interval_ms if min_trigger_interval_ms is not None else 200
        self._notify_channel = _resolve_channel(notify_channel or "market_data")
        self._max_iterations = max_iterations
        self._config_snapshot = dict(config_snapshot or {})
        self._paper_recovery_settings = paper_recovery
        self._recovery_failure: str | None = None
        self.recovered_account: RecoveredPaperAccount | None = None
        self._paper_portfolio: Portfolio | None = None
        self._paper_admission: AccountAdmissionState | None = None
        self.admission_counter = SessionAdmissionCounter()
        self._run_id: str | None = None
        if strategy is None:
            raise ValueError("TraderService requires an injected strategy instance.")
        if risk_manager is None:
            raise ValueError("TraderService requires an injected risk manager instance.")
        self._strategy = strategy
        self._risk_manager = risk_manager
        self._broker = build_runtime_broker(self._config, self._event_store)
        self._stop = False
        self._control = ControlState(max_age_seconds=config.trader_service_control_max_age_seconds)
        self._control_refresher: ControlRefresher | None = None
        self._metrics_worker: MetricsWorker | None = None
        self._last_order_reconciliation_at = 0.0
        self._coordinator: CycleCoordinator | None = None

    def run(self) -> None:
        """Start the trading service and record the enclosing run session.

        Startup records run metadata, reconciles open orders according to policy,
        synchronizes or seeds portfolio state, starts metrics sampling, and then
        dispatches to once/loop/realtime execution. The run session is always
        finished in the event store before owned resources are closed.
        """
        self.recovered_account = None
        self._paper_portfolio = None
        self._paper_admission = None
        self._recovery_failure = None
        self.admission_counter = SessionAdmissionCounter()
        _install_signal_handlers(self)
        strategy = self._strategy
        risk_manager = self._risk_manager
        strategy_id = resolve_strategy_id(strategy, self._config.strategy_id)
        mode = self._config.mode.lower()
        execution_mode = resolve_runtime_execution_mode(self._config.mode)
        started_at = datetime.now(timezone.utc)
        run_id = deterministic_run_session_id("trading", started_at)
        self._run_id = run_id
        with operational_logging(identities={'run_id': run_id}), CycleCoordinator() as coordinator:
            self._coordinator = coordinator
            run_status = "success"
            run_error: str | None = None
            operational_event(
                'trader.runtime.service.initializing_trader_service',
                'Initializing trader service',
                level='INFO',
                fields={
                    'run_id': run_id,
                    'mode': mode,
                    'broker': self._broker.__class__.__name__,
                    'strategy': strategy.__class__.__name__,
                    'symbols_count': len(self._config.market_data_symbols),
                    'timeframe': self._config.strategy_timeframe,
                },
            )
            startup_recovery_mode = validate_startup_recovery_mode(self._config.trader_service_startup_recovery_mode)
            try:
                if self._config.broker_type.lower() == "alpaca":
                    try:
                        self._paper_recovery_settings = self._paper_recovery_settings or resolve_paper_recovery_settings(self._config_snapshot)
                    except Exception:
                        operational_event(
                            "runtime.recovery.blocked", "Paper account recovery configuration required or invalid",
                            level="ERROR", fields={"run_id": run_id, "status": "blocked",
                                                   "reason": "paper_recovery_configuration_invalid"},
                        )
                        raise
                    self._config_snapshot["paper_account"] = self._paper_recovery_settings.scope_record()
                self._event_store.record_run_session_start(
                    run_id=run_id,
                    run_type="trading",
                    started_at=started_at,
                    strategy_id=strategy_id,
                    config_snapshot=self._config_snapshot,
                    mode=self._config.mode,
                    symbols=self._config.market_data_symbols,
                    timeframe=self._config.strategy_timeframe,
                )
                if self._config.broker_type.lower() == "alpaca":
                    self._recover_account(mode=startup_recovery_mode)
                else:
                    recovery = run_startup_recovery(
                        event_store=self._event_store,
                        broker=self._broker,
                        configured_symbols=self._config.market_data_symbols,
                        configured_asset_class=self._config.market_data_asset_class,
                        mode=startup_recovery_mode,
                        run_id=run_id,
                    )
                    operational_event(
                        'trader.runtime.service.startup_recovery',
                        'Startup recovery',
                        level='INFO',
                        fields={
                            'mode': recovery.mode,
                            'local_open_before': recovery.local_open_before,
                            'local_closed_missing': recovery.local_closed_missing,
                            'local_updated_from_broker': recovery.local_updated_from_broker,
                            'adopted_broker_open': recovery.adopted_broker_open,
                            'broker_open_in_scope': recovery.broker_open_in_scope,
                            'broker_open_out_of_scope': recovery.broker_open_out_of_scope,
                        },
                    )
                    self._last_order_reconciliation_at = time.monotonic()
                    _maybe_seed_portfolio(
                        self._event_store,
                        self._config,
                        self._config_snapshot,
                        run_id=run_id,
                    )
                self._start_control_worker()
                self._start_metrics_worker(run_id=run_id)
                self._consume_operator_commands()
                if self._stop:
                    return
                operational_event(
                    'trader.runtime.service.trader_service_start',
                    'Trader service start',
                    level='INFO',
                    fields={
                        'mode': mode,
                        'cadence_seconds': self._cadence_seconds,
                        'min_trigger_interval_ms': self._min_trigger_interval_ms,
                    },
                )
                if execution_mode == "once":
                    self._run_once(run_id=run_id, strategy=strategy, risk_manager=risk_manager)
                elif execution_mode == "realtime":
                    self._run_realtime(run_id=run_id, strategy=strategy, risk_manager=risk_manager)
                else:
                    self._run_loop(run_id=run_id, strategy=strategy, risk_manager=risk_manager)
            except BaseException as exc:
                run_status = "failed"
                run_error = str(exc)
                raise
            finally:
                original_error = sys.exception()
                cleanup_error = None
                try:
                    coordinator.close()
                except BaseException as exc:
                    cleanup_error = exc
                    run_status = "failed"
                    run_error = run_error or str(exc)
                if self._recovery_failure is not None:
                    run_status = "failed"
                    run_error = self._recovery_failure
                if self._control_refresher is not None:
                    self._control_refresher.close()
                self._event_store.record_run_session_finish(
                    run_id=run_id,
                    run_type="trading",
                    started_at=started_at,
                    finished_at=datetime.now(timezone.utc),
                    status=run_status,
                    error_message=run_error,
                    strategy_id=strategy_id,
                    mode=self._config.mode,
                    symbols=self._config.market_data_symbols,
                    timeframe=self._config.strategy_timeframe,
                )
                operational_event('runtime.session.finished', 'Run finish submitted to event store',
                                  fields={'run_id': run_id, 'status': run_status})
                if self._owns_event_store:
                    self._event_store.close()
                self._stop_metrics_worker()
                if cleanup_error is not None and original_error is None:
                    raise cleanup_error

    def stop(self) -> None:
        """Request graceful shutdown and stop the metrics worker if it is active.

        The running loop observes the stop flag between cycles, while the metrics
        worker is stopped immediately so background sampling does not outlive the
        service shutdown request.
        """
        self._stop = True
        if self._control_refresher is not None:
            self._control_refresher.stop()
        self._stop_metrics_worker()

    def _run_once(self, *, run_id: str, strategy: Strategy, risk_manager: RiskManager) -> None:
        """Execute exactly one trading cycle for the current service run."""
        operational_event(
            'trader.runtime.service.trader_service_executing_single_cycle',
            'Trader service executing single cycle',
            level='INFO',
        )
        _safe_run_cycle(
            self._event_store,
            self._config,
            run_id=run_id,
            run_type="trading",
            strategy=strategy,
            risk_manager=risk_manager,
            broker=self._broker,
            control=self._control,
            risk_history=self.recovered_account.history if self.recovered_account else None,
            admission_counter=self.admission_counter,
            admission_state=self._paper_admission,
            coordinator=self._coordinator,
            portfolio=self._paper_portfolio,
        )

    def _run_loop(self, *, run_id: str, strategy: Strategy, risk_manager: RiskManager) -> None:
        """Execute cycles at fixed cadence until stopped or iteration limit hit."""
        iterations = 0
        while not self._stop:
            self._consume_operator_commands()
            if self._stop:
                break
            _safe_run_cycle(
                self._event_store,
                self._config,
                run_id=run_id,
                run_type="trading",
                strategy=strategy,
                risk_manager=risk_manager,
                broker=self._broker,
                control=self._control,
                risk_history=self.recovered_account.history if self.recovered_account else None,
                admission_counter=self.admission_counter,
                admission_state=self._paper_admission,
                coordinator=self._coordinator,
                portfolio=self._paper_portfolio,
            )
            self._maybe_reconcile_orders(run_id=run_id)
            if self._stop:
                return
            iterations += 1
            if self._max_iterations is not None and iterations >= self._max_iterations:
                operational_event(
                    'trader.runtime.service.trader_service_reached_max',
                    'Trader service reached max',
                    level='INFO',
                    fields={
                        'iterations': self._max_iterations,
                    },
                )
                break
            time.sleep(self._cadence_seconds)

    def _run_realtime(self, *, run_id: str, strategy: Strategy, risk_manager: RiskManager) -> None:
        """Execute cycles in response to market-data notifications.

        Valid market-data payloads narrow the cycle to the notified symbol and
        timestamp. Invalid/generic notifications set a pending flag and are
        debounced through `min_trigger_interval_ms` before running a full cycle.
        If LISTEN/NOTIFY is unavailable the service falls back to loop mode.
        """
        connection = getattr(self._event_store, "connection", lambda: None)()
        if connection is None or not hasattr(connection, "notifies"):
            operational_event(
                'trader.runtime.service.realtime_mode_requires_postgres_listen_notify_falling_back_to_loop',
                'Realtime mode requires Postgres LISTEN/NOTIFY; falling back to loop',
                level='WARNING',
            )
            self._run_loop(run_id=run_id, strategy=strategy, risk_manager=risk_manager)
            return

        try:
            connection.execute(f"LISTEN {self._notify_channel}")
        except Exception:  # pragma: no cover - depends on Postgres
            operational_event(
                'trader.runtime.service.failed_to_listen_on',
                'Failed to LISTEN on',
                level='WARNING',
                fields={
                    'channel': self._notify_channel,
                },
            )
            self._run_loop(run_id=run_id, strategy=strategy, risk_manager=risk_manager)
            return

        iterations = 0
        pending = False
        last_run = 0.0
        last_seen: dict[tuple[str, str, str], datetime] = {}
        operational_event(
            'trader.runtime.service.listening_for_market_data_notifications',
            'Listening for market data notifications',
            level='INFO',
            fields={
                'channel': self._notify_channel,
            },
        )
        try:
            while not self._stop:
                notifications = list(connection.notifies(timeout=1.0))
                if notifications:
                    self._consume_operator_commands()
                    if self._stop:
                        break
                    for notify in notifications:
                        operational_event(
                            'trader.runtime.service.notification_received',
                            'Notification received',
                            level='DEBUG',
                            fields={
                                'channel': notify.channel,
                            },
                        )
                        notify_data = parse_market_data_notify(notify.payload)
                        if notify_data is not None:
                            notify_decision = deduplicate_market_data_notify(notify_data, last_seen)
                            last_seen = notify_decision.last_seen
                            if not notify_decision.should_run:
                                duplicate_key = notify_decision.duplicate_key or ("", "", "")
                                duplicate_ts = notify_decision.duplicate_ts
                                operational_event(
                                    'trader.runtime.service.skipping_duplicate_market_data_notify',
                                    'Skipping duplicate market data notify',
                                    level='DEBUG',
                                    fields={
                                        'symbol': duplicate_key[0],
                                        'timeframe': duplicate_key[1],
                                        'ts': duplicate_ts.isoformat() if duplicate_ts is not None else '<unknown>',
                                    },
                                )
                                continue
                            _safe_run_cycle_for_notify(
                                self._event_store,
                                self._config,
                                notify_data=notify_data,
                                run_id=run_id,
                                run_type="trading",
                                strategy=strategy,
                                risk_manager=risk_manager,
                                broker=self._broker,
                                control=self._control,
                                risk_history=self.recovered_account.history if self.recovered_account else None,
                                admission_counter=self.admission_counter,
                                admission_state=self._paper_admission,
                                coordinator=self._coordinator,
                                portfolio=self._paper_portfolio,
                            )
                            self._maybe_reconcile_orders(run_id=run_id)
                            if self._stop:
                                return
                            iterations += 1
                            if self._max_iterations is not None and iterations >= self._max_iterations:
                                operational_event(
                                    'trader.runtime.service.trader_service_reached_max',
                                    'Trader service reached max',
                                    level='INFO',
                                    fields={
                                        'iterations': self._max_iterations,
                                    },
                                )
                                return
                        else:
                            pending = True

                now = time.monotonic()
                self._consume_operator_commands()
                if self._stop:
                    break
                pending_decision = decide_pending_realtime_cycle(
                    pending=pending,
                    now_monotonic=now,
                    last_run_monotonic=last_run,
                    min_trigger_interval_ms=self._min_trigger_interval_ms,
                )
                if pending_decision.should_run:
                    _safe_run_cycle(
                        self._event_store,
                        self._config,
                        run_id=run_id,
                        run_type="trading",
                        strategy=strategy,
                        risk_manager=risk_manager,
                        broker=self._broker,
                        control=self._control,
                        risk_history=self.recovered_account.history if self.recovered_account else None,
                        admission_counter=self.admission_counter,
                        admission_state=self._paper_admission,
                        coordinator=self._coordinator,
                        portfolio=self._paper_portfolio,
                    )
                    self._maybe_reconcile_orders(run_id=run_id)
                    if self._stop:
                        return
                    last_run = time.monotonic()
                    pending = False
                    iterations += 1
                if self._max_iterations is not None and iterations >= self._max_iterations:
                    operational_event(
                        'trader.runtime.service.trader_service_reached_max',
                        'Trader service reached max',
                        level='INFO',
                        fields={
                            'iterations': self._max_iterations,
                        },
                    )
                    break
                self._maybe_reconcile_orders(run_id=run_id)
                if self._stop:
                    return
        except KeyboardInterrupt:
            operational_event(
                'trader.runtime.service.realtime_loop_interrupted_stopping_service',
                'Realtime loop interrupted; stopping service',
                level='INFO',
            )
            self.stop()

    def _recover_account(self, *, mode: str = "resume") -> int:
        """Replace account/history together at startup or explicit reconciliation boundaries.

        Failure invalidates readiness and stops dispatch. Successful recovery does
        not reapply broker-reflected fills and never calls strategy code.
        """
        prior = self.recovered_account
        prior_book = self._paper_admission.book if self._paper_admission else None
        self.recovered_account = None
        self._paper_portfolio = None
        self._paper_admission = None
        try:
            recovered = recover_paper_account(
                event_store=self._event_store, broker=self._broker, settings=self._paper_recovery_settings,
                run_id=self._run_id, symbols=self._config.market_data_symbols,
                asset_class=self._config.market_data_asset_class, timeframe=self._config.strategy_timeframe,
                requirements=self._risk_manager.history_requirements(), as_of=datetime.now(timezone.utc),
                max_price_age_seconds=self._config.market_data_max_age_seconds, mode=mode,
                state_version=(prior_book.version + 1 if prior_book else
                               prior.reservations.version + 1 if prior else 1),
            )
            self.recovered_account = recovered
            self._paper_portfolio = Portfolio(positions=dict(recovered.reservations.portfolio.positions),
                                              cash_balance=recovered.reservations.portfolio.cash_balance)
            self._paper_admission = AccountAdmissionState(
                book=recovered.reservations, counter=self.admission_counter,
                authority="reserved_account", paper_execution=True,
                mark_times={symbol: recovered.reservations.marked_at
                            for symbol in recovered.reservations.prices},
            )
            self._last_order_reconciliation_at = time.monotonic()
            return recovered.reconciled_orders
        except Exception as exc:
            self._recovery_failure = str(exc)
            self._stop = True
            raise

    def apply_paper_execution_update(
        self, *, order: Mapping[str, object], response: Mapping[str, object],
    ) -> bool:
        """Apply a confirmed broker update between cycles to the recovered owner.

        A broker adapter may deliver duplicate or delayed updates here. This
        boundary never queries broker balances and never submits another order.
        """
        if self.recovered_account is None or self._paper_admission is None or self._paper_portfolio is None:
            raise ValueError("Paper execution requires completed startup recovery")
        with self._paper_admission.lock:
            try:
                return apply_confirmed_paper_execution(
                    owner=self._paper_admission, portfolio=self._paper_portfolio,
                    history=self.recovered_account.history, event_store=self._event_store,
                    strategy_id=resolve_strategy_id(self._strategy, self._config.strategy_id),
                    order=order, response=response,
                )
            except PaperReconciliationRequired as exc:
                self._recovery_failure = str(exc)
                self._stop = True
                raise

    def _maybe_reconcile_orders(self, *, run_id: str, force: bool = False) -> None:
        """Periodically reconcile local open orders with the broker when supported."""
        interval = getattr(self._config, "trader_service_order_reconciliation_interval_seconds", 0)
        paper_account = self._config.broker_type.lower() == "alpaca"
        reconciler = self._recover_account if paper_account else getattr(self._broker, "reconcile_orders", None)
        now = time.monotonic()
        decision = decide_order_reconciliation(
            interval_seconds=interval,
            reconciler_available=callable(reconciler),
            now_monotonic=now,
            last_reconciliation_at=self._last_order_reconciliation_at,
            force=force,
        )
        if not decision.should_reconcile:
            return
        operational_event(
            'trader.runtime.service.broker_refresh_reason_periodic_order_reconciliation',
            'Broker refresh reason=periodic_order_reconciliation',
            level='INFO',
            fields={
                'run_id': run_id,
                'interval_seconds': decision.interval_seconds,
            },
        )
        try:
            assert callable(reconciler)
            updates = reconciler()
        except Exception:  # pragma: no cover - broker dependent
            operational_event(
                'trader.runtime.service.periodic_order_reconciliation_failed',
                'Periodic order reconciliation failed',
                level='ERROR',
            )
            return
        self._last_order_reconciliation_at = now
        operational_event(
            'trader.runtime.service.periodic_order_reconciliation_complete',
            'Periodic order reconciliation complete',
            level='INFO',
            fields={
                'updates': updates if paper_account else len(updates or ()),
            },
        )

    def _consume_operator_commands(self) -> None:
        """Apply queued human operator requests at a safe runtime boundary."""
        try:
            outcomes = consume_pending_operator_commands(
                self._event_store,
                stop_callback=self.stop,
                broker=self._broker,
                reconcile_callback=self._recover_account if self._config.broker_type.lower() == "alpaca" else None,
            )
        except Exception:  # pragma: no cover - storage/runtime dependent
            operational_event(
                'trader.runtime.service.operator_command_polling_unavailable',
                'Operator command polling unavailable',
                level='WARNING',
            )
            return
        if outcomes and self._control_refresher is not None:
            self._control_refresher.refresh()
        for outcome in outcomes:
            operational_event(
                'trader.runtime.service.operator_command_applied',
                'Operator command applied',
                level='INFO',
                fields={
                    'command_id': outcome.command_id,
                    'status': outcome.status,
                    'code': outcome.outcome_code,
                },
            )

    def _start_control_worker(self) -> None:
        """Own a separate read-only PostgreSQL connection for control freshness."""
        connection = getattr(self._event_store, "connection", lambda: None)()
        self._control_refresher = ControlRefresher(
            self._control, PostgresControlReader(connection),
            interval_seconds=self._config.trader_service_control_refresh_interval_seconds,
        )
        self._control_refresher.start()

    def _start_metrics_worker(self, *, run_id: str) -> None:
        """Start background metrics sampling if configured."""
        settings = resolve_metrics_worker_settings(self._config, run_id=run_id)
        if settings is None:
            return
        operational_event(
            'trader.runtime.service.metrics_worker_using_event_store_portfolio_snapshots',
            'Metrics worker using event-store portfolio snapshots',
            level='INFO',
        )
        self._metrics_worker = MetricsWorker(
            event_store=self._event_store,
            symbols=settings.symbols,
            asset_class=settings.asset_class,
            interval_seconds=settings.interval_seconds,
            window_seconds=settings.window_seconds,
            run_id=settings.run_id,
            persist_snapshots=settings.persist_snapshots,
            broker=None,
        )
        self._metrics_worker.start()

    def _stop_metrics_worker(self) -> None:
        """Stop the metrics worker if running."""
        if self._metrics_worker is not None:
            self._metrics_worker.stop()
            self._metrics_worker.join(timeout=2.0)
            self._metrics_worker = None


def _safe_run_cycle(
    event_store: EventStore,
    config: Config,
    *,
    run_id: str,
    run_type: str,
    strategy: Strategy | None = None,
    risk_manager: RiskManager | None = None,
    broker: Broker | None = None,
    control: ControlState | None = None,
    risk_history: RiskHistory | None = None,
    admission_counter: SessionAdmissionCounter | None = None,
    admission_state: AccountAdmissionState | None = None,
    coordinator: CycleCoordinator | None = None,
    portfolio: Portfolio | None = None,
) -> None:
    """Run a full-symbol cycle and contain failures inside the service loop."""
    try:
        portfolio = portfolio if portfolio is not None else Portfolio.from_event_store(event_store)
        if resolve_portfolio_source(config, None) == "alpaca":
            operational_event(
                'trader.runtime.service.trader_service_cached_portfolio_state',
                'Trader service cached portfolio state',
                level='INFO',
                fields={
                    'positions': len(portfolio.positions),
                    'cash': portfolio.cash_balance,
                },
            )
        else:
            _log_portfolio_state(portfolio)
        run_cycle(
            event_store=event_store,
            config=config,
            run_id=run_id,
            run_type=run_type,
            strategy=strategy,
            risk_manager=risk_manager,
            broker=broker,
            control=control,
            risk_history=risk_history,
            admission_counter=admission_counter,
            admission_state=admission_state,
            coordinator=coordinator,
            portfolio=portfolio,
        )
    except Exception as exc:
        operational_event(
            'trader.runtime.service.trading_cycle_failed',
            'Trading cycle failed',
            level='ERROR',
            fields={'reason': str(exc)},
        )
        if admission_state is not None and admission_state.paper_reconciliation_required:
            raise PaperReconciliationRequired(admission_state.paper_reconciliation_required) from exc


def _safe_run_cycle_for_notify(
    event_store: EventStore,
    config: Config,
    *,
    notify_data: Mapping[str, object],
    run_id: str,
    run_type: str,
    strategy: Strategy | None = None,
    risk_manager: RiskManager | None = None,
    broker: Broker | None = None,
    control: ControlState | None = None,
    risk_history: RiskHistory | None = None,
    admission_counter: SessionAdmissionCounter | None = None,
    admission_state: AccountAdmissionState | None = None,
    coordinator: CycleCoordinator | None = None,
    portfolio: Portfolio | None = None,
) -> None:
    """Run a notification-scoped cycle and contain failures inside realtime mode."""
    try:
        portfolio = portfolio if portfolio is not None else Portfolio.from_event_store(event_store)
        if resolve_portfolio_source(config, None) == "alpaca":
            operational_event(
                'trader.runtime.service.trader_service_cached_portfolio_state',
                'Trader service cached portfolio state',
                level='INFO',
                fields={
                    'positions': len(portfolio.positions),
                    'cash': portfolio.cash_balance,
                },
            )
        else:
            _log_portfolio_state(portfolio)
        event_config = build_notify_cycle_config(config, notify_data)
        run_cycle(
            event_store=event_store,
            config=event_config,
            run_id=run_id,
            run_type=run_type,
            market_data_source=NoOpMarketDataSource(),
            ingest_market_data=False,
            portfolio=portfolio,
            strategy=strategy,
            risk_manager=risk_manager,
            broker=broker,
            control=control,
            risk_history=risk_history,
            admission_counter=admission_counter,
            admission_state=admission_state,
            coordinator=coordinator,
        )
    except Exception as exc:
        operational_event(
            'trader.runtime.service.trading_cycle_failed_for_market_data_notify',
            'Trading cycle failed for market data notify',
            level='ERROR',
        )
        if admission_state is not None and admission_state.paper_reconciliation_required:
            raise PaperReconciliationRequired(admission_state.paper_reconciliation_required) from exc


def _log_portfolio_state(portfolio: Portfolio) -> None:
    """Log portfolio cash and position count without serializing account payloads."""
    if not portfolio.positions:
        operational_event(
            'trader.runtime.service.trader_service_portfolio',
            'Trader service portfolio',
            level='INFO',
            fields={
                'cash': portfolio.cash_balance,
            },
        )
        return
    operational_event(
        'trader.runtime.service.trader_service_portfolio',
        'Trader service portfolio',
        level='INFO',
        fields={
            'cash': portfolio.cash_balance,
            'positions': len(portfolio.positions),
        },
    )


def _maybe_seed_portfolio(
    event_store: EventStore,
    config: Config,
    config_snapshot: Mapping[str, object] | None,
    *,
    run_id: str,
) -> None:
    """Seed an initial portfolio for realtime trading when configured."""
    portfolio_source = resolve_portfolio_source(config, config_snapshot)
    seed_config = resolve_initial_portfolio_seed_config(
        portfolio_source=portfolio_source,
        config_snapshot=config_snapshot,
    )
    if seed_config.reason == "portfolio_source_alpaca":
        operational_event(
            'trader.runtime.service.portfolio_seed_skipped_portfolio_source_alpaca',
            'Portfolio seed skipped; portfolio_source=alpaca',
            level='INFO',
        )
        return
    if not seed_config.should_inspect_existing:
        return
    existing = Portfolio.from_event_store(event_store)
    seed_decision = build_initial_portfolio_seed(
        seed_config=seed_config,
        existing_positions_count=len(existing.positions),
        existing_cash_balance=existing.cash_balance,
    )
    if seed_decision.reason == "existing_state":
        operational_event(
            'trader.runtime.service.portfolio_seed_skipped_existing_state',
            'Portfolio seed skipped; existing state',
            level='INFO',
            fields={
                'positions': len(existing.positions),
                'cash': existing.cash_balance,
            },
        )
        return
    if not seed_decision.should_seed:
        return
    portfolio = Portfolio(
        positions={position.symbol: position for position in seed_decision.positions},
        cash_balance=seed_decision.cash,
    )
    snapshot = portfolio.snapshot(
        asof_ts=datetime.now(timezone.utc),
        run_id=run_id,
        session_id=run_id,
    )
    persist_portfolio_snapshot(snapshot, event_store)
    operational_event(
        'trader.runtime.service.seeded_initial_portfolio',
        'Seeded initial portfolio',
        level='INFO',
        fields={
            'positions': len(seed_decision.positions),
            'cash': seed_decision.cash,
        },
    )


def _resolve_channel(channel: str) -> str:
    """Validate a Postgres NOTIFY channel name with a safe fallback."""
    resolution = resolve_notify_channel(channel)
    if not resolution.valid:
        operational_event(
            'trader.runtime.service.invalid_notify_channel_falling_back_to_market_data',
            'Invalid notify channel; falling back to market_data',
            level='WARNING',
        )
    return resolution.channel


def _install_signal_handlers(service: TraderService) -> None:
    """Attach signal handlers to stop the service cleanly."""

    def _handle_signal(signum: int, _frame: object) -> None:
        """Translate process signals into a graceful service stop request."""
        operational_event(
            'trader.runtime.service.shutdown_signal_received',
            'Shutdown signal received',
            level='INFO',
        )
        service.stop()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)


if __name__ == "__main__":
    raise SystemExit(
        "trader.runtime.service is a library module. "
        "Use run_trader_service.py (external entrypoint) to start the service."
    )
