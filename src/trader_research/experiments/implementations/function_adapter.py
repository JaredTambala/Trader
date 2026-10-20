"""Adapters for plain Python strategy functions.

The adapter keeps an idea expressed as ``evaluate(context)`` while
presenting the bounded :class:`trader.strategies.Strategy` contract to
Trader's host-owned execution path.
"""

from collections.abc import Callable
from typing import Final

from trader.strategies import StrategyContext, StrategyOutput, Strategy


_ALLOWED_SCOPES: Final = frozenset({"per_symbol", "universe_snapshot"})


class FunctionStrategyAdapter(Strategy):
    """Wrap a plain closed-input function as a portable strategy.

    The function receives exactly one argument, a :class:`StrategyContext`, and
    must return a :class:`StrategyOutput`. The host continues to own context
    materialization, result validation, risk, execution and evidence recording.
    """

    def __init__(
        self,
        evaluate: Callable[[StrategyContext], StrategyOutput],
        *,
        strategy_id: str,
        evaluation_scope: str = "per_symbol",
        required_lookback: int = 0,
    ) -> None:
        """Bind identity and data requirements without exposing runtime state."""
        if not callable(evaluate):
            raise TypeError("evaluate must be callable")
        if not isinstance(strategy_id, str) or not strategy_id.strip() or len(strategy_id) > 256:
            raise ValueError("strategy_id must be a non-empty string of at most 256 characters")
        if evaluation_scope not in _ALLOWED_SCOPES:
            raise ValueError("evaluation_scope must be per_symbol or universe_snapshot")
        if type(required_lookback) is not int or not 0 <= required_lookback <= 200_000:
            raise ValueError("required_lookback must be between 0 and 200000")
        self._evaluate = evaluate
        self._strategy_id = strategy_id
        self.evaluation_scope = evaluation_scope
        self.required_lookback = required_lookback

    @property
    def strategy_id(self) -> str:
        """Return the stable researcher-supplied identity."""
        return self._strategy_id

    def evaluate(self, context: StrategyContext) -> StrategyOutput:
        """Invoke the idea with the closed context and require its value result."""
        if not isinstance(context, StrategyContext):
            raise TypeError("strategy function requires StrategyContext")
        result = self._evaluate(context)
        if not isinstance(result, StrategyOutput):
            raise TypeError("strategy function must return StrategyOutput")
        return result


def strategy_from_function(
    evaluate: Callable[[StrategyContext], StrategyOutput],
    *,
    strategy_id: str,
    evaluation_scope: str = "per_symbol",
    required_lookback: int = 0,
) -> FunctionStrategyAdapter:
    """Create a ``Strategy`` from a plain strategy function."""
    return FunctionStrategyAdapter(
        evaluate,
        strategy_id=strategy_id,
        evaluation_scope=evaluation_scope,
        required_lookback=required_lookback,
    )
