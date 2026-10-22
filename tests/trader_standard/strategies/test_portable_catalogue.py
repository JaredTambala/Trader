"""Exercise the first maintained strategies through the portable contract.

Subject: No-op, random, and toggle catalogue strategies.
Level: Pure contract unit tests.
Collaborators: Real Strategy implementations and immutable context values.
Guarantees: The migrated strategies return bounded StrategyOutput values without
receiving event-store or broker authority.
Non-goals: Broker fills, risk admission, and catalogue strategies not yet migrated.
"""

from datetime import datetime, timezone

from trader.portfolio import PortfolioState, Position
from trader.strategies import StrategyContext, StrategyOutput
from trader_standard.strategies import NoOpStrategy, RandomStrategy, ToggleUnitStrategy


def _context(*, positions=None) -> StrategyContext:
    """Build a two-symbol context with an immutable account snapshot."""
    return StrategyContext(
        as_of_ts=datetime(2026, 1, 1, tzinfo=timezone.utc),
        symbols=("AAA", "BBB"),
        asset_class="stocks",
        timeframe="1Min",
        account=PortfolioState(positions or {}, 1000.0),
        windows={"AAA": (), "BBB": ()},
        lookback=0,
    )


def test_noop_is_a_portable_strategy() -> None:
    """No-op output is bounded and contains no candidate orders."""
    result = NoOpStrategy().evaluate(_context())

    assert isinstance(result, StrategyOutput)
    assert result.orders == ()


def test_random_strategy_uses_context_symbols_and_seeded_output() -> None:
    """Seeded smoke orders remain deterministic and use only the supplied context symbols."""
    result = RandomStrategy(symbols=("AAA", "BBB"), buy_probability=1.0, rng_seed=7).evaluate(_context())

    assert tuple(order["symbol"] for order in result.orders) == ("AAA", "BBB")
    assert all(order["side"] == "buy" for order in result.orders)


def test_toggle_strategy_reads_only_the_account_snapshot() -> None:
    """Toggle emits a buy for flat and a flattening sell for long exposure."""
    result = ToggleUnitStrategy(symbols=("AAA", "BBB"), order_qty=2.0).evaluate(
        _context(positions={"BBB": Position("BBB", 3.0, 10.0)})
    )

    assert result.orders == (
        {"symbol": "AAA", "side": "buy", "qty": 2.0, "order_type": "market"},
        {"symbol": "BBB", "side": "sell", "qty": 3.0, "order_type": "market"},
    )
