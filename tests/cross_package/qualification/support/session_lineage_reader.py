"""Reconstruct the public session-to-execution chain in a fresh interpreter."""

from contextlib import closing
import json
import inspect
import os
from pathlib import Path

from trader_research.experiments import ExperimentJobRequest
from trader_research.foundation import json_payload_hash
from trader_research.governance import ExperimentProtocol, ResearchSession, WorkflowOutcome
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore, PostgresResearchJobStore


def verify(dsn: str, job_id: str, outcome_id: str) -> dict:
    """Reread every persisted link independently and compare immutable identities."""
    with closing(PostgresResearchArtifactStore(dsn=dsn)) as store:
        job = PostgresResearchJobStore(store.connection()).load(job_id)
        request_record = store.load_artifact_record("experiment_job_request", job.request_ref.rsplit("/", 1)[1])
        request = ExperimentJobRequest.from_dict(request_record.payload)
        assert json_payload_hash(request_record.payload) == job.request_digest
        protocol_record = store.load_artifact_record("experiment_protocol", request.approved_protocol_ref.artifact_id)
        assert json_payload_hash(protocol_record.payload) == request.approved_protocol_ref.metadata["payload_sha256"]
        protocol = ExperimentProtocol.from_dict(protocol_record.payload)
        terminal = store.load_artifact_record("workflow_outcome", outcome_id)
        outcome = WorkflowOutcome.from_dict(terminal.payload)
        run_ref = job.produced_artifact_refs[0]
        run = store.load_artifact_record("backtest_run", run_ref.artifact_id)
        assert json_payload_hash(run.payload) == run_ref.metadata["payload_sha256"]
        assert outcome.produced_artifact_refs == job.produced_artifact_refs
        assert outcome.protocol_ref == request.approved_protocol_ref
        assert request.session_ref == protocol.session_ref == outcome.session_ref
        expected = request.session_ref.to_dict() if request.session_ref else None
        limits = run.payload["bundle"]["provenance"]["backtest_specification"]["runtime_limits"]
        assert limits["session_ref"] == expected
        assert limits["experiment_job_request_ref"] == request_record.uri
        assert limits["experiment_job_request_sha256"] == job.request_digest
        if request.session_ref:
            session_record = store.load_artifact_record("research_session", request.session_ref.artifact_id)
            session = ResearchSession.from_dict(session_record.payload)
            assert json_payload_hash(session_record.payload) == request.session_ref.metadata["payload_sha256"]
            assert session.session_digest == request.session_ref.metadata["session_digest"] == session_record.source_hash
            assert job.requested_by == protocol.requested_by == outcome.requested_by == session.session_id
            assert terminal.metadata["session_id"] == session.session_id
            assert terminal.metadata["session_digest"] == session.session_digest
        else:
            assert terminal.metadata["session_id"] is None
        import trader_research.governance.orchestration.services as services
        import trader_research.experiments.job_handoff as handoff
        source_modules = {module.__name__: inspect.getfile(module) for module in (services, handoff)}
        root = Path(__file__).resolve().parents[4]
        assert all(Path(path).is_relative_to(root / "src") for path in source_modules.values())
        return {"loaded_sources": source_modules, "job_id": job_id, "run_id": run.artifact_id, "outcome_id": outcome_id,
                "session_ref": expected, "loaded_module": str(Path(__file__).resolve()),
                "request_sha256": job.request_digest, "outcome_sha256": json_payload_hash(terminal.payload)}


if __name__ == "__main__":
    print(json.dumps(verify(os.environ["UJ08_DSN"], os.environ["LINEAGE_JOB_ID"], os.environ["LINEAGE_OUTCOME_ID"])))
