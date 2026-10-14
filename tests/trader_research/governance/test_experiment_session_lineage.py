"""Canonical session association at experiment proposal and approval boundaries.

Subject: Exact session pins and workflow/operator ownership before persistence.
Level: In-process governance contract.
Collaborators: Real governance services and in-memory canonical artifact store.
Guarantees: Wrong digests, unrelated sessions and operators cannot create proposals.
Non-goals: Worker execution, PostgreSQL, graph publication or model behavior.
"""

from dataclasses import replace

import pytest

from trader_research.foundation import json_payload_hash
from trader_research.governance import (
    ApprovalStatus, ExperimentProtocolProposal, apply_experiment_protocol_approvals,
    create_agent_session, create_experiment_protocol_proposal,
    revalidate_experiment_protocol_inputs, register_experiment_workflow, record_workflow_outcome,
    artifact_report_ref, WorkflowOutcome, WorkflowOutcomeStatus,
)
from tests.trader_research.governance.test_agent_session_governance import _session
from tests.trader_research.governance.test_experiment_protocol_design import _prepared_design


def _inputs():
    """Create canonical session and executable inputs with the same operator."""
    store, objective, design = _prepared_design()
    session = replace(_session(), operator_id=design.requested_approver)
    assert create_agent_session(session.to_dict(), artifact_store=store).ok
    reference = {
        "artifact_type": "research_session", "artifact_id": session.session_id,
        "domain_owner": "Orchestration", "uri": f"research://postgres/research_session/{session.session_id}",
        "metadata": {"payload_sha256": json_payload_hash(session.to_dict()), "session_digest": session.session_digest},
    }
    arguments = dict(objective=objective.to_dict(), design_request=design.to_dict(),
                     requested_by=session.session_id, actor="Experiment Design Agent",
                     task_id="session-protocol", artifact_store=store, session_ref=reference)
    return store, session, arguments


def test_approval_preserves_the_exact_canonical_session_and_replay_identity() -> None:
    """Approval changes lifecycle state while preserving both canonical session pins."""
    store, session, arguments = _inputs()
    first = create_experiment_protocol_proposal(**arguments)
    assert first.ok, first.errors
    replay = create_experiment_protocol_proposal(**arguments)
    assert first.artifacts == replay.artifacts
    proposal = ExperimentProtocolProposal.from_dict(first.data["experiment_protocol_proposal"])
    decisions = tuple(replace(item, status=ApprovalStatus.APPROVED, decided_by=session.operator_id,
                              rationale="Approve this exact session-linked procedure.") for item in proposal.protocol.approvals)
    approved = apply_experiment_protocol_approvals(proposal, decisions)
    assert approved.session_ref.to_dict() == arguments["session_ref"]
    revalidate_experiment_protocol_inputs(proposal, artifact_store=store)


@pytest.mark.parametrize("field", ["payload_sha256", "session_digest", "requester", "approver", "session"])
def test_unrelated_or_changed_session_links_fail_before_proposal_persistence(field: str) -> None:
    """Changed pins and unrelated workflow or operator identities cannot publish proposals."""
    store, session, arguments = _inputs()
    if field in {"payload_sha256", "session_digest"}:
        arguments["session_ref"]["metadata"][field] = "0" * 64
    elif field == "requester":
        arguments["requested_by"] = "unrelated-workflow"
    elif field == "approver":
        arguments["design_request"]["requested_approver"] = "operator:other"
    else:
        other = replace(session, session_id="unrelated-session")
        assert create_agent_session(other.to_dict(), artifact_store=store).ok
        arguments["session_ref"].update(artifact_id=other.session_id, uri=f"research://postgres/research_session/{other.session_id}",
                                        metadata={"payload_sha256": json_payload_hash(other.to_dict()), "session_digest": other.session_digest})
    result = create_experiment_protocol_proposal(**arguments)
    assert not result.ok
    assert not store.list_artifacts(artifact_type="experiment_protocol_proposal")


def test_sessionless_proposals_do_not_attach_an_available_nearby_session() -> None:
    """An existing session never implicitly associates with a sessionless proposal."""
    _, _, arguments = _inputs()
    arguments["session_ref"] = None
    result = create_experiment_protocol_proposal(**arguments)
    assert result.ok, result.errors
    assert result.data["experiment_protocol_proposal"]["protocol"]["session_ref"] is None


@pytest.mark.parametrize("field", ["payload", "source_hash", "producer_tool", "requested_by", "actor", "artifact_type", "status"])
def test_admission_revalidation_rejects_canonical_session_drift(field: str) -> None:
    """Fresh admission rereads reject modified canonical session content or provenance."""
    store, session, arguments = _inputs()
    result = create_experiment_protocol_proposal(**arguments)
    assert result.ok
    proposal = ExperimentProtocolProposal.from_dict(result.data["experiment_protocol_proposal"])
    record = store.load_artifact_record("research_session", session.session_id)
    value = "0" * 64 if field == "source_hash" else "unrelated_producer"
    if field == "payload":
        value = replace(session, objective="A changed objective.").to_dict()
    store._records[("research_session", session.session_id)] = replace(record, **{field: value})
    with pytest.raises(ValueError, match="session"):
        revalidate_experiment_protocol_inputs(proposal, artifact_store=store)


def _registration_inputs():
    """Prepare a real linked proposal and its correctly approved registration."""
    from tests.trader_research.governance.test_orchestration_contracts import _ready_plan

    store, session, arguments = _inputs()
    result = create_experiment_protocol_proposal(**arguments)
    assert result.ok
    proposal = ExperimentProtocolProposal.from_dict(result.data["experiment_protocol_proposal"])
    approvals = tuple(replace(item, status=ApprovalStatus.APPROVED, decided_by=session.operator_id,
                              rationale="Approve this bounded session experiment.") for item in proposal.protocol.approvals)
    protocol = apply_experiment_protocol_approvals(proposal, approvals)
    plan = _ready_plan()
    plan = replace(plan, objective_ref=artifact_report_ref("research_objective", protocol.objective_id),
                   protocol_ref=artifact_report_ref("experiment_protocol", protocol.protocol_id),
                   requested_by=session.session_id, approvals=approvals,
                   steps=tuple(replace(step, approval_ids=tuple(item.approval_id for item in approvals)) for step in plan.steps))
    return store, protocol, plan, dict(objective=arguments["objective"], protocol=protocol.to_dict(),
                                     workflow_plan=plan.to_dict(), artifact_store=store)


@pytest.mark.parametrize("mutation", ["unauthorized", "missing_decider", "pending"])
def test_public_registration_rejects_unowned_or_incomplete_session_approval(mutation: str) -> None:
    """Public registration refuses wrong decision actors and incomplete approval decisions."""
    store, _, _, arguments = _registration_inputs()
    approval = arguments["protocol"]["approvals"][0]
    approval["decided_by"] = "operator:unauthorized" if mutation == "unauthorized" else None
    if mutation == "pending":
        approval.update(status="requested", rationale=None)
    result = register_experiment_workflow(**arguments)
    assert not result.ok
    assert not store.list_artifacts(artifact_type="experiment_protocol")
    assert not store.list_artifacts(artifact_type="workflow_plan")


@pytest.mark.parametrize("mutation", ["unauthorized", "missing_decider", "pending"])
def test_outcome_canonical_reload_rejects_changed_session_approval_authority(mutation: str) -> None:
    """Outcome recording rechecks canonical approval authority at the terminal boundary."""
    store, protocol, plan, arguments = _registration_inputs()
    assert register_experiment_workflow(**arguments).ok
    record = store.load_artifact_record("experiment_protocol", protocol.protocol_id)
    payload = protocol.to_dict()
    approval = payload["approvals"][0]
    approval["decided_by"] = "operator:unauthorized" if mutation == "unauthorized" else None
    if mutation == "pending":
        approval.update(status="requested", rationale=None)
    store._records[(record.artifact_type, record.artifact_id)] = replace(record, payload=payload)
    outcome = WorkflowOutcome(outcome_id="approval-reload", workflow_id=plan.requested_by, plan_id=plan.plan_id,
                              objective_ref=plan.objective_ref, protocol_ref=plan.protocol_ref,
                              status=WorkflowOutcomeStatus.COMPLETED, produced_artifact_refs=(), review_verdict_refs=(),
                              requested_by=plan.requested_by, actor=plan.actor, session_ref=protocol.session_ref)
    result = record_workflow_outcome(outcome=outcome.to_dict(), artifact_store=store)
    assert not result.ok
    assert not store.list_artifacts(artifact_type="workflow_outcome")
