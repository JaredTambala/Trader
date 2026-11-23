"""Verify the evidence shown when a Methods definition assignment runs out of budget.

Subject: Stopped Methods definition evidence and its public review.
Collaborators: Typed returns and deterministic canonical-read projections.
Level: Coordinator contract, with typed returns and deterministic canonical-read projections.
Guarantees: Only this attempt’s outputs and a report bound to that exact draft are displayed.
Non-goals: Provider behavior, numerical validity, HTTP authorization and durable storage.
"""

import pytest

from trader_agents.contracts.domain import (
    AgendaTaskProposal, BudgetUsage, CanonicalEvidenceRef, CoordinatorDecision, PublicIssue,
    SpecialistReturn, build_delegation,
)
from trader_agents.coordination.proposal_review import (
    bind_stopped_methods_review, methods_stopped_for_budget, stopped_methods_draft,
)
from trader_agents.specialists.methods_policy import tool_reference


def pin(kind, name, digest):
    return CanonicalEvidenceRef(artifact_type=kind, artifact_id=name, uri=f"research://postgres/{kind}/{name}",
                                domain_owner="Knowledge/Methodology", payload_sha256=digest * 64)


@pytest.mark.parametrize("scenario", ["draft", "input_only", "other_writer", "other_report"])
def test_budget_stop_keeps_only_attributable_drafts_and_matching_checks(scenario):
    """A blocked review cites the current assignment's draft and only its own exact formal finding."""
    ingredient = pin("component_definition", "input", "1")
    draft = pin("component_definition", "draft", "2")
    report = pin("component_formal_report", "formal", "3")
    task = AgendaTaskProposal(task_id="proposal", role="quant_methods_agent", work_kind="define",
                              question="Define the allocator", expected_information_gain="Rules and independent check",
                              mutation_requested=True, required_evidence=["component_definition"])
    delegation = build_delegation(session_id="session", branch_id="branch", task=task,
        required_input_refs=[ingredient], permitted_side_effects=["read_only", "local_mutating"],
        reserved_model_calls=2, reserved_tool_calls=4, reserved_tokens=4000, reserved_duration_ms=10000,
        reserved_mutations=2, reserved_revisions=1, attempt=1)
    refs = [ingredient] if scenario == "input_only" else [ingredient, draft, report]
    issue = PublicIssue(code="session_budget_exceeded", message="Methods exhausted its allowance.")
    returned = SpecialistReturn(delegation_id=delegation.delegation_id, session_id="session", branch_id="branch",
        attempt_id=delegation.attempt_id, role=task.role, program_id="methods", model_profile_id="local",
        tool_catalog_id="tools", status="blocked", budget_used=BudgetUsage(), blockers=[issue], evidence_refs=refs)
    records = [{"reference": ref.model_dump(mode="json"), "actor": "agent:" + delegation.attempt_id,
                "producer_tool": "research_define_component"} for ref in refs]
    if report in refs:
        records[-1].update(producer_tool="research_validate_component", payload={
            "definition": tool_reference(ingredient if scenario == "other_report" else draft),
            "valid": False, "blockers": ["Missing instruments"]})
    if scenario == "other_writer":
        records[1]["actor"] = "agent:earlier-attempt"
    assert methods_stopped_for_budget(delegation, returned)
    finding = stopped_methods_draft(delegation, returned, records)
    decision = CoordinatorDecision(action="stop_fail_closed", summary="No proposal was produced.",
        blockers=[issue], criteria_applied=["formal result"], reviewed_delegation_ids=[delegation.delegation_id],
        cited_evidence_refs=refs)
    public = bind_stopped_methods_review(decision, finding, [delegation.model_dump(mode="json")],
                                         [returned.model_dump(mode="json")])
    expected = {"draft": [draft, report], "other_report": [draft]}.get(scenario, [])
    assert public.cited_evidence_refs == expected
    assert ("No new Methods draft" in public.summary) == (not expected)
    assert ("Missing instruments" in public.summary) == (scenario == "draft")
    assert ("Open the saved definition" in public.summary) == bool(expected)
    assert public.action == decision.action and public.blockers == [issue]
