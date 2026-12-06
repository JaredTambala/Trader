"""Freeze independent engineering checks for the bounded named-observation formula language."""

from __future__ import annotations

import ast
from collections.abc import Iterator, Mapping
from fractions import Fraction
import operator
from pathlib import Path

from trader_research.foundation import json_payload_hash
from trader_research.foundation.signal_interfaces import reference_provenance

from . import numerical_conformance as conformance
from .component_reference import _rounded, component_validator_digest
from .components import ComponentDefinition
from .numerical_review import NumericalReview, _parse, review_validator_digest


_CUTOFF = "2025-01-03T21:00:00+00:00"
_AFTER_CLOSE = "2025-01-03T21:00:01+00:00"
_ARITHMETIC = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def validator_digest() -> str:
    """Identify the independent arithmetic, synthetic inputs, rounding and allowed syntax."""
    return json_payload_hash({"reference": Path(__file__).read_text(), "rounding": component_validator_digest(),
                              "language": review_validator_digest()})


def case_validator_digests() -> tuple[str, ...]:
    """Pin both the general reference and installed separately worked suites before a Methods turn."""
    return (validator_digest(), *(conformance.validator_digest(suite) for suite in conformance._suites()))


def _price_reference(function: str, inputs: list[Fraction | None]) -> Fraction | None:
    prices: list[Fraction] = []
    for value in inputs:
        if value is None or value <= 0:
            return None
        prices.append(value)
    if function == "simple_return":
        return (prices[1] - prices[0]) / prices[0]
    # Adding one to every return leaves centered products unchanged. Use gross
    # ratios and expand the sums independently of the worked-example algorithm.
    x = [prices[i] / prices[i - 1] for i in range(1, len(prices))]
    n = len(x)
    mean = sum(x, Fraction()) / n
    total = sum((v * v for v in x), Fraction()) - n * mean**2
    adjacent = sum((x[i - 1] * x[i] for i in range(1, n)), Fraction())
    numerator = adjacent - (n + 1) * mean**2 + mean * (x[0] + x[-1])
    return numerator / total if total else None


def _calculate(node: ast.expr, operands: Mapping[str, Fraction | None]) -> Fraction | None:
    """Interpret an already validated expression without calling the proposal's worked-example evaluator."""
    if isinstance(node, ast.Name):
        return operands[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return Fraction(node.value)
    if isinstance(node, ast.UnaryOp):
        operand = _calculate(node.operand, operands)
        return -operand if operand is not None else None
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id in {"acf1", "simple_return"}:
            return _price_reference(node.func.id, [_calculate(arg, operands) for arg in node.args])
        operand = _calculate(node.args[0], operands)
        return None if operand is None else Fraction((operand > 0) - (operand < 0))
    if not isinstance(node, ast.BinOp) or type(node.op) not in _ARITHMETIC:
        raise ValueError("Independent checks do not support this expression.")
    left, right = _calculate(node.left, operands), _calculate(node.right, operands)
    if left is None or right is None or (isinstance(node.op, ast.Div) and right == 0):
        return None
    return _ARITHMETIC[type(node.op)](left, right)


def _output(value: Fraction | None) -> str | None:
    if value is None:
        return None
    result = _rounded(value).rstrip("0").rstrip(".")
    if len(result) > 64:
        raise ValueError("The independent result exceeds the named signal's 64-character output limit.")
    return result


def _samples(names: list[str], review: NumericalReview) -> Iterator[tuple[str, str, Mapping[str, str | None]]]:
    # Distinct magnitudes and both orderings expose substitutions between named inputs.
    positive = {name: str((i + 1) ** 2 + 1) for i, name in enumerate(names)}
    yield "distinct", "Different positive magnitudes for each named observation.", positive
    yield "reversed", "Reverse the assignment of the positive observations.", dict(zip(names, reversed(positive.values())))
    mixed = {name: str((-1) ** (i + 1) * (i + 1)) for i, name in enumerate(names)}
    yield "mixed_signs", "Use positive and negative operands.", mixed
    yield "opposite_signs", "Reverse the sign of each operand.", {name: str(-int(value)) for name, value in mixed.items()}
    halves = {name: f"{i + 1}.00000000000{i % 2}5" for i, name in enumerate(names)}
    yield "half_steps", "Probe the half-even boundary with values between adjacent twelve-place decimals.", halves
    yield "equal_inputs", "Equal observations expose ties and zero differences.", dict.fromkeys(names, "1")
    yield "zero_inputs", "Check zero values and undefined division.", dict.fromkeys(names, "0")
    # Independently calculate one researcher-readable anchor as well as the synthetic challenges.
    example = next((row for row in review.examples if all(v is not None for v in row.values.values())), None)
    if example is not None:
        yield "review_input", f"Recalculate the inputs from {example.label} with the independent reference.", example.values
    for name in names:
        yield f"missing_{name}", f"Withdraw {name} and check both output fields.", {**positive, name: None}


def build_cases(definition: ComponentDefinition, review: NumericalReview) -> dict:
    """Bind independently computed complete outputs and cutoff checks to the exact selected definition.

    Candidates supply no cases or expected answers. All formulas use the same rational reference,
    with equality of both canonical outputs and availability after rounding half-even to 12 places.
    """
    variant = next((item for item in review.variants if item.key == review.selected), None)
    if variant is None:
        raise ValueError("Select a calculation before requesting independent implementation checks.")
    names = sorted(review.observations)
    raw = _parse(variant.raw, set(names))
    score = _parse(variant.score, {*names, "raw"})
    clocks = dict.fromkeys(names, _CUTOFF)
    cases: list[dict] = []
    for name, purpose, observations in _samples(names, review):
        operands = {key: None if value is None else Fraction(value) for key, value in observations.items()}
        measured = _calculate(raw, operands)
        mapped = None if measured is None else _calculate(score, {**operands, "raw": measured})
        expected = {"raw": _output(measured), "score": _output(mapped),
                    "status": "unavailable" if mapped is None else "available"}
        cases.append({"name": name, "purpose": purpose, "input_contract": conformance.INPUT,
                      "output_contract": conformance.OUTPUT, "expected": expected,
                      "input": {"as_of": _CUTOFF, "available_at": clocks.copy(), "observations": dict(observations)}})
    if not any(case["expected"]["score"] is not None and case["name"] != "review_input" for case in cases):
        raise ValueError("Independent challenge inputs produced no available score. A separately worked case suite is required.")
    base = cases[0]["input"]["observations"]
    rejections = [
        {"name": "nonfinite", "input_contract": conformance.INPUT, "expected_error": "invalid_input",
         "input": {"as_of": _CUTOFF, "available_at": clocks.copy(), "observations": {**base, names[0]: "NaN"}}},
        {"name": "after_cutoff", "input_contract": conformance.INPUT, "expected_error": "invalid_input",
         "input": {"as_of": _CUTOFF, "available_at": {**clocks, names[-1]: _AFTER_CLOSE}, "observations": base.copy()}},
    ]
    return {"schema_version": "1", "validator": conformance.VALIDATOR, "validator_sha256": validator_digest(),
            "numeric_policy": definition.numeric_policy, "definition_id": definition.definition_id,
            "definition_digest": json_payload_hash(definition.to_dict()), "provenance": reference_provenance(),
            "required_case_names": [row["name"] for row in [*cases, *rejections]], "cases": cases, "rejections": rejections}
