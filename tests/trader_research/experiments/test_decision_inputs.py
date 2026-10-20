"""Optional closed decision inputs for custom research strategies.

Subject: DecisionInput and DecisionInputProvider contracts.
Level: component.
Collaborators: real immutable core values, the research strategy adapter and
the managed JSON codec.
Guarantees: provider output is causal, bounded, provenance-carrying, scoped,
immutable and round-trippable without authority objects.
Non-goals: provider scientific validity, persistence and process isolation.
"""

from datetime import datetime, timedelta
import json

import pytest

from trader.event_store import NoOpEventStore
from trader.portfolio import Portfolio
from trader.strategies import DecisionInput, DecisionInputs, DecisionStrategy, DecisionResult
from trader_research.experiments.implementations.isolation.codec import (
    decision_context,
    decision_payload,
    json_default,
)
from trader_research.experiments.implementations.strategy_adapter import ResearchStrategyAdapter

from tests.trader_research.experiments.test_decision_context import NOW, _context, _reader


def _input(*, clock: datetime = NOW, available_at: datetime | None = None) -> DecisionInput:
    return DecisionInput(
        provider_id="zscore-v1",
        name="rank",
        decision_scope="universe_snapshot",
        decision_ts=clock,
        available_at=clock if available_at is None else available_at,
        value={"AAA": 0.4, "BBB": -0.2},
        provenance={"source": "completed-close", "lookback": 20},
    )


def test_decision_inputs_freeze_values_and_round_trip_through_worker_codec() -> None:
    """Provider values survive managed transport as immutable JSON data."""
    inputs = DecisionInputs((_input(),))
    assert DecisionInputs.from_dict(inputs.to_dict()) == inputs
    with pytest.raises(TypeError):
        inputs.values[0].value["AAA"] = 1.0  # type: ignore[index]
    context = _context()
    from dataclasses import replace

    with_inputs = replace(context, inputs=inputs)
    wire = json.loads(json.dumps(decision_payload(with_inputs), default=json_default))
    assert decision_context(wire).inputs == inputs


def test_decision_input_rejects_future_availability_and_nonfinite_values() -> None:
    """The provider contract cannot introduce future or non-finite evidence."""
    with pytest.raises(ValueError, match="not available"):
        _input(available_at=NOW + timedelta(hours=1))
    with pytest.raises(ValueError, match="non-finite"):
        DecisionInput(
            "provider", "score", "per_symbol", NOW, NOW, float("nan"), {}
        )


class RankProvider:
    """A deterministic universe provider used to exercise the adapter seam."""

    provider_id = "rank-v1"
    decision_scope = "universe_snapshot"
    required_lookback = 20

    def build(self, *, context):
        return DecisionInputs(
            (
                DecisionInput(
                    provider_id=self.provider_id,
                    name="rank",
                    decision_scope=self.decision_scope,
                    decision_ts=context.decision_ts,
                    available_at=context.decision_ts,
                    value={symbol: index for index, symbol in enumerate(context.symbols)},
                    provenance={"source": "test"},
                ),
            )
        )


class InputIdea(DecisionStrategy):
    """Consume optional provider data while retaining ordinary order output."""

    strategy_id = "input-idea"
    decision_scope = "universe_snapshot"
    required_lookback = 2

    def decide(self, context):
        assert context.inputs.values[0].name == "rank"
        return DecisionResult()


def test_adapter_adds_optional_provider_inputs_without_changing_order_contract() -> None:
    """The adapter materializes provider inputs before the closed callback."""
    adapter = ResearchStrategyAdapter(
        InputIdea(),
        symbols=["SPY"],
        asset_class="stocks",
        timeframe="1Min",
        input_providers=(RankProvider(),),
    )
    assert adapter.generate_orders_with_recent_bar_reader(
        run_id="run",
        cycle_id="cycle",
        decision_ts=NOW,
        event_store=NoOpEventStore(),
        portfolio=Portfolio.empty(cash_balance=100),
        recent_bar_reader=_reader(),
    ) == ()
