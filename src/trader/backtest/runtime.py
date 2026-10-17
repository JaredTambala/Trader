"""Backtest runtime dependency and logging adapters."""

from __future__ import annotations


from ..broker import InternalPaperBroker
from .models import BacktestAssumptions
from .runtime_planning import (
    _build_backtest_runtime_config,
    _build_symbol_runtime_configs,
    _count_scheduled_symbol_runs,
    _resolve_effective_replay_limit,
    _signal_lookback_window,
)

__all__ = [
    "_build_backtest_broker",
    "_build_backtest_runtime_config",
    "_build_symbol_runtime_configs",
    "_count_scheduled_symbol_runs",
    "_resolve_effective_replay_limit",
    "_signal_lookback_window",
]


def _build_backtest_broker(assumptions: BacktestAssumptions) -> InternalPaperBroker:
    """Create a deterministic internal broker for backtest execution."""
    return InternalPaperBroker(
        reject_probability=0.0,
        fill_delay_ms_mean=0.0,
        fill_delay_ms_stddev=0.0,
        fill_qty_fraction_mean=1.0,
        fill_qty_fraction_stddev=0.0,
        slippage_bps=max(0.0, assumptions.slippage.bps),
        fee_fixed_per_order=max(0.0, assumptions.fees.fixed_per_order),
        fee_bps=max(0.0, assumptions.fees.bps),
        fee_minimum=max(0.0, assumptions.fees.minimum_fee),
        sleep_on_fill_delay=False,
    )
