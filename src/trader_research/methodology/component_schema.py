"""Discoverable component shapes alongside the unchanged formal validator.

Schema guidance belongs to Methodology and is derived from its canonical domain
value. Keeping descriptions separate avoids changing numerical validator pins
when explaining existing interface mechanics. Unsupported/incomplete proposals
remain retainable; formal completeness is still checked by the validator.
"""

from typing import Any, Literal

from pydantic import TypeAdapter
from typing_extensions import TypedDict

from .components import ComponentDefinition


# Pydantic enforces PEP 728 at runtime. The pinned mypy does not yet model closed keys.
class ComponentFieldOrigin(TypedDict, closed=True):  # type: ignore[call-arg]
    """One field's attribution; no label grants human meaning acceptance.

    Attributes:
        origin: Operator rule, verified source claim or proposed interpretation.
        reference: Exact public event, verified binding or proposal request.
    """

    origin: Literal["operator_specified", "source_supported", "trader_proposed"]
    reference: str


_OPERATION_MEANINGS: dict[str, dict[str, str]] = {
    "bar_signal_v1": {
        "candidate_interface": "build_component(parameters) returns a concrete trader.signals.Signal. Implement name, window and evaluate(latest-first OHLCV bars) returning SignalEvaluation. Only the approved window is passed to the factory.",
        "calculation": "Compute all intermediate quantities from completed bars according to the reviewed rule. Methods freezes expected scalar results before Engineering starts.",
    },
    "numerical_signal_v1": {
        "candidate_interface": "For a checked numerical signal, implement build_component(parameters) returning an object with evaluate(observations). The host checks cutoff timestamps and passes a plain dict of named decimal strings or None. Return a plain dict with raw, score and status. Return shortest decimal strings rounded half-even to 12 places, omit trailing fractional zeroes (write integers as 1 or 0, never 1.0, 0.0 or -0), and use None for unavailable outputs. Compute raw before score. If an operand used only by the score is missing but the raw operands are present, retain the computed raw value and set score to None. Status is available if score exists, otherwise unavailable. Historical data is outside this contract.",
        "calculation": "Calculate the selected raw expression over named observations, then its score expression, which can use raw.",
        "tie_handling": "sign(0) is zero. The selected expression determines the score.",
        "missing_inputs": "An unavailable operand or division by zero makes its expression unavailable. Preserve a known raw result when only the score cannot be calculated.",
        "numeric_policy": "Use exact rational arithmetic and round outputs half-even to 12 decimal places.",
    },
    "ranked_session_return": {
        "calculation": (
            "For each instrument, divide the latest completed-session total-return index by the index "
            "lookback_sessions intervals earlier and subtract one. This requires lookback_sessions + 1 "
            "observations. Apply negate to the return when specified, then round before ranking. For N "
            "instruments the signed score is (number of strictly lower rounded returns minus number of "
            "strictly higher rounded returns) / (N - 1). The research horizon does not change the lookback."
        ),
        "tie_handling": (
            "Tied returns receive the same average normalized rank. A partially tied group can have a "
            "nonzero score. Zero means equally many returns are lower and higher; when all returns tie, "
            "all scores are zero. Do not replace every tied score with zero."
        ),
        "missing_inputs": (
            "Missing, stale, unfinished or not-yet-available required observations, or insufficient history, "
            "produce no consumable scores for the whole snapshot. Invalid availability is reported explicitly. "
            "A missing observation is never a zero return or a reason to drop an instrument."
        ),
        "numeric_policy": "Use decimal34_half_even_12: round returns before comparisons and round signed scores to 12 places.",
    },
    "weighted_score_sum": {
        "calculation": (
            "For each instrument, sum each child's signed score multiplied by its corresponding weight. "
            "Weights follow the exact pinned child order and sum to one. Do not rank the combined result again. "
            "Opposing signals offset according to their weights; retain the contributing child digests."
        ),
        "tie_handling": "Equal weighted sums remain equal. A zero combined score is valid and is not missing information.",
        "missing_inputs": (
            "Every required child must supply compatible, available scores for the same universe, timing and "
            "horizon. Missing or incompatible children produce no consumable combined scores. Do not drop a "
            "child, zero-fill it or redistribute its weight."
        ),
        "numeric_policy": "Use decimal34_half_even_12 for the weighted sum and output scores.",
    },
    "capped_positive": {
        "calculation": (
            "Select at most max_positions instruments with strictly positive scores, ordered by descending "
            "score. Equal sizing assigns 1 / selected count before the cap; proportional sizing divides "
            "each selected score by the sum of selected scores. Clip each position at cap, round targets "
            "down to 12 places and hold the unallocated remainder as cash. Do not redistribute capped excess. "
            "Every unselected instrument has zero target weight."
        ),
        "tie_handling": "Break equal-score selection ties by ascending security identifier; this does not change the scores.",
        "missing_inputs": (
            "Unavailable scores produce no target, rather than an all-cash target. Available scores with no "
            "positive instrument produce an all-cash result. If full investment is required but cash remains, "
            "report infeasible and return no target weights."
        ),
        "numeric_policy": "Use decimal34_half_even_12, with downward rounding for nonnegative target weights and residual cash accounting.",
    },
}


_FIELD_DESCRIPTIONS: dict[str, str] = {
    "operation": "Supported formal operations: bar_signal_v1 (executable OHLCV signal), ranked_session_return (signal), weighted_score_sum (composite), capped_positive (allocation), numerical_signal_v1 (new signal meaning review). Missing or unsupported operations may be retained as incomplete proposals but cannot pass formal validation. Choose only an operation matching the intended meaning.",
    "parameters": "Formal operation parameters have exactly these keys. ranked_session_return: lookback_sessions (integer 1..4095) and negate (boolean). weighted_score_sum: weights (ordered array of 2..32 nonnegative decimal strings summing exactly to one, one per pinned child). capped_positive: sizing (equal or proportional), max_positions (integer 1..256), cap (decimal string >0 and <=1, exactly representable at 12 places), redistribute (false). For numerical_signal_v1 use observations (map of names to unit/timing descriptions), variants (array of {key,label,raw,score}), selected (variant key or null pending human choice), examples (array of {label,values} with a decimal string or null for each observation). Expressions allow named operands, integer constants, + - * / and sign(x). simple_return(a,b) = b/a-1. acf1 takes 4 to 16 distinct named positive closes oldest first. Center their simple returns on the full mean; divide the sum of adjacent products by the sum of squares. Constant returns are unavailable. Score can use raw. Input is {kind:named_observations, clock:completed_session_close, history_sessions, horizon_sessions}; output {kind:scalar_score,units:dimensionless}; use rational_half_even_12, required_input_unavailable and no children. Preserve the textbook locator and distinguish its claim from proposed choices in evidence_notes. No floats; no silently chosen parameters.",
    "input_contract": "Complete formal inputs require exactly kind, universe (unique instrument strings), horizon_sessions (integer 1..512), clock (completed_session_close), history_sessions (integer 0..4096). Return leaves use kind=session_total_return_index, at least two instruments and history_sessions=lookback_sessions+1. Composites and allocators use kind=signed_score_snapshot and history_sessions=0.",
    "output_contract": "Signal/composite output is exactly {kind: signed_score_snapshot, units: dimensionless}; allocation output is exactly {kind: target_weights, units: fraction}.",
    "numeric_policy": "The admitted decimal34_half_even_12 policy uses precision 34 and half-even rounding to 12 places. Return values are rounded before ranking and tie comparisons; signed scores are rounded too. Another policy remains a proposal without an admitted formal validator.",
    "missing_policy": "The admitted whole_snapshot_unavailable policy never drops or zero-fills a missing required observation or child. Another policy remains a proposal without an admitted formal validator.",
    "field_origins": "Formal validation needs an origin object for each material field: children, input_contract, missing_policy, numeric_policy, operation, output_contract, parameters. Each object contains exactly origin and reference. Attribution does not imply human acceptance. Source-supported fields require verified bindings; an arbitrary citation does not suffice.",
    "unresolved_fields": (
        "List only fields whose rule or value is missing or undecided. A fully specified Trader-proposed rule can "
        "be formally validated while awaiting human acceptance. Leave that field out of this list and record its "
        "origin in field_origins. Proposing a value does not accept it. If a material choice is missing and you "
        "are not authorized to propose a value, ask the operator."
    ),
}


def component_operation_meaning(operation: str | None) -> dict[str, str]:
    """Explain an installed operation without selecting parameters or granting authority.

    Args:
        operation: The operation named by an already selected definition.

    Returns:
        A fresh plain-data explanation of calculation, ties, missingness and rounding.

    Raises:
        ValueError: The operation has no supported formal meaning.
    """
    if operation is None or operation not in _OPERATION_MEANINGS:
        raise ValueError("component operation has no supported meaning")
    return {"operation": operation, **_OPERATION_MEANINGS[operation]}


def component_definition_schema() -> dict[str, Any]:
    """Describe canonical definition fields without choosing a component's meaning.

    Returns:
        A fresh JSON schema for the domain value, including attribution shape
        and supported formal operations. Transport removes its owned fields.
        Numeric validation, provenance authority and human decisions remain
        separate checks; descriptive guidance grants none of them.
    """
    schema = TypeAdapter(ComponentDefinition).json_schema()
    for name, description in _FIELD_DESCRIPTIONS.items():
        schema["properties"][name]["description"] = description
    schema["properties"]["operation"]["description"] += " " + " ".join(
        f"{name}: {' '.join(meaning.values())}" for name, meaning in _OPERATION_MEANINGS.items()
    )
    schema["properties"]["field_origins"]["additionalProperties"] = TypeAdapter(ComponentFieldOrigin).json_schema()
    return schema
