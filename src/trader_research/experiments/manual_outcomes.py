"""Publish honest terminal evidence for an explicitly approved human experiment."""

from typing import Any

from trader.runtime.operator_control import is_human_operator_principal
from trader_research.foundation import (
    ContextualResearchArtifactStore, ResearchArtifactNotFound, ResearchArtifactRecord,
    ResearchArtifactStore, json_payload_hash, stable_research_id,
)
from trader_research.governance import (
    ArtifactCardinality, ArtifactReportRef, ArtifactSlot, CapabilityDefinition,
    CapabilitySideEffect, ExperimentProtocol, ExperimentProtocolProposal, ResearchIssue,
    ResearchJob, WorkflowOutcome, WorkflowOutcomeStatus, WorkflowPlan, WorkflowPlanStatus,
    WorkflowStep, record_workflow_outcome, register_experiment_workflow,
)
from .job_handoff import ExperimentJobRequest, validate_candidate_protocol


class _ImmutablePublicationStore(ContextualResearchArtifactStore):
    """Retain existing canonical inputs unchanged and reject conflicting publication."""

    def save_artifact(self, **values: Any) -> ResearchArtifactRecord:
        try:
            existing = self.load_artifact_record(values["artifact_type"], values["artifact_id"])
        except ResearchArtifactNotFound:
            return super().save_artifact(**values)
        if (dict(existing.payload) != dict(values["payload"]) or existing.domain_owner != values["domain_owner"]
                or existing.status != values["status"] or existing.requested_by != self.requested_by
                or existing.actor != self.actor or existing.schema_version != "1"
                or (values["artifact_type"] in {"workflow_plan", "workflow_outcome"}
                    and existing.producer_tool != values["producer_tool"])):
            raise ValueError("Manual outcome publication conflicts with retained canonical evidence")
        return existing


def _reference(record: ResearchArtifactRecord) -> ArtifactReportRef:
    return ArtifactReportRef(record.artifact_id, record.artifact_type, record.domain_owner, record.uri,
                             metadata={"payload_sha256": json_payload_hash(record.payload)})


def publish_manual_experiment_outcome(
    *, job: ResearchJob, request: ExperimentJobRequest, protocol: ExperimentProtocol,
    run_ref: ArtifactReportRef, artifact_store: ResearchArtifactStore,
) -> ArtifactReportRef:
    """Publish a blocked scientific outcome for a genuine completed manual run.

    Args:
        job: Claimed canonical human job whose producer has succeeded.
        request: Reloaded immutable candidate/proposal/approval execution request.
        protocol: Exact approved prospective protocol validated by the executor.
        run_ref: Actual completed canonical BacktestRunner receipt.
        artifact_store: Research-owned persistence, with existing inputs retained.

    Returns:
        Digest-pinned blocked outcome. Missing independent reviews remain explicit.

    Raises:
        ValueError: Any owner, request, input, run or retained publication has drifted.
    """
    if not is_human_operator_principal(request.actor) or request.actor != request.requested_by or request.candidate_ref is None:
        raise ValueError("Manual outcomes require the actual human candidate requester")
    if (job.status.value not in {"running", "succeeded"}
            or job.job_id != stable_research_id("research_job", {"proposal_id": request.proposal_ref.artifact_id})
            or job.code_identity != request.code_identity or job.environment_identity != request.environment_identity
            or job.actor != request.actor or job.requested_by != request.requested_by
            or job.request_digest != json_payload_hash(request.to_dict())
            or job.request_ref != f"research://postgres/experiment_job_request/{request.request_id}"):
        raise ValueError("Manual outcome job/request attribution or digest differs")
    proposal_record = artifact_store.load_artifact_record("experiment_protocol_proposal", request.proposal_ref.artifact_id)
    if json_payload_hash(proposal_record.payload) != request.proposal_ref.metadata["payload_sha256"]:
        raise ValueError("Manual outcome proposal changed")
    proposal = ExperimentProtocolProposal.from_dict(proposal_record.payload)
    validate_candidate_protocol(request.candidate_ref, proposal, artifact_store, request.requested_by)
    objective = artifact_store.load_artifact_record("research_objective", proposal.objective_id)
    approved = artifact_store.load_artifact_record("experiment_protocol", protocol.protocol_id)
    if (dict(approved.payload) != protocol.to_dict()
            or json_payload_hash(approved.payload) != request.approved_protocol_ref.metadata["payload_sha256"]):
        raise ValueError("Manual outcome approved protocol changed")
    run = artifact_store.load_artifact_record("backtest_run", run_ref.artifact_id)
    limits = run.payload.get("bundle", {}).get("provenance", {}).get("backtest_specification", {}).get("runtime_limits", {})
    if (run_ref != _reference(run) or run.payload.get("status") != "passed" or run.status != "passed"
            or run.requested_by != request.requested_by or run.actor != request.actor
            or limits.get("experiment_job_request_ref") != job.request_ref
            or limits.get("experiment_job_request_sha256") != job.request_digest):
        raise ValueError("Manual outcome requires the completed run from this exact execution request")
    store = _ImmutablePublicationStore(artifact_store, requested_by=request.requested_by, actor=request.actor)
    slot = ArtifactSlot("run", "backtest_run", "Experiments", ArtifactCardinality.EXACTLY_ONE, True)
    capability = CapabilityDefinition("approved_manual_backtest", "1", "Execute the human-approved exploratory backtest",
        "Experiments", "research_run_backtest_specification", CapabilitySideEffect.LOCAL_MUTATING, (), (slot,))
    plan = WorkflowPlan(
        plan_id=stable_research_id("manual_experiment_plan", {"job_id": job.job_id, "request_digest": job.request_digest}),
        objective_ref=_reference(objective), protocol_ref=_reference(approved),
        template_id="approved_manual_backtest", template_version="1", capabilities=(capability,), artifact_slots=(slot,),
        prerequisites=(), approvals=protocol.approvals,
        steps=(WorkflowStep("backtest", capability.capability_id, output_bindings={"run": "run"},
                            approval_ids=tuple(item.approval_id for item in protocol.approvals)),),
        requested_by=request.requested_by, actor=request.actor, status=WorkflowPlanStatus.READY,
    )
    registered = register_experiment_workflow(objective=objective.payload, protocol=approved.payload,
                                               workflow_plan=plan.to_dict(), artifact_store=store)
    if not registered.ok:
        raise ValueError(str(registered.errors))
    pins = {"job_id": job.job_id, "job_request_ref": job.request_ref, "job_request_sha256": job.request_digest,
            "candidate_ref": request.candidate_ref.to_dict(), "proposal_ref": request.proposal_ref.to_dict(),
            "approved_protocol_ref": request.approved_protocol_ref.to_dict(),
            "scientific_review_status": "not_assessed"}
    outcome = WorkflowOutcome(
        outcome_id=stable_research_id("manual_experiment_outcome", {"job_id": job.job_id, "request_digest": job.request_digest}),
        workflow_id=job.job_id, plan_id=plan.plan_id, objective_ref=plan.objective_ref, protocol_ref=_reference(approved),
        status=WorkflowOutcomeStatus.BLOCKED, produced_artifact_refs=(run_ref,), review_verdict_refs=(),
        requested_by=request.requested_by, actor=request.actor, next_permitted_actions=("reject", "refine"),
        blockers=tuple(ResearchIssue(code=f"{review}_review_not_assessed",
            message=f"Independent {review} review has not been produced for this exploratory run.", details=pins)
            for review in ("evaluation", "adversarial")), session_ref=request.session_ref,
    )
    recorded = record_workflow_outcome(outcome=outcome.to_dict(), artifact_store=store)
    if not recorded.ok:
        raise ValueError(str(recorded.errors))
    return _reference(store.load_artifact_record("workflow_outcome", outcome.outcome_id))
