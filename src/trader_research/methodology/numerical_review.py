"""Review bounded numerical signal proposals over named, cutoff-available observations.

The arithmetic is for worked examples in a meaning review. An implementation has
a separate runtime input contract, independent conformance cases and coding grant.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from trader_research.foundation import json_payload_hash

from .components import ComponentDefinition, MATERIAL_FIELDS, _decimal


OPERATION = "numerical_signal_v1"
VALIDATOR = "numerical_meaning_review_v1"
Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Label = Annotated[str, Field(min_length=1, max_length=160)]
Formula = Annotated[str, Field(min_length=1, max_length=200)]


class ReviewValue(BaseModel):
    """Closed, versioned data owned by one component definition."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Variant(ReviewValue):
    """A researcher-selectable interpretation of the raw value and its score."""

    key: Name
    label: Label
    raw: Formula
    score: Formula


class WorkedInput(ReviewValue):
    """Illustrative observations known by the stated decision cutoff."""

    label: Label
    values: dict[Name, str | None] = Field(min_length=1, max_length=16)


class NumericalReview(ReviewValue):
    """Exact inputs, selectable formula, and examples for a numerical proposal."""

    observations: dict[Name, Label] = Field(min_length=1, max_length=16)
    variants: list[Variant] = Field(min_length=1, max_length=6)
    selected: Name | None
    examples: list[WorkedInput] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def check_examples(self) -> NumericalReview:
        """Check every alternative against the same observations before retention."""
        keys = [variant.key for variant in self.variants]
        if len(set(keys)) != len(keys) or self.selected is not None and self.selected not in keys:
            raise ValueError("Select one of the uniquely named calculation variants.")
        if {"raw", "sign"}.intersection(self.observations):
            raise ValueError("raw and sign are reserved formula names.")
        if len({example.label for example in self.examples}) != len(self.examples):
            raise ValueError("Give each worked example a distinct label.")
        for example in self.examples:
            if set(example.values) != set(self.observations):
                raise ValueError("Supply every named example input, using null for a missing observation.")
        self.outcomes()
        return self

    def outcomes(self) -> dict[str, list[dict]]:
        """Return raw values and scores for each variant using exact rational arithmetic."""
        result = {}
        for variant in self.variants:
            raw = _parse(variant.raw, set(self.observations))
            score = _parse(variant.score, {*self.observations, "raw"})
            rows = []
            for example in self.examples:
                values = {key: Fraction(_decimal(value, key)) if value is not None else None
                          for key, value in example.values.items()}
                measured = _value(raw, values)
                mapped = None if measured is None else _value(score, {**values, "raw": measured})
                rows.append({"name": example.label, "inputs": example.values, "raw": _rounded(measured),
                             "score": _rounded(mapped), "status": "unavailable" if mapped is None else "available"})
            result[variant.key] = rows
        return result


def _parse(expression: str, names: set[str]) -> ast.expr:
    if not re.fullmatch(r"[a-z0-9_,()+*/ \-]+", expression):
        raise ValueError("Use named observations, small integers, arithmetic, sign, acf1 or simple_return.")
    try:
        tree = ast.parse(expression, mode="eval").body
    except (SyntaxError, ValueError) as exc:
        raise ValueError("Invalid numerical formula.") from exc
    nodes = list(ast.walk(tree))
    if len(nodes) > 64:
        raise ValueError("A numerical formula exceeds 64 syntax nodes.")
    for node in nodes:
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            continue
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            continue
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "sign" and len(node.args) == 1 and not node.keywords:
            continue
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"acf1", "simple_return"}:
            valid_count = 4 <= len(node.args) <= 16 if node.func.id == "acf1" else len(node.args) == 2
            inputs = [a.id for a in node.args if isinstance(a, ast.Name) and a.id in names and a.id != "raw"]
            if node.keywords or not valid_count or len(set(inputs)) != len(node.args):
                raise ValueError("Supply distinct named closes oldest first: 4 to 16 for acf1, two for simple_return.")
            continue
        if isinstance(node, ast.Name) and node.id in names:
            continue
        if isinstance(node, ast.Name) and node.id in {"sign", "acf1", "simple_return"} and any(isinstance(n, ast.Call) and n.func is node for n in nodes):
            continue
        if isinstance(node, ast.Constant) and type(node.value) is int and 0 <= node.value <= 1000:
            continue
        if isinstance(node, (ast.Load, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.USub)):
            continue
        raise ValueError("Unknown observation or unsupported numerical expression.")
    return tree


def _prices(function: str, closes: list[Fraction | None]) -> Fraction | None:
    prices = [p for p in closes if p is not None and p > 0]
    if len(prices) != len(closes):
        return None
    returns = [b / a - 1 for a, b in zip(prices, prices[1:])]
    if function == "simple_return":
        return returns[0]
    mean = sum(returns, Fraction()) / len(returns)
    centered = [r - mean for r in returns]
    squares = sum((r * r for r in centered), Fraction())
    pairs = sum((a * b for a, b in zip(centered, centered[1:])), Fraction())
    return pairs / squares if squares else None


def _value(node: ast.expr, values: Mapping[str, Fraction | None]) -> Fraction | None:
    if isinstance(node, ast.Name):
        return values[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return Fraction(node.value)
    if isinstance(node, ast.UnaryOp):
        value = _value(node.operand, values)
        return None if value is None else -value
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id in {"acf1", "simple_return"}:
            return _prices(node.func.id, [_value(arg, values) for arg in node.args])
        value = _value(node.args[0], values)
        return None if value is None else Fraction((value > 0) - (value < 0))
    if not isinstance(node, ast.BinOp):
        raise ValueError("Unsupported numerical expression.")
    left, right = _value(node.left, values), _value(node.right, values)
    if left is None or right is None:
        return None
    if isinstance(node.op, ast.Add):
        return left + right
    if isinstance(node.op, ast.Sub):
        return left - right
    if isinstance(node.op, ast.Mult):
        return left * right
    return left / right if right else None


def _rounded(value: Fraction | None) -> str | None:
    if value is None:
        return None
    integer = round(value * 10**12)
    whole, fraction = divmod(abs(integer), 10**12)
    return ("-" if integer < 0 else "") + f"{whole}.{fraction:012d}".rstrip("0").rstrip(".")


def review_validator_digest() -> str:
    """Identify the independent rules that generated these worked results."""
    return sha256(Path(__file__).read_bytes()).hexdigest()


def numerical_review(definition: ComponentDefinition) -> NumericalReview:
    """Read closed proposal data without losing immutable definition ownership."""
    if definition.kind != "signal" or definition.operation != OPERATION or definition.children:
        raise ValueError("Numerical reviews require a standalone numerical signal.")
    return NumericalReview.model_validate(definition.to_dict()["parameters"])


def numerical_blockers(definition: ComponentDefinition, review: NumericalReview) -> list[str]:
    """Identify outstanding human choices and unsupported timing or output claims."""
    issues = [f"unresolved: {path}" for path in definition.unresolved_fields]
    if review.selected is None:
        issues.append("Choose a calculation variant and save the revision before accepting its meaning.")
    if set(MATERIAL_FIELDS) - set(definition.field_origins):
        issues.append("Attribute each material field to its source, researcher or proposal.")
    inputs = definition.input_contract
    if (set(inputs) != {"kind", "clock", "history_sessions", "horizon_sessions"}
            or inputs.get("kind") != "named_observations" or inputs.get("clock") != "completed_session_close"
            or any(type(inputs.get(k)) is not int or not 1 <= inputs[k] <= 4096 for k in ("history_sessions", "horizon_sessions"))):
        issues.append("Specify completed-session inputs, history and research horizon.")
    if (dict(definition.output_contract) != {"kind": "scalar_score", "units": "dimensionless"}
            or definition.numeric_policy != "rational_half_even_12" or definition.missing_policy != "required_input_unavailable"):
        issues.append("Review supports a dimensionless score, exact arithmetic rounded to 12 places, and unavailable required inputs.")
    if review.selected and not any(row["status"] == "available" for row in review.outcomes()[review.selected]):
        issues.append("Include at least one available worked result for the selected calculation.")
    return issues


def meaning_cases(definition: ComponentDefinition, review: NumericalReview) -> dict:
    """Pin the selected worked results for meaning acceptance only."""
    if review.selected is None:
        raise ValueError("Select a calculation before requesting worked results.")
    return {"schema_version": "1", "validator": VALIDATOR, "validator_sha256": review_validator_digest(),
            "definition_id": definition.definition_id, "definition_digest": json_payload_hash(definition.to_dict()),
            "provenance": "illustrative_meaning_review", "selected": review.selected,
            "worked_examples": review.outcomes()[review.selected], "implementation_check_available": False}
