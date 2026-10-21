"""Sequential compute, admission and execution for each market-data decision."""

from __future__ import annotations

from trader.operational import operational_event

from datetime import datetime, timezone
from trader.diagnostics import active, order_fact, cycle_summary, public_code, fact
from typing import AsyncIterator, Mapping, Sequence

from .coordinator import CycleCoordinator, closing_stream

from ..broker import Broker
from ..broker.contracts import ReversibleSubmission
from ..control import ControlState, ControlSnapshot
from ..config import Config
from ..event_store import EventStore
from ..market_data import MarketDataEvent, RecentBarReader
from ..portfolio import Portfolio
from ..risk.history import RiskHistory
from .admission import AccountAdmissionState
from ..risk import RiskManager
from ..strategies.base import _StrategyRuntime as Strategy
from .broker_state import _build_cycle_broker_response_plan
from .proposals import StrategyProposal, gather_proposal, admit_proposal
from .paper_events import PaperReconciliationRequired, normalize_paper_execution_response
from .portfolio_state import _sync_portfolio_for_broker_response
from .recording import _record_broker_responses, _record_order_events, _record_risk_decisions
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
    coordinator: CycleCoordinator,
    config: Config,
    enforce_staleness: bool,
    sync_portfolio_on_fill: bool,
    broker_kind: str,
    risk_manager: RiskManager,
    recent_bar_reader: RecentBarReader | None,
    control: ControlState,
    risk_history: RiskHistory | None = None,
    admission_state: AccountAdmissionState | None = None,
) -> tuple[Sequence[Mapping[str, object]], Mapping[str, float]]:
    """Run a market-event stream through strategy, risk, and broker stages."""
    return coordinator.run(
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
            admission_state=admission_state,
            control=control,
        )
    )


async def _process_market_events(
    *,
    runtime: CycleStreamRuntime,
    state: CycleStreamState,
    event_stream: AsyncIterator[MarketDataEvent],
) -> None:
    """Generate enriched order intents from fresh per-symbol market events."""
    if runtime.strategy.evaluation_scope == "universe_snapshot":
        proposal = await _gather_universe_proposal(
            runtime=runtime,
            state=state,
            event_stream=event_stream,
        )
        approved = _admit_orders(runtime=runtime, state=state, proposal=proposal)
        _submit_orders(runtime=runtime, state=state, orders=approved)
        return
    if runtime.strategy.evaluation_scope != "per_symbol":
        raise ValueError(f"unsupported strategy evaluation scope: {runtime.strategy.evaluation_scope}")
    async for event in event_stream:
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
        proposal = await gather_proposal(runtime, {symbol: plan.close_price}, decision_ts,
            lambda snapshot: runtime.strategy.order_stream_for_symbol_with_recent_bar_reader(
                symbol, run_id=runtime.run_id, cycle_id=runtime.cycle_id, decision_ts=decision_ts,
                event_store=runtime.event_store, portfolio=snapshot, recent_bar_reader=runtime.recent_bar_reader))
        approved = _admit_orders(runtime=runtime, state=state, proposal=proposal)
        _submit_orders(runtime=runtime, state=state, orders=approved)


async def _gather_universe_proposal(
    *,
    runtime: CycleStreamRuntime,
    state: CycleStreamState,
    event_stream: AsyncIterator[MarketDataEvent],
) -> StrategyProposal:
    """Collect one complete same-time universe before invoking the strategy once."""
    plans = []
    async for event in event_stream:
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
    proposal = await gather_proposal(runtime, price_lookup, decision_ts,
        lambda snapshot: runtime.strategy.order_stream_with_recent_bar_reader(
            run_id=runtime.run_id, cycle_id=runtime.cycle_id, decision_ts=decision_ts,
            event_store=runtime.event_store, portfolio=snapshot, recent_bar_reader=runtime.recent_bar_reader))
    return proposal


def _admit_orders(*, runtime: CycleStreamRuntime, state: CycleStreamState,
                  proposal: StrategyProposal) -> tuple[Mapping[str, object], ...]:
    """Admit a fully gathered decision and publish its complete evidence group."""
    owner = runtime.admission_state
    with owner.lock:
        approved, rejected, traces, book = admit_proposal(runtime, proposal)
        before, count = owner.book, owner.admitted_count
        for order in proposal.orders:
            _log_order_status("created", order, run_id=runtime.run_id, cycle_id=runtime.cycle_id)
        try:
            with runtime.event_store.admit_transition():
                _record_order_events(runtime.event_store, proposal.orders, status="created")
                _record_risk_decisions(runtime.event_store, traces)
                _record_order_events(runtime.event_store, rejected, status="rejected")
                _record_order_events(runtime.event_store, approved, status="validated")
            owner.book, owner.admitted_count = book, count + len(approved)
        except BaseException:
            owner.book, owner.admitted_count = before, count
            raise
    if owner.complete_basket and rejected:
        fact("risk.basket_rejected", "Complete strategy basket rejected before submission",
             identities={"run_id": runtime.run_id, "cycle_id": runtime.cycle_id},
             reason_code="basket_rejected", count=len(proposal.orders),
             orders_rejected=len(rejected))
    state.counters.orders_emitted += len(proposal.orders)
    state.counters.orders_rejected_locally += len(rejected)
    state.counters.orders_validated += len(approved)
    for order in rejected:
        _log_order_status("rejected", order, run_id=runtime.run_id, cycle_id=runtime.cycle_id,
                          reason=order.get("rejection_reason"),
                          manager=next((trace.manager_type.rsplit(".", 1)[-1] for trace in traces
                              if trace.client_order_id == order["client_order_id"] and trace.outcome == "rejected"), None))
    for order in approved:
        _log_order_status("validated", order, run_id=runtime.run_id, cycle_id=runtime.cycle_id)
    return approved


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


def _submit_orders(*, runtime: CycleStreamRuntime, state: CycleStreamState,
                   orders: Sequence[Mapping[str, object]]) -> None:
    """Submit in proposal order on the account owner and record complete transitions."""
    for order in orders:
        if runtime.admission_state.paper_reconciliation_required:
            raise PaperReconciliationRequired(runtime.admission_state.paper_reconciliation_required)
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
            # Intent persistence may have delayed this call since the first
            # authority check. Recheck immediately before broker mutation.
            authority = runtime.control.snapshot()
            if authority.reason is not None:
                return None, authority
            return runtime.broker.submit_orders([order]), authority
        reversible = runtime.event_store.working_evidence is not None and isinstance(runtime.broker, ReversibleSubmission)
        checkpoint = runtime.broker.submission_checkpoint() if reversible else None
        responses, authority = submit()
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
    if runtime.broker_type == "alpaca" and runtime.admission_state.paper_execution:
        _apply_paper_responses(runtime, state, order, responses)
        return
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


def _apply_paper_responses(runtime, state, order, responses):
    """Publish each confirmed broker observation and its account snapshot atomically."""
    with runtime.admission_state.lock:
        _apply_paper_responses_locked(runtime, state, order, responses)


def _apply_paper_responses_locked(runtime, state, order, responses):
    """Apply a response batch under the paper account owner's lock."""
    owner = runtime.admission_state
    state.counters.broker_responses += len(responses)
    processed = order
    for response in responses:
        normalized, identity, fingerprint = normalize_paper_execution_response(owner, response)
        if normalized is None:
            if identity is not None:
                owner.paper_execution_ids[identity] = fingerprint
                if response.get("broker_order_id") is not None:
                    owner.paper_broker_order_ids[str(order["client_order_id"])] = str(response["broker_order_id"])
            continue
        before_positions = dict(runtime.portfolio.positions)
        before_cash = runtime.portfolio.cash_balance
        try:
            with runtime.event_store.transaction():
                _record_broker_responses(runtime.event_store, [order], [normalized])
                if normalized["_paper_fill_delta"]:
                    _sync_portfolio_for_broker_response(
                        runtime=runtime, order=order, response=normalized,
                        fill_ts=getattr(runtime.event_store, "effective_at", datetime.now(timezone.utc)),
                    )
        except BaseException:
            runtime.portfolio.positions = before_positions
            runtime.portfolio.cash_balance = before_cash
            raise
        if identity is not None:
            owner.paper_execution_ids[identity] = fingerprint
        if normalized.get("broker_order_id") is not None:
            owner.paper_broker_order_ids[str(order["client_order_id"])] = str(normalized["broker_order_id"])
        plan = _build_cycle_broker_response_plan(
            order, normalized, sync_portfolio_on_fill=False,
            fallback_fill_ts=datetime.now(timezone.utc),
        )
        processed = plan.processed_order
        if normalized["status"] == "error":
            owner.paper_reconciliation_required = (
                f"Uncertain paper broker state {normalized.get('raw_status') or 'error'} "
                f"for {order['client_order_id']}; reconcile the account"
            )
    if processed is not None:
        state.processed_orders.append(processed)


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
    admission_state: AccountAdmissionState | None = None,
) -> tuple[Sequence[Mapping[str, object]], Mapping[str, float]]:
    """Run streaming market events through signal, risk, and broker stages."""
    if admission_state is None:
        admission_state = AccountAdmissionState.start(portfolio=portfolio, run_id=run_id,
            timestamp=datetime.min.replace(tzinfo=timezone.utc))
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
        admission_state=admission_state,
        control=control,
    )
    state = _build_cycle_stream_state()

    async with closing_stream(event_stream):
        await _process_market_events(runtime=runtime, state=state, event_stream=event_stream)
    _log_cycle_stream_summary(runtime, state)
    return state.processed_orders, _latest_stream_prices(state)


async def _event_stream_from_list(events: Sequence[MarketDataEvent]) -> AsyncIterator[MarketDataEvent]:
    """Adapt a synchronous event sequence to the streaming pipeline protocol."""
    for event in events:
        yield event


__all__ = []
