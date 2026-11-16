"""Strict public Methods actions and attributed original-rule provenance.

Subject: Provider JSON schema and immutable Methods request boundaries.
Level: Contract tests.
Collaborators: Actual Pydantic/JSON Schema validators and explicit values only.
Guarantees: One action, bounded typed fields, no authority extras, no invented
source claims, and no evidence from outcomes in an original semantic request.
Non-goals: Model judgment, graph behavior, services or persistence.
"""

from jsonschema import Draft202012Validator
import pytest

from trader_agents.contracts.methods import MethodsTurn, OperatorDefinedEntry


def test_provider_action_schema_matches_runtime_payload_exclusivity():
    """Provider grammar cannot omit the selected payload or add a second action."""
    base = {"request_id": "request", "delegation_id": "delegation", "working_revision": 0,
            "explanation": "Clarify a material rule.", "action": "return_result"}
    schema = MethodsTurn.model_json_schema()
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    valid = {**base, "conclusion": {"status": "partial"}}
    assert validator.is_valid(valid)
    assert MethodsTurn.model_validate(valid).action == "return_result"
    for invalid in (base, {**valid, "conclusion": None}, {**valid, "definition": {"name": "idea", "purpose": "test", "kind": "signal"}},
                    {**valid, "hidden_reasoning": "private"}):
        assert not validator.is_valid(invalid)
        with pytest.raises(ValueError):
            MethodsTurn.model_validate(invalid)
    for branch in schema["oneOf"]:
        assert "request_id" in branch["required"] and branch["additionalProperties"] is False


def test_original_rules_cannot_claim_unresolved_external_source_support():
    """An original-rule input does not silently become a sourced dossier."""
    with pytest.raises(ValueError, match="exactly an admitted claim"):
        OperatorDefinedEntry(public_event_id="idea", known_rules=[{"field_path": "parameters.lookback_sessions",
            "value": 63, "origin": "source_supported", "public_event_id": "invented-paper"}])
    with pytest.raises(ValueError, match="outside the semantic"):
        OperatorDefinedEntry(public_event_id="idea", unresolved_fields=["provider.credentials"])


def test_known_rule_values_have_a_real_byte_ceiling():
    """A valid JSON value cannot smuggle an unbounded source or outcome transcript."""
    with pytest.raises(ValueError, match="byte budget"):
        OperatorDefinedEntry(public_event_id="idea", known_rules=[{"field_path": "purpose", "value": "x" * 5000,
            "origin": "operator_specified", "public_event_id": "idea"}])
