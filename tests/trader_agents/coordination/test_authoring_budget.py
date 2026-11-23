"""Component delegation budget conservation and reserved review capacity.

Subject: Admission of specialist work within an explicit parent session budget.
Level: Unit tests of the deterministic allocation boundary.
Collaborators: Real budget contracts and ledger; no models, transport or database.
Guarantees: A larger admitted budget reaches the specialist, full review capacity
    remains available, and insufficient capacity fails before dispatch.
Non-goals: Provider token estimation and durable crash accounting, covered by
    the structured-runtime and conversation-recovery suites.
"""

import pytest
from types import SimpleNamespace

from trader_agents import AgendaTaskProposal, BudgetLedger, BudgetUsage, SpecialistDelegation, build_delegation
from trader_agents.coordination.authoring import _remaining, _validate_delegation
from trader_agents.mcp.policy import PolicyViolation
from trader_research.governance import AgentBudget


def budget(**changes):
    """Create an explicitly bounded session matching measured authoring workloads."""
    return AgentBudget(**{ "max_model_calls": 40, "max_tool_calls": 48,
        "max_tokens": 300_000, "max_duration_seconds": 600,
        "max_mutations": 24, "max_revisions": 2, "concurrency_limit": 1, **changes})


def test_specialist_can_use_admitted_tokens_while_full_review_remains():
    """Source work exceeding the old hidden cap retains two full review calls."""
    parent = budget()
    used = BudgetUsage(model_calls=5, tool_calls=5, input_tokens=40_000,
                       output_tokens=2_000, duration_ms=51_001)
    child = _remaining(parent, used, mutation=True, review_calls=2,
                       review_request_tokens=32_768)
    assert child.max_tokens > 60_000
    assert used.total_tokens + child.max_tokens + 2 * 32_768 == parent.max_tokens
    assert used.model_calls + child.max_model_calls + 2 <= parent.max_model_calls
    assert used.tool_calls + child.max_tool_calls + 5 <= parent.max_tool_calls
    assert child.max_duration_seconds == 549
    delegation = build_delegation(session_id="budget-session", branch_id="budget-branch",
        task=AgendaTaskProposal(task_id="author-component", role="strategy_engineering", work_kind="construct",
            question="Implement the accepted component.", required_evidence=["independent source check"],
            expected_information_gain="Obtain actual checked source.", mutation_requested=True),
        required_input_refs=[], permitted_side_effects=["read_only", "local_mutating"],
        reserved_model_calls=child.max_model_calls, reserved_tool_calls=child.max_tool_calls,
        reserved_tokens=child.max_tokens, reserved_duration_ms=600_000-used.duration_ms,
        reserved_mutations=child.max_mutations, reserved_revisions=child.max_revisions, attempt=1)
    recovered = SpecialistDelegation.model_validate_json(delegation.model_dump_json())
    assert recovered.reserved_tokens == child.max_tokens
    ledger = BudgetLedger(parent, used)
    ledger.record_model_call(input_tokens=child.max_tokens - 1, output_tokens=1, duration_ms=1)
    for _ in range(2):
        ledger.record_model_call(input_tokens=24_576, output_tokens=8_192, duration_ms=1)
    assert ledger.usage.total_tokens == parent.max_tokens
    with pytest.raises(PolicyViolation, match="tokens"):
        ledger.record_model_call(input_tokens=1, output_tokens=0, duration_ms=1)


@pytest.mark.parametrize("changes,used", [
    ({"max_tokens": 65_536}, BudgetUsage()),
    ({"max_tokens": 70_000}, BudgetUsage(input_tokens=4_465)),
    ({"max_model_calls": 2}, BudgetUsage()),
    ({"max_tool_calls": 5}, BudgetUsage()),
    ({}, BudgetUsage(duration_ms=600_000)),
])
def test_insufficient_work_and_review_capacity_rejects_delegation(changes, used):
    """No specialist starts by borrowing the Coordinator's reserved review allowance."""
    with pytest.raises(PolicyViolation, match="insufficient remaining budget"):
        _remaining(budget(**changes), used, mutation=False, review_calls=2,
                   review_request_tokens=32_768)


def test_profile_and_program_determine_review_reservation():
    """A smaller profile and no repair allowance reserve their actual declared limit."""
    parent = budget(max_tokens=32_000)
    child = _remaining(parent, BudgetUsage(), mutation=False, review_calls=1,
                       review_request_tokens=8_192)
    assert child.max_tokens == 23_808


def test_renamed_delegation_cannot_repeat_unavailable_infrastructure():
    """A new task label cannot spend another specialist allowance on the same broken runner."""
    task = SimpleNamespace(task_id="new-name", role="strategy_engineering", work_kind="construct",
                           join_mode="hard", scope_item_ids=[], dependencies=[])
    invocation = SimpleNamespace(intent=SimpleNamespace(value="propose"), authorization_receipt_id="grant")
    state = {"active_delegations": [], "delegations": [{"delegation_id": "old", "task": {
        "task_id": "old-name", "role": task.role, "work_kind": task.work_kind}}],
        "specialist_returns": [{"delegation_id": "old", "status": "failed", "blockers": [
            {"code": "engineering_infrastructure_unavailable"}]}]}
    with pytest.raises(PolicyViolation, match="resolve the retained Engineering prerequisite"):
        _validate_delegation(SimpleNamespace(task=task, source_rules=()), invocation, state)
