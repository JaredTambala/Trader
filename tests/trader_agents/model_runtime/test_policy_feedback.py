"""Public policy failures remain actionable without exposing exception payloads.

Subject: Fixed public explanations for component prerequisites and duplicate work.
Level: Unit contract at the model-loop failure boundary.
Collaborators: Real PolicyViolation and public issue serialization; no external I/O.
Guarantees: Known blockers retain safe corrective guidance; arbitrary exception text is hidden.
Non-goals: LLM comprehension, tool execution or recovery correctness.
"""

import pytest

from trader_agents.mcp.policy import PolicyViolation
from trader_agents.model_runtime.middleware import _failure
from trader_agents.contracts.authoring import AuthoringDelegationChoice
from trader_agents.model_runtime.supervisor_harness import ComponentTaskDeclaration
from trader_agents.model_runtime.middleware import _validate_tool_arguments


@pytest.mark.parametrize("code,expected", [
    ("engineering_infrastructure_unavailable", "Restore the runner"),
    ("component_prerequisite_required", "research_get_component_work"),
    ("authoring_task_reused", "Review its retained result"),
    ("authoring_prerequisite_unchanged", "a new task ID cannot retry"),
])
def test_known_policy_blockers_provide_safe_corrective_action(code, expected):
    """A trusted code selects reviewed guidance without copying the exception's private message."""
    issue = _failure(PolicyViolation(code, "private-account-detail"), "fallback", "Generic failure")["failure"]
    assert issue["code"] == code and expected in issue["message"]
    assert "private-account-detail" not in str(issue)


def test_unknown_policy_messages_remain_private():
    """Unreviewed errors preserve a safe code while retaining the generic public message."""
    issue = _failure(PolicyViolation("unknown_policy", "secret"), "fallback", "Generic failure")["failure"]
    assert issue == {"code": "unknown_policy", "message": "Generic failure", "details": {}}


@pytest.mark.parametrize(("changes", "expected"), [
    ({"required_evidence": [42]}, "task.required_evidence[0] — expected string, received number"),
    ({"required_evidence": []}, "task.required_evidence — expected at least 1 item"),
    ({"work_kind": "define"}, "task.work_kind — expected one of complete, catalogue, construct for strategy_engineering, received define"),
    ({"role": "data_research"}, "task.role — expected one of quant_methods_agent, strategy_engineering, received data_research"),
    ({"scope_item_ids": ["secret-canary"]}, "task — contains an unexpected field"),
    ({"component_kind": "signal"}, "task.component_kind — contains an unexpected field"),
    ({"secret-canary": 10}, "task — contains an unexpected field"),
    ({"work_kind": "secret-canary"}, "task.work_kind — expected a permitted value, received string"),
])
def test_nested_task_fields_expose_only_reviewed_paths_and_contract_values(changes, expected):
    """Field and relationship failures expose approved names while omitting arbitrary values."""
    choice = {"task": {"task_id": "implement", "role": "strategy_engineering", "work_kind": "construct",
        "required_evidence": ["implementation_version"],
        "expected_information_gain": "Check the signal.", **changes}}
    with pytest.raises(PolicyViolation) as caught:
        _validate_tool_arguments(ComponentTaskDeclaration(name="task", description="Delegate", args_schema=AuthoringDelegationChoice), choice)
    issue = _failure(caught.value, "fallback", "Generic failure")["failure"]
    assert issue["code"] == "authoring_delegation_task_invalid"
    assert expected in issue["message"] and "secret-canary" not in str(issue)
