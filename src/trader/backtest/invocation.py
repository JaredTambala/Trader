"""Canonical invocation of an admitted, resolved backtest.

Admission and implementation loading belong to callers. This boundary accepts
core objects and owns runner construction and the point where failures become
potentially side-effecting. It does not persist application-specific receipts.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Mapping

from trader_logging import RuntimeLogger
from trader.config import Config
from trader.event_store import EventStore
from trader.market_data.equity.snapshots import EquitySnapshot
from trader.portfolio import EquityAccountActions, Position
from trader.portfolio.reservations import ReservationPolicy
from trader.portfolio.financing import CashFinancingPolicy, ShortBorrowPolicy
from trader.risk import RiskManager
from trader.strategies import Strategy, StrategyHost
from .core import BacktestRunner
from .execution import RecordedOpenPolicy
from .execution.terminal import TerminalPositionPolicy
from .models import BacktestAssumptions, BacktestResult, BacktestSpec


@dataclass(frozen=True)
class ResolvedBacktest:
    """Core execution inputs after caller-owned admission and implementation resolution.

    Attributes:
        spec: Exact replay window and resource bound.
        strategy: Portable strategy or resolved host. The runner hosts a portable strategy.
        risk_manager: Resolved risk implementation or pipeline.
        run_id: Caller-reserved stable identity.
        config_snapshot: Caller-owned provenance retained with runtime events.
    """

    spec: BacktestSpec
    strategy: Strategy | StrategyHost
    risk_manager: RiskManager
    run_id: str
    symbols: tuple[str, ...]
    asset_class: str
    initial_positions: tuple[Position, ...]
    initial_cash: float
    assumptions: BacktestAssumptions
    config_snapshot: Mapping[str, object]
    started_at: datetime | None = None
    data_snapshot: EquitySnapshot | None = None
    account_actions: EquityAccountActions | None = None
    execution_policy: RecordedOpenPolicy | None = None
    cash_financing: CashFinancingPolicy | None = None
    terminal_position_policy: TerminalPositionPolicy | None = None
    rebalance_execution_policy: str = 'independent_legs'
    short_borrow_policy: ShortBorrowPolicy | None = None
    reservation_policy: ReservationPolicy | None = None


class BacktestExecutionInterrupted(RuntimeError):
    """Execution began but returned no trustworthy result; effects may exist."""


def execute_resolved_backtest(
    request: ResolvedBacktest,
    *,
    config: Config,
    event_store: EventStore | None = None,
    progress_callback: Callable[[int, int, datetime | None], None] | None = None,
    log_cycle_details: bool = False,
    runtime_logger: RuntimeLogger | None = None,
) -> BacktestResult:
    """Run resolved inputs once, separating construction from execution failure.

    Construction errors propagate before execution. Once ``run`` begins, any
    exception is wrapped as ``BacktestExecutionInterrupted``; callers must retain
    an ambiguous outcome rather than automatically resubmit the same run.
    """
    runner = BacktestRunner(
        config=config, spec=request.spec, strategy=request.strategy, risk_manager=request.risk_manager,
        symbols=request.symbols, asset_class=request.asset_class, event_store=event_store,
        initial_positions=request.initial_positions, initial_cash=request.initial_cash,
        assumptions=request.assumptions, config_snapshot=request.config_snapshot, run_id=request.run_id,
        started_at=request.started_at, data_snapshot=request.data_snapshot, account_actions=request.account_actions,
        execution_policy=request.execution_policy, cash_financing=request.cash_financing,
        terminal_position_policy=request.terminal_position_policy,
        rebalance_execution_policy=request.rebalance_execution_policy, short_borrow_policy=request.short_borrow_policy,
        reservation_policy=request.reservation_policy,
    )
    try:
        return runner.run(progress_callback=progress_callback, log_cycle_details=log_cycle_details,
                          runtime_logger=runtime_logger)
    except Exception as exc:
        raise BacktestExecutionInterrupted(str(exc)) from exc
