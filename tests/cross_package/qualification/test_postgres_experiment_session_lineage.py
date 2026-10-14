"""Session association through public MCP admission, real execution and restart.

Subject: Canonical session identity across approved protocol, job, run and outcome.
Level: Cross-package PostgreSQL/stdio integration qualification.
Collaborators: Real MCP registrations, canonical stores, worker and BacktestRunner.
Guarantees: Exact session pins survive recovery; unrelated links cannot be recorded.
Non-goals: Model behavior, graph publishing, scientific reviews or browser controls.
"""

import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from trader_console_api import ApprovedExperimentBacktestExecutor, BacktestRunnerResearchProducer, ResearchJobWorker
from trader_research.foundation import json_payload_hash
from trader_research.governance import ApprovalStatus, ExperimentDesignRequest, ExperimentProtocolProposal, apply_experiment_protocol_approvals, ArtifactReportRef, ResearchIssue, ResearchJob, ResearchJobStatus, WorkflowOutcome, WorkflowOutcomeStatus
from tests.cross_package.qualification.support.realistic_optimization_fixture import build_backtest_config
from tests.cross_package.qualification.support.uj08_campaign import REPO_ROOT, call, isolated_store, mcp_client, prepare_protocol
from tests.cross_package.qualification.support.uj08_inputs import _pinned_ref
from tests.cross_package.qualification.support.uj08_session import campaign_runtime
from tests.cross_package.qualification.test_uj08_postgres_campaign import uj08_postgres_settings  # noqa: F401


pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("linked", [True, False], ids=["linked", "sessionless"])
def test_real_session_lineage_survives_execution_and_fresh_process(uj08_postgres_settings: dict, tmp_path: Path, linked: bool) -> None:  # noqa: F811
    """Public producer execution preserves explicit linkage and never adopts nearby sessions."""
    with isolated_store(uj08_postgres_settings) as campaign:
        async def execute():
            async with mcp_client(campaign.dsn) as client:
                _, session = campaign_runtime(campaign.dsn, None)
                await call(client, "research_create_agent_session", {"session": session.to_dict()})
                session_ref = ArtifactReportRef(session.session_id, "research_session", "Orchestration",
                    f"research://postgres/research_session/{session.session_id}",
                    metadata={"payload_sha256": json_payload_hash(session.to_dict()), "session_digest": session.session_digest})
                proposal, protocol, objective, plan = await prepare_protocol(campaign, client, session_ref=session_ref.to_dict() if linked else None)
                if linked:
                    for key in ("payload_sha256", "session_digest"):
                        altered_ref = replace(session_ref, metadata={**session_ref.metadata, key: "0" * 64})
                        altered_protocol = replace(protocol, session_ref=altered_ref)
                        await call(client, "research_register_experiment_workflow", {
                            "objective": objective.to_dict(), "protocol": altered_protocol.to_dict(),
                            "workflow_plan": plan.to_dict(), "requested_by": plan.requested_by, "actor": plan.actor,
                        }, ok=False)
                    assert campaign.artifacts.load_artifact("experiment_protocol", protocol.protocol_id) == protocol.to_dict()
                admission = dict(
                    proposal_ref=_pinned_ref(campaign.artifacts.load_artifact_record("experiment_protocol_proposal", proposal.proposal_id)).to_dict(),
                    approved_protocol_ref=_pinned_ref(campaign.artifacts.load_artifact_record("experiment_protocol", protocol.protocol_id)).to_dict(),
                    requested_by=proposal.requested_by, actor="workflow_executor", code_identity="session-lineage-fixture",
                    environment_identity="isolated-postgres",
                )
                admitted = await call(client, "research_submit_approved_experiment_job", admission)
                job = ResearchJob.from_dict(admitted["data"]["research_job"])
                assert admitted["data"]["experiment_job_request"]["session_ref"] == (session_ref.to_dict() if linked else None)
                worker = ResearchJobWorker(campaign.jobs, ApprovedExperimentBacktestExecutor(campaign.artifacts,
                    BacktestRunnerResearchProducer(campaign.artifacts, build_backtest_config(uj08_postgres_settings), campaign.events)),
                    worker_id="session-lineage-worker")
                assert await worker.run_once()
                completed = campaign.jobs.load(job.job_id)
                assert completed.status is ResearchJobStatus.SUCCEEDED, completed.to_dict()
                outcome = WorkflowOutcome(
                    outcome_id="session-lineage-terminal", workflow_id=proposal.requested_by, plan_id=plan.plan_id,
                    objective_ref=_pinned_ref(campaign.artifacts.load_artifact_record("research_objective", objective.objective_id)),
                    protocol_ref=ArtifactReportRef.from_dict(admission["approved_protocol_ref"]),
                    status=WorkflowOutcomeStatus.BLOCKED, produced_artifact_refs=completed.produced_artifact_refs,
                    review_verdict_refs=(), requested_by=plan.requested_by, actor=plan.actor,
                    blockers=(ResearchIssue("independent_review_unavailable", "No independent scientific review has been produced."),),
                    session_ref=session_ref if linked else None,
                )
                if linked:
                    design_keys = set(ExperimentDesignRequest.__dataclass_fields__)
                    design = {key: value for key, value in protocol.to_dict().items() if key in design_keys}
                    design.update(requested_approver=session.operator_id, deterministic_seed=protocol.deterministic_seed + 1)
                    alternate = await call(client, "research_create_experiment_protocol_proposal", {
                        "objective": objective.to_dict(), "design_request": design, "task_id": "another-session-protocol",
                        "requested_by": proposal.requested_by, "actor": "Experiment Design Agent", "session_ref": session_ref.to_dict(),
                    })
                    alternative = ExperimentProtocolProposal.from_dict(alternate["data"]["experiment_protocol_proposal"])
                    approvals = tuple(replace(item, status=ApprovalStatus.APPROVED, decided_by=session.operator_id,
                                              rationale="Approve a different exact protocol.") for item in alternative.protocol.approvals)
                    other_protocol = apply_experiment_protocol_approvals(alternative, approvals)
                    other_ref = ArtifactReportRef(other_protocol.protocol_id, "experiment_protocol", "Experiments",
                                                  f"research://postgres/experiment_protocol/{other_protocol.protocol_id}")
                    other_plan = replace(plan, plan_id="different-protocol-plan", protocol_ref=other_ref, approvals=approvals,
                                         steps=tuple(replace(step, approval_ids=tuple(item.approval_id for item in approvals)) for step in plan.steps))
                    await call(client, "research_register_experiment_workflow", {
                        "objective": objective.to_dict(), "protocol": other_protocol.to_dict(), "workflow_plan": other_plan.to_dict(),
                        "requested_by": plan.requested_by, "actor": plan.actor,
                    })
                    other_pinned = _pinned_ref(campaign.artifacts.load_artifact_record("experiment_protocol", other_protocol.protocol_id))
                    swapped = replace(outcome, plan_id=other_plan.plan_id, protocol_ref=other_pinned)
                    rejected = await call(client, "research_record_workflow_outcome", {
                        "outcome": swapped.to_dict(), "requested_by": plan.requested_by, "actor": plan.actor,
                    }, ok=False)
                    assert "another approved protocol" in rejected["errors"][0]["message"]
                wrong = replace(outcome, session_ref=None if linked else session_ref)
                await call(client, "research_record_workflow_outcome", {"outcome": wrong.to_dict(), "requested_by": plan.requested_by, "actor": plan.actor}, ok=False)
                assert not campaign.artifacts.list_artifacts(artifact_type="workflow_outcome")
                await call(client, "research_record_workflow_outcome", {"outcome": outcome.to_dict(), "requested_by": plan.requested_by, "actor": plan.actor})
                replay = await call(client, "research_submit_approved_experiment_job", admission)
                assert replay["data"]["research_job"]["job_id"] == job.job_id
                return job.job_id, outcome.outcome_id

        job_id, outcome_id = asyncio.run(execute())
        reader = subprocess.run([sys.executable, "-m", "tests.cross_package.qualification.support.session_lineage_reader"],
            cwd=REPO_ROOT, env={**os.environ, "UJ08_DSN": campaign.dsn, "LINEAGE_JOB_ID": job_id,
                               "LINEAGE_OUTCOME_ID": outcome_id, "PYTHONPATH": f"{REPO_ROOT / 'src'}{os.pathsep}{REPO_ROOT}"},
            check=True, capture_output=True, text=True)
        evidence = json.loads(reader.stdout)
        assert evidence["loaded_module"].startswith(str(REPO_ROOT))
        assert (evidence["session_ref"] is not None) is linked
        from tests.cross_package.qualification.test_uj09_postgres_browser_campaign import _checkout_identity
        evidence["checkout"] = _checkout_identity()
        output = Path(os.environ.get("TRD355_EVIDENCE_DIRECTORY", str(tmp_path)))
        output.mkdir(parents=True, exist_ok=True)
        (output / f"session-lineage-{'linked' if linked else 'sessionless'}.json").write_text(json.dumps(evidence, indent=2))
