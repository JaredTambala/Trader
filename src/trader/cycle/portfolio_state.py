"""Portfolio loading, synchronization, and snapshot helpers for cycles."""

from __future__ import annotations

from trader.operational import operational_event

from datetime import datetime, timezone
from trader.diagnostics import fact
from typing import Mapping, Sequence

from ..broker import Broker
from ..config import Config
from ..event_store import EventStore
from ..market_data import MarketDataEvent
from ..portfolio import Portfolio, persist_portfolio_snapshot
from .broker_state import _build_portfolio_from_broker_payload
from .lifecycle import (
    CycleExecutionPlan,
    _build_post_order_portfolio_snapshot_plan,
    _resolve_cycle_snapshot_ts,
    _resolve_portfolio_asof_ts,
    _should_load_broker_portfolio,
)
from .market_data import _build_price_lookup
from .metrics import _resolve_metrics_price_lookup, build_metrics_snapshot_event
from .portfolio_updates import build_internal_fill_portfolio_application
from .stream import CycleStreamRuntime


def _load_cycle_portfolio(
    *,
    broker: Broker,
    event_store: EventStore,
    run_id: str,
    cycle_id: str,
    decision_ts: datetime,
    config: Config,
    execution_plan: CycleExecutionPlan,
    portfolio: Portfolio | None,
) -> Portfolio:
    """Load the portfolio used for strategy decisions in one cycle."""
    if _should_load_broker_portfolio(execution_plan):
        loaded = _load_portfolio_from_broker(
            broker=broker,
            event_store=event_store,
            run_id=run_id,
            cycle_id=cycle_id,
            decision_ts=decision_ts,
            config=config,
        )
        operational_event(
            'trader.cycle.portfolio_state.broker_refresh_reason_cycle_portfolio_source_alpaca',
            'Broker refresh reason=cycle_portfolio_source_alpaca',
            level='INFO',
            fields={
                'positions': len(loaded.positions),
                'cash': loaded.cash_balance,
            },
            replay_detail=True,
        )
        return loaded
    if portfolio is None:
        portfolio_asof = _resolve_portfolio_asof_ts(config.mode, decision_ts)
        loaded = Portfolio.from_event_store(event_store, asof_ts=portfolio_asof)
        operational_event(
            'trader.cycle.portfolio_state.portfolio_loaded',
            'Portfolio loaded',
            level='INFO',
            fields={
                'positions': len(loaded.positions),
            },
            replay_detail=True,
        )
        return loaded
    operational_event(
        'trader.cycle.portfolio_state.portfolio_override',
        'Portfolio override',
        level='INFO',
        fields={
            'positions': len(portfolio.positions),
        },
        replay_detail=True,
    )
    return portfolio


def _record_post_order_portfolio_snapshot(
    *,
    event_store: EventStore,
    portfolio: Portfolio,
    processed_orders: Sequence[Mapping[str, object]],
    sync_portfolio_on_fill: bool,
    broker_kind: str,
    mode: str,
    decision_ts: datetime,
    run_id: str,
    cycle_id: str,
    price_lookup: Mapping[str, float],
) -> None:
    """Persist portfolio state after processed orders when the broker requires it."""
    snapshot_plan = _build_post_order_portfolio_snapshot_plan(
        processed_orders=processed_orders,
        sync_portfolio_on_fill=sync_portfolio_on_fill,
        broker_kind=broker_kind,
    )
    if snapshot_plan.action == "none":
        return
    if snapshot_plan.action == "skip_alpaca_synced":
        operational_event(
            'trader.cycle.portfolio_state.portfolio_snapshot_skipped_alpaca_fills_sync_portfolio_state',
            'Portfolio snapshot skipped; alpaca fills sync portfolio state',
            level='INFO',
            replay_detail=True,
        )
        return

    snapshot_ts = _resolve_cycle_snapshot_ts(
        mode=mode,
        decision_ts=decision_ts,
        current_ts=datetime.now(timezone.utc),
    )
    if snapshot_plan.action == "persist_broker_fill_snapshot":
        snapshot = portfolio.snapshot(
            asof_ts=snapshot_ts,
            run_id=run_id,
            cycle_id=cycle_id,
            session_id=run_id,
        )
        persist_portfolio_snapshot(snapshot, event_store)
        fact("account.recorded", "Post-fill account snapshot recorded", identities={"run_id": run_id, "cycle_id": cycle_id},
             cash_balance=portfolio.cash_balance, position_count=len(snapshot.positions), decision_ts=decision_ts.isoformat())
        operational_event(
            'trader.cycle.portfolio_state.portfolio_snapshot_submitted_broker_fills',
            'Portfolio snapshot submitted (broker fills)',
            level='INFO',
            fields={
                'count': len(snapshot.positions),
            },
            replay_detail=True,
        )
        return

    _record_portfolio_snapshot(
        event_store=event_store,
        portfolio=portfolio,
        orders=processed_orders,
        market_data_events=[],
        asof_ts=snapshot_ts,
        run_id=run_id,
        cycle_id=cycle_id,
        price_lookup=price_lookup,
    )


def _record_cycle_metrics_snapshot_if_enabled(
    *,
    event_store: EventStore,
    portfolio: Portfolio,
    price_lookup: Mapping[str, float],
    market_data_events: Sequence[MarketDataEvent],
    metrics_enabled: bool,
    mode: str,
    decision_ts: datetime,
    run_id: str,
    cycle_id: str,
    asset_class: str,
    symbols: Sequence[str],
) -> Mapping[str, float]:
    """Record metrics snapshot when enabled and return the resolved prices."""
    resolved_price_lookup = _resolve_metrics_price_lookup(
        price_lookup=price_lookup,
        market_data_events=market_data_events,
    )
    if not metrics_enabled or not resolved_price_lookup:
        return resolved_price_lookup

    snapshot_ts = _resolve_cycle_snapshot_ts(
        mode=mode,
        decision_ts=decision_ts,
        current_ts=datetime.now(timezone.utc),
    )
    _record_metrics_snapshot(
        event_store=event_store,
        portfolio=portfolio,
        price_lookup=resolved_price_lookup,
        asof_ts=snapshot_ts,
        run_id=run_id,
        cycle_id=cycle_id,
        asset_class=asset_class,
        symbols=symbols,
    )
    return resolved_price_lookup


def _record_portfolio_snapshot(
    *,
    event_store: EventStore,
    portfolio: Portfolio,
    orders: Sequence[Mapping[str, object]],
    market_data_events: Sequence[MarketDataEvent],
    asof_ts: datetime,
    run_id: str,
    cycle_id: str | None,
    price_lookup: Mapping[str, float] | None = None,
) -> None:
    """Apply processed orders to portfolio state and persist a snapshot.

    This path is used when order intents are the best available local evidence.
    Price lookup comes from current market data unless the caller supplies a
    broker/fill-derived lookup.
    """
    if not orders:
        operational_event(
            'trader.cycle.portfolio_state.portfolio_snapshot_skipped_no_orders_to_apply',
            'Portfolio snapshot skipped; no orders to apply',
            level='INFO',
            replay_detail=True,
        )
        return

    price_lookup = price_lookup or _build_price_lookup(market_data_events)
    operational_event(
        'trader.cycle.portfolio_state.portfolio_pricing_lookup',
        'Portfolio pricing lookup',
        level='DEBUG',
        fields={
            'symbols_count': len(price_lookup.keys()),
        },
        replay_detail=True,
    )

    portfolio.apply_orders(orders, price_lookup=price_lookup)
    snapshot = portfolio.snapshot(
        asof_ts=asof_ts,
        run_id=run_id,
        cycle_id=cycle_id,
        session_id=run_id,
    )
    persist_portfolio_snapshot(snapshot, event_store)
    operational_event(
        'trader.cycle.portfolio_state.portfolio_snapshot_submitted',
        'Portfolio snapshot submitted',
        level='INFO',
        fields={
            'count': len(snapshot.positions),
        },
        replay_detail=True,
    )


def _apply_fill_to_portfolio(
    *,
    portfolio: Portfolio,
    order: Mapping[str, object],
    response: Mapping[str, object],
) -> None:
    """Apply one internal-broker fill to in-memory portfolio accounting."""
    application = build_internal_fill_portfolio_application(order=order, response=response)
    if application is None:
        return
    portfolio.apply_orders([application.order], price_lookup=application.price_lookup)


def _load_portfolio_from_broker(
    *,
    broker: Broker,
    event_store: EventStore,
    run_id: str,
    cycle_id: str | None,
    decision_ts: datetime,
    config: Config,
) -> Portfolio:
    """Refresh portfolio state from broker account/positions before a cycle.

    Live Alpaca mode treats broker state as authoritative when configured. The
    positions are normalized, checked against the configured universe, persisted
    as a snapshot, and returned as the portfolio used for strategy decisions.
    """
    get_account = getattr(broker, "get_account", None)
    get_positions = getattr(broker, "get_positions", None)
    if not callable(get_account) or not callable(get_positions):
        operational_event(
            'trader.cycle.portfolio_state.broker_portfolio_load_skipped_broker_lacks_account_position_access',
            'Broker portfolio load skipped; broker lacks account/position access',
            level='WARNING',
        )
        return Portfolio.from_event_store(event_store)

    try:
        account = get_account()
        positions_raw = get_positions() or []
        portfolio = _build_portfolio_from_broker_payload(
            account=account,
            positions_raw=positions_raw,
            config=config,
        )
        snapshot = portfolio.snapshot(
            asof_ts=decision_ts,
            run_id=run_id,
            cycle_id=cycle_id,
            session_id=run_id,
        )
        persist_portfolio_snapshot(snapshot, event_store)
        return portfolio
    except Exception:  # pragma: no cover - external dependency
        operational_event(
            'trader.cycle.portfolio_state.broker_portfolio_load_failed',
            'Broker portfolio load failed',
            level='ERROR',
        )
        raise


def _sync_portfolio_from_broker(
    *,
    event_store: EventStore,
    broker: Broker,
    portfolio: Portfolio,
    run_id: str,
    cycle_id: str | None,
    asof_ts: datetime,
    config: Config,
) -> None:
    """Refresh and persist broker-authoritative portfolio state after a fill."""
    get_account = getattr(broker, "get_account", None)
    get_positions = getattr(broker, "get_positions", None)
    if not callable(get_account) or not callable(get_positions):
        operational_event(
            'trader.cycle.portfolio_state.portfolio_sync_skipped_broker_lacks_account_position_access',
            'Portfolio sync skipped; broker lacks account/position access',
            level='WARNING',
        )
        return

    operational_event(
        'trader.cycle.portfolio_state.broker_refresh_reason_post_fill_sync',
        'Broker refresh reason=post_fill_sync',
        level='INFO',
        fields={
            'run_id': run_id,
            'cycle_id': cycle_id,
        },
        replay_detail=True,
    )
    account = get_account()
    positions_raw = get_positions() or []
    broker_portfolio = _build_portfolio_from_broker_payload(
        account=account,
        positions_raw=positions_raw,
        config=config,
    )
    portfolio.positions = dict(broker_portfolio.positions)
    portfolio.cash_balance = broker_portfolio.cash_balance
    snapshot = portfolio.snapshot(
        asof_ts=asof_ts,
        run_id=run_id,
        cycle_id=cycle_id,
        session_id=run_id,
    )
    persist_portfolio_snapshot(snapshot, event_store)
    operational_event(
        'trader.cycle.portfolio_state.portfolio_synced_from_broker',
        'Portfolio synced from broker',
        level='INFO',
        fields={
            'positions': len(portfolio.positions),
            'cash': portfolio.cash_balance,
        },
        replay_detail=True,
    )


def _sync_portfolio_for_broker_response(
    *,
    runtime: CycleStreamRuntime,
    order: Mapping[str, object],
    response: Mapping[str, object],
    fill_ts: object,
) -> None:
    """Apply broker-fill portfolio side effects for supported broker types."""
    if runtime.broker_type == "alpaca":
        _sync_portfolio_from_broker(
            event_store=runtime.event_store,
            broker=runtime.broker,
            portfolio=runtime.portfolio,
            run_id=runtime.run_id,
            cycle_id=runtime.cycle_id,
            asof_ts=fill_ts,
            config=runtime.config,
        )
    elif runtime.broker_type == "internal":
        _apply_fill_to_portfolio(
            portfolio=runtime.portfolio,
            order=order,
            response=response,
        )
        snapshot = runtime.portfolio.snapshot(
            asof_ts=fill_ts,
            run_id=runtime.run_id,
            cycle_id=runtime.cycle_id,
            session_id=runtime.run_id,
        )
        persist_portfolio_snapshot(snapshot, runtime.event_store)
        operational_event(
            'trader.cycle.portfolio_state.portfolio_snapshot_submitted_internal_fill',
            'Portfolio snapshot submitted (internal fill)',
            level='INFO',
            fields={
                'count': len(snapshot.positions),
            },
            replay_detail=True,
        )


def _record_metrics_snapshot(
    *,
    event_store: EventStore,
    portfolio: Portfolio,
    price_lookup: Mapping[str, float],
    asof_ts: datetime,
    run_id: str,
    cycle_id: str | None,
    asset_class: str,
    symbols: Sequence[str],
) -> None:
    """Persist point-in-time equity, cash, and exposure metrics.

    Metrics are stored as JSON so dashboards can evolve without schema changes.
    Positions without current prices are excluded from exposure calculations
    instead of carrying stale valuations silently.
    """
    event = build_metrics_snapshot_event(
        positions=portfolio.positions,
        cash_balance=portfolio.cash_balance,
        price_lookup=price_lookup,
        asof_ts=asof_ts,
        run_id=run_id,
        cycle_id=cycle_id,
        asset_class=asset_class,
        symbols=symbols,
    )
    event_store.record_event(
        "metrics_snapshots",
        event.to_record(),
    )


__all__ = [
    "_load_cycle_portfolio",
    "_record_cycle_metrics_snapshot_if_enabled",
    "_record_post_order_portfolio_snapshot",
    "_sync_portfolio_for_broker_response",
]
