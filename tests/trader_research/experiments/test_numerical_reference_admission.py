"""Exercise independent admission and editor replay for a numerical signal outside the turnover pilot.

Subject: exact numerical reference, managed checks and revision-local replay.
Level: Application integration.
Collaborators: The real isolated Python worker and in-memory artifact stores.
Guarantees: hand-calculated answers, immutable evidence and detection of a wrong score convention.
Non-goals: a researcher's adoption, market-data qualification or predictive performance.
"""

from copy import deepcopy
from hashlib import sha256
import json
import subprocess
import sys

import pytest

from trader_research.coding.investigation_review import editor_revision
from trader_research.experiments.implementations.component_authoring import submit_component_revision
from trader_research.foundation import ArtifactReference
from tests.trader_research.experiments.support.component_authoring import _arguments, _setup
from tests.trader_research.governance.support.component_decisions import authorize
from tests.trader_research.methodology.component_fixtures import definition_payload


def range_definition():
    """Return the closing price's fractional location and its signed score."""
    return definition_payload(
        name="Close location in the daily range", operation="numerical_signal_v1",
        parameters={
            "observations": {"close": "Completed close", "high": "Session high", "low": "Session low"},
            "variants": [{"key": "location", "label": "Signed close location",
                          "raw": "(close-low)/(high-low)", "score": "2*raw-1"}],
            "selected": "location", "examples": [
                {"label": "Upper quarter", "values": {"low": "96", "high": "104", "close": "102"}}],
        },
        input_contract={"kind": "named_observations", "clock": "completed_session_close",
                        "history_sessions": 1, "horizon_sessions": 1},
        output_contract={"kind": "scalar_score", "units": "dimensionless"},
        numeric_policy="rational_half_even_12", missing_policy="required_input_unavailable",
    )


# This independently supplied candidate uses Decimal; the reference uses exact fractions.
SOURCE = '''from decimal import Decimal

def display(number):
    return format(number, ".12f").rstrip("0").rstrip(".") if number else "0"

class CloseLocation:
    def evaluate(self, observations):
        if None in observations.values():
            return {"raw": None, "score": None, "status": "unavailable"}
        low, high, close = (Decimal(observations[k]) for k in ("low", "high", "close"))
        if high == low:
            return {"raw": None, "score": None, "status": "unavailable"}
        raw = (close - low) / (high - low)
        return {"raw": display(raw), "score": display(2 * raw - 1), "status": "available"}

def build_component(parameters):
    return CloseLocation()
'''


@pytest.mark.skipif(sys.platform != "linux", reason="the managed worker and investigation editor run Linux")
def test_new_signal_rejects_wrong_score_and_replays_correct_source(tmp_path):
    """A wrong convention fails before repair, and the researcher can reproduce the exact passing source."""
    ctx = _setup(profile="momentum", authorize=False)
    methods = ctx["methods"]
    ref = ArtifactReference(**methods.define(range_definition()).artifacts["definition"])
    report = ArtifactReference(**methods.validate(ref).artifacts["formal_report"])
    brief = methods.get_brief(ref, report)
    ctx.update(definition=ref, formal=report, working_id=ctx["human"].create(ref).working_id,
               brief=brief, profile="Close location")
    manifest = deepcopy(brief.data["reference_cases"])
    cases = {case["name"]: case["expected"] for case in manifest["cases"]}
    assert cases["review_input"] == {"raw": "0.75", "score": "0.5", "status": "available"}
    assert cases["equal_inputs"] == cases["missing_low"] == {"raw": None, "score": None, "status": "unavailable"}
    assert [row["name"] for row in manifest["rejections"]] == ["nonfinite", "after_cutoff"]
    assert ctx["human"].read(ctx["working_id"]).authorization_receipt_id is None
    ctx["authorization"] = authorize(ctx, attempts=2, timeout=300)
    directory = editor_revision(tmp_path, ctx["human"].evidence.get_brief(ref, report))
    frozen = (directory / "review.json").read_bytes()

    def submit(source, operation, previous=None):
        args = _arguments(ctx, source=source, operation=operation, previous=previous)
        args["authority"] = args.pop("component_authority")
        return submit_component_revision(**args)

    failed = submit(SOURCE.replace("display(2 * raw - 1)", "display(raw)"), "wrong-score")
    assert not failed.ok
    results = failed.data["implementation_validation_report"]["fixture"]["case_results"]
    wrong = next(row for row in results if row["name"] == "review_input")
    assert wrong["status"] == "blocked" and wrong["actual"][0]["score"] == "0.75"
    passed = submit(SOURCE, "corrected-score", ArtifactReference(**failed.artifacts["implementation_version"]))
    assert passed.ok, passed.errors
    assert all(row["status"] == "passed" for row in passed.data["implementation_validation_report"]["fixture"]["case_results"])
    candidate = directory / "coding_workspace_corrected" / "candidate" / "implementation.py"
    candidate.parent.mkdir(parents=True)
    candidate.write_text(SOURCE)
    replay = subprocess.run([directory / "rerun.py", "--workspace", "coding_workspace_corrected"],
                            check=True, capture_output=True, text=True)
    assert sha256(candidate.read_bytes()).hexdigest() in replay.stdout
    assert f"{len(manifest['required_case_names'])} passed, 0 failed" in replay.stdout
    assert (directory / "review.json").read_bytes() == frozen
    assert json.loads(frozen)["pins"]["definition_ref"] == ref.to_dict()
    assert json.loads(frozen)["provenance"] == manifest["provenance"]
    assert methods.get_brief(ref, report).data["reference_cases"] == manifest
    assert ctx["human"].read(ctx["working_id"]).adoption_receipt_id is None
