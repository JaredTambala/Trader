"""Owned producer, API and recovery processes for persisted specialist qualification.

Deterministic branch receipts describe fixtures, not real-model decisions. Artifact
producers and canonical persistence are real; authentication is loopback test composition.
"""

from __future__ import annotations

from dataclasses import replace
import json
import os
import re
import sys
from typing import Any

from fastapi import Request
from pydantic import SecretStr
import psycopg

from trader.event_store import PostgresEventStore
from trader.event_store.console_read_contract import install_console_read_contract
from trader_console_api import create_app
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import (
    BrokerAccountBinding,
    ConsoleEnvironment,
    ConsoleScope,
    TraderPrincipal,
)
from trader_console_api.repositories.agent_sessions_schema import (
    install_agent_session_schema,
)
from trader_research.foundation import json_payload_hash
from trader_research.governance import (
    AgentDecisionReceipt,
    AgentDecisionStatus,
    ArtifactReportRef,
    ResearchIssue,
    build_agent_decision_receipt,
)
from trader_research.governance.agentic.services import (
    create_agent_session,
    record_agent_decision,
)
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.trader_agents.support.runtime_contracts import _session
from tests.cross_package.qualification.support.realistic_optimization_fixture import (
    build_realistic_optimization_fixture,
    seed_fixture,
    data_evidence,
)
from tests.cross_package.qualification.support.uj08_inputs import realistic_design

SESSION_ID = "specialist-console-persisted"
CASES = (
    ("data-ready", "data_research", "ready", None),
    ("data-partial", "data_research", "partial", None),
    ("data-blocked", "data_research", "blocked", None),
    ("strategy-reused", "strategy_engineering", "ready", "reused"),
    ("strategy-adapted", "strategy_engineering", "ready", "adapted"),
    ("strategy-authored", "strategy_engineering", "ready", "authored"),
    ("strategy-failed", "strategy_engineering", "failed", "failed_admission"),
)


def dsn() -> str:
    """Accept only a campaign-owned disposable database, never user settings."""
    value = os.environ["SPECIALIST_CONSOLE_DSN"]
    settings = psycopg.conninfo.conninfo_to_dict(value)
    if not re.fullmatch(r"trader_uj07_[0-9a-f]{32}_test", settings.get("dbname", "")):
        raise ValueError("Specialist campaign requires its own disposable database")
    return value


def seed() -> None:
    """Produce canonical Data/admitted implementation artifacts and public fixture receipts."""
    events = PostgresEventStore(dsn=dsn())
    artifacts = PostgresResearchArtifactStore(dsn=dsn())
    try:
        fixture = build_realistic_optimization_fixture()
        seed_fixture(events, fixture)
        manifest, quality = data_evidence(events, fixture.selection)
        realistic_design(artifacts, events, manifest, quality)
        data = artifacts.list_artifacts(artifact_type="dataset_manifest")[0]
        strategy = artifacts.list_artifacts(artifact_type="implementation_version")[0]
        session = replace(
            _session(session_id=SESSION_ID),
            operator_id="operator:jared",
            objective="Deterministic specialist Console qualification; no real model execution.",
        )
        created = create_agent_session(session.to_dict(), artifact_store=artifacts)
        assert created.ok, created.errors
        for branch, role, outcome, mode in CASES:
            record = data if role == "data_research" else strategy
            reference = ArtifactReportRef(
                artifact_type=record.artifact_type,
                artifact_id=record.artifact_id,
                domain_owner=record.domain_owner,
                uri=record.uri,
                metadata={
                    **record.reference().metadata,
                    "payload_sha256": json_payload_hash(record.payload),
                },
            )
            receipt = build_agent_decision_receipt(
                session_id=SESSION_ID,
                branch_id=branch,
                sequence=1,
                actor="Research Coordinator",
                program_id=session.agent_program_ids[0],
                model_profile_id=session.model_profile_id,
                action="review_specialist",
                status=AgentDecisionStatus.ACCEPTED,
                summary=f"Deterministic fixture: {branch}; specialist outcome {outcome}.",
                delegation_id=f"delegation-{branch}",
                attempt_id=f"attempt-{branch}-1",
                evidence_refs=(reference,),
                blockers=()
                if outcome == "ready"
                else (
                    ResearchIssue(
                        code=outcome, message=f"Fixture {outcome} remains explicit."
                    ),
                ),
                metadata={
                    "role": role,
                    "owner": record.domain_owner,
                    "specialist_status": outcome,
                    "construction_mode": mode,
                    "handoff_digest": json_payload_hash(
                        {"branch": branch, "reference": reference.to_dict()}
                    ),
                    "qualification_fixture": "deterministic-specialist-console-v1",
                },
            )
            result = record_agent_decision(receipt.to_dict(), artifact_store=artifacts)
            assert result.ok, result.errors
        with psycopg.connect(dsn()) as connection:
            install_console_read_contract(connection)
            install_agent_session_schema(connection)
        print(
            json.dumps(
                {
                    "session_id": SESSION_ID,
                    "data": data.artifact_id,
                    "strategy": strategy.artifact_id,
                }
            )
        )
    finally:
        artifacts.close()
        events.close()


class Authentication:
    """Test-only process identity; browser headers cannot choose another owner."""

    async def authenticate(self, request: Request) -> TraderPrincipal:
        """Return the owning human principal for this isolated qualification process."""
        del request
        return TraderPrincipal(principal_id="operator:jared")


def api() -> None:
    """Serve the real API and repositories with the explicit test database."""
    import uvicorn

    settings = ConsoleApiSettings(
        database_url=SecretStr(dsn()),
        scope=ConsoleScope(
            scope_id="specialist-console",
            display_name="Deterministic specialist qualification",
            environment=ConsoleEnvironment.SYNTHETIC_DEMO,
            broker_account_binding=BrokerAccountBinding.NOT_APPLICABLE,
        ),
    )
    uvicorn.run(
        create_app(settings, authentication_provider=Authentication()),
        host="127.0.0.1",
        port=int(os.environ["SPECIALIST_CONSOLE_API_PORT"]),
    )


def verify() -> None:
    """Reload every canonical receipt and exact artifact in a fresh interpreter."""
    artifacts = PostgresResearchArtifactStore(dsn=dsn(), ensure_schema=False)
    try:
        result: dict[str, Any] = {}
        for branch, _, _, _ in CASES:
            receipt = next(
                record
                for record in artifacts.list_artifacts(
                    artifact_type="agent_decision_receipt"
                )
                if record.payload["branch_id"] == branch
            )
            parsed = AgentDecisionReceipt.from_dict(receipt.payload)
            assert parsed.decision_digest == receipt.source_hash
            for ref in parsed.evidence_refs:
                record = artifacts.load_artifact_record(
                    ref.artifact_type, ref.artifact_id
                )
                assert record.domain_owner == ref.domain_owner
                for key in ("producer_tool", "requested_by", "actor", "source_hash"):
                    assert getattr(record, key) == ref.metadata[key]
                assert (
                    json_payload_hash(record.payload) == ref.metadata["payload_sha256"]
                )
            result[branch] = dict(receipt.payload)
        print(json.dumps(result, sort_keys=True))
    finally:
        artifacts.close()


if __name__ == "__main__":
    {"seed": seed, "api": api, "verify": verify}[sys.argv[1]]()
