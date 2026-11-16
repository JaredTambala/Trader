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


class ComponentFieldOrigin(TypedDict, closed=True):
    """One field's attribution; no label grants human meaning acceptance.

    Attributes:
        origin: Operator rule, verified source claim or proposed interpretation.
        reference: Exact public event, verified binding or proposal request.
    """

    origin: Literal["operator_specified", "source_supported", "trader_proposed"]
    reference: str


_FIELD_DESCRIPTIONS: dict[str, str] = {
    "operation": "Supported formal operations: ranked_session_return (signal), weighted_score_sum (composite), capped_positive (allocation). Missing or unsupported operations may be retained as incomplete proposals but cannot pass formal validation. Choose only an operation matching the intended meaning.",
    "parameters": "Formal operation parameters have exactly these keys. ranked_session_return: lookback_sessions (integer 1..4095) and negate (boolean). weighted_score_sum: weights (ordered array of 2..32 nonnegative decimal strings summing exactly to one, one per pinned child). capped_positive: sizing (equal or proportional), max_positions (integer 1..256), cap (decimal string >0 and <=1, exactly representable at 12 places), redistribute (false). No floats; no silently chosen parameters.",
    "input_contract": "Complete formal inputs require exactly kind, universe (unique instrument strings), horizon_sessions (integer 1..512), clock (completed_session_close), history_sessions (integer 0..4096). Return leaves use kind=session_total_return_index, at least two instruments and history_sessions=lookback_sessions+1. Composites and allocators use kind=signed_score_snapshot and history_sessions=0.",
    "output_contract": "Signal/composite output is exactly {kind: signed_score_snapshot, units: dimensionless}; allocation output is exactly {kind: target_weights, units: fraction}.",
    "numeric_policy": "The admitted decimal34_half_even_12 policy uses precision 34 and half-even rounding to 12 places. Return values are rounded before ranking and tie comparisons; signed scores are rounded too. Another policy remains a proposal without an admitted formal validator.",
    "missing_policy": "The admitted whole_snapshot_unavailable policy never drops or zero-fills a missing required observation or child. Another policy remains a proposal without an admitted formal validator.",
    "field_origins": "Formal validation needs an origin object for each material field: children, input_contract, missing_policy, numeric_policy, operation, output_contract, parameters. Each object contains exactly origin and reference. Attribution does not imply human acceptance. Source-supported fields require verified bindings; an arbitrary citation does not suffice."
}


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
    schema["properties"]["field_origins"]["additionalProperties"] = TypeAdapter(ComponentFieldOrigin).json_schema()
    return schema
