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

from trader_agents.contracts.methods import MethodsFinal, ComponentResearchEntry, SEMANTIC_FIELDS


def test_methods_final_excludes_actions_and_requires_exactly_one_outcome():
    """Native structured results accept one question or conclusion, with no tool or attribution fields."""
    schema = MethodsFinal.model_json_schema()
    assert not any(key in schema for key in ("oneOf", "anyOf", "allOf"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    valid = {"conclusion": {"status": "partial"}}
    assert validator.is_valid(valid)
    assert MethodsFinal.model_validate(valid).conclusion.status == "partial"
    question = {"question_id": "question", "field_path": "parameters.lookback_sessions",
                "question": "Which lookback?", "reason": "It changes the rule."}
    question_schema = schema["$defs"]["MethodsQuestionContent"]["properties"]["field_path"]
    assert ", ".join(sorted(SEMANTIC_FIELDS)) in question_schema["description"]
    for payload in ({"question": question}, {"question": question, "conclusion": None}, {**valid, "question": None}):
        assert validator.is_valid(payload)
        MethodsFinal.model_validate(payload)
    for invalid in (
        {}, {"question": None, "conclusion": None}, {**valid, "question": question},
        {**valid, "action": "return_result"}, {**valid, "request_id": "invented"}, {**valid, "hidden_reasoning": "private"},
    ):
        # Exclusive outcomes are enforced by the typed runtime validator.
        with pytest.raises(ValueError):
            MethodsFinal.model_validate(invalid)


def test_original_rules_cannot_claim_unresolved_external_source_support():
    """An original-rule input does not silently become a sourced dossier."""
    with pytest.raises(ValueError, match="exactly an observed component field binding"):
        ComponentResearchEntry(public_event_id="idea", known_rules=[{"field_path": "parameters.lookback_sessions",
            "value": 63, "origin": "source_supported", "public_event_id": "invented-paper"}])
    with pytest.raises(ValueError, match="outside the semantic"):
        ComponentResearchEntry(public_event_id="idea", unresolved_fields=["provider.credentials"])


def test_known_rule_values_have_a_real_byte_ceiling():
    """A valid JSON value cannot smuggle an unbounded source or outcome transcript."""
    with pytest.raises(ValueError, match="byte budget"):
        ComponentResearchEntry(public_event_id="idea", known_rules=[{"field_path": "purpose", "value": "x" * 5000,
            "origin": "operator_specified", "public_event_id": "idea"}])
