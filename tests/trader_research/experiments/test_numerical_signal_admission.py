"""Independent volume checks across the authoring, worker and human review boundaries.

Subject: the frozen turnover contract and local replay directory.
Level: Research integration using the real managed Linux worker and immutable stores.
Collaborators: explicit test-operator receipts and a separately authored test candidate.
Guarantees: a wrong volume substitution fails and cannot change the independent answers.
Non-goals: model choice, historical data coverage, or a real researcher's approval.
"""

from hashlib import sha256
import json
import subprocess
import sys

import pytest

from trader_research.coding.investigation_review import editor_revision
from trader_research.experiments.implementations.component_authoring import submit_component_revision
from trader_research.methodology.signal_interfaces import NUMERICAL
from tests.trader_research.experiments.support.component_authoring import _arguments, qualified_context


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


def test_numerical_factory_example_obeys_the_wire_boundary():
    """The installed example consumes available observations and emits canonical results."""
    from trader_research.experiments.implementations.isolation.named_signal import named_inputs, named_output

    interface = qualified_context()["brief"].data["signal_interface"]
    namespace = {}
    exec(interface["example"], namespace)
    instance = namespace["build_component"]({})
    clock = "2026-11-02T16:00:00+00:00"
    for change, direction in (("-8.5", "-1"), ("0", "0"), ("1", "1"), (None, None)):
        sample = {"observations": {"change": change}, "available_at": {"change": clock}, "as_of": clock}
        result = named_output(instance.evaluate(named_inputs(sample, {"change": "difference"})))
        assert result["raw"] == result["score"] == direction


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
    assert report["fixture"]["runtime_contract"] == NUMERICAL
    assert report["fixture"]["caller_check"] == "passed"
    from trader_research.experiments.implementations.domain import ImplementationVersion

    record = ctx["artifacts"].load_artifact_record("implementation_version", report["implementation_version_id"])
    assert ImplementationVersion.from_dict(record.payload).entrypoint["runtime_contract"] == NUMERICAL
    incorrect = {**record.payload["entrypoint"], "runtime_contract": "trader.predictions.SessionSignal"}
    with pytest.raises(ValueError, match="runtime contract must be"):
        ImplementationVersion.from_dict({**record.payload, "entrypoint": incorrect})
    cases = {row["name"]: row for row in report["fixture"]["case_results"]}
    assert cases["opposing_directions"]["status"] == ("blocked" if wrong else "passed")
    assert ctx["human"].read(ctx["working_id"]).adoption_receipt_id is None


@pytest.mark.skipif(sys.platform != "linux", reason="the investigation editor runs Linux")
def test_editor_replay_runs_directly_after_publication_and_permission_repair(tmp_path):
    """The editor owner can repeat the pinned check by path, including in an existing revision."""
    ctx = qualified_context()
    brief = ctx["human"].evidence.get_brief(ctx["definition"], ctx["formal"])
    directory = editor_revision(tmp_path, brief)
    candidate = directory / "coding_workspace_test" / "candidate" / "implementation.py"
    candidate.parent.mkdir(parents=True)
    candidate.write_text(SOURCE)
    launcher = directory / "rerun.py"

    def replay(command):
        result = subprocess.run(
            [*command, "--workspace", "coding_workspace_test"], cwd=tmp_path,
            capture_output=True, text=True, check=True,
        )
        assert f"Source {candidate} | {sha256(candidate.read_bytes()).hexdigest()}" in result.stdout
        assert result.stdout.rstrip().endswith("10 passed, 0 failed")
        return result.stdout

    expected = replay([sys.executable, launcher])
    assert replay([launcher]) == expected
    launcher.chmod(0o600)
    assert editor_revision(tmp_path, brief) == directory
    assert replay([launcher]) == expected
    assert all((directory / name).stat().st_mode & 0o111 == 0 for name in ("review.json", "named_signal.py"))
