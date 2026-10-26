"""Backtest execution, accounting, export, and persistence helpers.

The module replays historical bars through the same `run_cycle` path used by
live trading, but supplies deterministic market data, an internal paper broker,
and frozen execution assumptions so research runs can be reproduced and audited.
"""

from __future__ import annotations

from trader.operational import operational_event

import argparse
from copy import deepcopy
from dataclasses import replace
from .evidence import ReplayEventStore
from .completion import BacktestCompletion, completion_payload, require_completion_boundary
from ..event_store.evidence.models import CommitReceipt
from ..event_store.evidence.retention import ReplayRetention
from datetime import datetime, timezone
from time import perf_counter
from trader_logging import RuntimeLogger, resolve_config, bind_context, capture_context
from trader.diagnostics import replay_diagnostics, fact, progress
from typing import Callable, Mapping, Sequence

from ..config import Config
from ..cycle import CycleCoordinator, run_cycle
from ..market_data.availability import completed_bar, fixed_bar_duration
from ..event_store import EventStore, build_event_store
from ..identifiers import deterministic_run_session_id
from trader.market_data.equity.snapshots import EquitySnapshot
from ..portfolio import EquityAccountActions, PortfolioState, Position
from ..portfolio.financing import CashFinancingPolicy, retain_cash_financing_policy
from .cash_financing import CashFinancingReplay
from .short_financing import ShortFinancingReplay
from ..portfolio.financing import ShortBorrowPolicy, retain_short_borrow_policy
from .execution.terminal import TerminalPositionPolicy, funded_nav, record_account_boundary, apply_terminal_policy
from ..strategies import StrategyHost as Strategy
from ..strategies import Strategy as PortableStrategy, StrategyHost as PortableStrategyHost
from ..risk import RiskManager
from ..control import ControlState
from ..risk.history import HistoryLimits, RiskHistory
from ..risk.history.serialization import requirement_payload
from ..cycle.risk_history import RiskHistoryEventStore
from ..cycle.admission import AccountAdmissionState
from ..portfolio.reservations import ReservationPolicy
from ..strategy_metadata import resolve_strategy_info
from ..market_data.queries.runtime import load_bar_window
from .data import (
    BacktestMarketDataSource,
    _build_data_sources,
)
from .execution import RecordedOpenIndex, RecordedOpenPolicy
from .execution.pending import PendingRecordedOpenBroker
from .recent_bars import InMemoryRecentBarReader
from .account_actions import AccountActionReplay
from .data_queries import _build_symbol_schedule
from .benchmark import (
    _build_buy_hold_baseline,
    _compute_equity,
    _compute_holdings_equity,
)
from .models import (
    BacktestAssumptions,
    BacktestEvidenceCoverage,
    BacktestResult,
    BacktestSpec,
    EquityPoint,
    TradeStats as _TradeStats,
)
from .performance import (
    _build_performance_summary,
    _build_relative_metrics,
)
from .persistence import _compute_trade_stats
from .portfolio_state import (
    _build_initial_portfolio,
    _build_portfolio_summary,
    _fill_initial_avg_prices,
    _filter_positions,
    _seed_positions,
)
from .result_builders import (
    _build_completed_backtest_result,
    _build_empty_backtest_result,
)
from .review_scope import build_backtest_review_scope, build_backtest_variant
from .trade_accounting import _empty_trade_stats
from .results import (
    _log_backtest_result,
)
from .runtime_planning import (
    _build_backtest_runtime_config,
    _build_symbol_runtime_configs,
    _count_scheduled_symbol_runs,
    _normalize_backtest_symbols,
    _resolve_backtest_asset_class,
    _resolve_effective_replay_limit,
    _signal_lookback_window,
)
from .replay import _PriceState
from .runtime import (
    _build_backtest_broker,
)


class BacktestRunner:
    """Replay historical bars through the production cycle orchestration.

    The runner loads bars, seeds initial portfolio state, creates an internal
    broker from assumptions, invokes `run_cycle` for each replay timestamp, and
    aggregates persisted events into performance, trade, and portfolio summaries.
    Strategy and risk dependencies are injected so backtests exercise the same
    contracts as live trading without constructing hidden defaults.
    """

    def __init__(
        self,
        config: Config,
        spec: BacktestSpec,
        *,
        strategy: Strategy,
        risk_manager: RiskManager,
        symbols: Sequence[str] | None = None,
        asset_class: str | None = None,
        event_store: EventStore | None = None,
        initial_positions: Sequence[Position] | None = None,
        initial_cash: float | None = None,
        config_snapshot: Mapping[str, object] | None = None,
        assumptions: BacktestAssumptions | None = None,
        run_id: str | None = None,
        started_at: datetime | None = None,
        data_snapshot: EquitySnapshot | None = None,
        account_actions: EquityAccountActions | None = None,
        execution_policy: RecordedOpenPolicy | None = None,
        cash_financing: CashFinancingPolicy | None = None,
        terminal_position_policy: TerminalPositionPolicy | None = None,
        rebalance_execution_policy: str = "independent_legs",
        short_borrow_policy: ShortBorrowPolicy | None = None,
        risk_history_limits: HistoryLimits = HistoryLimits(),
        reservation_policy: ReservationPolicy | None = None,
        control: ControlState | None = None,
    ) -> None:
        """Configure a reproducible backtest run.

        Args:
            config: Runtime config used as the base for event store, symbols,
                asset class, and timeframe settings.
            spec: Replay window and timeframe.
            strategy: Injected strategy instance to execute.
            risk_manager: Injected risk manager or pipeline for candidate orders.
            symbols: Optional symbol override; defaults to config symbols.
            asset_class: Optional asset-class override.
            event_store: Optional store, typically a test or research store.
            initial_positions: Positions to seed before the first cycle.
            initial_cash: Cash balance to seed before the first cycle.
            config_snapshot: Optional config payload recorded with run metadata.
            assumptions: Execution/data assumptions for broker and pricing.
            run_id: Optional deterministic run ID supplied by a caller.
            started_at: Optional start timestamp for reproducible metadata.
            data_snapshot: Exact retained equity inputs, replacing mutable bar reads.
            account_actions: Explicit raw-price corporate-action account policy.
            execution_policy: Optional exact recorded-open pending-order convention.
            cash_financing: Explicit covered rates and settlement for cash/financing accrual.
            terminal_position_policy: Explicit funded-capital and terminal exit convention.
            rebalance_execution_policy: Independent legs or complete research baskets.
            short_borrow_policy: Explicit conditional borrowing, collateral and fee assumptions.
            control: Optional replay-local host control; global paper authority is rejected.
            risk_history_limits: Explicit bounded terminal/active risk-state capacity for this run.
            reservation_policy: Independent funded/credit/borrow constraints. Omission explicitly
                labels unconstrained research; existing financed/complete-book execution guards remain active.

        Raises:
            ValueError: If strategy or risk manager dependencies are missing.
        """
        if control is not None and not control.replay:
            raise ValueError("Backtests require replay-local control authority")
        self._control = control
        if reservation_policy is not None and not isinstance(reservation_policy, ReservationPolicy):
            raise ValueError("reservation_policy must be an explicit ReservationPolicy")
        self._reservation_policy = reservation_policy or ReservationPolicy(capital="unconstrained", allow_unborrowed_shorts=True)
        self._risk_history_limits = risk_history_limits
        self._spec = spec
        self._symbols = _normalize_backtest_symbols(symbols, config_symbols=config.market_data_symbols)
        self._asset_class = _resolve_backtest_asset_class(
            asset_class,
            config_asset_class=config.market_data_asset_class,
        )
        if data_snapshot is not None and self._asset_class != "stocks":
            raise ValueError("Equity snapshots require the stocks asset class")
        if account_actions is not None and (data_snapshot is None
                or data_snapshot.snapshot_id != account_actions.snapshot_id
                or data_snapshot.source.adjustment != "raw"
                or account_actions.security_symbols != tuple(sorted(
                    (security, symbol) for symbol, security in data_snapshot.source.security_ids))):
            raise ValueError("Account actions require their exact raw retained snapshot")
        if execution_policy is not None and data_snapshot is not None and data_snapshot.source.adjustment != "raw":
            raise ValueError("Recorded-open execution requires raw retained prices")
        if execution_policy is not None and not (config.log_order_events and config.log_fill_events and config.log_position_snapshots):
            raise ValueError("Recorded-open execution requires order, fill and complete account logging")
        if cash_financing is not None:
            if execution_policy is None or initial_cash is None:
                raise ValueError("Cash financing requires declared initial cash and chronological recorded-open execution")
            cash_financing.validate_window(spec.start, spec.end)
            if short_borrow_policy is None:
                cash_financing.validate_account(PortfolioState({p.symbol: p for p in (initial_positions or ())}, float(initial_cash)))
        if terminal_position_policy is not None:
            if initial_cash is None or execution_policy is None or not self._symbols:
                raise ValueError("Terminal policy requires declared initial cash and recorded-open execution")
            if any(p.symbol not in self._symbols for p in (initial_positions or ())):
                raise ValueError("Funded account scope must include every initial holding")
        if rebalance_execution_policy not in {"independent_legs", "complete_basket"}:
            raise ValueError("Unknown rebalance execution policy")
        if rebalance_execution_policy == "complete_basket" and (execution_policy is None
                or data_snapshot is None or not config.log_signal_events):
            raise ValueError("Complete baskets require recorded-open execution, retained inputs and target-plan logging")
        self._rebalance_execution_policy = rebalance_execution_policy
        self._terminal_position_policy = terminal_position_policy
        if short_borrow_policy is not None:
            if cash_financing is None or terminal_position_policy is None or data_snapshot is None:
                raise ValueError("Short accounts require explicit cash financing, terminal policy and retained raw inputs")
            short_borrow_policy.validate_window(spec.start, spec.end)
            source_mapping = {(security, symbol) for symbol, security in data_snapshot.source.security_ids}
            if not set(short_borrow_policy.security_symbols) <= source_mapping:
                raise ValueError("Short-loan identities must match the retained capture")
        self._short_borrow_policy = short_borrow_policy
        self._cash_financing = cash_financing
        self._execution_policy = execution_policy
        self._account_actions = account_actions
        self._data_snapshot = data_snapshot
        self._data_snapshot_id = data_snapshot.snapshot_id if data_snapshot is not None else None
        self._event_store = event_store or build_event_store(config)
        if account_actions is not None and not self._event_store.supports_admitted_events(
                ("account_action_events", "position_snapshots", "portfolio_snapshots")):
            raise ValueError("Account-action replay requires atomic admitted ledger and snapshot writes")
        if cash_financing is not None and not self._event_store.supports_admitted_events(
                ("cash_financing_policies", "cash_accrual_events", "position_snapshots", "portfolio_snapshots")):
            raise ValueError("Cash financing requires atomic admitted policy, charge and account retention")
        if terminal_position_policy is not None and not self._event_store.supports_admitted_events(
                ("backtest_account_boundaries", "position_snapshots", "portfolio_snapshots")):
            raise ValueError("Funded terminal policies require atomic admitted boundary/account retention")
        if short_borrow_policy is not None and not self._event_store.supports_admitted_events(
                ("short_borrow_policies", "borrow_charge_events", "cash_accrual_events", "portfolio_snapshots", "position_snapshots")):
            raise ValueError("Short accounts require atomic admitted loan and account evidence")
        self._owns_event_store = event_store is None
        self._initial_positions = list(initial_positions) if initial_positions else []
        self._initial_cash = float(initial_cash) if initial_cash is not None else 0.0
        self._config_snapshot = config_snapshot
        self._assumptions = assumptions or BacktestAssumptions()
        if self._assumptions.fill_model != "full_fill":
            raise ValueError("Unsupported fill model; select RecordedOpenPolicy explicitly for later prices")
        if self._assumptions.latency_ms != 0:
            raise ValueError("Use recorded-open delay intervals instead of timestamp-only latency")
        self._run_id = run_id
        self._started_at = started_at
        if strategy is None:
            raise ValueError("BacktestRunner requires an injected strategy instance.")
        if risk_manager is None:
            raise ValueError("BacktestRunner requires an injected risk manager instance.")
        if isinstance(strategy, PortableStrategy):
            strategy = PortableStrategyHost(
                strategy,
                symbols=self._symbols,
                asset_class=self._asset_class,
                timeframe=spec.timeframe,
            )
        self._strategy = strategy
        self._risk_manager = risk_manager
        self._config = _build_backtest_runtime_config(
            config,
            symbols=self._symbols,
            asset_class=self._asset_class,
            timeframe=spec.timeframe,
        )

    def _reservation_policy_payload(self) -> dict[str, object]:
        policy = self._reservation_policy
        return {"capital": policy.capital, "credit_limit": policy.credit_limit,
                "max_gross_notional": policy.max_gross_notional,
                "allow_unborrowed_shorts": policy.allow_unborrowed_shorts,
                "short_borrow": policy.short_borrow.to_dict() if policy.short_borrow else None}

    def _evidence_coverage(self, *, replayed: bool) -> BacktestEvidenceCoverage:
        """Describe which optional event streams were enabled for this run."""
        def status(enabled: bool) -> str:
            if not replayed:
                return "not_applicable"
            return "recorded" if enabled else "not_recorded"

        return BacktestEvidenceCoverage(
            signal_events=status(self._config.log_signal_events),
            order_events=status(self._config.log_order_events),
            fill_events=status(self._config.log_fill_events),
            position_snapshots=status(self._config.log_position_snapshots),
        )

    def run(self, *, log_cycle_details: bool = False,
            progress_callback: Callable[[int, int, datetime | None], None] | None = None,
            runtime_logger: RuntimeLogger | None = None) -> BacktestResult:
        """Replay with scoped structured diagnostics and unchanged accounting.

        Args:
            log_cycle_details: Include cycle-level events when the sink enables DEBUG.
            progress_callback: Existing execution progress/lease callback.
            runtime_logger: Application-owned sink; None uses common stderr settings.
                An injected CRITICAL threshold silences ordinary replay diagnostics.

        Returns:
            The canonical backtest result; diagnostic failures do not alter execution.
        """
        from uuid import uuid4
        self._session_started = False
        self._run_snapshot = None
        elapsed_start = perf_counter()
        started_at = self._started_at or datetime.now(timezone.utc)
        run_id = self._run_id or deterministic_run_session_id("backtest", started_at)
        sink = runtime_logger if runtime_logger is not None else RuntimeLogger("trader.backtest", resolve_config())
        with bind_context(operation_id=capture_context().get("operation_id") or "backtest_" + uuid4().hex):
            with replay_diagnostics(sink, details=log_cycle_details, run_id=run_id), CycleCoordinator() as coordinator:
                fact("backtest.started", "Backtest started", asset_class=self._asset_class,
                     symbol_count=len(self._symbols), timeframe=self._spec.timeframe,
                     start=self._spec.start.isoformat(), end=self._spec.end.isoformat())
                try:
                    result = self._run(coordinator=coordinator, progress_callback=progress_callback,
                                       started_at=started_at, run_id=run_id,
                                       elapsed_start=elapsed_start)
                    coordinator.close()
                    if self._owns_event_store:
                        self._event_store.close()
                    result = replace(result, duration_seconds=perf_counter() - elapsed_start)
                    _log_backtest_result(result)
                    return result
                except BaseException as exc:
                    try:
                        if self._session_started:
                            self._finish_session(run_id, started_at, status="failed", error=str(exc))
                            self._event_store.flush()
                    except BaseException:
                        fact("backtest.failure_not_persisted", "Failed attempt status could not be confirmed",
                             level="ERROR")
                    if self._owns_event_store:
                        try:
                            self._event_store.close()
                        except BaseException:
                            pass  # Preserve the original failure; no success is reported.
                    fact("backtest.failed", "Backtest did not complete", level="ERROR",
                         duration_seconds=perf_counter() - elapsed_start,
                         error_code="cancelled" if isinstance(exc, (KeyboardInterrupt, SystemExit)) else "execution_failed")
                    raise

    def _run(
        self,
        *,
        coordinator: CycleCoordinator,
        started_at: datetime,
        run_id: str,
        elapsed_start: float,
        progress_callback: Callable[[int, int, datetime | None], None] | None = None,
    ) -> BacktestResult:
        """Execute the replay and aggregate persisted accounting evidence.

        The method loads historical bars, derives replay timestamps, records a
        run session, seeds initial portfolio state, and executes one production
        cycle per timestamp. It then reads order/fill/portfolio events back from
        the event store to compute trade statistics, equity curves, benchmark
        comparisons, warnings, and final position summaries.

        Args:
            progress_callback: Optional callback receiving completed count, total
                count, and current replay timestamp.

        Returns:
            Serializable `BacktestResult` containing performance, accounting,
            provenance, warnings, and final portfolio state.
        """
        warnings: list[str] = []
        strategy_info = resolve_strategy_info(self._strategy, fallback_id=self._config.strategy_id)
        strategy_id = strategy_info.strategy_id
        variant = build_backtest_variant(
            strategy_id=strategy_info.strategy_id,
            strategy_version=strategy_info.version,
            parameters=strategy_info.parameters,
        )
        if not self._symbols:
            fact("backtest.empty", "No symbols configured for backtest", level="WARNING", reason_code="no_symbols")
            now = datetime.now(timezone.utc)
            return _build_empty_backtest_result(
                asset_class=self._asset_class,
                symbols=self._symbols,
                timeframe=self._spec.timeframe,
                assumptions=self._assumptions,
                run_id=run_id,
                timestamp=now,
                duration_seconds=perf_counter() - elapsed_start,
                warning="No symbols configured for backtest.",
                evidence_coverage=self._evidence_coverage(replayed=False),
                review_scope=build_backtest_review_scope(
                    data_snapshot_id=self._data_snapshot_id,
                    account_action_policy=self._account_actions.to_dict() if self._account_actions else None,
                    execution_policy=self._execution_policy.to_dict() if self._execution_policy else None,
                    cash_financing_policy=self._cash_financing.to_dict() if self._cash_financing else None,
                    terminal_position_policy=self._terminal_position_policy.to_dict() if self._terminal_position_policy else None,
                    rebalance_execution_policy=self._rebalance_execution_policy,
                    short_borrow_policy=self._short_borrow_policy.to_dict() if self._short_borrow_policy else None,
                    reservation_policy=self._reservation_policy_payload(),
                    asset_class=self._asset_class,
                    symbols=self._symbols,
                    timeframe=self._spec.timeframe,
                    replay_start=self._spec.start,
                    replay_end=self._spec.end,
                    bars_by_symbol={},
                    initial_cash=self._initial_cash,
                    initial_positions=self._initial_positions,
                    assumptions=self._assumptions,
                ),
                variant=variant,
            )
        if self._spec.start > self._spec.end:
            raise ValueError("Backtest start must be <= end")

        lookback = _signal_lookback_window(self._strategy)
        if self._data_snapshot is not None:
            load_end = self._spec.end
            if self._execution_policy is not None:
                duration = fixed_bar_duration(self._spec.timeframe)
                capture_end = self._data_snapshot.end
                if self._data_snapshot.source.timestamp_convention == "interval_start":
                    capture_end += duration
                load_end = min(self._spec.end + duration, capture_end)
            bars_by_symbol = self._data_snapshot.replay_bars(
                symbols=self._symbols, timeframe=self._spec.timeframe,
                start=self._spec.start, end=load_end, lookback_bars=lookback,
            )
        else:
            bars_by_symbol = load_bar_window(
                self._event_store, self._asset_class, self._symbols,
                self._spec.timeframe, self._spec.start - fixed_bar_duration(self._spec.timeframe), self._spec.end,
                lookback_bars=lookback,
            )
        bars_by_symbol = {
            symbol: [completed_bar(bar, self._spec.timeframe) for bar in bars]
            for symbol, bars in bars_by_symbol.items()
        }
        recent_bar_reader = InMemoryRecentBarReader(
            bars_by_symbol=bars_by_symbol,
            asset_class=self._asset_class,
            timeframe=self._spec.timeframe,
        )
        symbol_schedule = _build_symbol_schedule(bars_by_symbol, self._spec.start, self._spec.end)
        action_replay = None
        if self._account_actions is not None:
            action_replay = AccountActionReplay(self._account_actions, start=self._spec.start,
                                               end=self._spec.end, bars_by_symbol=bars_by_symbol)
            symbol_schedule = action_replay.eligible_schedule(symbol_schedule, bars_by_symbol)
            warnings.append("Action-aware replay omits the frictionless benchmark; a matched account baseline is required.")
        timestamps = sorted(symbol_schedule.keys())
        evaluation_scope = self._strategy.evaluation_scope
        if evaluation_scope not in {"per_symbol", "universe_snapshot"}:
            raise ValueError(f"unsupported strategy evaluation scope: {evaluation_scope}")
        if evaluation_scope == "universe_snapshot":
            expected_symbols = set(self._symbols)
            incomplete = [
                ts for ts in timestamps if set(symbol_schedule.get(ts, ())) != expected_symbols
            ]
            if incomplete:
                warnings.append(
                    f"Skipped {len(incomplete)} incomplete universe timestamps; exact symbol alignment is required."
                )
            timestamps = [
                ts for ts in timestamps if set(symbol_schedule.get(ts, ())) == expected_symbols
            ]
        if action_replay is not None and action_replay.actions and (
                not timestamps or action_replay.actions[-1].effective_at >= timestamps[-1]):
            raise ValueError("Account actions require a subsequent eligible decision and valuation timestamp")
        if not timestamps and self._terminal_position_policy is not None:
            raise ValueError("Funded replay requires admitted market observations")
        if not timestamps:
            fact("backtest.empty", "No bars found for backtest window", level="WARNING", reason_code="no_bars")
            now = datetime.now(timezone.utc)
            return _build_empty_backtest_result(
                asset_class=self._asset_class,
                symbols=self._symbols,
                timeframe=self._spec.timeframe,
                assumptions=self._assumptions,
                run_id=run_id,
                timestamp=now,
                duration_seconds=perf_counter() - elapsed_start,
                warning="No bars found for backtest window.",
                evidence_coverage=self._evidence_coverage(replayed=False),
                review_scope=build_backtest_review_scope(
                    data_snapshot_id=self._data_snapshot_id,
                    account_action_policy=self._account_actions.to_dict() if self._account_actions else None,
                    execution_policy=self._execution_policy.to_dict() if self._execution_policy else None,
                    cash_financing_policy=self._cash_financing.to_dict() if self._cash_financing else None,
                    terminal_position_policy=self._terminal_position_policy.to_dict() if self._terminal_position_policy else None,
                    rebalance_execution_policy=self._rebalance_execution_policy,
                    short_borrow_policy=self._short_borrow_policy.to_dict() if self._short_borrow_policy else None,
                    reservation_policy=self._reservation_policy_payload(),
                    asset_class=self._asset_class,
                    symbols=self._symbols,
                    timeframe=self._spec.timeframe,
                    replay_start=self._spec.start,
                    replay_end=self._spec.end,
                    bars_by_symbol=bars_by_symbol,
                    initial_cash=self._initial_cash,
                    initial_positions=self._initial_positions,
                    assumptions=self._assumptions,
                ),
                variant=variant,
            )

        count = 0
        limit = self._spec.max_runs
        failed = 0
        equity_curve: list[EquityPoint] = []
        benchmark_curve: list[EquityPoint] = []
        exposure_samples: list[tuple[float, float, float | None]] = []
        price_state = _PriceState(
            bars_by_symbol,
            allow_price_carry_forward=self._assumptions.data.allow_price_carry_forward,
        )
        fact("backtest.assumptions", "Resolved execution assumptions",
             fill_model=self._assumptions.fill_model, latency_ms=self._assumptions.latency_ms,
             fee_fixed=self._assumptions.fees.fixed_per_order, fee_bps=self._assumptions.fees.bps,
             fee_min=self._assumptions.fees.minimum_fee, slippage_bps=self._assumptions.slippage.bps,
             allow_latest_prior_bar=self._assumptions.data.allow_latest_prior_bar,
             allow_price_carry_forward=self._assumptions.data.allow_price_carry_forward,
             latest_prior_max_age_seconds=self._assumptions.data.latest_prior_max_age_seconds,
             decision_clock=self._assumptions.data.decision_clock, performance_clock=self._assumptions.data.performance_clock)
        admission_prices = _PriceState(bars_by_symbol,
                                      allow_price_carry_forward=self._assumptions.data.allow_price_carry_forward)
        strategy = self._strategy
        risk_manager = self._risk_manager
        control = self._control or ControlState(replay=True)
        history = RiskHistory(account_id=run_id, run_id=run_id, inception=self._spec.start,
                              requirements=risk_manager.history_requirements(), limits=self._risk_history_limits)
        replay_store = ReplayEventStore(self._event_store, ReplayRetention(run_id, history,
            capacity=self._risk_history_limits.active_capacity))
        lifecycle_store = RiskHistoryEventStore(replay_store, history,
                                               strategy_id=strategy_id, effective_at=self._spec.start)
        history_metadata = {"terminal_capacity": self._risk_history_limits.terminal_capacity,
                            "active_capacity": self._risk_history_limits.active_capacity,
                            "max_horizon_seconds": self._risk_history_limits.max_horizon.total_seconds(),
                            "requirements": [requirement_payload(item) for item in history.requirements]}
        broker = _build_backtest_broker(self._assumptions)
        pending_broker = None
        short_replay = None
        if self._execution_policy is not None:
            pending_broker = PendingRecordedOpenBroker(policy=self._execution_policy,
                prices=RecordedOpenIndex(bars_by_symbol), fill_broker=broker, store=lifecycle_store,
                account_guard=(lambda state, at, prices: short_replay.admission_reason(state, at, prices))
                    if self._short_borrow_policy is not None else
                    ((lambda state, at, prices: self._cash_financing.validate_account(state)) if self._cash_financing else None),
                complete_baskets=self._rebalance_execution_policy == "complete_basket")
            broker = pending_broker
            warnings.append("Recorded-open fills are bar-reference assumptions, not guaranteed venue prices; matched delayed benchmark pending.")
        seeded_positions = _filter_positions(self._initial_positions, set(self._symbols))
        seeded_positions = _fill_initial_avg_prices(
            replay_store,
            self._asset_class,
            self._spec.timeframe,
            self._spec.start,
            seeded_positions,
            bars_by_symbol=bars_by_symbol,
        )
        portfolio = _build_initial_portfolio(seeded_positions, cash_balance=self._initial_cash)
        admission_state = AccountAdmissionState.start(portfolio=portfolio, run_id=run_id,
            timestamp=self._spec.start, policy=self._reservation_policy,
            active_capacity=self._risk_history_limits.active_capacity,
            terminal_capacity=self._risk_history_limits.terminal_capacity,
            slippage_bps=self._assumptions.slippage.bps, fee_fixed=self._assumptions.fees.fixed_per_order,
            fee_bps=self._assumptions.fees.bps, fee_minimum=self._assumptions.fees.minimum_fee,
            complete_basket=self._rebalance_execution_policy == "complete_basket")
        lifecycle_store.admission_state = admission_state
        if pending_broker is not None:
            pending_broker.admission_state = admission_state
        initial_prices = price_state.advance(self._spec.start) if self._terminal_position_policy else {}
        initial_nav = funded_nav(portfolio, initial_prices) if self._terminal_position_policy else None
        if self._short_borrow_policy is not None:
            short_replay = ShortFinancingReplay(self._cash_financing, self._short_borrow_policy,
                start=self._spec.start, end=self._spec.end, bars_by_symbol=bars_by_symbol,
                actions=self._account_actions, fill_marks=lambda: pending_broker.marks)
            self._short_borrow_policy.validate_account(PortfolioState(portfolio.positions, portfolio.cash_balance),
                                                       initial_prices, self._spec.start)
        replay_store.flush()
        connection = replay_store.connection()
        if connection is not None:
            require_completion_boundary(replay_store)
            existing = connection.execute("SELECT 1 FROM runs WHERE run_id=%s", (run_id,)).fetchone()
            if existing is not None:
                raise ValueError("Replay requires a fresh run ID; resume is not supported")
        persistence = replay_store.persistence_fields()
        binding = {"mode": "ordered" if replay_store.deferred else "synchronous",
                   "stream_id": persistence.get("stream_id"),
                   "after_sequence": persistence.get("accepted_sequence")}
        self._run_snapshot = {**deepcopy(dict(self._config_snapshot or {})), "risk_history": history_metadata,
                              "evidence_binding": binding, "account_admission": admission_state.provenance()}
        replay_store.record_run_session_start(
            run_id=run_id,
            run_type="backtest",
            started_at=started_at,
            strategy_id=strategy_id,
            config_snapshot=self._run_snapshot,
            mode=self._config.mode,
            symbols=self._symbols,
            timeframe=self._spec.timeframe,
            start_ts=self._spec.start,
            end_ts=self._spec.end,
        )
        replay_store.flush()  # Provenance must be durable before any simulation advances.
        self._session_started = True
        review_scope = build_backtest_review_scope(
            data_snapshot_id=self._data_snapshot_id,
            account_action_policy=self._account_actions.to_dict() if self._account_actions else None,
            execution_policy=self._execution_policy.to_dict() if self._execution_policy else None,
            cash_financing_policy=self._cash_financing.to_dict() if self._cash_financing else None,
            terminal_position_policy=self._terminal_position_policy.to_dict() if self._terminal_position_policy else None,
            rebalance_execution_policy=self._rebalance_execution_policy,
            short_borrow_policy=self._short_borrow_policy.to_dict() if self._short_borrow_policy else None,
            reservation_policy=self._reservation_policy_payload(),
            asset_class=self._asset_class,
            symbols=self._symbols,
            timeframe=self._spec.timeframe,
            replay_start=self._spec.start,
            replay_end=self._spec.end,
            bars_by_symbol=bars_by_symbol,
            initial_cash=self._initial_cash,
            initial_positions=seeded_positions,
            assumptions=self._assumptions,
        )
        benchmark_holdings = _build_buy_hold_baseline(
            symbols=self._symbols,
            initial_cash=self._initial_cash,
            initial_positions=seeded_positions,
            bars_by_symbol=bars_by_symbol,
            start=self._spec.start,
        )
        if seeded_positions or self._initial_cash:
            _seed_positions(
                replay_store,
                seeded_positions,
                asof_ts=self._spec.start,
                cash_balance=self._initial_cash,
                run_id=run_id,
            )
            operational_event(
                'trader.backtest.core.backtest_seeded_positions',
                'Backtest seeded positions',
                level='INFO',
                replay_detail=True,
                fields={
                    'count': len(seeded_positions),
                    'cash_balance': self._initial_cash,
                },
            )
        total_runs = (
            len(timestamps)
            if evaluation_scope == "universe_snapshot"
            else _count_scheduled_symbol_runs(symbol_schedule, timestamps)
        )
        effective_limit = _resolve_effective_replay_limit(total_bars=total_runs, max_runs=limit)
        fact("backtest.prepared", "Replay schedule prepared", total=effective_limit or total_runs, scope=evaluation_scope,
             cash_balance=portfolio.cash_balance, position_count=len(portfolio.positions))

        data_sources_by_symbol = _build_data_sources(
            bars_by_symbol=bars_by_symbol,
            asset_class=self._asset_class,
            timeframe=self._spec.timeframe,
            symbols=self._symbols,
            allow_latest_prior_bar=self._assumptions.data.allow_latest_prior_bar,
            latest_prior_max_age_seconds=self._assumptions.data.latest_prior_max_age_seconds,
            warnings=warnings,
        )
        configs_by_symbol = _build_symbol_runtime_configs(self._config, self._symbols)
        universe_data_source = BacktestMarketDataSource(
            bars_by_symbol=bars_by_symbol,
            asset_class=self._asset_class,
            timeframe=self._spec.timeframe,
            symbols=self._symbols,
            allow_latest_prior_bar=False,
            warnings=warnings,
        )
        if self._terminal_position_policy is not None:
            record_account_boundary(replay_store, run_id=run_id, kind="funded", timestamp=self._spec.start,
                portfolio=portfolio, policy=self._terminal_position_policy,
                details={"initial_nav": initial_nav, "initial_marks": initial_prices,
                         "data_snapshot_id": self._data_snapshot_id, "review_scope_id": review_scope.scope_fingerprint})
            equity_curve.append(EquityPoint(ts=self._spec.start, equity=initial_nav))
            valuation = _compute_equity(portfolio, initial_prices)
            exposure_samples.append((valuation.net_notional, valuation.gross_notional, valuation.invested_pct))
        financing_replay = None
        if self._cash_financing is not None:
            financing_replay = short_replay or CashFinancingReplay(self._cash_financing, start=self._spec.start, end=self._spec.end)
            if self._short_borrow_policy is not None:
                retain_short_borrow_policy(replay_store, self._short_borrow_policy, run_id=run_id)
                warnings.append("Short borrowing is conditional research; supplied/assumed availability does not establish historical deployability.")
            retain_cash_financing_policy(replay_store, self._cash_financing, run_id=run_id)
        trade_stats: _TradeStats | None = None
        decision_timestamps = set(timestamps)
        timeline = set(timestamps)
        if pending_broker is not None:
            timeline.update(self._execution_policy.target_at(ts) for ts in timestamps
                            if self._execution_policy.target_at(ts) <= self._spec.end)
            if action_replay is not None:
                timeline.update(action.effective_at for action in action_replay.actions)
            timeline.add(self._spec.end)
        if financing_replay is not None:
            timeline.update(financing_replay.daily_boundaries())
        if short_replay is not None:
            timeline.update(short_replay.extra_boundaries())
        final_marks = price_state.marks
        last_timestamp = self._spec.start
        try:
            for ts in sorted(timeline):
                lifecycle_store.set_clock(ts)
                last_timestamp = ts
                stop = False
                financed = False
                if financing_replay is not None:
                    financed = financing_replay.advance(ts, portfolio=portfolio, store=replay_store, run_id=run_id)
                if action_replay is not None:
                    applied = action_replay.apply_through(ts, event_store=replay_store,
                                                         portfolio=portfolio, run_id=run_id)
                    if applied and pending_broker is not None:
                        mapping = dict(action_replay.policy.security_symbols)
                        pending_broker.cancel(ts, portfolio, reason="corporate_action_discontinuity",
                            symbols={mapping[action.security_id] for action in applied})
                known_prices = admission_prices.advance(ts)
                admission_state.prepare(portfolio, known_prices, ts,
                    mark_times={symbol: mark[0] for symbol, mark in admission_prices.marks.items()})
                filled = False
                if pending_broker is not None:
                    filled = pending_broker.advance(ts, portfolio)
                    pending_broker.set_decision_time(ts)
                if evaluation_scope == "universe_snapshot" and ts in decision_timestamps:
                    universe_data_source.set_as_of(ts)
                    run_cycle(
                        coordinator=coordinator,
                        event_store=replay_store,
                        config=self._config,
                        decision_ts=ts,
                        market_data_source=universe_data_source,
                        strategy=strategy,
                        risk_manager=risk_manager,
                        broker=broker,
                        portfolio=portfolio,
                        ingest_market_data=False,
                        run_id=run_id,
                        run_type="backtest",
                        recent_bar_reader=recent_bar_reader.at_cutoff(ts),
                        risk_history=history,
                        admission_state=admission_state,
                        control=control,
                    )
                    count += 1
                    progress(count, effective_limit or total_runs, ts, persistence=replay_store.persistence_fields)
                    if progress_callback:
                        progress_callback(count, effective_limit or total_runs, ts)
                    if limit is not None and count >= limit:
                        stop = True
                elif evaluation_scope == "per_symbol":
                    for symbol in sorted(symbol_schedule.get(ts, [])):
                        data_source = data_sources_by_symbol.get(symbol)
                        config = configs_by_symbol.get(symbol)
                        if data_source is None or config is None:
                            continue
                        data_source.set_as_of(ts)
                        run_cycle(
                            coordinator=coordinator,
                            event_store=replay_store,
                            config=config,
                            decision_ts=ts,
                            market_data_source=data_source,
                            strategy=strategy,
                            risk_manager=risk_manager,
                            broker=broker,
                            portfolio=portfolio,
                            ingest_market_data=False,
                            run_id=run_id,
                            run_type="backtest",
                            recent_bar_reader=recent_bar_reader.at_cutoff(ts),
                            risk_history=history,
                            admission_state=admission_state,
                            control=control,
                        )
                        count += 1
                        progress(count, effective_limit or total_runs, ts, persistence=replay_store.persistence_fields)
                        if progress_callback:
                            progress_callback(count, effective_limit or total_runs, ts)
                        if limit is not None and count >= limit:
                            stop = True
                            break
                if pending_broker is not None:
                    filled = pending_broker.advance(ts, portfolio) or filled
                replay_store.working_evidence.retain_pending_plans(
                    {str(item.order["cycle_id"]) for item in pending_broker._pending}
                    if pending_broker is not None and pending_broker.complete_baskets else set())
                if short_replay is not None:
                    continuation = short_replay.admission_reason(PortfolioState(portfolio.positions, portfolio.cash_balance), ts, {})
                    if continuation is not None:
                        raise ValueError("Short-account continuation blocked: " + continuation)
                if ts not in decision_timestamps and not filled and not financed and not (
                        self._terminal_position_policy is not None and ts == self._spec.end):
                    continue
                if action_replay is not None and not action_replay.valuation_eligible(ts):
                    warnings.append(f"No completed post-action mark at {ts.isoformat()}; cash evidence retained without a fabricated valuation.")
                    continue
                prices = price_state.advance(ts)
                final_marks = dict(price_state.marks)
                if pending_broker is not None:
                    for symbol, mark in pending_broker.marks.items():
                        if not self._assumptions.data.allow_price_carry_forward and mark[0] != ts:
                            continue
                        if symbol not in final_marks or mark[0] >= final_marks[symbol][0]:
                            final_marks[symbol] = mark
                            prices[symbol] = mark[1]
                if self._terminal_position_policy is not None and any(
                        symbol not in prices for symbol, position in portfolio.positions.items() if position.qty != 0):
                    raise ValueError("Funded valuation requires an eligible mark for every held security")
                valuation = _compute_equity(portfolio, prices)
                equity_curve.append(EquityPoint(ts=ts, equity=valuation.equity))
                exposure_samples.append(
                    (
                        valuation.net_notional,
                        valuation.gross_notional,
                        valuation.invested_pct,
                    )
                )
                # The passive benchmark is an independent, frictionless account.
                # Delayed strategy fills must not suppress it: the benchmark is
                # marked from the same replay bars, without broker costs or
                # pending-order state. Account-action replays still require a
                # matched benchmark policy and remain excluded here.
                if action_replay is None:
                    benchmark_equity = _compute_holdings_equity(benchmark_holdings, prices)
                    benchmark_curve.append(EquityPoint(ts=ts, equity=benchmark_equity))
                if stop:
                    break
            if pending_broker is not None:
                pending_broker.cancel(last_timestamp, portfolio, reason="replay_boundary")
                if self._terminal_position_policy is not None:
                    outcome = apply_terminal_policy(broker=pending_broker, portfolio=portfolio,
                        policy=self._terminal_position_policy, run_id=run_id, timestamp=last_timestamp,
                        replay_end=self._spec.end)
                    warnings.append("Declared terminal account outcome: " + outcome)
                    if outcome in {"liquidated", "already_flat"}:
                        final_nav = portfolio.cash_balance
                        if equity_curve and equity_curve[-1].ts == last_timestamp:
                            equity_curve.pop()
                            exposure_samples.pop()
                        equity_curve.append(EquityPoint(ts=last_timestamp, equity=final_nav))
                        exposure_samples.append((0.0, 0.0, 0.0))
                        final_marks.update(pending_broker.marks)
                warnings.extend(pending_broker.warnings)
            progress(count, effective_limit or total_runs, last_timestamp, final=True,
                     persistence=replay_store.persistence_fields, phase="draining")
        except BaseException:
            # run() owns the failed marker/drain and resource teardown.
            raise

        coordinator.close()
        drain_start = perf_counter()
        receipt = replay_store.flush()
        completion = None
        if connection is not None:
            if replay_store.deferred and not isinstance(receipt, CommitReceipt):
                raise RuntimeError("Deferred replay did not return a commit receipt")
            completion = BacktestCompletion(run_id=run_id, **binding,
                required_sequence=receipt.sequence if isinstance(receipt, CommitReceipt) else None)
        fact("backtest.evidence_committed" if completion else "backtest.evidence_unretained",
             "Required replay evidence committed" if completion else "Replay has no retained completion evidence",
             drain_seconds=perf_counter() - drain_start,
             values={**replay_store.persistence_fields(), "persistence_state": "committed" if completion else "not_retained"})
        summary = _build_portfolio_summary(
            replay_store, self._asset_class, self._spec.timeframe,
            portfolio=portfolio, valuation_prices=final_marks,
        )
        trade_stats = _compute_trade_stats(replay_store, run_id, equity_curve,
            initial_positions=seeded_positions, include_account_actions=action_replay is not None)

        trade_stats = trade_stats or _empty_trade_stats()

        fact("backtest.bar_reads", "Replay bar reads completed", request_count=recent_bar_reader.stats.request_count,
             bars_returned=recent_bar_reader.stats.bars_returned)

        finished_at = datetime.now(timezone.utc)
        strategy_summary = _build_performance_summary(
            equity_curve,
            self._spec.timeframe,
            exposure_samples=exposure_samples,
            trade_stats=trade_stats,
        )
        benchmark_summary = _build_performance_summary(
            benchmark_curve,
            self._spec.timeframe,
            exposure_samples=None,
            trade_stats=None,
        )
        comparison = _build_relative_metrics(
            strategy_curve=equity_curve,
            benchmark_curve=benchmark_curve,
            timeframe=self._spec.timeframe,
        )
        result = _build_completed_backtest_result(
            total_runs=count,
            failed_runs=failed,
            started_at=started_at,
            finished_at=finished_at,
            duration_seconds=0.0,
            asset_class=self._asset_class,
            symbols=self._symbols,
            timeframe=self._spec.timeframe,
            portfolio_summary=summary,
            assumptions=self._assumptions,
            warnings=warnings,
            trade_stats=trade_stats,
            strategy_performance=strategy_summary,
            benchmark_performance=benchmark_summary,
            relative_metrics=comparison,
            equity_curve=equity_curve,
            benchmark_curve=benchmark_curve,
            run_id=run_id,
            evidence_coverage=self._evidence_coverage(replayed=True),
            review_scope=review_scope,
            variant=variant,
        )
        self._run_snapshot["evidence_completion"] = completion_payload(completion)
        self._finish_session(run_id, started_at, status="success")
        self._event_store.flush()
        progress(count, effective_limit or total_runs, last_timestamp, final=True,
                 persistence=replay_store.persistence_fields, phase="committed" if completion else "computed")
        return replace(result, duration_seconds=perf_counter() - elapsed_start, completion=completion)

    def _finish_session(self, run_id: str, started_at: datetime, *, status: str,
                        error: str | None = None) -> None:
        """Publish core lifecycle through the same ordered evidence owner."""
        self._event_store.record_run_session_finish(
            run_id=run_id, run_type="backtest", started_at=started_at,
            finished_at=datetime.now(timezone.utc), status=status, error_message=error,
            config_snapshot=self._run_snapshot,
            strategy_id=resolve_strategy_info(self._strategy, fallback_id=self._config.strategy_id).strategy_id,
            mode=self._config.mode, symbols=self._symbols, timeframe=self._spec.timeframe,
            start_ts=self._spec.start, end_ts=self._spec.end,
        )



def _parse_datetime(value: str) -> datetime:
    """Parse ISO datetime config values, accepting a trailing `Z` UTC suffix."""
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


def _parse_symbols_value(value: object | None) -> Sequence[str] | None:
    """Parse optional backtest symbols from a comma string or sequence."""
    if value is None:
        return None
    if isinstance(value, str):
        symbols = [symbol.strip().upper() for symbol in value.split(",") if symbol.strip()]
        return symbols or None
    if isinstance(value, (list, tuple)):
        symbols = [str(symbol).strip().upper() for symbol in value if str(symbol).strip()]
        return symbols or None
    raise ValueError("backtest.symbols must be a string or list")


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for this module."""
    parser = argparse.ArgumentParser(description="Run a backtest over stored bars.")
    parser.add_argument("config", help="Path to the YAML configuration file.")
    return parser.parse_args()


def main() -> None:
    """Reject direct module execution in favor of injected wrapper scripts.

    The backtest module requires caller-supplied strategy and risk-manager
    instances, so direct CLI execution would hide dependencies that should be
    explicit in a wrapper.
    """
    raise SystemExit(
        "trader.backtest is a library module. "
        "Construct a Strategy and RiskManager in your own wrapper script and call BacktestRunner(...)."
    )


def _as_bool(value: object | None, default: bool) -> bool:
    """Coerce common YAML/env boolean spellings into a bool."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y", "on"}:
        return True
    if text in {"0", "false", "no", "n", "off"}:
        return False
    raise ValueError(f"Invalid boolean value: {value}")


if __name__ == "__main__":
    main()
