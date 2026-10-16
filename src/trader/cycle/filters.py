"""Pure event-filter policy helpers for decision cycles."""

from __future__ import annotations

from ..config import Config


def _allowed_cycle_event_types(config: Config) -> set[str]:
    """Return event types allowed by cycle observability configuration."""
    allowed = {
        "runs",
        "run_events",
        "stock_bar_events",
        "crypto_bar_events",
        "config_kv",
        "prediction_events",
    }
    if config.log_signal_events:
        allowed.update({"signal_events", "rebalance_plans"})
    if config.log_indicator_events:
        allowed.add("indicator_events")
    # Keep the composition snapshot even when detailed order events are disabled:
    # a zero-trade or no-signal run still needs to explain which risk profile was
    # configured. Per-order decisions remain coupled to order-event persistence.
    allowed.add("risk_compositions")
    if config.log_order_events:
        allowed.add("order_events")
        allowed.add("risk_decisions")
    if config.log_fill_events:
        allowed.add("fill_events")
    if config.log_position_snapshots:
        allowed.update({"position_snapshots", "portfolio_snapshots"})
    return allowed


__all__ = ["_allowed_cycle_event_types"]
