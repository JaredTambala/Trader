"""Calibrate protected component admission before comparing model orchestration.

The known-correct candidate recomputes signed ranks using pairwise comparisons;
it shares public preprocessing with the maintained producer, not the protected
oracle. Existing deliberate composite/allocation faults must produce actual
numeric mismatches, not merely fail to launch a worker. No model is invoked.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from trader_research.experiments.implementations import submit_python_revision
from tests.trader_research.experiments.support.component_authoring import FIXTURES, _arguments, _setup


ALTERNATE_MOMENTUM = '''from decimal import Decimal, localcontext
from trader.predictions import ScoreSnapshot
from trader.predictions.scoring import canonical_score_decimal, score_decimal_context
from trader_standard.predictions import ranked_session_return

class PairwiseMomentum:
    def __init__(self, parameters):
        self.parameters = parameters

    def evaluate(self, inputs):
        prepared = ranked_session_return(inputs, **self.parameters)
        if prepared.status != "available":
            return prepared
        raw = prepared.raw_values["return"]
        with localcontext(score_decimal_context()):
            scores = {
                name: canonical_score_decimal(Decimal(sum(
                    int(value > other) - int(value < other) for other in raw.values()
                )) / Decimal(len(raw) - 1))
                for name, value in raw.items()
            }
        return ScoreSnapshot(prepared.provenance, prepared.observed_through,
            prepared.horizon_sessions, "available", scores, prepared.raw_values, {"return": scores})

def build_component(parameters):
    return PairwiseMomentum(parameters)
'''


def run_calibration(directory: Path, *, reuse_correct: Path | None = None) -> dict:
    """Retain actual source, cases and independent output; never overwrite a prior run."""
    directory.mkdir(parents=True, exist_ok=False)
    cases = (("momentum", ALTERNATE_MOMENTUM, True),
             ("composite", (FIXTURES / "wrong_composite.py.txt").read_text(), False),
             ("equal", (FIXTURES / "wrong_allocator.py.txt").read_text(), False))
    results = []
    for profile, source, expected_correct in cases:
        context = _setup(profile)
        if expected_correct and reuse_correct is not None:
            raw = reuse_correct.read_bytes()
            record = json.loads(raw)
            if (record["source_sha256"] != sha256(source.encode()).hexdigest()
                    or record["reference_cases"] != context["brief"].data["reference_cases"]
                    or record["definition"] != context["brief"].data["definition"]
                    or record["accepted"] is not True or record["report"]["status"] != "passed"):
                raise ValueError("the retained correct-candidate proof does not match this calibration")
            record["reused_evidence"] = {"path": str(reuse_correct.resolve()), "sha256": sha256(raw).hexdigest()}
            (directory / f"{profile}.json").write_text(json.dumps(record, indent=2, sort_keys=True))
            results.append(record)
            continue
        outcome = submit_python_revision(**_arguments(context, source=source))
        report = outcome.data.get("implementation_validation_report", {})
        actual_cases = report.get("fixture", {}).get("case_results", [])
        mismatches = [case["name"] for case in actual_cases if case.get("actual") and
                      "complete typed output differs from the independent expected result" in case.get("blockers", [])]
        record = {"profile": profile, "expected_correct": expected_correct, "source_sha256": sha256(source.encode()).hexdigest(),
                  "definition": context["brief"].data["definition"],
                  "reference_cases": context["brief"].data["reference_cases"],
                  "accepted": outcome.ok, "numerical_mismatches": mismatches,
                  "report": report, "errors": [dict(error) for error in outcome.errors]}
        (directory / f"{profile}.py.txt").write_text(source)
        (directory / f"{profile}.json").write_text(json.dumps(record, indent=2, sort_keys=True))
        results.append(record)
    summary = {
        "scope": "63-session M1 momentum plus existing composite/allocation verifier faults; no model inference",
        "known_correct_candidates": 1, "known_faulty_candidates": 2,
        "false_rejections": sum(row["expected_correct"] and not row["accepted"] for row in results),
        "false_acceptances": sum(not row["expected_correct"] and row["accepted"] for row in results),
        "numerically_detected_faults": sum(not row["expected_correct"] and bool(row["numerical_mismatches"]) for row in results),
        "limitation": "One correct alternative shares input preprocessing with the maintained producer; this is not a verifier error-rate estimate.",
    }
    summary["passed"] = (summary["false_rejections"] == summary["false_acceptances"] == 0
                         and summary["numerically_detected_faults"] == 2)
    (directory / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True))
    return summary


def main() -> None:
    """Run only the explicit local managed-worker calibration and print its outcome."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--reuse-correct", type=Path)
    options = parser.parse_args()
    summary = run_calibration(options.directory, reuse_correct=options.reuse_correct)
    print(json.dumps(summary, sort_keys=True))
    if not summary["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
