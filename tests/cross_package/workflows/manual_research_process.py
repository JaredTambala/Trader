"""Fresh API, worker and canonical recovery processes for the manual journey."""

import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import sys

from trader.event_store.postgres import PostgresEventStore
from trader_console_api import ApprovedExperimentBacktestExecutor, BacktestRunnerResearchProducer, ResearchJobWorker, create_app
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from trader_research.experiments import resolve_strategy_candidate_handoff
from trader_research.foundation import json_payload_hash
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore, PostgresResearchJobStore
from tests.cross_package.qualification.support.postgres_verification import assert_verification_database, load_test_settings
from tests.cross_package.qualification.support.realistic_optimization_fixture import build_backtest_config
from tests.cross_package.workflows.manual_research_inputs import HUMAN, SYMBOL


class HumanAuthentication:
    """Inject the named loopback test human independently of request content."""

    async def authenticate(self, request: object) -> TraderPrincipal:
        """Supply explicit test authentication; no deployment IAM claim is made."""
        del request
        return TraderPrincipal(principal_id=HUMAN)


def settings():
    """Require guarded disposable PostgreSQL credentials for every process."""
    result = load_test_settings()
    if result is None:
        raise RuntimeError("Manual journey requires guarded PG_TEST_* settings")
    assert_verification_database(result)
    return result


def api() -> None:
    """Start the actual API composition with explicit human and worker identity."""
    import uvicorn

    config = ConsoleApiSettings.from_environment({
        "TRADER_CONSOLE_DATABASE_URL": settings().conninfo(),
        "TRADER_CONSOLE_SCOPE_ID": os.environ["MANUAL_CONSOLE_SCOPE"],
        "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest",
        "TRADER_CONSOLE_RESEARCH_CODE_IDENTITY": os.environ["MANUAL_CODE_IDENTITY"],
        "TRADER_CONSOLE_RESEARCH_ENVIRONMENT_IDENTITY": "manual-guarded-postgres",
    })
    uvicorn.run(create_app(config, authentication_provider=HumanAuthentication()),
                host="127.0.0.1", port=int(os.environ["MANUAL_CONSOLE_API_PORT"]))


def worker() -> None:
    """Claim the browser-admitted job and run the actual core backtest runner."""
    postgres = settings()
    artifacts = PostgresResearchArtifactStore(dsn=postgres.conninfo(), ensure_schema=False)
    events = PostgresEventStore(dsn=postgres.conninfo())
    try:
        config = replace(build_backtest_config(postgres.connect_kwargs()), strategy_timeframe="1Min",
                         market_data_asset_class="crypto", market_data_symbols=(SYMBOL,))
        jobs = PostgresResearchJobStore(artifacts.connection())
        executor = ApprovedExperimentBacktestExecutor(
            artifacts, BacktestRunnerResearchProducer(artifacts, config, events),
            code_identity=os.environ["MANUAL_CODE_IDENTITY"], environment_identity="manual-guarded-postgres",
        )
        assert asyncio.run(ResearchJobWorker(jobs, executor, worker_id="manual-browser-worker").run_once())
        receipt = json.loads(Path(os.environ["MANUAL_CONSOLE_RECEIPT"]).read_text())
        job = jobs.load(receipt["execution"]["job_id"])
        assert job.status.value == "succeeded", job.to_dict()
        assert job.actor == job.requested_by == HUMAN
        run = artifacts.load_artifact_record("backtest_run", job.produced_artifact_refs[0].artifact_id)
        result = run.payload["bundle"]["result"]
        assert result["total_runs"] == 8, "One experiment must replay all eight declared bars"
        assert result["trades"], "The maintained Bollinger fixture must exercise actual orders and fills"
        print(json.dumps({"job": job.to_dict(), "run": run.payload}, sort_keys=True))
    finally:
        events.close()
        artifacts.close()


def verify() -> None:
    """Reread the browser-created complete chain without reconstructing intent."""
    receipt = json.loads(Path(os.environ["MANUAL_CONSOLE_RECEIPT"]).read_text())
    artifacts = PostgresResearchArtifactStore(dsn=settings().conninfo(), ensure_schema=False)
    try:
        candidate = resolve_strategy_candidate_handoff(candidate_ref=receipt["candidate"]["candidate_id"], artifact_store=artifacts)
        assert candidate.ok, candidate.errors
        verified = []
        expected_digests = {
            receipt["accepted"]["hypothesis_brief"]["artifact_id"]: receipt["accepted"]["downstream_handoff"]["brief_ref"]["metadata"]["payload_sha256"],
            receipt["candidate"]["candidate_id"]: receipt["candidate"]["candidate"]["payload_sha256"],
            receipt["proposal"]["proposal_id"]: receipt["proposal"]["proposal_sha256"],
            receipt["approval"]["protocol_id"]: receipt["approval"]["protocol_sha256"],
        }
        for kind, identity in (
            ("hypothesis_card", receipt["accepted"]["hypothesis_brief"]["artifact_id"]),
            ("strategy_candidate_handoff", receipt["candidate"]["candidate_id"]),
            ("experiment_protocol_proposal", receipt["proposal"]["proposal_id"]),
            ("experiment_protocol", receipt["approval"]["protocol_id"]),
            ("backtest_run", receipt["run_id"]),
            ("research_next_decision", receipt["decision"]["artifact_id"]),
        ):
            record = artifacts.load_artifact_record(kind, identity)
            digest = json_payload_hash(record.payload)
            if identity in expected_digests:
                assert digest == expected_digests[identity]
            if kind == "research_next_decision":
                assert record.payload["source_run_ref"]["artifact_id"] == receipt["run_id"]
                assert record.payload["blocked_evidence"]["scientific_review_status"] == "not_assessed"
                assert record.payload["outcome"] == "reject"
            verified.append({"artifact_type": kind, "artifact_id": identity, "payload_sha256": digest})
        print(json.dumps(verified, sort_keys=True))
    finally:
        artifacts.close()


if __name__ == "__main__":
    {"api": api, "worker": worker, "verify": verify}[sys.argv[1]]()
