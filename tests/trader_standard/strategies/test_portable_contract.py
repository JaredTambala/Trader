"""Portable strategy contract and parity fixtures.

Subject: bounded ``Strategy`` input/output contract. Level: component.
Collaborators: immutable core value objects only. Guarantees: one strategy can
describe per-symbol or universe behaviour, serialize its output, and expose
bounded signal evidence without receiving execution authority. Non-goals:
cycle scheduling, risk admission, broker submission, or accounting parity.
"""

from datetime import datetime, timezone

from trader.portfolio import PortfolioState
from trader.strategies import (
    SignalObservation,
    Strategy,
    StrategyContext,
    StrategyOutput,
)


NOW = datetime(2026, 1, 2, tzinfo=timezone.utc)


class UniverseFixtureStrategy(Strategy):
    """Return a deterministic multi-asset output used by later parity tests."""

    strategy_id = "fixture:universe:v1"
    evaluation_scope = "universe_snapshot"
    required_lookback = 2

    def evaluate(self, context: StrategyContext) -> StrategyOutput:
        """Emit one signal and one order for the first ranked symbol."""
        symbol = context.symbols[0]
        return StrategyOutput(
            signals=(
                SignalObservation(
                    signal_name="fixture_rank",
                    symbol=symbol,
                    evaluation_scope=context.inputs.values[0].evaluation_scope
                    if context.inputs.values
                    else self.evaluation_scope,
                    value=0.75,
                    target_qty=1.0,
                    provenance={"fixture": "portable-contract"},
                ),
            ),
            orders=(
                {
                    "symbol": symbol,
                    "side": "buy",
                    "qty": 1.0,
                    "order_type": "market",
                },
            ),
        )


def _context() -> StrategyContext:
    """Build a complete immutable universe context for the fixture strategy."""
    return StrategyContext(
        NOW,
        ("AAA", "BBB"),
        "stocks",
        "1Min",
        PortfolioState({}, 1_000.0),
        {"AAA": (), "BBB": ()},
        2,
    )


def test_portable_strategy_returns_round_trippable_orders_and_signal_evidence() -> None:
    """The canonical output preserves the exact candidate order and signal evidence."""
    result = UniverseFixtureStrategy().evaluate(_context())

    assert result.orders == (
        {"symbol": "AAA", "side": "buy", "qty": 1.0, "order_type": "market"},
    )
    assert result.signals[0].signal_name == "fixture_rank"
    assert StrategyOutput.from_dict(result.to_dict()) == result


def test_portable_strategy_context_is_immutable_and_bounded() -> None:
    """The strategy sees a snapshot and cannot reach host execution authority."""
    context = _context()

    assert context.as_of_ts == NOW
    assert context.symbols == ("AAA", "BBB")
    assert not hasattr(context, "event_store")
    assert not hasattr(context, "broker")
    assert not hasattr(context, "reader")
