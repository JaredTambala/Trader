"""Subject: plain-function Strategy adapter.

Level: unit. Collaborators: only closed core value objects. Guarantees: a
research function receives StrategyContext and returns StrategyOutput while
metadata and authority boundaries are validated. Non-goals: execution,
risk admission, managed-process isolation, or persistence.
"""

from datetime import datetime, timezone

import pytest

from trader.portfolio import PortfolioState
from trader.strategies import StrategyContext, StrategyOutput
from trader_research.experiments.implementations import (
    FunctionStrategyAdapter,
    strategy_from_function,
)


NOW = datetime(2026, 1, 2, tzinfo=timezone.utc)


def context() -> StrategyContext:
    """Build the smallest closed context needed by the adapter contract."""
    return StrategyContext(
        NOW, ("SPY",), "stocks", "1d", PortfolioState({}, 1_000.0), {"SPY": ()}, 0
    )


def test_plain_function_is_invoked_with_closed_context_and_result() -> None:
    """The adapter preserves the function's StrategyOutput for host validation."""
    received = []

    def evaluate(value: StrategyContext) -> StrategyOutput:
        received.append(value)
        return StrategyOutput()

    strategy = strategy_from_function(
        evaluate, strategy_id="idea-v1", evaluation_scope="universe_snapshot", required_lookback=32
    )

    result = strategy.evaluate(context())

    assert result == StrategyOutput()
    assert received == [context()]
    assert strategy.strategy_id == "idea-v1"
    assert strategy.evaluation_scope == "universe_snapshot"
    assert strategy.required_lookback == 32


def test_adapter_rejects_non_decision_result() -> None:
    """A plain function cannot bypass the existing typed result boundary."""
    strategy = FunctionStrategyAdapter(lambda _: {}, strategy_id="idea-v1")  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="must return StrategyOutput"):
        strategy.evaluate(context())


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"strategy_id": ""}, "strategy_id"),
        ({"strategy_id": "idea", "evaluation_scope": "bad"}, "evaluation_scope"),
        ({"strategy_id": "idea", "required_lookback": -1}, "required_lookback"),
        ({"strategy_id": "idea", "required_lookback": True}, "required_lookback"),
    ],
)
def test_adapter_validates_declaration(kwargs, message) -> None:
    """Invalid identity and data declarations fail before any decision runs."""
    with pytest.raises((TypeError, ValueError), match=message):
        FunctionStrategyAdapter(lambda _: StrategyOutput(), **kwargs)


def test_adapter_rejects_non_context_input() -> None:
    """The function boundary accepts only the closed decision context."""
    strategy = FunctionStrategyAdapter(lambda _: StrategyOutput(), strategy_id="idea")

    with pytest.raises(TypeError, match="StrategyContext"):
        strategy.evaluate(object())  # type: ignore[arg-type]
