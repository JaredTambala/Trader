"""Backtest result logging helpers."""

from __future__ import annotations

from .models import (
    BacktestResult,
)
from .result_builders import (
    _build_completed_backtest_result,
    _build_empty_backtest_result,
)

__all__ = [
    "_build_completed_backtest_result",
    "_build_empty_backtest_result",
    "_log_backtest_result",
]


def _log_backtest_result(result: BacktestResult) -> None:
    """Emit human-readable summary logs for a completed backtest result."""
    from trader.diagnostics import fact
    completion = result.completion
    fields = {"persistence_state": "committed" if completion is not None else "not_retained",
              "stream_id": completion.stream_id if completion else None,
              "required_sequence": completion.required_sequence if completion else None}
    fact("backtest.completed", "Backtest complete", total=result.total_runs, success=result.success_runs,
         failed=result.failed_runs, duration_seconds=result.duration_seconds, values=fields)
    fact("backtest.portfolio", "Final portfolio", position_count=result.position_count,
         long=result.long_positions, short=result.short_positions, net_qty=result.net_qty,
         gross_qty=result.gross_qty, net_notional=result.net_notional, gross_notional=result.gross_notional)
    import math
    for event, performance in (("backtest.performance", result.strategy_performance),
                               ("backtest.benchmark", result.benchmark_performance)):
        values = {name: getattr(performance, name) for name in
                  ("total_return", "cagr", "volatility", "sharpe", "sortino", "max_drawdown")}
        nonfinite = any(value is not None and not math.isfinite(value) for value in values.values())
        fact(event, "Performance summary", **{name: value if value is None or math.isfinite(value) else None
             for name, value in values.items()}, reason_code="nonfinite_metrics_omitted" if nonfinite else "available")
    fact("backtest.relative", "Relative performance", tracking_error=result.tracking_error,
         information_ratio=result.information_ratio, alpha=result.alpha, beta=result.beta)
    for position in result.positions:
        fact("backtest.position", "Final position", detail=True, symbol=position.symbol, qty=position.qty,
             avg_price=position.avg_price, last_price=position.last_price,
             last_ts=position.last_ts.isoformat() if position.last_ts else None,
             market_value=position.market_value, pnl=position.unrealized_pnl)
