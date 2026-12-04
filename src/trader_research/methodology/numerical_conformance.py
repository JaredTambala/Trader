"""Bind separately worked answers to a numerical definition with matching semantics."""

from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import json

from trader_research.foundation import json_payload_hash, signal_interfaces
from .components import ComponentDefinition
from .numerical_review import NumericalReview, review_validator_digest


VALIDATOR = signal_interfaces.NUMERICAL_VALIDATOR
INPUT = signal_interfaces.NUMERICAL_INPUT
OUTPUT = signal_interfaces.NUMERICAL_OUTPUT
_CUTOFF = "2025-01-03T21:00:00+00:00"


@lru_cache
def _suites() -> tuple[dict, ...]:
    return (json.loads(Path(__file__).with_name("volume_turnover_cases.json").read_text()),)


def matching_suite(definition: ComponentDefinition, review: NumericalReview) -> dict | None:
    """Select a separately authored case set only for the complete selected calculation."""
    variant = next((item for item in review.variants if item.key == review.selected), None)
    if variant is None:
        return None
    meaning = {"observations": review.observations, "raw": variant.raw, "score": variant.score,
               "input_contract": dict(definition.input_contract), "output_contract": dict(definition.output_contract),
               "numeric_policy": definition.numeric_policy, "missing_policy": definition.missing_policy}
    return next((suite for suite in _suites() if suite["meaning"] == meaning), None)


def validator_digest(suite: dict) -> str:
    """Pin the reviewed fixture data, transformation and numerical definition checker."""
    return json_payload_hash({"suite": suite, "builder": Path(__file__).read_text(),
                              "caller": Path(signal_interfaces.__file__).read_text(),
                              "meaning_validator": review_validator_digest()})


def independent_cases(definition: ComponentDefinition, suite: dict) -> dict:
    """Attach data-only known answers, cutoff and rejection cases to this exact revision."""
    cases = []
    for row in suite["cases"]:
        observations = dict(row["observations"])
        sample = {"as_of": _CUTOFF, "available_at": dict.fromkeys(observations, _CUTOFF),
                  "observations": observations}
        cases.append({"name": row["name"], "purpose": row["purpose"], "input": sample,
                      "expected": dict(row["expected"]), "input_contract": INPUT, "output_contract": OUTPUT})
    invalid = deepcopy(cases[0]["input"])
    invalid["observations"]["daily_return"] = "NaN"
    future = deepcopy(cases[0]["input"])
    future["available_at"]["current_turnover"] = "2025-01-03T21:00:01+00:00"
    rejections = [{"name": name, "input": value, "expected_error": "invalid_input", "input_contract": INPUT}
                  for name, value in (("nonfinite", invalid), ("after_cutoff", future))]
    return {"schema_version": "1", "validator": VALIDATOR, "validator_sha256": validator_digest(suite),
            "numeric_policy": definition.numeric_policy, "definition_id": definition.definition_id,
            "definition_digest": json_payload_hash(definition.to_dict()), "provenance": "synthetic_engineering_fixture",
            "required_case_names": [case["name"] for case in [*cases, *rejections]],
            "cases": cases, "rejections": rejections}
