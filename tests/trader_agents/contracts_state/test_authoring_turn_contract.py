"""Typed final contracts for the continuing native Supervisor.

Subject: Snapshot explanation and authoring-decision wire schemas.
Level: In-process contract.
Collaborators: Actual LangChain tool conversion, JSON Schema and Pydantic.
Guarantees: Final response arguments contain only the admitted public fields.
Non-goals: Model judgment, tool execution and checkpoint recovery.
"""

from jsonschema import Draft202012Validator
from langchain_core.utils.function_calling import convert_to_openai_tool
import pytest

from trader_agents.contracts.authoring import AuthoringDecision, SnapshotExplanation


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
    assert set(schema["properties"]["action"]["enum"]) == {"conclude", "ask_operator", "stop_fail_closed"}
