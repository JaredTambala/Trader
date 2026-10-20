"""Maintained universe strategy adapting supplied contributions to one account book."""

from dataclasses import dataclass, replace
import hashlib
import json
from datetime import datetime
from types import MappingProxyType
from typing import Callable, Mapping, Sequence

from trader.event_store import EventStore
from trader.market_data import RecentBarReader
from trader.portfolio import Portfolio, PortfolioState
from trader.portfolio.targets import TargetContribution, net_rebalance_targets, pending_account_symbols, persist_rebalance_plan
from trader.portfolio.targets import ExposureInputs, PortfolioMandate, assess_rebalance_mandate
from trader.strategies.base import RuntimeStrategy as Strategy
from trader.strategy_metadata import StrategyInfo


@dataclass(frozen=True)
class TargetContext:
    """Completed-information context supplied to an application-owned target producer."""

    decision_at: datetime
    account: PortfolioState
    recent_bar_reader: RecentBarReader | None


class TargetRebalanceStrategy(Strategy):
    """Net a complete supplied target book before emitting any risk-reviewed orders.

    The producer owns its signal/model, covariance estimate and target policy.
    This adapter owns deterministic composition and account-delta conversion,
    not optimisation, complete-basket admission or borrow/margin qualification.
    """

    def __init__(self, *, provider_id: str, securities: Mapping[str, str],
                 producer: Callable[[TargetContext], Sequence[TargetContribution]], required_lookback: int = 0,
                 mandate: PortfolioMandate | None = None,
                 exposure_provider: Callable[[TargetContext], ExposureInputs] | None = None) -> None:
        """Freeze the controlled security scope and identify the supplied producer."""
        if not provider_id.strip() or required_lookback < 0:
            raise ValueError("Target producer identity and nonnegative lookback are required")
        if (mandate is None) != (exposure_provider is None):
            raise ValueError("Supply both a mandate and its exposure provider")
        self._mandate = mandate
        self._exposure_provider = exposure_provider
        self._provider_id = provider_id
        self._securities = dict(securities)
        self._producer = producer
        self._lookback = required_lookback

    @property
    def strategy_id(self) -> str:
        """Identify this supplied-target adapter in the ordinary strategy lifecycle."""
        return "target_rebalance:" + self._provider_id

    @property
    def strategy_info(self) -> StrategyInfo:
        """Retain adapter version, supplied-producer identity and controlled securities."""
        return StrategyInfo(strategy_id=self.strategy_id, name="Target rebalance", version="1",
            description="Net supplied absolute targets before trading one shared account.",
            parameters={"provider_id": self._provider_id, "securities": self._securities,
                        "required_lookback": self._lookback,
                        "mandate": self._mandate.to_dict() if self._mandate is not None else None}, author="trader_standard",
            source=f"{type(self).__module__}.{type(self).__qualname__}")

    @property
    def decision_scope(self) -> str:
        """Compose the whole target book at one synchronized universe decision."""
        return "universe_snapshot"

    @property
    def required_lookback(self) -> int:
        """Request the supplied producer's declared completed-bar warmup."""
        return self._lookback

    def generate_orders(self, *, run_id: str, cycle_id: str, decision_ts: datetime,
                        event_store: EventStore, portfolio: Portfolio) -> Sequence[Mapping[str, object]]:
        """Use the same target workflow when no replay reader was supplied."""
        return self.generate_orders_with_recent_bar_reader(run_id=run_id, cycle_id=cycle_id,
            decision_ts=decision_ts, event_store=event_store, portfolio=portfolio, recent_bar_reader=None)

    def generate_orders_with_recent_bar_reader(self, *, run_id: str, cycle_id: str, decision_ts: datetime,
            event_store: EventStore, portfolio: Portfolio,
            recent_bar_reader: RecentBarReader | None) -> Sequence[Mapping[str, object]]:
        """Persist desired/netted targets and emit only the current account's aggregate deltas."""
        account = PortfolioState(MappingProxyType(dict(portfolio.positions)), portfolio.cash_balance)
        context = TargetContext(decision_ts, account, recent_bar_reader)
        contributions = tuple(self._producer(context))
        plan = net_rebalance_targets(decision_at=decision_ts, securities=self._securities,
            contributions=contributions, positions=account.positions,
            pending_symbols=pending_account_symbols(event_store, run_id=run_id))
        if self._mandate is not None:
            assessment = assess_rebalance_mandate(plan, account=account, mandate=self._mandate,
                                                  inputs=self._exposure_provider(context))
            digest = hashlib.sha256(json.dumps({"target_plan_id": plan.plan_id, "assessment": assessment},
                sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
            plan = replace(plan, plan_id="rebalance:" + digest, mandate_assessment=assessment)
        persist_rebalance_plan(event_store, plan, run_id=run_id, cycle_id=cycle_id)
        return plan.orders()
