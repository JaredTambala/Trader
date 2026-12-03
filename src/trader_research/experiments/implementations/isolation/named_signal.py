"""Closed value boundary for research-only numerical candidates and terminal replays."""

from datetime import datetime
from decimal import Decimal
import re


def _clock(value: object) -> datetime:
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError("An observation clock must be a timezone-aware timestamp.")
    timestamp = datetime.fromisoformat(value)
    if timestamp.utcoffset() is None:
        raise ValueError("An observation clock needs a UTC offset.")
    return timestamp


def _number(value: object) -> None:
    if value is None:
        return
    if not isinstance(value, str) or not re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", value) or len(value) > 64:
        raise ValueError("Observations and outputs require finite decimal strings or null.")


def named_inputs(sample: object, names: object) -> dict:
    """Return the complete named observation map after checking data availability at cutoff."""
    if not isinstance(sample, dict) or set(sample) != {"as_of", "available_at", "observations"}:
        raise ValueError("Named inputs need observations, availability times and an as-of time.")
    values, clocks = sample["observations"], sample["available_at"]
    if not isinstance(names, dict) or not isinstance(values, dict) or not isinstance(clocks, dict):
        raise ValueError("Named observations and their clocks must be objects.")
    if set(values) != set(names) or set(clocks) != set(names) or not 1 <= len(names) <= 16:
        raise ValueError("Supply the exact accepted set of observation names.")
    cutoff = _clock(sample["as_of"])
    for name, value in values.items():
        _number(value)
        if _clock(clocks[name]) > cutoff:
            raise ValueError("An observation is later than the decision cutoff.")
    return dict(values)


def named_output(value: object) -> dict:
    """Validate a candidate's complete canonical raw value, score and availability."""
    if not isinstance(value, dict) or set(value) != {"raw", "score", "status"}:
        raise ValueError("Return raw, score and status for this signal.")
    for name in ("raw", "score"):
        number = value[name]
        _number(number)
        if number is not None and (len(number.partition(".")[2]) > 12 or
                ("." in number and number.endswith("0")) or (number.startswith("-") and Decimal(number) == 0)):
            raise ValueError("Return canonical decimal strings rounded to twelve places.")
    if value["raw"] is None and value["score"] is not None:
        raise ValueError("An unavailable measure cannot have a signal score.")
    if value["status"] != ("unavailable" if value["score"] is None else "available"):
        raise ValueError("Signal status must agree with score availability.")
    return dict(value)
