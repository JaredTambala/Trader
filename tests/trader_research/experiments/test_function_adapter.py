"""Subject: plain-function DecisionStrategy adapter.

Level: unit. Collaborators: only closed core value objects. Guarantees: a
research function receives DecisionContext and returns DecisionResult while
metadata and authority boundaries are validated. Non-goal: execution,
risk admission, managed-process isolation, or persistence.
"""

from datetime import datetime, timezone

import pytest

from trader.portfolio import PortfolioState
from trader.strategies import DecisionContext, DecisionResult
from trader_research.experiments.implementations import (
    FunctionDecisionStrategy,
    decision_strategy_from_function,
)


NOW = datetime(2026, 1, 2, tzinfo=timezone.utc)


def context() -> DecisionContext:
    """Build the smallest closed context needed by the adapter contract."""
    return DecisionContext(
        NOW, ("SPY",), "stocks", "1d", PortfolioState({}, 1_000.0), {"SPY": ()}, 0
    )


def test_plain_function_is_invoked_with_closed_context_and_result() -> None:
    """The adapter preserves the function's DecisionResult for host validation."""
    received = []

    def decide(value: DecisionContext) -> DecisionResult:
        received.append(value)
        return DecisionResult()

    strategy = decision_strategy_from_function(
        decide, strategy_id="idea-v1", decision_scope="universe_snapshot", required_lookback=32
    )

    result = strategy.decide(context())

    assert result == DecisionResult()
    assert received == [context()]
    assert strategy.strategy_id == "idea-v1"
    assert strategy.decision_scope == "universe_snapshot"
    assert strategy.required_lookback == 32


def test_adapter_rejects_non_decision_result() -> None:
    """A plain function cannot bypass the existing typed result boundary."""
    strategy = FunctionDecisionStrategy(lambda _: {}, strategy_id="idea-v1")  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="must return DecisionResult"):
        strategy.decide(context())


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"strategy_id": ""}, "strategy_id"),
        ({"strategy_id": "idea", "decision_scope": "bad"}, "decision_scope"),
        ({"strategy_id": "idea", "required_lookback": -1}, "required_lookback"),
        ({"strategy_id": "idea", "required_lookback": True}, "required_lookback"),
    ],
)
def test_adapter_validates_declaration(kwargs, message) -> None:
    """Invalid identity and data declarations fail before any decision runs."""
    with pytest.raises((TypeError, ValueError), match=message):
        FunctionDecisionStrategy(lambda _: DecisionResult(), **kwargs)


def test_adapter_rejects_non_context_input() -> None:
    """The function boundary accepts only the closed decision context."""
    strategy = FunctionDecisionStrategy(lambda _: DecisionResult(), strategy_id="idea")

    with pytest.raises(TypeError, match="DecisionContext"):
        strategy.decide(object())  # type: ignore[arg-type]
