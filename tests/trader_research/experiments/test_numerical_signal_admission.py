"""Independent volume checks across the authoring, worker and human review boundaries.

Subject: the frozen turnover contract and local replay directory.
Level: Research integration using the real managed Linux worker and immutable stores.
Collaborators: explicit test-operator receipts and a separately authored test candidate.
Guarantees: a wrong volume substitution fails and cannot change the independent answers.
Non-goals: model choice, historical data coverage, or a real researcher's approval.
"""

import json
from pathlib import Path
import sys

import pytest

from trader_research.coding.investigation_review import editor_revision
from trader_research.experiments.implementations.component_authoring import submit_component_revision
from trader_research.foundation import ArtifactReference
from trader_research.methodology import numerical_conformance
from tests.trader_research.experiments.support.component_authoring import _arguments, _setup
from tests.trader_research.governance.support.component_decisions import authorize
from tests.trader_research.methodology.component_fixtures import definition_payload


SOURCE = '''from decimal import Decimal
class Signal:
    def evaluate(self, observations):
        now = observations["current_turnover"]
        prior = observations["prior_turnover"]
        ret = observations["daily_return"]
        raw = None if now is None or prior is None or Decimal(prior) == 0 else Decimal(now) / Decimal(prior) - 1
        score = None if raw is None or ret is None else -((raw > 0) - (raw < 0)) * Decimal(ret)
        def encode(number):
            if number is None:
                return None
            if number == 0:
                return "0"
            return format(number, ".12f").rstrip("0").rstrip(".")
        return {"raw": encode(raw), "score": encode(score), "status": "available" if score is not None else "unavailable"}
def build_component(parameters):
    return Signal()
'''


def qualified_context():
    """Build a disposable mathematical revision and explicit fixture grant."""
    ctx = _setup(profile="momentum", authorize=False)
    suite = json.loads(Path(numerical_conformance.__file__).with_name("volume_turnover_cases.json").read_text())
    meaning = suite["meaning"]
    definition = definition_payload(name="Turnover test", operation="numerical_signal_v1",
        **{key: meaning[key] for key in ("input_contract", "output_contract", "numeric_policy", "missing_policy")},
        parameters={"selected": "turnover", "observations": meaning["observations"],
                    "variants": [{"key": "turnover", "label": "Turnover", "raw": meaning["raw"], "score": meaning["score"]}],
                    "examples": [{"label": "Illustration", "values": suite["cases"][0]["observations"]}]})
    ref = ArtifactReference(**ctx["methods"].define(definition).artifacts["definition"])
    report = ArtifactReference(**ctx["methods"].validate(ref).artifacts["formal_report"])
    ctx.update(definition=ref, formal=report, working_id=ctx["human"].create(ref).working_id,
               brief=ctx["methods"].get_brief(ref, report), profile="Turnover test")
    ctx["authorization"] = authorize(ctx, attempts=2, timeout=300)
    return ctx


@pytest.mark.skipif(sys.platform != "linux", reason="managed worker uses Linux isolation")
@pytest.mark.parametrize("wrong", [False, True])
def test_managed_turnover_checks_expose_wrong_measure_and_immutable_replay(tmp_path, wrong):
    """The selected turnover passes or fails on exact case outcomes using real isolated processes."""
    ctx = qualified_context()
    brief = ctx["human"].evidence.get_brief(ctx["definition"], ctx["formal"])
    folder = editor_revision(tmp_path, brief)
    assert folder == editor_revision(tmp_path, brief)
    retained = json.loads((folder / "review.json").read_text())
    assert retained["pins"]["definition_ref"] == ctx["definition"].to_dict()
    assert len(retained["cases"]) == 8 and len(retained["rejections"]) == 2
    source = SOURCE.replace('turnover"', 'volume"') if wrong else SOURCE
    args = _arguments(ctx, source=source)
    args["authority"] = args.pop("component_authority")
    result = submit_component_revision(**args)
    assert result.ok == (not wrong), result
    report = result.data["implementation_validation_report"]
    cases = {row["name"]: row for row in report["fixture"]["case_results"]}
    assert cases["opposing_directions"]["status"] == ("blocked" if wrong else "passed")
    assert ctx["human"].read(ctx["working_id"]).adoption_receipt_id is None
