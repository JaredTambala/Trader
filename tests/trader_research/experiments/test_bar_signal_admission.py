"""Bar Signal authoring through actual managed workers.

Subject: The generated factory, core caller and frozen OHLCV examples.
Level: Application integration. Collaborators: In-memory evidence and real Linux workers.
Guarantees: New arithmetic qualifies through the nominal core type and its actual caller.
Non-goals: Provider service availability, predictive performance or broker execution.
"""

import subprocess
import sys

import pytest

from trader_research.experiments import submit_python_revision
from tests.trader_research.experiments.support.component_authoring import _arguments, bar_context

def test_methods_rejects_an_oversized_bar_definition_before_it_can_be_accepted():
    """The manual service and agent share a bounded, transportable bar definition."""
    from tests.trader_research.experiments.support.component_authoring import bar_payload

    ctx = bar_context()
    payload = bar_payload()
    payload["input_contract"]["history_sessions"] = 512
    for item in payload["parameters"]["examples"]:
        item["bars"] *= 256
    result = ctx["methods"].define(payload)
    assert not result.ok and "definition" not in result.artifacts
    assert "16,000" in str(result.errors)


def test_reviewed_comparison_separates_continuous_scores_from_exact_decisions():
    """Binary price subtraction may round, while categorical scores and zero stay exact."""
    from trader_research.foundation.bar_scores import bar_score_matches

    actual, expected = {"value": 1.20 - 1.10}, {"value": 0.10}
    assert bar_score_matches(actual, expected, "relative")
    assert not bar_score_matches(actual, expected, "exact")
    assert not bar_score_matches({"value": 1e-14}, {"value": 0}, "relative")
    assert not bar_score_matches({"value": 1 + 1e-14}, {"value": 1}, "exact")


def test_researcher_can_rerun_the_exact_bar_revision_in_the_editor(tmp_path):
    """The published editor runner reopens the frozen fixtures and executes the same core caller."""
    from hashlib import sha256

    from trader_research.coding.investigation_review import editor_revision

    ctx = bar_context()
    brief = ctx["executor"].evidence.get_brief(ctx["definition"], ctx["formal"])
    root = editor_revision(tmp_path, brief)
    candidate = root / "coding_workspace_test" / "candidate" / "implementation.py"
    candidate.parent.mkdir(parents=True)
    source = ctx["brief"].data["signal_interface"]["example"]
    accepts_short = source.replace("if len(bars) < self.window:", "if not bars:").replace("bars[1].close", "bars[-1].close")
    for data, failures in ((source, 0), (source.replace("CloseChange(Signal)", "CloseChange"), 3), (accepts_short, 1),
                           (source.replace("build_component(parameters)", "build_component(window)"), 3)):
        candidate.write_text(data)
        result = subprocess.run([sys.executable, str(root / "rerun.py")], cwd=root,
                                text=True, capture_output=True, timeout=30, check=False)
        assert result.returncode == int(bool(failures)), result.stdout + result.stderr
        assert sha256(candidate.read_bytes()).hexdigest() in result.stdout
        assert f"{3 - failures} passed, {failures} failed" in result.stdout


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Requires managed Linux workers")


@pytest.mark.parametrize("defect", ["none", "lookalike", "wrong_score", "wrong_result", "short_history", "wrong_factory"])
def test_exact_factory_must_pass_core_caller_and_expected_scores(defect):
    """A duck type, wrong scalar or untyped result cannot qualify a candidate."""
    ctx = bar_context()
    source = ctx["brief"].data["signal_interface"]["example"]
    if defect == "lookalike":
        source = source.replace("CloseChange(Signal)", "CloseChange")
    elif defect == "wrong_score":
        source = source.replace("bars[0].close - bars[1].close", "0.0")
    elif defect == "wrong_factory":
        source = source.replace("build_component(parameters)", "build_component(window)")
    elif defect == "short_history":
        source = source.replace("if len(bars) < self.window:", "if not bars:").replace("bars[1].close", "bars[-1].close")
    elif defect == "wrong_result":
        source = source.replace("return SignalEvaluation(bars[0].close - bars[1].close)", "return 0.0")
    result = submit_python_revision(**_arguments(ctx, source=source))
    assert "implementation_validation_report" in result.data, result.errors
    report = result.data["implementation_validation_report"]
    assert result.ok is (defect == "none"), result.errors
    assert report["fixture"]["runtime_contract"] == "trader.signals.Signal"
    assert report["fixture"]["caller_check"] == ("blocked" if defect in {"lookalike", "wrong_result", "short_history", "wrong_factory"} else "passed")
    if defect == "none":
        assert [row["status"] for row in report["fixture"]["case_results"]] == ["passed"] * 3
