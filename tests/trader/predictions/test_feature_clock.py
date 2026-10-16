"""Requested-clock validation at the prediction runtime boundary.

Subject: Custom feature producer clock integrity.
Level: Unit contracts.
Collaborators: Real binding/domain values and deterministic doubles.
Guarantees: Shifted batches never reach inference; valid instants preserve behavior.
Non-goals: OS isolation, feature correctness, database persistence or model efficacy.
"""

from dataclasses import replace
from datetime import timedelta, timezone

import pytest

from tests.trader.predictions.test_predictions import (
    NOW,
    FixtureFeatureProvider,
    FixturePredictor,
    RecordingStore,
    _binding,
)
from trader.predictions import PredictionRuntimeError


class ShiftedFeatures(FixtureFeatureProvider):
    """Return internally consistent features under a different decision clock."""

    def __init__(self, shift):
        self.shift = shift

    def build(self, **kwargs):
        kwargs["context"] = replace(
            kwargs["context"], decision_ts=kwargs["context"].decision_ts + self.shift
        )
        return super().build(**kwargs)


class UncalledPredictor(FixturePredictor):
    """Fail if invalid features reach inference."""

    def predict(self, request):
        raise AssertionError("invalid features reached inference")


@pytest.mark.parametrize("seconds", [-60, 60, 86400])
@pytest.mark.parametrize("failure_action", ["fail_closed", "skip_decision"])
def test_shifted_features_never_reach_inference(seconds, failure_action):
    """Reject both stale and future self-consistent clocks under failure policies."""
    store = RecordingStore()
    binding = replace(
        _binding(predictor=UncalledPredictor(), failure_action=failure_action),
        feature_provider=ShiftedFeatures(timedelta(seconds=seconds)),
    )

    def evaluate():
        return binding.evaluate(
            run_id="run", cycle_id="cycle", decision_ts=NOW, event_store=store
        )

    if failure_action == "fail_closed":
        with pytest.raises(
            PredictionRuntimeError, match="does not match requested decision"
        ):
            evaluate()
    else:
        assert evaluate().strategy_inputs == ()
    assert len(store.events) == 1
    evidence = store.events[0][1]
    assert evidence["decision_ts"] == NOW
    assert evidence["status"] == "error"
    assert f"requested={NOW.isoformat()}" in evidence["error_message"]
    assert "returned=" in evidence["error_message"]


@pytest.mark.parametrize(
    "decision",
    [NOW, NOW.replace(tzinfo=None), NOW.astimezone(timezone(timedelta(hours=2)))],
)
def test_equivalent_requested_instants_preserve_prediction(decision):
    """Preserve existing UTC-naive semantics and equivalent aware instants."""
    result = _binding().evaluate(
        run_id="run",
        cycle_id="cycle",
        decision_ts=decision,
        event_store=RecordingStore(),
    )
    assert result.prediction_batch.decision_ts == NOW
    assert [item.value for item in result.strategy_inputs] == [0.01, 0.02]


def test_future_bar_perturbation_cannot_change_prior_prediction():
    """Changing unavailable prices leaves feature hashes and predictions unchanged."""
    from trader.backtest.recent_bars import InMemoryRecentBarReader
    from trader.signals import Bar
    from trader_standard.predictions.features import BarFeatureProvider

    provider = BarFeatureProvider(
        feature_set={
            "feature_set_id": "fixture",
            "feature_set_digest": "digest",
            "schema": [{"name": "close", "transform": {"kind": "bar_field"}}],
        },
        decision_scope="universe_snapshot",
    )
    binding = replace(_binding(), feature_provider=provider)
    results = []
    for future_close in (1.0, 1000000.0):
        bars = [
            Bar(
                ts=NOW + timedelta(minutes=offset),
                open=value,
                high=value,
                low=value,
                close=value,
                volume=1.0,
                vwap=None,
                trade_count=None,
            )
            for offset, value in [(-1, 100.0), (1, future_close)]
        ]
        reader = InMemoryRecentBarReader(
            bars_by_symbol={"AAA": bars, "BBB": bars},
            asset_class="stocks",
            timeframe="1Min",
        )
        results.append(
            binding.evaluate(
                run_id="run",
                cycle_id="cycle",
                decision_ts=NOW,
                event_store=RecordingStore(),
                recent_bar_reader=reader.at_cutoff(NOW),
            )
        )
    assert results[0].feature_batch.input_hash == results[1].feature_batch.input_hash
    assert results[0].strategy_inputs == results[1].strategy_inputs
    assert [item.value for item in results[0].strategy_inputs] == [1.0, 1.0]
