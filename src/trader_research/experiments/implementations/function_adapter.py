"""Adapters for plain Python decision functions.

The adapter keeps a research idea expressed as ``decision(context)`` while
presenting the existing :class:`trader.strategies.DecisionStrategy` contract to
Trader's host-owned execution path.
"""

from collections.abc import Callable
from typing import Final

from trader.strategies import DecisionContext, DecisionResult, DecisionStrategy


_ALLOWED_SCOPES: Final = frozenset({"per_symbol", "universe_snapshot"})


class FunctionDecisionStrategy(DecisionStrategy):
    """Wrap a plain closed-input decision function as a research strategy.

    The function receives exactly one argument, a :class:`DecisionContext`, and
    must return a :class:`DecisionResult`. The host continues to own context
    materialization, result validation, risk, execution and evidence recording.
    """

    def __init__(
        self,
        decision: Callable[[DecisionContext], DecisionResult],
        *,
        strategy_id: str,
        decision_scope: str = "per_symbol",
        required_lookback: int = 0,
    ) -> None:
        """Bind identity and data requirements without exposing runtime state."""
        if not callable(decision):
            raise TypeError("decision must be callable")
        if not isinstance(strategy_id, str) or not strategy_id.strip() or len(strategy_id) > 256:
            raise ValueError("strategy_id must be a non-empty string of at most 256 characters")
        if decision_scope not in _ALLOWED_SCOPES:
            raise ValueError("decision_scope must be per_symbol or universe_snapshot")
        if type(required_lookback) is not int or not 0 <= required_lookback <= 200_000:
            raise ValueError("required_lookback must be between 0 and 200000")
        self._decision = decision
        self._strategy_id = strategy_id
        self.decision_scope = decision_scope
        self.required_lookback = required_lookback

    @property
    def strategy_id(self) -> str:
        """Return the stable researcher-supplied identity."""
        return self._strategy_id

    def decide(self, context: DecisionContext) -> DecisionResult:
        """Invoke the idea with the closed context and require its value result."""
        if not isinstance(context, DecisionContext):
            raise TypeError("decision function requires DecisionContext")
        result = self._decision(context)
        if not isinstance(result, DecisionResult):
            raise TypeError("decision function must return DecisionResult")
        return result


def decision_strategy_from_function(
    decision: Callable[[DecisionContext], DecisionResult],
    *,
    strategy_id: str,
    decision_scope: str = "per_symbol",
    required_lookback: int = 0,
) -> FunctionDecisionStrategy:
    """Create a ``DecisionStrategy`` from a plain research decision function."""
    return FunctionDecisionStrategy(
        decision,
        strategy_id=strategy_id,
        decision_scope=decision_scope,
        required_lookback=required_lookback,
    )
