"""Async market-stream execution pipeline for decision cycles."""

from __future__ import annotations

from trader.operational import operational_event

import asyncio
from datetime import datetime, timezone
from trader.diagnostics import active, order_fact, cycle_summary, public_code
from typing import AsyncIterator, Mapping, Sequence

from ..broker import Broker
from ..broker.contracts import ReversibleSubmission
from ..control import ControlState, ControlSnapshot
from ..config import Config
from ..event_store import EventStore
from ..market_data import MarketDataEvent, RecentBarReader
from ..portfolio import Portfolio
from ..risk.history import RiskHistory
from ..risk import RiskManager
from ..strategies import Strategy
from . import state as cycle_state
from .broker_state import _build_cycle_broker_response_plan
from .orders import _attach_order_metadata
from .portfolio_state import _sync_portfolio_for_broker_response
from .risk_history import active_order_mappings
from .recording import _record_broker_responses, _record_order_events, _record_risk_decisions
from .risk import _build_cycle_risk_context, _evaluate_cycle_order_risk
from .stream import (
    CycleStreamRuntime,
    CycleStreamState,
    _build_cycle_stream_state,
    _latest_stream_prices,
    _plan_cycle_stream_market_event,
)


def _log_order_status(
    status: str,
    order: Mapping[str, object],
    *,
    run_id: str,
    cycle_id: str,
    reason: object = None,
    manager: str | None = None,
    broker_order_id: object = None,
) -> None:
    """Emit a concise runtime log for order lifecycle state."""
    if active():
        if status == "created":
            order_fact("strategy.proposed", "Strategy proposed an order", order,
                       decision_ts=order["created_at"].isoformat())
        elif status == "submitted":
            order_fact("execution.submitted", "Order submitted to broker", order)
        return
    operational_event(
        'trader.cycle.order_status',
        'Order lifecycle observation',
        fields={
            'status': status,
            'reason': public_code(reason),
            'manager': manager,
            'broker_order_id': broker_order_id,
            'symbol': order.get('symbol'),
            'side': order.get('side'),
            'qty': order.get('qty'),
            'run_id': run_id,
            'cycle_id': cycle_id,
            'client_order_id': order.get('client_order_id'),
        },
    )


async def _event_stream_with_count(
    event_stream: AsyncIterator[MarketDataEvent],
    counter: dict[str, int],
) -> AsyncIterator[MarketDataEvent]:
    """Wrap an async event stream and count items as they flow through."""
    async for event in event_stream:
        counter["count"] = counter.get("count", 0) + 1
        yield event


def _run_market_event_stream_pipeline(
    *,
    event_store: EventStore,
    strategy: Strategy,
    broker: Broker,
    portfolio: Portfolio,
    run_id: str,
    cycle_id: str,
    event_stream: AsyncIterator[MarketDataEvent],
    config: Config,
    enforce_staleness: bool,
    sync_portfolio_on_fill: bool,
    broker_kind: str,
    risk_manager: RiskManager,
    recent_bar_reader: RecentBarReader | None,
    control: ControlState,
    risk_history: RiskHistory | None = None,
) -> tuple[Sequence[Mapping[str, object]], Mapping[str, float]]:
    """Run a market-event stream through strategy, risk, and broker stages."""
    return asyncio.run(
        _process_market_stream_async(
            event_store=event_store,
            strategy=strategy,
            broker=broker,
            portfolio=portfolio,
            run_id=run_id,
            cycle_id=cycle_id,
            event_stream=event_stream,
            max_age_seconds=config.market_data_max_age_seconds,
            enforce_staleness=enforce_staleness,
            asset_class=config.market_data_asset_class,
            time_in_force=config.broker_time_in_force,
            sync_portfolio_on_fill=sync_portfolio_on_fill,
            broker_type=broker_kind,
            config=config,
            risk_manager=risk_manager,
            recent_bar_reader=recent_bar_reader,
            risk_history=risk_history,
            control=control,
        )
    )


async def _produce_market_events(
    event_stream: AsyncIterator[MarketDataEvent],
    event_queue: asyncio.Queue[MarketDataEvent | None],
) -> None:
    """Read upstream market events and terminate the queue with a sentinel."""
    async for event in event_stream:
        await event_queue.put(event)
    await event_queue.put(None)


async def _generate_stream_orders(
    *,
    runtime: CycleStreamRuntime,
    state: CycleStreamState,
    event_queue: asyncio.Queue[MarketDataEvent | None],
    order_queue: asyncio.Queue[Mapping[str, object] | None],
) -> None:
    """Generate enriched order intents from fresh per-symbol market events."""
    if runtime.strategy.decision_scope == "universe_snapshot":
        await _generate_universe_snapshot_orders(
            runtime=runtime,
            state=state,
            event_queue=event_queue,
            order_queue=order_queue,
        )
        return
    if runtime.strategy.decision_scope != "per_symbol":
        raise ValueError(f"unsupported strategy decision scope: {runtime.strategy.decision_scope}")
    while True:
        event = await event_queue.get()
        if event is None:
            await order_queue.put(None)
            break
        plan = _plan_cycle_stream_market_event(
            event,
            enforce_staleness=runtime.enforce_staleness,
            now=datetime.now(timezone.utc),
            max_age_seconds=runtime.max_age_seconds,
        )
        if plan.should_skip:
            operational_event(
                'trader.cycle.stream_pipeline.skipping_unavailable_or_stale_market_data',
                'Skipping unavailable or stale market data',
                level='WARNING',
                fields={
                    'symbol': event.symbol,
                    'ts': event.ts.isoformat(),
                },
            )
            continue
        symbol = plan.symbol
        decision_ts = plan.decision_ts
        state.latest_prices[symbol] = (decision_ts, plan.close_price)
        async for order in runtime.strategy.order_stream_for_symbol_with_recent_bar_reader(
            symbol,
            run_id=runtime.run_id,
            cycle_id=runtime.cycle_id,
            decision_ts=decision_ts,
            event_store=runtime.event_store,
            portfolio=runtime.portfolio,
            recent_bar_reader=runtime.recent_bar_reader,
        ):
            enriched = _attach_order_metadata(
                [order],
                run_id=runtime.run_id,
                cycle_id=runtime.cycle_id,
                created_at=decision_ts,
                price_lookup={symbol: plan.close_price},
                asset_class=runtime.asset_class,
                time_in_force=runtime.time_in_force,
            )[0]
            _record_order_events(runtime.event_store, [enriched], status="created")
            _log_order_status(
                "created",
                enriched,
                run_id=runtime.run_id,
                cycle_id=runtime.cycle_id,
            )
            state.counters.orders_emitted += 1
            await order_queue.put(enriched)


async def _generate_universe_snapshot_orders(
    *,
    runtime: CycleStreamRuntime,
    state: CycleStreamState,
    event_queue: asyncio.Queue[MarketDataEvent | None],
    order_queue: asyncio.Queue[Mapping[str, object] | None],
) -> None:
    """Collect one complete same-time universe before invoking the strategy once."""
    plans = []
    while True:
        event = await event_queue.get()
        if event is None:
            break
        plan = _plan_cycle_stream_market_event(
            event,
            enforce_staleness=runtime.enforce_staleness,
            now=datetime.now(timezone.utc),
            max_age_seconds=runtime.max_age_seconds,
        )
        if plan.should_skip:
            raise RuntimeError(
                f"universe_snapshot contains unavailable or stale market data for {plan.symbol} at {plan.decision_ts.isoformat()}"
            )
        plans.append(plan)
    expected = tuple(str(item).strip().upper() for item in runtime.config.market_data_symbols)
    actual = tuple(plan.symbol for plan in plans)
    if len(set(actual)) != len(actual):
        raise RuntimeError("universe_snapshot contains duplicate symbols")
    if set(actual) != set(expected) or len(actual) != len(expected):
        raise RuntimeError(
            f"universe_snapshot requires exactly the configured symbols: expected={list(expected)} actual={list(actual)}"
        )
    timestamps = {plan.decision_ts for plan in plans}
    if len(timestamps) != 1:
        raise RuntimeError("universe_snapshot market data is not aligned to one decision timestamp")
    decision_ts = timestamps.pop()
    price_lookup = {plan.symbol: plan.close_price for plan in plans}
    state.latest_prices.update(
        {plan.symbol: (decision_ts, plan.close_price) for plan in plans}
    )
    async for order in runtime.strategy.order_stream_with_recent_bar_reader(
        run_id=runtime.run_id,
        cycle_id=runtime.cycle_id,
        decision_ts=decision_ts,
        event_store=runtime.event_store,
        portfolio=runtime.portfolio,
        recent_bar_reader=runtime.recent_bar_reader,
    ):
        enriched = _attach_order_metadata(
            [order],
            run_id=runtime.run_id,
            cycle_id=runtime.cycle_id,
            created_at=decision_ts,
            price_lookup=price_lookup,
            asset_class=runtime.asset_class,
            time_in_force=runtime.time_in_force,
        )[0]
        _record_order_events(runtime.event_store, [enriched], status="created")
        _log_order_status(
            "created",
            enriched,
            run_id=runtime.run_id,
            cycle_id=runtime.cycle_id,
        )
        state.counters.orders_emitted += 1
        await order_queue.put(enriched)
    await order_queue.put(None)


async def _validate_stream_orders(
    *,
    runtime: CycleStreamRuntime,
    state: CycleStreamState,
    order_queue: asyncio.Queue[Mapping[str, object] | None],
    validated_queue: asyncio.Queue[Mapping[str, object] | None],
) -> None:
    """Evaluate queued orders against the configured risk managers."""
    while True:
        order = await order_queue.get()
        if order is None:
            await validated_queue.put(None)
            break
        history = (runtime.risk_history.view(decision_ts=runtime.risk_history.decision_time)
                   if runtime.risk_history is not None else None)
        context = _build_cycle_risk_context(
            positions=runtime.portfolio.positions,
            open_orders=(active_order_mappings(history)
                         if history is not None else cycle_state._load_latest_order_events(runtime.event_store)),
            latest_prices=state.latest_prices,
            order=order,
            run_id=runtime.run_id,
            cycle_id=runtime.cycle_id,
            halted=runtime.control.snapshot().reason is not None,
            fallback_ts=datetime.now(timezone.utc),
            history=history,
        )

        evaluation = _evaluate_cycle_order_risk(
            order=order,
            context=context,
            risk_manager=runtime.risk_manager,
        )
        _record_risk_decisions(runtime.event_store, evaluation.decision_traces)
        for rejection in evaluation.rejection_logs:
            state.counters.orders_rejected_locally += 1
            _log_order_status(
                "rejected",
                rejection.order,
                run_id=runtime.run_id,
                cycle_id=runtime.cycle_id,
                reason=rejection.order.get("rejection_reason"),
                manager=rejection.manager_name,
            )
        _record_order_events(runtime.event_store, evaluation.rejected_orders, status="rejected")
        if evaluation.approved_orders:
            _record_order_events(runtime.event_store, evaluation.approved_orders, status="validated")
            _log_order_status(
                "validated",
                evaluation.approved_orders[0],
                run_id=runtime.run_id,
                cycle_id=runtime.cycle_id,
            )
            state.counters.orders_validated += len(evaluation.approved_orders)
            await validated_queue.put(evaluation.approved_orders[0])


def _block_control_order(runtime: CycleStreamRuntime, state: CycleStreamState, order: Mapping[str, object],
                         authority: ControlSnapshot | None = None) -> bool:
    """Reject queued work against current host authority without reading SQL."""
    authority = authority or runtime.control.snapshot()
    if authority.reason is None:
        return False
    rejected = {**order, "rejection_reason": authority.reason}
    _record_order_events(runtime.event_store, [rejected], status="rejected")
    state.counters.orders_rejected_locally += 1
    _log_order_status("rejected", rejected, run_id=runtime.run_id, cycle_id=runtime.cycle_id,
                      reason=authority.reason)
    operational_event('runtime.control.order_blocked', 'Order blocked by control authority', level='WARNING',
                      fields={'run_id': runtime.run_id, 'cycle_id': runtime.cycle_id,
                              'client_order_id': order.get('client_order_id'), 'symbol': order.get('symbol'),
                              'code': authority.reason, 'control_version': authority.version,
                              'age_seconds': authority.age_seconds, 'scope': authority.scope})
    return True


async def _submit_stream_orders(
    *,
    runtime: CycleStreamRuntime,
    state: CycleStreamState,
    validated_queue: asyncio.Queue[Mapping[str, object] | None],
) -> None:
    """Submit validated orders and persist broker/accounting side effects."""
    while True:
        order = await validated_queue.get()
        if order is None:
            break
        if _block_control_order(runtime, state, order):
            continue
        _record_order_events(runtime.event_store, [order], status="submitted")
        _log_order_status(
            "submitted",
            order,
            run_id=runtime.run_id,
            cycle_id=runtime.cycle_id,
        )
        def submit():
            # Check in the executor as well: scheduling and intent persistence may
            # have delayed this call since the queue-side admission check.
            authority = runtime.control.snapshot()
            if authority.reason is not None:
                return None, authority
            return runtime.broker.submit_orders([order]), authority
        reversible = runtime.event_store.working_evidence is not None and isinstance(runtime.broker, ReversibleSubmission)
        checkpoint = runtime.broker.submission_checkpoint() if reversible else None
        responses, authority = await asyncio.to_thread(submit)
        if authority.reason is not None:
            _block_control_order(runtime, state, order, authority)
            continue
        state.counters.orders_submitted += 1
        if runtime.event_store.working_evidence is None:
            _apply_recorded_responses(runtime, state, order, responses)
        else:
            positions, cash = dict(runtime.portfolio.positions), runtime.portfolio.cash_balance
            processed_count = len(state.processed_orders)
            response_count = state.counters.broker_responses
            try:
                with runtime.event_store.admit_transition():
                    _apply_recorded_responses(runtime, state, order, responses)
            except BaseException:
                runtime.portfolio.positions, runtime.portfolio.cash_balance = positions, cash
                del state.processed_orders[processed_count:]
                state.counters.broker_responses = response_count
                if reversible:
                    runtime.broker.restore_submission(checkpoint)
                raise
        _log_recorded_responses(runtime, order, responses)


def _apply_recorded_responses(runtime, state, order, responses):
    """Record responses and their complete working account without an asynchronous suspension."""
    _record_broker_responses(runtime.event_store, [order], responses)
    state.counters.broker_responses += len(responses)
    processed_order = order
    if responses:
        response = responses[0]
        plan = _build_cycle_broker_response_plan(
            order,
            response,
            sync_portfolio_on_fill=runtime.sync_portfolio_on_fill,
            fallback_fill_ts=datetime.now(timezone.utc),
        )
        if plan.processed_order is None:
            return
        processed_order = plan.processed_order
        if plan.should_sync_portfolio:
            _sync_portfolio_for_broker_response(
                runtime=runtime,
                order=order,
                response=response,
                fill_ts=plan.fill_ts,
            )
    state.processed_orders.append(processed_order)


def _log_recorded_responses(runtime, order, responses):
    """Describe accepted outcomes only after their complete account transition is admitted."""
    for response in responses:
        if response.get("status") in {"filled", "partially_filled"}:
            order_fact("execution.fill_recorded", "Broker fill recorded", order,
                **runtime.event_store.persistence_fields(),
                fill_ts=response.get("fill_ts").isoformat() if isinstance(response.get("fill_ts"), datetime) else None,
                raw_price=response.get("raw_fill_price"), fill_price=response.get("fill_price"),
                fee_amount=response.get("fee_amount"), slippage_amount=response.get("slippage_amount"))
    if responses:
        response = responses[0]
        _log_order_status(
            public_code(str(response.get("status", "submitted"))),
            order,
            run_id=runtime.run_id,
            cycle_id=runtime.cycle_id,
            broker_order_id=response.get("broker_order_id"),
            reason=response.get("rejection_reason"),
        )


def _log_cycle_stream_summary(runtime: CycleStreamRuntime, state: CycleStreamState) -> None:
    """Log final order counters for one market-stream pipeline run."""
    counters = state.counters
    cycle_summary(run_id=runtime.run_id, cycle_id=runtime.cycle_id, emitted=counters.orders_emitted,
                  validated=counters.orders_validated, rejected=counters.orders_rejected_locally,
                  submitted=counters.orders_submitted, responses=counters.broker_responses)
    operational_event(
        'trader.cycle.stream_pipeline.cycle_order_summary',
        'Cycle order summary',
        level='INFO',
        fields={
            'run_id': runtime.run_id,
            'cycle_id': runtime.cycle_id,
            'orders_emitted': counters.orders_emitted,
            'orders_rejected_locally': counters.orders_rejected_locally,
            'orders_validated': counters.orders_validated,
            'orders_submitted': counters.orders_submitted,
            'broker_responses': counters.broker_responses,
        },
        replay_detail=True,
    )


async def _process_market_stream_async(
    *,
    event_store: EventStore,
    strategy: Strategy,
    broker: Broker,
    portfolio: Portfolio,
    run_id: str,
    cycle_id: str,
    event_stream: AsyncIterator[MarketDataEvent],
    max_age_seconds: int,
    enforce_staleness: bool,
    asset_class: str,
    time_in_force: str,
    sync_portfolio_on_fill: bool,
    broker_type: str,
    config: Config,
    risk_manager: RiskManager,
    recent_bar_reader: RecentBarReader | None,
    control: ControlState,
    risk_history: RiskHistory | None = None,
) -> tuple[Sequence[Mapping[str, object]], Mapping[str, float]]:
    """Run streaming market events through signal, risk, and broker stages."""
    event_queue: asyncio.Queue[MarketDataEvent | None] = asyncio.Queue()
    order_queue: asyncio.Queue[Mapping[str, object] | None] = asyncio.Queue()
    validated_queue: asyncio.Queue[Mapping[str, object] | None] = asyncio.Queue()
    runtime = CycleStreamRuntime(
        event_store=event_store,
        strategy=strategy,
        broker=broker,
        portfolio=portfolio,
        run_id=run_id,
        cycle_id=cycle_id,
        max_age_seconds=max_age_seconds,
        enforce_staleness=enforce_staleness,
        asset_class=asset_class,
        time_in_force=time_in_force,
        sync_portfolio_on_fill=sync_portfolio_on_fill,
        broker_type=broker_type,
        config=config,
        risk_manager=risk_manager,
        recent_bar_reader=recent_bar_reader,
        risk_history=risk_history,
        control=control,
    )
    state = _build_cycle_stream_state()

    await asyncio.gather(
        _produce_market_events(event_stream, event_queue),
        _generate_stream_orders(
            runtime=runtime,
            state=state,
            event_queue=event_queue,
            order_queue=order_queue,
        ),
        _validate_stream_orders(
            runtime=runtime,
            state=state,
            order_queue=order_queue,
            validated_queue=validated_queue,
        ),
        _submit_stream_orders(
            runtime=runtime,
            state=state,
            validated_queue=validated_queue,
        ),
    )
    _log_cycle_stream_summary(runtime, state)
    return state.processed_orders, _latest_stream_prices(state)


async def _event_stream_from_list(events: Sequence[MarketDataEvent]) -> AsyncIterator[MarketDataEvent]:
    """Adapt a synchronous event sequence to the streaming pipeline protocol."""
    for event in events:
        yield event


__all__ = []
