"""Custom producer evidence through the actual host strategy boundary.

Subject: StrategyOutput and observation semantics/provenance.
Level: Domain and component integration.
Collaborators: Real adapter and admitted source; recording event store only.
Guarantees: No-trade observations survive, incompatible clocks/semantics fail,
producer diagnostics are bounded and evidence is revalidated before persistence.
Non-goals: Scientific calibration, OS isolation, model fitting or broker execution.
"""

from dataclasses import replace
from datetime import timedelta
import json

import pytest

from trader.portfolio import Portfolio
from trader.indicators import IndicatorObservation
from trader.predictions import ObservationProvenance, PredictionObservation
from trader.strategies import SignalObservation, StrategyDiagnostic, StrategyOutput, Strategy
from trader_research.experiments.implementations.strategy_adapter import StrategyHost
from tests.trader.predictions.test_predictions import NOW, RecordingStore


def observation(**changes):
    """Build known-answer engineering evidence with explicit declared input/fit IDs."""
    values = dict(output_name="alpha", semantics="expected_return", value=0.002,
                  horizon="28min", symbol="SPY", units="simple_return",
                  uncertainty={"standard_error": 0.001},
                  provenance=ObservationProvenance(("SPY",), NOW, NOW - timedelta(minutes=1),
                                                   ("fixture-input-v1",), "fixture-fit-v1"))
    return PredictionObservation(**{**values, **changes})


def run_result(result, store=None):
    """Invoke the same host boundary used by admitted custom strategies."""
    class Idea(Strategy):
        strategy_id = "evidence-fixture"

        def evaluate(self, context):
            return result

    store = store or RecordingStore()
    strategy = StrategyHost(Idea(), symbols=["SPY"], asset_class="stocks", timeframe="1Min",
                                       implementation_ref="implementation-fixture-v1")
    orders = strategy.generate_orders(run_id="run", cycle_id="cycle", decision_ts=NOW,
                                      event_store=store, portfolio=Portfolio.empty())
    return orders, store


def test_no_trade_decision_retains_reopenable_forecast_and_diagnostics():
    """A no-trade result retains the complete forecast, fit, uncertainty and input clocks."""
    result = StrategyOutput(observations=(observation(),),
                            diagnostics=(StrategyDiagnostic("training_rows", 60, "count", "alpha"),))
    assert StrategyOutput.from_dict(json.loads(json.dumps(result.to_dict()))) == result
    orders, store = run_result(result)
    assert orders == ()
    kind, row = store.events[0]
    assert kind == "prediction_events"
    assert row["run_id"] == "run" and row["cycle_id"] == "cycle"
    assert PredictionObservation.from_dict(json.loads(row["value_payload"])) == observation()
    assert json.loads(row["payload"]) == {
        "producer_kind": "custom_strategy", "strategy_id": "evidence-fixture",
        "implementation_ref": "implementation-fixture-v1",
        "diagnostics": [result.diagnostics[0].to_dict()],
    }
    assert "model_version_id" not in row  # Custom code is not an invented ML deployment.


def test_diagnostics_without_predictions_or_orders_are_retained():
    """Insufficient-history diagnostics remain inspectable even before a model is fitted."""
    _, store = run_result(StrategyOutput(diagnostics=(StrategyDiagnostic("training_rows", 0, "count"),)))
    assert len(store.events) == 1
    assert store.events[0][1]["value_payload"] is None
    assert json.loads(store.events[0][1]["payload"])["diagnostics"][0]["value"] == 0


def test_signal_and_indicator_evidence_is_host_owned_and_linked_to_orders():
    """The host persists returned signal evidence and attaches its deterministic ID to orders."""
    signal = SignalObservation(
        signal_name="mean_reversion",
        symbol="SPY",
        evaluation_scope="per_symbol",
        value=-0.25,
        target_qty=2,
        provenance={"source": "close-minus-sma", "lookback": 20},
        indicators=(IndicatorObservation("sma_20", NOW, 101.0),),
    )
    orders, store = run_result(StrategyOutput(
        signals=(signal,),
        orders=({"symbol": "SPY", "side": "buy", "qty": 2, "order_type": "market"},),
    ))

    assert orders[0]["signal_event_id"].startswith("signal_")
    assert [kind for kind, _ in store.events] == ["signal_events", "indicator_events"]
    signal_row = store.events[0][1]
    indicator_row = store.events[1][1]
    assert signal_row["signal_event_id"] == orders[0]["signal_event_id"]
    assert signal_row["signal_name"] == "mean_reversion"
    assert json.loads(indicator_row["payload"])["metadata"]["signal_event_id"] == signal_row["signal_event_id"]


def test_signal_scope_and_duplicate_identities_fail_before_evidence_write():
    """The host rejects scope mismatches and duplicate signal identities before persistence."""
    store = RecordingStore()
    signal = SignalObservation("entry", "SPY", "universe_snapshot", 1.0)
    with pytest.raises(ValueError, match="scope"):
        run_result(StrategyOutput(signals=(signal,)), store)
    assert store.events == []
    with pytest.raises(ValueError, match="unique"):
        StrategyOutput(signals=(
            SignalObservation("entry", "SPY", "per_symbol", 1.0),
            SignalObservation("entry", "SPY", "per_symbol", 2.0),
        ))


def test_descriptive_universe_observation_does_not_imply_tradable_symbol():
    """A named universe statistic can be retained independently of instrument orders."""
    value = observation(semantics="event_response", symbol=None,
                        provenance=ObservationProvenance(("universe:fixture",), NOW, NOW, ("events-v1",)))
    orders, store = run_result(StrategyOutput(observations=(value,)))
    assert orders == () and store.events[0][1]["symbol"] is None


@pytest.mark.parametrize("semantics,value,units", [
    ("rank", 0, "ordinal"), ("rank", 1.2, "ordinal"), ("rank", 1, "simple_return"),
    ("expected_return", {}, "ordinal"), ("expected_return", 0.1, "ordinal"), ("probability", 1.1, "fraction"),
    ("target_weight", True, "weight"), ("score", float("nan"), "score"),
])
def test_known_semantics_reject_invalid_values_or_units(semantics, value, units):
    """Ranks, probabilities, forecasts and target weights retain distinct numeric meaning."""
    with pytest.raises(ValueError):
        observation(semantics=semantics, value=value, units=units)


@pytest.mark.parametrize("change", ["clock", "fit", "units", "null", "provenance"])
def test_incomplete_or_shifted_producer_evidence_fails_before_any_write(change):
    """Missing fit identity, units or provenance and shifted clocks cannot enter evidence."""
    store = RecordingStore()
    with pytest.raises(ValueError):
        value = observation()
        if change == "clock":
            value = replace(value, provenance=replace(value.provenance, decision_ts=NOW + timedelta(seconds=1)))
        elif change == "fit":
            value = replace(value, provenance=replace(value.provenance, fit_ref=None))
        else:
            value = replace(value, **{"units": None} if change == "units" else
                            {"value": None} if change == "null" else {"provenance": None})
        run_result(StrategyOutput(observations=(value,)), store)
    assert store.events == []


def test_future_availability_and_invalid_evidence_identity_are_rejected():
    """Producer declarations cannot place knowledge after the decision or split a string into IDs."""
    with pytest.raises(ValueError, match="availability"):
        replace(observation().provenance, available_at=NOW + timedelta(seconds=1))
    payload = observation().provenance.to_dict()
    payload["subject"] = "SPY"
    with pytest.raises(ValueError, match="sequence"):
        ObservationProvenance.from_dict(payload)


def test_output_limits_and_mutated_nested_values_are_rechecked():
    """Invalid producer state cannot bypass host validation through nested mutable payloads."""
    with pytest.raises(ValueError, match="collection limits"):
        StrategyOutput(diagnostics=tuple(StrategyDiagnostic(str(i), i, "count") for i in range(129)))
    with pytest.raises(ValueError, match="100000-byte"):
        StrategyOutput(observations=(observation(metadata={"oversized": "x" * 100_000}),))
    value = observation(metadata={"fit": "ok"})
    result = StrategyOutput(observations=(value,))
    value.metadata["fit"] = float("nan")
    store = RecordingStore()
    with pytest.raises(ValueError):
        run_result(result, store)
    assert store.events == []


def test_obsolete_order_only_callback_is_rejected():
    """The custom callback cutover has one explicit result contract, without a fallback reader."""
    with pytest.raises(ValueError, match="StrategyOutput"):
        run_result([])


SOURCE = '''from trader.strategies import Strategy, StrategyOutput, StrategyDiagnostic
from trader.predictions import PredictionObservation, ObservationProvenance
class Idea(Strategy):
    strategy_id = "evidence-fixture"
    def evaluate(self, context):
        return StrategyOutput(observations=(PredictionObservation(
            output_name="alpha", semantics="expected_return", value=0.002, horizon="28min",
            symbol=context.symbols[0], units="simple_return", uncertainty={"standard_error": 0.001},
            provenance=ObservationProvenance(context.symbols, context.as_of_ts, context.as_of_ts,
                ("fixture-input-v1",), "fixture-fit-v1")),),
            diagnostics=(StrategyDiagnostic("training_rows", 60, "count", "alpha"),))
def build_strategy():
    return Idea()
'''


def test_admitted_source_produces_no_trade_evidence_through_normal_factory():
    """A researcher can register and validate the result contract without platform edits."""
    from trader_research.experiments.implementations import (
        register_strategy_implementation, validate_strategy_implementation,
        load_passed_implementation, instantiate_strategy,
    )
    from trader_research.foundation import InMemoryResearchArtifactStore
    artifacts = InMemoryResearchArtifactStore()
    registered = register_strategy_implementation(name="evidence", version="1", source_code=SOURCE,
                                                  factory_name="build_strategy", artifact_store=artifacts)
    assert registered.ok, registered.errors
    implementation_id = registered.data["implementation_version"]["implementation_version_id"]
    validated = validate_strategy_implementation(implementation_version_id=implementation_id, artifact_store=artifacts)
    assert validated.ok, validated.errors
    implementation, _ = load_passed_implementation(artifacts,
        validated.data["implementation_validation_report"]["validation_id"], expected_kind="strategy")
    strategy = instantiate_strategy(implementation, symbols=["SPY"], asset_class="stocks", timeframe="1Min", parameters={})
    events = RecordingStore()
    assert strategy.generate_orders(run_id="r", cycle_id="c", decision_ts=NOW,
                                    event_store=events, portfolio=Portfolio.empty()) == ()
    assert json.loads(events.events[0][1]["payload"])["implementation_ref"] == implementation_id


def test_no_trade_numeric_diagnostics_are_visible_in_scoped_replay():
    """Actual host-admitted no-trade diagnostics retain numeric meaning in DEBUG output."""
    import io
    from trader.diagnostics import replay_diagnostics
    from trader_logging import RuntimeLogger, LogConfig

    output = io.StringIO()
    sink = RuntimeLogger("test", LogConfig("DEBUG", "json"), output)
    with replay_diagnostics(sink, details=True, run_id="run"):
        orders, _ = run_result(StrategyOutput(diagnostics=(StrategyDiagnostic("training_rows", 0, "count"),)))
    logs = [json.loads(line) for line in output.getvalue().splitlines()]
    diagnostic = next(row for row in logs if row["event"] == "strategy.diagnostic")
    assert orders == () and diagnostic["fields"]["diagnostic_value"] == 0
    assert diagnostic["fields"]["diagnostic_name"] == "training_rows"
    assert diagnostic["correlation"]["cycle_id"] == "cycle"
    assert sink.failure_count == 0
