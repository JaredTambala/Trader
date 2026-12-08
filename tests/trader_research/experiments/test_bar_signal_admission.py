"""Bar Signal authoring through actual managed workers.

Subject: The generated factory, core caller and frozen OHLCV examples.
Level: Application integration. Collaborators: In-memory evidence and real Linux workers.
Guarantees: New arithmetic qualifies through the nominal core type and its actual caller.
Non-goals: Provider service availability, predictive performance or broker execution.
"""

import sys

import pytest

from trader_research.experiments import submit_python_revision
from tests.trader_research.experiments.support.component_authoring import _arguments, bar_context

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Requires managed Linux workers")


@pytest.mark.parametrize("defect", ["none", "lookalike", "wrong_score", "wrong_result"])
def test_exact_factory_must_pass_core_caller_and_expected_scores(defect):
    """A duck type, wrong scalar or untyped result cannot qualify a candidate."""
    ctx = bar_context()
    source = ctx["brief"].data["signal_interface"]["example"]
    if defect == "lookalike":
        source = source.replace("CloseChange(Signal)", "CloseChange")
    elif defect == "wrong_score":
        source = source.replace("bars[0].close - bars[1].close", "0.0")
    elif defect == "wrong_result":
        source = source.replace("return SignalEvaluation(bars[0].close - bars[1].close)", "return 0.0")
    result = submit_python_revision(**_arguments(ctx, source=source))
    assert "implementation_validation_report" in result.data, result.errors
    report = result.data["implementation_validation_report"]
    assert result.ok is (defect == "none"), result.errors
    assert report["fixture"]["runtime_contract"] == "trader.signals.Signal"
    assert report["fixture"]["caller_check"] == ("blocked" if defect in {"lookalike", "wrong_result"} else "passed")
    if defect == "none":
        assert [row["status"] for row in report["fixture"]["case_results"]] == ["passed"] * 3
