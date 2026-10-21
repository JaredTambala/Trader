"""Explicit common replay inputs and independently constructed policy cases."""

from collections.abc import Callable
from dataclasses import dataclass
import math

from trader.config import Config
from trader.market_data.equity.sessions import ExchangeCalendar
from trader.market_data.equity.snapshots import EquitySnapshot
from trader.portfolio import Position
from trader.portfolio.corporate_actions import EquityAccountActions
from trader.portfolio.financing import CashFinancingPolicy, ShortBorrowPolicy
from trader.portfolio.targets import PortfolioMandate
from trader.strategies.base import _StrategyRuntime as Strategy
from ..accounts import DailyAccountPolicy
from ..execution import RecordedOpenPolicy
from ..execution.terminal import TerminalPositionPolicy
from ..models import BacktestAssumptions, BacktestSpec


@dataclass(frozen=True)
class MatchedAccountSetup:
    """Common economic and observation assumptions for actual counterfactual replays.

    All cases receive the same funded state, raw capture, cash/action/short policies,
    mandate, delayed complete-basket execution and daily valuation convention.
    Stateful strategy and risk instances must be independently constructed.
    """

    config: Config
    spec: BacktestSpec
    snapshot: EquitySnapshot
    initial_cash: float
    initial_positions: tuple[Position, ...]
    assumptions: BacktestAssumptions
    execution_policy: RecordedOpenPolicy
    financing: CashFinancingPolicy
    terminal_policy: TerminalPositionPolicy
    calendar: ExchangeCalendar
    daily_policy: DailyAccountPolicy
    mandate: PortfolioMandate
    account_actions: EquityAccountActions
    short_borrow_policy: ShortBorrowPolicy | None = None

    def __post_init__(self) -> None:
        """Require explicit complete runs and the same raw action-qualified source."""
        if not math.isfinite(self.initial_cash) or self.spec.max_runs is not None:
            raise ValueError("Matched accounts require finite funding and an untruncated replay window")
        if self.snapshot.snapshot_id != self.account_actions.snapshot_id:
            raise ValueError("Matched accounts require the source's exact action policy")
        self.financing.validate_window(self.spec.start, self.spec.end)
        self.account_actions.in_window(self.spec.start, self.spec.end)
        object.__setattr__(self, "initial_positions", tuple(self.initial_positions))


@dataclass(frozen=True)
class AccountPolicyCase:
    """A named reference or counterfactual using the public strategy extension.

    The factory accepts the common mandate. Each strategy must retain that same
    mandate and complete target plans. Roles describe the supplied policy; they
    are not statistical claims of a causal or exposure-matched estimator.
    """

    name: str
    role: str
    strategy_factory: Callable[[PortfolioMandate], Strategy]

    def __post_init__(self) -> None:
        """Reject ambiguous policy identities or unsupported comparison roles."""
        if not self.name.strip() or self.role not in {"reference", "cash", "passive", "exposure"}:
            raise ValueError("Name each reference, cash, passive or supplied exposure policy")
