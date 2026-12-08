"""Frozen comparison rules shared by OHLCV review, admission and local replay."""

from collections.abc import Mapping
from math import isclose, isfinite
from typing import Literal

ScoreComparison = Literal["exact", "relative"]


def bar_score_matches(actual: object, expected: object, comparison: str) -> bool:
    """Compare finite scalar outputs, requiring exact zero even in relative mode."""
    if comparison not in ("exact", "relative"):
        raise ValueError("Unknown bar score comparison")
    if not isinstance(actual, Mapping) or not isinstance(expected, Mapping):
        return False
    if set(actual) != {"value"} or set(expected) != {"value"}:
        return False
    value, target = actual["value"], expected["value"]
    if any(type(number) not in (int, float) or not isfinite(number) for number in (value, target)):
        return False
    return value == target if comparison == "exact" else isclose(value, target, rel_tol=1e-12, abs_tol=0.0)
