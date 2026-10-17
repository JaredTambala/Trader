"""Optional inference adapter diagnostic contracts.

Subject: safe success/error/timeout observations without changing predictions.
Level: unit. Collaborators: real adapter and core contracts, fake frame/model/clock.
Guarantees: inference identity and status survive; provider prose is absent from logs.
Non-goals: real MLflow server, deployment governance or prediction quality.
"""

from io import StringIO
import json
import pytest
from trader_logging import RuntimeLogger, LogConfig
from trader.operational import operational_logging
from trader.predictions import PredictionRequest
from trader_mlflow import MLflowPyfuncPredictor
from tests.trader_mlflow.inference.test_pyfunc_inference_adapter import (
    _Frame,
    _identity,
    _batch,
)


@pytest.mark.parametrize("outcome", ["success", "error", "timeout"])
def test_inference_outcome_and_identity_are_preserved(outcome, monkeypatch):
    """Safe diagnostics distinguish inference outcomes without exposing provider failures."""

    class Model:
        def predict(self, frame):
            if outcome == "error":
                raise RuntimeError("private-provider-response")
            return [[0.5]]

    times = iter([0.0, 1.0 if outcome == "timeout" else 0.001])
    monkeypatch.setattr("trader_mlflow.inference.perf_counter", lambda: next(times))
    predictor = MLflowPyfuncPredictor(
        model=Model(),
        dataframe_factory=_Frame,
        identity=_identity(),
        output_contract=(
            {
                "name": "alpha",
                "semantics": "expected_return",
                "horizon": "1bar",
                "units": "return",
            },
        ),
    )
    output = StringIO()
    logger = RuntimeLogger("test.inference", LogConfig("DEBUG", "json"), stream=output)
    with operational_logging(logger):
        result = predictor.predict(
            PredictionRequest(
                run_id="run-model",
                cycle_id="cycle-model",
                feature_batch=_batch(),
                requested_outputs=("alpha",),
                timeout_ms=100,
            )
        )
    assert result.status == outcome
    events = [json.loads(line) for line in output.getvalue().splitlines()]
    assert events[-1]["fields"]["status"] == outcome
    assert all(e["correlation"]["run_id"] == "run-model" for e in events)
    assert "private-provider-response" not in output.getvalue()
    assert logger.failure_count == 0
