"""Run-owned asynchronous compute lifecycle and immutable cycle configuration."""

from __future__ import annotations

import asyncio
from threading import Lock, get_ident
from contextvars import copy_context
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from types import MappingProxyType
from collections.abc import Mapping
from typing import Coroutine, Any, TypeVar, cast

from trader.config import Config
from trader.risk import RiskManager, build_risk_composition
from trader.risk.evidence import RiskComposition
from trader.strategies.base import _StrategyRuntime as Strategy
from trader.strategy_metadata import resolve_strategy_id, resolve_strategy_type
from .lifecycle import CycleExecutionPlan, _build_cycle_execution_plan

T = TypeVar("T")


@dataclass(frozen=True)
class PreparedCycle:
    """Stable identities, configuration and risk composition for one run."""

    strategy_id: str
    strategy_type: str
    execution_plan: CycleExecutionPlan
    risk_composition: RiskComposition


class CycleCoordinator:
    """Own one compute loop for serial decisions in a backtest or service run.

    Strategy and manager objects, their constructor configuration and execution
    mode remain stable within this lifetime. Symbol subsets and decision inputs
    can vary per cycle. The caller owns account state and all broker mutation.
    """

    def __init__(self) -> None:
        self._runner = asyncio.Runner()
        self._binding: tuple[object, ...] | None = None
        self._prepared: PreparedCycle | None = None
        self._closed = False
        self._owner = get_ident()
        self._flight = Lock()

    def __enter__(self) -> CycleCoordinator:
        return self

    def __exit__(self, *exc: object) -> None:
        if exc and exc[0] is not None:
            try:
                self.close()
            except BaseException:
                pass  # Preserve the failure already leaving the run.
        else:
            self.close()

    def prepare(self, strategy: Strategy, manager: RiskManager, config: Config,
                run_type: str | None) -> PreparedCycle:
        """Bind immutable run inputs once; reject accidental reuse for another run configuration."""
        self._check_owner()
        if self._closed:
            raise RuntimeError("Cycle coordinator is closed")
        portfolio_source = config.trader_service_portfolio_source
        binding = (strategy, manager, config.mode, config.broker_type, portfolio_source,
                   run_type, config.strategy_id, config.strategy_type)
        if self._binding is not None and (strategy is not self._binding[0]
                or manager is not self._binding[1] or binding[2:] != self._binding[2:]):
            raise ValueError("Cycle coordinator requires stable strategy, risk manager and execution configuration")
        if self._prepared is None:
            self._binding = binding
            self._prepared = PreparedCycle(
                resolve_strategy_id(strategy, config.strategy_id),
                resolve_strategy_type(strategy, config.strategy_type),
                _build_cycle_execution_plan(mode=config.mode, broker_type=config.broker_type,
                    portfolio_source=portfolio_source, run_type=run_type),
                _detached_composition(manager),
            )
        return self._prepared

    def _check_owner(self) -> None:
        if get_ident() != self._owner:
            raise RuntimeError("Cycle coordinator must run on its owning account thread")

    def run(self, operation: Coroutine[Any, Any, T]) -> T:
        """Gather async compute once, rejecting nested/overlapping use without leaking coroutines."""
        wrapper = None
        acquired = False
        try:
            self._check_owner()
            if self._closed:
                raise RuntimeError("Cycle coordinator is closed")
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                pass
            else:
                raise RuntimeError("Cycle coordinator cannot run inside an active event loop")
            acquired = self._flight.acquire(blocking=False)
            if not acquired:
                raise RuntimeError("Cycle coordinator already has an active decision")
            wrapper = self._execute(operation)
            return self._runner.run(wrapper, context=copy_context())
        finally:
            # Runner can reject before awaiting the wrapper. Explicit ownership
            # closes both created coroutines even on that pre-execution path.
            if wrapper is not None:
                wrapper.close()
            operation.close()
            if acquired:
                self._flight.release()

    async def _execute(self, operation: Coroutine[Any, Any, T]) -> T:
        try:
            result = await operation
        except BaseException:
            try:
                await self._cancel_pending()
            except BaseException:
                pass  # Cleanup must not replace the strategy's original failure.
            raise
        await self._cancel_pending()
        return result

    @staticmethod
    async def _cancel_pending() -> None:
        current = asyncio.current_task()
        pending = [task for task in asyncio.all_tasks() if task is not current]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)

    def close(self) -> None:
        """Cancel remaining compute and close async generators/executors before releasing the run."""
        self._check_owner()
        if self._flight.locked():
            raise RuntimeError("Cannot close coordinator during an active decision")
        if not self._closed:
            self._closed = True
            self._runner.close()


@asynccontextmanager
async def closing_stream(stream: AsyncIterator[T]) -> AsyncIterator[AsyncIterator[T]]:
    """Close an owned async generator while also supporting plain async iterators."""
    close = getattr(stream, "aclose", None)
    try:
        yield stream
    except BaseException:
        if close is not None:
            try:
                await close()
            except BaseException:
                pass  # Preserve a source/strategy failure if its close also fails.
        raise
    else:
        if close is not None:
            await close()


def _detached_composition(manager: RiskManager) -> RiskComposition:
    composition = build_risk_composition(manager.components())
    def freeze(value: object) -> object:
        if isinstance(value, Mapping):
            return MappingProxyType({key: freeze(item) for key, item in value.items()})
        if isinstance(value, (list, tuple)):
            return tuple(freeze(item) for item in value)
        return value
    return replace(composition, managers=tuple(replace(descriptor,
        parameters=cast(Mapping[str, object], freeze(descriptor.to_payload()["parameters"]))) for descriptor in composition.managers))
