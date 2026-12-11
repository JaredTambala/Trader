"""Serve or drain browser-queued work on an existing exact model campaign.

The HTTP process uses the ordinary Console app on the owned campaign store.
It has no model connection. A separate explicit worker action drains one
reviewed, exact public turn under the campaign's original physical call budget.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
from uuid import uuid4

import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
import uvicorn

from trader.event_store.console_read_contract import install_console_read_contract
from trader.event_store.postgres import PostgresEventStore
from trader_agents import development_model_profiles
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_agents.observability.console import CompositeObservabilityEventSink
from trader_console_api.application import create_app
from trader_console_api.authentication import LocalAuthenticationSettings
from trader_console_api.conversation_runtime import _services, open_conversation_runtime
from trader_console_api.repositories.agent_sessions_schema import INSTALL_PUBLIC_STATE_SQL
from trader_mcp.catalogue.policy import load_local_environment
from trader_research.foundation import json_payload_hash
from trader_research.governance import AttemptStatus, ComponentDecisionNotFound, DispatchStatus, PublicIntent
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from trader_research.methodology.component_reference import component_validator_digest

from tests.cross_package.qualification.support.component_model_campaign import (
    OWNER, SCOPE, _identity, _load_campaign, _settings, _write_new,
)
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from tests.cross_package.qualification.support.campaign_control import bind_authoring_grant


def _campaign(directory: Path, identity: dict) -> dict:
    campaign = _load_campaign(directory, identity)
    if (campaign.get("owner"), campaign.get("scope")) != (OWNER, SCOPE):
        raise ValueError("Console requires the exact retained campaign owner and scope")
    return campaign


def _install_console_reads():
    # The owned campaign server has only its research schema. Install the
    # normal deployment read contract without seeding any data or results.
    from tests.cross_package.qualification.support.development_postgres import development_settings

    connection = development_settings()
    if connection is None:
        raise ValueError("select the owned disposable development Postgres manifest")
    with psycopg.connect(**connection, autocommit=True) as admin:
        assert_selected_development_connection(admin)
        if admin.info.server_version < 150000:
            raise ValueError("full Console read views require PostgreSQL 15 or newer")
        dsn = make_conninfo(**connection)
        PostgresEventStore(dsn=dsn).close()
        PostgresResearchArtifactStore(dsn=dsn).close()
        install_console_read_contract(admin)
        admin.execute(INSTALL_PUBLIC_STATE_SQL)


def _frontend_identity(frontend: Path) -> dict:
    files = [*frontend.glob("next.config.*"), frontend / "package.json", frontend / "package-lock.json",
        frontend / "tsconfig.json", *sorted((frontend / "src").rglob("*")), *sorted((frontend / "public").rglob("*"))]
    inventory = {str(path.relative_to(frontend)): sha256(path.read_bytes()).hexdigest() for path in files if path.is_file()}
    if "package-lock.json" not in inventory or "src/generated/api.d.ts" not in inventory:
        raise ValueError("select the frozen Console application files and checked frontend dependency lock")
    return {"sha256": json_payload_hash(inventory), "files": len(inventory)}


def _serve(options, campaign, identity):
    runtime = options.runtime.resolve()
    runtime.mkdir(parents=True, exist_ok=True, mode=0o700)
    credential = runtime / "browser-auth.private.json"
    if not credential.exists():
        fd = os.open(credential, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            json.dump({"username": OWNER.partition(":")[2], "password": secrets.token_urlsafe(32)}, target)
    if credential.stat().st_mode & 0o077:
        raise ValueError("the local credential must remain private")
    api_origin, web_origin = f"http://127.0.0.1:{options.api_port}", f"http://127.0.0.1:{options.web_port}"
    info = {"source_sha256": identity["source_sha256"], "frontend": _frontend_identity(options.frontend),
        "campaign": str(options.campaign.resolve()), "api_origin": api_origin, "browser_origin": web_origin,
        "surface": "full_console", "model_profile": campaign["model_profile"],
        "model_budget": campaign.get("model_budget")}
    manifest = runtime / "console-session.json"
    if manifest.exists():
        if json.loads(manifest.read_text()) != info:
            raise ValueError("restart requires the exact same campaign and Console identity")
    else:
        _write_new(manifest, info)
    settings = _settings(campaign["schema"])
    auth = LocalAuthenticationSettings(principal_id=OWNER, scope_id=SCOPE, api_origin=api_origin,
        browser_origin=web_origin, password=json.loads(credential.read_text())["password"])
    app = create_app(settings.model_copy(update={"local_authentication": auth}))
    boot = uuid4().hex

    @app.middleware("http")
    async def qualification_boot_header(request, call_next):
        response = await call_next(request)
        response.headers["X-Trader-Qualification-Boot"] = boot
        return response

    uvicorn.run(app, host="127.0.0.1", port=options.api_port, access_log=False, log_level="warning")


def _turn_before_dispatch(settings, conversation_id, turn_id):
    with psycopg.connect(settings.database_url.get_secret_value(), autocommit=True, row_factory=dict_row) as connection:
        artifacts, _, conversations = _services(connection, settings, OWNER, actor="qualification_host")
        try:
            state = conversations.read(conversation_id)
        finally:
            artifacts.close()
    turns = [item for item in state.turns if item.turn_id == turn_id and item.role == "human"]
    pending = [item for item in state.dispatches if item.status in {DispatchStatus.READY, DispatchStatus.QUEUED}]
    active = next((item for item in state.attempts if item.attempt_id == state.active_attempt_id), None)
    if len(turns) != 1 or (active is None and (not pending or pending[0].turn_id != turn_id)
            or active is not None and active.turn_id != turn_id):
        raise ValueError("select the exact next browser-admitted or active turn")
    return state, turns[0]


def _turn_budget(turn):
    from tests.cross_package.qualification.support.component_engineering_campaign import BUDGET as engineering_budget
    from tests.cross_package.qualification.support.component_model_campaign import BUDGET as methods_budget

    if turn.intent is PublicIntent.EXECUTE:
        return engineering_budget
    if turn.intent in {PublicIntent.PROPOSE, PublicIntent.ANSWER, PublicIntent.REVISE}:
        return methods_budget
    raise ValueError("qualification dispatch requires an authoring proposal, answer, revision or execution")


def _retained_evidence(worker, conversation):
    from tests.cross_package.qualification.support.component_engineering_campaign import _working_id

    contexts = [conversation.context, *(turn.context for turn in conversation.turns)]
    references = [ref for context in contexts
                  for ref in (context.selected_ref, *context.evidence_refs) if ref is not None]
    working = {}
    for pin in dict((ref.uri, ref) for ref in references if ref.artifact_type == "component_definition").values():
        root = _working_id(worker.decisions, pin)
        if root in working:
            continue
        try:
            record = worker.decisions.read(root)
        except ComponentDecisionNotFound:
            # A browsable canonical definition can exist before a human opens a working root.
            continue
        working[root] = record.model_dump(mode="json")
        references.append(record.definition_ref)
        references.extend(ref for receipt in record.receipts if receipt.pins is not None
                          for ref in (receipt.pins.definition_ref, receipt.pins.formal_report_ref,
                                      receipt.pins.case_set_ref))
        references.extend(ref for attempt in record.attempts
                          for ref in (attempt.pins.definition_ref, attempt.pins.formal_report_ref,
                                      attempt.pins.case_set_ref, attempt.implementation_ref, attempt.report_ref)
                          if ref is not None)

    artifacts = {}
    for pin in references:
        pinned = pin.to_dict()
        if pin.uri in artifacts:
            if artifacts[pin.uri]["reference"] != pinned:
                raise ValueError("conflicting canonical pins in the retained conversation")
            continue
        payload = worker.decisions.artifacts.load_artifact(pin.artifact_type, pin.uri.rsplit("/", 1)[-1])
        if json_payload_hash(payload) != pin.metadata["payload_sha256"]:
            raise ValueError("retained evidence differs from the exact canonical pin")
        artifacts[pin.uri] = {"reference": pinned, "payload": payload}
    return working, artifacts


async def _drain(options, root, identity):
    from tests.cross_package.qualification.support.component_model_campaign import load_full_authoring_campaign, open_campaign_model

    if os.environ.get("TRADER_RUN_COMPONENT_MODEL_CAMPAIGN") != "1":
        raise ValueError("explicit component model campaign opt-in required")
    campaign = load_full_authoring_campaign(options.campaign, identity, options.budget_journal)
    settings = _settings(campaign["schema"])
    image = campaign["coding_image"]
    report = options.report
    if report.exists():
        raise ValueError("retain prior outcomes and choose a new evidence file")
    before, turn = _turn_before_dispatch(settings, options.conversation, options.turn)
    journal = options.budget_journal
    before_sha = sha256(journal.read_bytes() if journal.exists() else b"").hexdigest()
    profile = development_model_profiles().get(campaign["model_profile"]["profile_id"])
    budget = _turn_budget(turn)
    policy = AuthoringHostPolicy(model_profile_id=profile.profile_id, validator_sha256=component_validator_digest(),
        budget=budget, python_quality_guide=(root / "src/trader_research/coding/component_authoring.md").read_text())
    environment = replace(load_local_environment(root / "env.template"), allow_coding_workspace=True,
        coding_workspace_root=options.campaign / "coding-workspaces", coding_repository_root=root,
        coding_repository_revision=identity["source_sha256"], coding_container_image=image)
    outcome = {"source_sha256": identity["source_sha256"], "conversation": options.conversation, "turn": options.turn,
        "before": before.model_dump(mode="json"), "journal_before_sha256": before_sha, "status": "interrupted",
        "driver_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "model_profile": campaign["model_profile"], "model_budget": campaign.get("model_budget"),
        "intent": turn.intent.value, "budget": budget.to_dict()}
    try:
        async with (
            open_campaign_model(profile, journal=journal, inference=True, full_authoring=True) as (model, sink),
            open_conversation_runtime(settings=settings, requested_by=OWNER, environment=environment, policy=policy,
                checkpoint_dsn=settings.database_url.get_secret_value(), model_environment={}, model=model) as worker,
        ):
            worker.event_emitter.sink = CompositeObservabilityEventSink((worker.event_emitter.sink, sink))
            outcome["working_before"], _ = _retained_evidence(worker, before)
            if turn.intent is PublicIntent.EXECUTE:
                from tests.cross_package.qualification.support.component_engineering_campaign import _working_id
                if turn.context.selected_ref is None:
                    raise ValueError("campaign execution requires an exact selected component")
                target = _working_id(worker.decisions, turn.context.selected_ref)
                bind_authoring_grant(journal, outcome["working_before"][target])
            try:
                result = await worker.run_turn(options.conversation, options.turn)
                attempt = next(item for item in result.attempts if item.turn_id == options.turn)
            finally:
                retained = worker.conversations.read(options.conversation)
                outcome["after"] = retained.model_dump(mode="json")
                outcome["events"] = [event.to_dict() for event in sink.events]
                outcome["working_after"], outcome["canonical_artifacts"] = _retained_evidence(worker, retained)
            outcome["status"] = "retained_for_semantic_review" if attempt.status is AttemptStatus.SUCCEEDED else attempt.status.value
    finally:
        outcome["journal_after_sha256"] = sha256(journal.read_bytes() if journal.exists() else b"").hexdigest()
        _write_new(report, outcome)


def main() -> None:
    """Prepare standard read schemas, serve one campaign, or drain one explicit turn."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="action")
    commands.add_parser("prepare-console-db")
    serve = commands.add_parser("serve")
    serve.add_argument("--campaign", required=True, type=Path)
    serve.add_argument("--runtime", required=True, type=Path)
    serve.add_argument("--frontend", required=True, type=Path)
    serve.add_argument("--api-port", required=True, type=int)
    serve.add_argument("--web-port", required=True, type=int)
    drain = commands.add_parser("drain")
    drain.add_argument("--campaign", required=True, type=Path)
    drain.add_argument("--conversation", required=True)
    drain.add_argument("--turn", required=True)
    drain.add_argument("--budget-journal", required=True, type=Path)
    drain.add_argument("--report", required=True, type=Path)
    options = parser.parse_args()
    root, identity = _identity()
    if options.action == "prepare-console-db":
        _install_console_reads()
        return
    campaign = _campaign(options.campaign, identity)
    if options.action == "serve":
        _serve(options, campaign, identity)
    else:
        asyncio.run(_drain(options, root, identity))


if __name__ == "__main__":
    main()
