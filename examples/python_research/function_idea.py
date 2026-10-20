"""Run a pure multi-asset idea through the research function adapter.

This is the smallest useful authoring step before a resolved backtest: the
idea remains a plain function, while the adapter supplies the core
``DecisionStrategy`` boundary and keeps execution authority with the host.
"""

from datetime import datetime, timezone

from trader.portfolio import PortfolioState
from trader.signals import Bar
from trader.strategies import DecisionContext, DecisionResult
from trader_research.experiments.implementations import decision_strategy_from_function


def mean_reversion_idea(context: DecisionContext) -> DecisionResult:
    """Buy one unit for each symbol trading below the current universe mean."""
    closes = {symbol: context.windows[symbol][0].close for symbol in context.symbols}
    mean_close = sum(closes.values()) / len(closes)
    return DecisionResult(
        orders=tuple(
            {"symbol": symbol, "side": "buy", "qty": 1, "order_type": "market"}
            for symbol, close in closes.items()
            if close < mean_close
        )
    )


def build_example_strategy():
    """Return the idea in the same strategy shape accepted by a backtest."""
    return decision_strategy_from_function(
        mean_reversion_idea,
        strategy_id="mean-reversion-v1",
        decision_scope="universe_snapshot",
        required_lookback=1,
    )


def main() -> None:
    """Evaluate the idea against two in-memory bars."""
    now = datetime(2026, 1, 2, tzinfo=timezone.utc)
    context = DecisionContext(
        now,
        ("AAA", "BBB"),
        "stocks",
        "1d",
        PortfolioState({}, 1_000.0),
        {
            "AAA": (Bar(now, 10, 10, 10, 90, 1, None, None),),
            "BBB": (Bar(now, 10, 10, 10, 110, 1, None, None),),
        },
        1,
    )
    print(build_example_strategy().decide(context).to_dict())


if __name__ == "__main__":
    main()
