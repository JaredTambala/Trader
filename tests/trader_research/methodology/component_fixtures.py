"""Original operator definitions used by component contract tests.

These inputs carry no market-data qualification, sourced-method claim, generated
code conformance or human adoption evidence.
"""

from trader_research.methodology.components import MATERIAL_FIELDS


def definition_payload(fixture_kind="signal", **changes):
    """Build one complete original rule without assigning server-owned identity."""
    kind = fixture_kind
    payload = {
        "name": "Momentum" if kind == "signal" else "Capped allocator",
        "purpose": "A synthetic authoring contract fixture", "kind": kind,
        "operation": "ranked_session_return" if kind == "signal" else "capped_positive",
        "parameters": {"lookback_sessions": 63, "negate": False} if kind == "signal" else {
            "sizing": "equal", "max_positions": 2, "cap": "0.4", "redistribute": False},
        "input_contract": {"kind": "session_total_return_index" if kind == "signal" else "signed_score_snapshot",
                           "universe": ["XLE", "XLP", "XLU"], "horizon_sessions": 21,
                           "clock": "completed_session_close", "history_sessions": 64 if kind == "signal" else 0},
        "output_contract": {"kind": "signed_score_snapshot", "units": "dimensionless"} if kind == "signal" else {
            "kind": "target_weights", "units": "fraction"},
        "field_origins": {key: {"origin": "operator_specified", "reference": "Synthetic public test brief"}
                          for key in sorted(MATERIAL_FIELDS)},
    }
    payload.update(changes)
    return payload
