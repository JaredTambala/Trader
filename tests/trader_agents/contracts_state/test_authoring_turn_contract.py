"""Typed final contracts for the continuing native Supervisor.

Subject: Snapshot explanation and authoring-decision wire schemas.
Level: In-process contract.
Collaborators: Actual LangChain tool conversion, JSON Schema and Pydantic.
Guarantees: Final response arguments contain only the admitted public fields.
Non-goals: Model judgment, tool execution and checkpoint recovery.
"""

from langchain.agents.structured_output import StructuredOutputValidationError, ToolStrategy
from langchain_core.messages import AIMessage
from pydantic import ValidationError

from jsonschema import Draft202012Validator
from langchain_core.utils.function_calling import convert_to_openai_tool
import pytest

from trader_agents.contracts.authoring import AuthoringDecision, SnapshotExplanation
from trader_agents.model_runtime.middleware import _schema_repair_reason, _structured_output_diagnostic


def test_snapshot_explanation_has_an_exact_native_tool_object():
    """The final tool carries a saved revision and deliberate public answer."""
    schema = convert_to_openai_tool(SnapshotExplanation)["function"]["parameters"]
    Draft202012Validator.check_schema(schema)
    assert schema["type"] == "object"
    assert set(schema["properties"]) == {"snapshot_revision", "text"}
    payload = {"snapshot_revision": 7, "text": "Methods was waiting."}
    Draft202012Validator(schema).validate(payload)
    assert SnapshotExplanation.model_validate(payload).snapshot_revision == 7


@pytest.mark.parametrize("change", [
    {"snapshot_revision": None}, {"action": "return_result"},
    {"tool_call": {"name": "research_get_component", "args": {}}},
])
def test_snapshot_explanation_rejects_invalid_revision_and_extra_actions(change):
    """A missing saved revision or an extra effect cannot enter the typed final."""
    payload = {"snapshot_revision": 7, "text": "Methods was waiting.", **change}
    schema = convert_to_openai_tool(SnapshotExplanation)["function"]["parameters"]
    assert not Draft202012Validator(schema).is_valid(payload)
    with pytest.raises(ValueError):
        SnapshotExplanation.model_validate(payload)


def test_authoring_decision_exposes_only_terminal_actions_at_its_root():
    """The review final cannot act as a delegation or another tool dispatch."""
    schema = convert_to_openai_tool(AuthoringDecision)["function"]["parameters"]
    assert schema["type"] == "object"
    assert {"action", "summary", "cited_evidence_refs"} <= set(schema["properties"])
    assert set(schema["properties"]["action"]["enum"]) == {"reply", "conclude", "ask_operator", "stop_fail_closed"}


def test_conversation_reply_and_evidence_review_are_distinct():
    """An ordinary answer needs no evidence and cannot claim research or grant implementation."""
    fields = {"summary": "A signal describes an observation.", "criteria_applied": ["conceptual question"]}
    assert AuthoringDecision(action="reply", **fields).summary == fields["summary"]
    with pytest.raises(ValueError, match="requires canonical evidence"):
        AuthoringDecision(action="conclude", **fields)
    attributed = AuthoringDecision(action="reply", **fields, reviewed_delegation_ids=["investigation"])
    assert attributed.reviewed_delegation_ids == ["investigation"]
    for effects in ({"affected_task_ids": ["engineering"]}, {"permitted_next_actions": ["implement"]}):
        with pytest.raises(ValueError, match="conversational reply"):
            AuthoringDecision(action="reply", **fields, **effects)

@pytest.mark.parametrize("question, repair", [("Would you like to adopt it?", "final_schema"), (None, None)])
def test_final_field_correction_preserves_research_evidence_requirement(question, repair):
    """An irrelevant question field can be corrected while missing canonical evidence remains terminal."""
    payload = {"action": "conclude", "summary": "The candidate passed.", "criteria_applied": ["checked"],
               "operator_question": question}
    with pytest.raises(ValidationError) as rejected:
        AuthoringDecision.model_validate(payload)
    message = AIMessage(content="", tool_calls=[{"name": "AuthoringDecision", "args": payload, "id": "review"}])
    error = StructuredOutputValidationError("AuthoringDecision", rejected.value, message)
    strategy = ToolStrategy(AuthoringDecision)
    assert _schema_repair_reason(error, strategy) == repair
    if repair:
        assert "Omit it for conclude" in _structured_output_diagnostic(error, strategy)
