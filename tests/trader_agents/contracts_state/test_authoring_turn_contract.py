"""Typed public actions for the continuing Coordinator programme.

Subject: Provider and runtime authoring action contracts.
Level: Schema contract tests.
Collaborators: Real JSON Schema and Pydantic validators with explicit values.
Guarantees: Complete exclusive branches, snapshot attribution and unchanged
canonical-evidence requirements for research conclusions.
Non-goals: Model judgment, tool execution and checkpoint recovery.
"""

from jsonschema import Draft202012Validator
import pytest

from trader_agents import AuthoringCoordinatorTurn


def test_snapshot_explanation_is_an_explicit_complete_schema_branch():
    """Explanation carries its saved revision without inventing a canonical research artifact."""
    schema = AuthoringCoordinatorTurn.model_json_schema()
    Draft202012Validator.check_schema(schema)
    payload = {"invocation_id": "saved-explanation", "explanation": "Describe the saved public basis.",
        "action": "explain_snapshot", "snapshot_explanation": {"snapshot_revision": 7, "text": "Methods was waiting."}}
    Draft202012Validator(schema).validate(payload)
    parsed = AuthoringCoordinatorTurn.model_validate(payload)
    assert parsed.snapshot_explanation.snapshot_revision == 7
    assert parsed.decision is None and parsed.tool_call is None and parsed.delegation is None


@pytest.mark.parametrize("change", [
    {"snapshot_explanation": None}, {"action": "return_result"},
    {"tool_call": {"call_id": "invented", "tool_name": "research_get_component", "arguments": {},
        "purpose": "Leave the saved snapshot", "expected_evidence": []}},
])
def test_provider_and_runtime_reject_missing_or_mixed_authoring_payloads(change):
    """A provider cannot emit an explanation with a second effect or a missing matching payload."""
    payload = {"invocation_id": "saved-explanation", "explanation": "Describe the saved public basis.",
        "action": "explain_snapshot", "snapshot_explanation": {"snapshot_revision": 7, "text": "Methods was waiting."},
        **change}
    assert not Draft202012Validator(AuthoringCoordinatorTurn.model_json_schema()).is_valid(payload)
    with pytest.raises(ValueError):
        AuthoringCoordinatorTurn.model_validate(payload)
