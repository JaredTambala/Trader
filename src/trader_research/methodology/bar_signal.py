"""Review an original OHLCV signal rule and freeze its pre-Engineering examples."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
from inspect import getsource
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from trader.signals import Bar, Signal, SignalEvaluation
from trader_standard.bar_signals import compute_signal_evaluations
from trader_research.foundation import json_payload_hash
from trader_research.foundation.bar_scores import ScoreComparison, bar_score_matches
from trader_research.foundation.signal_callers import BAR, BAR_VALIDATOR
from .components import MATERIAL_FIELDS, ComponentDefinition, _decimal


OPERATION = "bar_signal_v1"
INPUT = "ohlcv_bars"
OUTPUT = "signal_evaluation"


class BarExample(BaseModel):
    """Chronological OHLCV rows and a score established by Methods before coding."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    label: str = Field(min_length=1, max_length=100)
    bars: list[tuple[str, str, str, str, str]] = Field(min_length=1, max_length=512)
    expected: str = Field(description="Expected scalar score as a finite decimal string.")

    @model_validator(mode="after")
    def valid_market_data(self):
        """Validate finite decimals, market ranges and nonnegative volume."""
        _decimal(self.expected, "expected")
        for row in self.bars:
            opening, high, low, close, volume = (_decimal(value, "OHLCV") for value in row)
            if min(opening, close) < low or max(opening, close) > high or volume < 0:
                raise ValueError("Each example row needs open, high, low, close and nonnegative volume.")
        return self

    def sample(self) -> list[dict]:
        """Return the latest-first sequence of completed bars used by the caller."""
        first = datetime(2025, 1, 1, 21, tzinfo=timezone.utc)
        bars = []
        for i, row in enumerate(self.bars):
            bars.append(dict(zip(("open", "high", "low", "close", "volume"), map(float, row), strict=True),
                             ts=(first + timedelta(days=i)).isoformat(), vwap=None, trade_count=None))
        return list(reversed(bars))


class BarRule(BaseModel):
    """Accepted calculation, with independent expected values supplied before Engineering."""

    model_config = ConfigDict(extra="forbid")
    calculation: str = Field(min_length=1, max_length=1800)
    score_comparison: ScoreComparison = Field(description="Use exact for discrete decisions. Relative permits 1e-12 relative error for continuous scores and requires exact zero.")
    examples: list[BarExample] = Field(min_length=2, max_length=12)


def require_bounded_definition(definition: ComponentDefinition) -> None:
    """Keep a normalized definition small enough for Methods and the full Engineering brief."""
    if len(json.dumps(definition.to_dict()).encode()) > 16_000:
        raise ValueError("The bar definition exceeds 16,000 serialized bytes. Shorten the examples or their labels before review.")


def compact_brief(data: dict) -> dict:
    """Fit the verified source and complete definition in the native tool response."""
    manifest = data["reference_cases"]
    summary = {key: value for key, value in manifest.items() if key not in {"cases", "rejections"}}
    summary.update(case_count=len(manifest["cases"]), rejection_count=len(manifest["rejections"]))
    compact = {**data, "reference_cases": summary}
    if len(json.dumps(compact).encode()) > 24_000:
        raise ValueError("The exact Engineering brief exceeds 24,000 serialized bytes. Shorten the definition before authorizing code.")
    return compact


def validator_digest() -> str:
    """Pin the fixture normalization and review policy to this installed source."""
    sources = [Path(__file__).read_bytes()]
    sources.extend(getsource(item).encode() for item in (Bar, Signal, SignalEvaluation, compute_signal_evaluations, bar_score_matches))
    return sha256(b"\0".join(sources)).hexdigest()


def reference_cases(definition: ComponentDefinition) -> dict:
    """Check the reviewed window, inputs and output, then freeze exact bar examples."""
    require_bounded_definition(definition)
    data = definition.to_dict()
    inputs = data["input_contract"]
    window = inputs.get("history_sessions")
    output = data["output_contract"]
    units = output.get("units")
    if (set(inputs) != {"kind", "clock", "history_sessions", "horizon_sessions"} or definition.kind != "signal" or definition.children or inputs.get("kind") != INPUT
            or inputs.get("clock") != "completed_session_close" or type(window) is not int
            or not 1 <= window <= 512 or type(inputs.get("horizon_sessions")) is not int
            or not 1 <= inputs["horizon_sessions"] <= 4096
            or set(output) != {"kind", "units"} or output["kind"] != OUTPUT
            or not isinstance(units, str) or not units.strip() or len(units) > 80
            or definition.numeric_policy != "finite_scalar" or definition.missing_policy != "insufficient_bars"
            or definition.unresolved_fields or MATERIAL_FIELDS - definition.field_origins.keys()):
        raise ValueError("Resolve the signal rule, field origins, completed-bar window and scalar output before coding.")
    rule = BarRule.model_validate(data["parameters"])
    samples = [item.sample() for item in rule.examples]
    if (any(len(sample) != window for sample in samples)
            or len({json_payload_hash({"bars": sample}) for sample in samples}) != len(samples)
            or len({item.label for item in rule.examples}) != len(samples)):
        raise ValueError("Supply distinct, named OHLCV examples of the declared window length.")
    cases = [{"name": item.label, "purpose": item.label, "input": sample,
              "expected": {"value": float(item.expected)}, "input_contract": INPUT, "output_contract": BAR}
             for item, sample in zip(rule.examples, samples, strict=True)]
    rejections = [{"name": "insufficient_history", "input": samples[0][1:],
                   "expected_error": "invalid_input", "input_contract": INPUT}]
    if any(case["name"] == "insufficient_history" for case in cases):
        raise ValueError("insufficient_history is a reserved case name")
    return {"schema_version": "1", "validator": BAR_VALIDATOR, "validator_sha256": validator_digest(),
            "numeric_policy": definition.numeric_policy, "score_comparison": rule.score_comparison, "definition_id": definition.definition_id,
            "definition_digest": json_payload_hash(data), "provenance": "reviewed_ohlcv_examples",
            "required_case_names": [c["name"] for c in cases + rejections], "cases": cases, "rejections": rejections}
