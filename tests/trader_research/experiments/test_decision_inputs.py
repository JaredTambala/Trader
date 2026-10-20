"""Optional closed decision inputs for custom research strategies.

Subject: StrategyInput and StrategyInputProvider contracts.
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
from trader.strategies import StrategyInput, StrategyInputs, Strategy, StrategyOutput
from trader_research.experiments.implementations.isolation.codec import (
    strategy_context,
    strategy_payload,
    json_default,
)
from trader_research.experiments.implementations.strategy_adapter import StrategyHost

from tests.trader_research.experiments.test_decision_context import NOW, _context, _reader


def _input(*, clock: datetime = NOW, available_at: datetime | None = None) -> StrategyInput:
    return StrategyInput(
        provider_id="zscore-v1",
        name="rank",
        evaluation_scope="universe_snapshot",
        as_of_ts=clock,
        available_at=clock if available_at is None else available_at,
        value={"AAA": 0.4, "BBB": -0.2},
        provenance={"source": "completed-close", "lookback": 20},
    )


def test_decision_inputs_freeze_values_and_round_trip_through_worker_codec() -> None:
    """Provider values survive managed transport as immutable JSON data."""
    inputs = StrategyInputs((_input(),))
    assert StrategyInputs.from_dict(inputs.to_dict()) == inputs
    with pytest.raises(TypeError):
        inputs.values[0].value["AAA"] = 1.0  # type: ignore[index]
    context = _context()
    from dataclasses import replace

    with_inputs = replace(context, inputs=inputs)
    wire = json.loads(json.dumps(strategy_payload(with_inputs), default=json_default))
    assert strategy_context(wire).inputs == inputs


def test_decision_input_rejects_future_availability_and_nonfinite_values() -> None:
    """The provider contract cannot introduce future or non-finite evidence."""
    with pytest.raises(ValueError, match="not available"):
        _input(available_at=NOW + timedelta(hours=1))
    with pytest.raises(ValueError, match="non-finite"):
        StrategyInput(
            "provider", "score", "per_symbol", NOW, NOW, float("nan"), {}
        )


class RankProvider:
    """A deterministic universe provider used to exercise the adapter seam."""

    provider_id = "rank-v1"
    evaluation_scope = "universe_snapshot"
    required_lookback = 20

    def build(self, *, context):
        return StrategyInputs(
            (
                StrategyInput(
                    provider_id=self.provider_id,
                    name="rank",
                    evaluation_scope=self.evaluation_scope,
                    as_of_ts=context.as_of_ts,
                    available_at=context.as_of_ts,
                    value={symbol: index for index, symbol in enumerate(context.symbols)},
                    provenance={"source": "test"},
                ),
            )
        )


class InputIdea(Strategy):
    """Consume optional provider data while retaining ordinary order output."""

    strategy_id = "input-idea"
    evaluation_scope = "universe_snapshot"
    required_lookback = 2

    def evaluate(self, context):
        assert context.inputs.values[0].name == "rank"
        return StrategyOutput()


def test_adapter_adds_optional_provider_inputs_without_changing_order_contract() -> None:
    """The adapter materializes provider inputs before the closed callback."""
    adapter = StrategyHost(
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
