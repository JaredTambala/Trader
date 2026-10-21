"""Private execution adapter retained while callers migrate to ``StrategyHost``.

This module is intentionally not imported from ``trader.strategies``. It is an
internal cycle port for the host-owned execution pipeline; user strategies
must implement the portable ``Strategy.evaluate`` contract instead.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import AsyncIterator, Mapping, Sequence

from trader.event_store import EventStore
from trader.market_data import RecentBarReader
from trader.portfolio import Portfolio


class _StrategyRuntime(ABC):
    """Internal lifecycle port used by the host-owned cycle pipeline.

    The portable :class:`trader.strategies.Strategy` contract is the only
    user-facing strategy API. This adapter remains private while the existing
    cycle, streaming and broker orchestration finishes moving behind
    :class:`trader.strategies.StrategyHost`.
    """

    @property
    def decision_scope(self) -> str:
        """Return whether decisions run independently or on one synchronized universe."""
        return "per_symbol"

    @property
    def evaluation_scope(self) -> str:
        """Return the portable scope exposed to host-owned execution paths."""
        return self.decision_scope

    @property
    def required_lookback(self) -> int:
        """Return the minimum market-data warmup required before decisions."""
        return 0

    @property
    @abstractmethod
    def strategy_id(self) -> str:
        """Return the stable strategy/version identifier stored in run metadata and artifacts."""

    @abstractmethod
    def generate_orders(
        self,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
    ) -> Sequence[Mapping[str, object]]:
        """Generate order intents for the current decision point.

        Returned mappings should contain at least symbol, side, quantity, and
        order type. The cycle adds traceability, prices, asset class, and
        time-in-force before risk validation and broker submission.
        """

    def generate_orders_for_symbol(
        self,
        symbol: str,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
    ) -> Sequence[Mapping[str, object]]:
        """Generate decision-point orders and keep only the requested canonical symbol.

        The default adapter calls batch generation, then compares symbols
        case-insensitively after trimming whitespace. Strategies with native
        per-symbol logic can override this to avoid computing the full universe.
        """
        return [
            order
            for order in self.generate_orders(
                run_id=run_id,
                cycle_id=cycle_id,
                decision_ts=decision_ts,
                event_store=event_store,
                portfolio=portfolio,
            )
            if str(order.get("symbol", "")).strip().upper() == symbol.strip().upper()
        ]

    def generate_orders_with_recent_bar_reader(
        self,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        recent_bar_reader: RecentBarReader | None,
    ) -> Sequence[Mapping[str, object]]:
        """Generate orders with an explicit optional replay bar reader.

        The default delegates to the established strategy contract so custom
        strategies that do not consume historical bars remain source-compatible.
        Maintained bar-backed strategies override this entrypoint to use the
        reader during replay.
        """
        del recent_bar_reader
        return self.generate_orders(
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
        )

    def generate_orders_for_symbol_with_recent_bar_reader(
        self,
        symbol: str,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        recent_bar_reader: RecentBarReader | None,
    ) -> Sequence[Mapping[str, object]]:
        """Generate one-symbol orders with an explicit optional replay reader."""
        del recent_bar_reader
        return self.generate_orders_for_symbol(
            symbol,
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
        )

    async def order_stream(
        self,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
    ) -> AsyncIterator[Mapping[str, object]]:
        """Yield batch-generated orders through the async strategy-stream interface.

        Realtime cycle code can consume strategies uniformly as streams while the
        default implementation still delegates to synchronous `generate_orders`.
        """
        for order in self.generate_orders(
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
        ):
            yield order

    async def order_stream_with_recent_bar_reader(
        self,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        recent_bar_reader: RecentBarReader | None,
    ) -> AsyncIterator[Mapping[str, object]]:
        """Stream orders through the explicit optional replay reader path."""
        for order in self.generate_orders_with_recent_bar_reader(
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
            recent_bar_reader=recent_bar_reader,
        ):
            yield order

    async def order_stream_for_symbol(
        self,
        symbol: str,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
    ) -> AsyncIterator[Mapping[str, object]]:
        """Yield per-symbol orders through the async strategy-stream interface.

        The default implementation delegates to `generate_orders_for_symbol`, so
        native per-symbol overrides automatically flow through streaming cycle
        execution as well.
        """
        for order in self.generate_orders_for_symbol(
            symbol,
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
        ):
            yield order

    async def order_stream_for_symbol_with_recent_bar_reader(
        self,
        symbol: str,
        *,
        run_id: str,
        cycle_id: str,
        decision_ts: datetime,
        event_store: EventStore,
        portfolio: Portfolio,
        recent_bar_reader: RecentBarReader | None,
    ) -> AsyncIterator[Mapping[str, object]]:
        """Stream one-symbol orders through the explicit replay reader path."""
        for order in self.generate_orders_for_symbol_with_recent_bar_reader(
            symbol,
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            event_store=event_store,
            portfolio=portfolio,
            recent_bar_reader=recent_bar_reader,
        ):
            yield order
