"""Maintained universe strategy adapting supplied contributions to one account book."""

from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Callable, Mapping, Sequence

from trader.market_data import RecentBarRequest
from trader.portfolio import PortfolioState
from trader.portfolio.targets import (
    ExposureInputs,
    PortfolioMandate,
    RebalancePlan,
    TargetContribution,
    TargetRiskPolicy,
    apply_target_risk,
    net_rebalance_targets,
)
from trader.signals import Bar
from trader.strategies import Strategy, StrategyContext, StrategyOutput
from trader.strategy_metadata import StrategyInfo


@dataclass(frozen=True)
class TargetContext:
    """Closed inputs supplied to an application-owned target producer.

    The producer sees completed bars already bounded by the host. It has no
    replay reader or event-store handle and therefore cannot expand the data
    scope or persist its own plan.
    """

    decision_at: datetime
    account: PortfolioState
    windows: Mapping[str, tuple[Bar, ...]]

    def __post_init__(self) -> None:
        """Detach the host-owned window mapping before producer dispatch."""
        object.__setattr__(self, "windows", MappingProxyType({
            str(symbol): tuple(bars) for symbol, bars in self.windows.items()
        }))

    def read(self, request: RecentBarRequest) -> tuple[Bar, ...]:
        """Read only the already-materialized target scope."""
        if request.as_of_ts > self.decision_at:
            raise ValueError("Target request exceeds the strategy information cutoff")
        if request.symbol not in self.windows:
            raise ValueError("Target request is outside the declared strategy scope")
        if request.limit < 0:
            raise ValueError("Target request limit must be nonnegative")
        return tuple(self.windows[request.symbol][:request.limit])


class TargetRebalanceStrategy(Strategy):
    """Net supplied absolute targets before emitting risk-reviewed orders.

    Target composition remains a maintained strategy implementation, while the
    host owns pending-order state and persistence of the resulting plan.
    """

    evaluation_scope = "universe_snapshot"

    def __init__(
        self,
        *,
        provider_id: str,
        securities: Mapping[str, str],
        producer: Callable[[TargetContext], Sequence[TargetContribution] | None],
        required_lookback: int = 0,
        mandate: PortfolioMandate | None = None,
        target_risk_policy: TargetRiskPolicy = TargetRiskPolicy.REJECT,
        exposure_provider: Callable[[TargetContext], ExposureInputs] | None = None,
    ) -> None:
        """Freeze the controlled security scope and identify the supplied producer."""
        if not provider_id.strip() or isinstance(required_lookback, bool) or required_lookback < 0:
            raise ValueError("Target producer identity and nonnegative lookback are required")
        if (mandate is None) != (exposure_provider is None):
            raise ValueError("Supply both a mandate and its exposure provider")
        self._target_risk_policy = TargetRiskPolicy(target_risk_policy)
        if self._target_risk_policy is not TargetRiskPolicy.REJECT and mandate is None:
            raise ValueError("The position-cap policy requires a mandate and exposure provider")
        self._mandate = mandate
        self._exposure_provider = exposure_provider
        self._provider_id = provider_id
        self._securities = dict(securities)
        self._producer = producer
        # Target producers may size from the current completed price even when
        # callers omit an explicit warmup; one bar is the smallest bounded
        # context that preserves that existing baseline behaviour.
        self._lookback = max(required_lookback, 1)
        self._pending_symbols: frozenset[str] = frozenset()
        self._last_plan: RebalancePlan | None = None

    @property
    def strategy_id(self) -> str:
        """Identify this supplied-target strategy in the ordinary lifecycle."""
        return "target_rebalance:" + self._provider_id

    @property
    def strategy_info(self) -> StrategyInfo:
        """Retain strategy version, producer identity and controlled securities."""
        return StrategyInfo(
            strategy_id=self.strategy_id,
            name="Target rebalance",
            version="1",
            description="Net supplied absolute targets before trading one shared account.",
            parameters={
                "provider_id": self._provider_id,
                "securities": self._securities,
                "required_lookback": self._lookback,
                "target_risk_policy": {"policy": self._target_risk_policy.value, "revision": 1} if self._mandate else None,
                "mandate": self._mandate.to_dict() if self._mandate is not None else None,
            },
            author="trader_standard",
            source=f"{type(self).__module__}.{type(self).__qualname__}",
        )

    @property
    def required_lookback(self) -> int:
        """Request the supplied producer's declared completed-bar warmup."""
        return self._lookback

    def set_pending_symbols(self, symbols: Sequence[str]) -> None:
        """Accept host-derived pending symbols without receiving persistence authority."""
        self._pending_symbols = frozenset(str(symbol).strip().upper() for symbol in symbols)

    def evaluate(self, context: StrategyContext) -> StrategyOutput:
        """Compose one synchronized target book and return bounded order intents."""
        account = context.account or PortfolioState({}, 0.0)
        target_context = TargetContext(context.as_of_ts, account, context.windows)
        contributions = self._producer(target_context)
        if contributions is None:
            self._last_plan = RebalancePlan.unavailable(context.as_of_ts, self._securities, self._provider_id)
            return StrategyOutput(orders=())
        plan = net_rebalance_targets(
            decision_at=context.as_of_ts,
            securities=self._securities,
            contributions=contributions,
            positions=target_context.account.positions,
            pending_symbols=self._pending_symbols,
        )
        if self._mandate is not None:
            if self._exposure_provider is None:
                raise ValueError("Target mandate requires an exposure provider")
            plan = apply_target_risk(
                plan,
                account=target_context.account,
                mandate=self._mandate,
                inputs=self._exposure_provider(target_context),
                policy=self._target_risk_policy,
            )
        self._last_plan = plan
        return StrategyOutput(orders=plan.orders())

    def consume_rebalance_plan(self) -> RebalancePlan | None:
        """Transfer the completed plan to the host for persistence exactly once."""
        plan, self._last_plan = self._last_plan, None
        return plan
