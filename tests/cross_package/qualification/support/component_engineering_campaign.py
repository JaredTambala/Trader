"""Run explicit human decisions and real Engineering against a reviewed Methods result.

Each command is one bounded development-qualification stage. The driver uses the
production conversation host, actual MCP/Coding Workspace and independent managed
checks. It supplies no candidate source or specialist response, and never adopts
an implementation implicitly. Synthetic human receipts are labelled as such.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from trader_agents import development_model_profiles
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_agents.observability.console import CompositeObservabilityEventSink
from trader_agents.observability.events import RecordingObservabilityEventSink
from trader_console_api.conversation_runtime import _services, open_conversation_runtime
from trader_mcp.catalogue.policy import load_local_environment
from trader_research.foundation import ArtifactReference, json_payload_hash
from trader_research.governance import (
    AgentBudget, AuthoringBudget, ComponentDecisionCommand, ConversationContext, PublicIntent, TurnCommand,
)
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.component_model_campaign import (
    OWNER, _identity, _reviewed_pins, _settings, _write_new,
    load_full_authoring_campaign, open_campaign_model,
)
from tests.cross_package.qualification.support.campaign_control import authoring_attempt_limit, bind_authoring_grant


BUDGET = AgentBudget(max_model_calls=40, max_tool_calls=48, max_tokens=300_000,
                     max_duration_seconds=600, max_mutations=24, max_revisions=2,
                     concurrency_limit=1)


def _working_id(decisions, reference: ArtifactReference) -> str:
    seen = set()
    definition = decisions.evidence.get_definition(reference)
    while definition.predecessor is not None:
        if definition.definition_id in seen or len(seen) >= 128:
            raise ValueError("component lineage exceeds the campaign's bounded lookup")
        seen.add(definition.definition_id)
        definition = decisions.evidence.get_definition(definition.predecessor)
    return definition.definition_id


async def run_stage(options) -> None:
    """Execute one requested stage against exact reviewed meaning and current authority."""
    root, identity = _identity()
    directory = options.directory.resolve()
    campaign = load_full_authoring_campaign(directory, identity, options.budget_journal, options.image)
    image = campaign["coding_image"]
    profile = development_model_profiles().get(campaign["model_profile"]["profile_id"])
    review_path = options.review.resolve()
    prerequisite = campaign.get("methods_prerequisite")
    if review_path.parent != directory and (
            prerequisite is None or str(review_path) != prerequisite["review_path"]):
        raise ValueError("review must belong to this campaign or its pinned Methods prerequisite")
    pins = _reviewed_pins(review_path.parent, review_path)
    definition = pins["component_definition"]
    conversation_id = json.loads((directory / "conversation.json").read_text())["conversation_id"]
    if prerequisite is not None and conversation_id != prerequisite["conversation_id"]:
        raise ValueError("reviewed Methods conversation identity changed")
    report_path = directory / f"{options.label}.json"
    if report_path.exists():
        raise ValueError("stage evidence already exists; do not overwrite outcomes")
    settings = _settings(campaign["schema"])
    report = {"action": options.action, "source_sha256": identity["source_sha256"],
              "driver_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
              "status": "failed", "scope": "synthetic human decisions; actual specialist and source checks",
              "budget": BUDGET.to_dict(), "coding_image": image, "model_profile": profile.to_dict(),
              "model_budget": campaign.get("model_budget"),
              "review_sha256": sha256(review_path.read_bytes()).hexdigest()}
    sink = RecordingObservabilityEventSink()
    try:
        if options.action in {"open", "select", "accept", "authorize", "adopt", "reject"}:
            with psycopg.connect(settings.database_url.get_secret_value(), autocommit=True,
                                 row_factory=dict_row) as connection:
                artifacts, human, _ = _services(connection, settings, OWNER, actor=OWNER)
                try:
                    if options.action == "open":
                        report["working"] = human.create(definition).model_dump(mode="json")
                    else:
                        _record_decision(human, options, pins, report)
                finally:
                    artifacts.close()
        else:
            inference = options.action == "execute"
            if inference and os.environ.get("TRADER_RUN_COMPONENT_MODEL_CAMPAIGN") != "1":
                raise ValueError("explicit model campaign opt-in required")
            journal_before = options.budget_journal.read_bytes() if options.budget_journal.exists() else b""
            environment = replace(load_local_environment(root / "env.template"), allow_coding_workspace=True,
                coding_workspace_root=directory / "coding-workspaces", coding_repository_root=root,
                coding_repository_revision=identity["source_sha256"], coding_container_image=image)
            policy = AuthoringHostPolicy(model_profile_id=profile.profile_id, validator_sha256=component_validator_digest(),
                budget=BUDGET, python_quality_guide=(root / "src/trader_research/coding/component_authoring.md").read_text())
            async with open_campaign_model(profile, journal=options.budget_journal, inference=inference,
                    full_authoring=True) as (model, sink), open_conversation_runtime(
                    settings=settings, requested_by=OWNER, environment=environment,
                    policy=policy, checkpoint_dsn=settings.database_url.get_secret_value(),
                    model_environment={}, model=model) as worker:
                worker.event_emitter.sink = CompositeObservabilityEventSink((worker.event_emitter.sink, sink))
                working_id = _working_id(worker.decisions, definition)
                state = worker.conversations.read(conversation_id)
                report["before"] = state.model_dump(mode="json")
                report["working_before"] = worker.decisions.read(working_id).model_dump(mode="json")
                if inference:
                    bind_authoring_grant(options.budget_journal, report["working_before"])
                    worker.conversations.submit(conversation_id, TurnCommand(operation_key=options.label,
                        expected_revision=state.revision, intent=PublicIntent.EXECUTE,
                        text=options.text or ("Implement the exact reviewed component under my existing bounded work "
                            "authorization. Use the real coding workspace and independent checks. Return the actual "
                            "result for review; do not change its meaning, expected cases or adopt it."),
                        context=ConversationContext(selected_ref=definition, evidence_refs=tuple(pins.values()))))
                try:
                    await worker.run_pending(conversation_id)
                finally:
                    report["after"] = worker.conversations.read(conversation_id).model_dump(mode="json")
                    retained = worker.decisions.read(working_id)
                    report["working_after"] = retained.model_dump(mode="json")
                    artifacts = {}
                    references = list(pins.values())
                    for attempt in retained.attempts:
                        references.extend(ref for ref in (attempt.implementation_ref, attempt.report_ref) if ref)
                    for reference in references:
                        payload = worker.decisions.artifacts.load_artifact(
                            reference.artifact_type, reference.uri.rsplit("/", 1)[-1])
                        if json_payload_hash(payload) != reference.metadata["payload_sha256"]:
                            raise AssertionError("retained source evidence changed")
                        artifacts[reference.uri] = {"reference": reference.to_dict(), "payload": payload}
                    report["canonical_artifacts"] = artifacts
                if options.action == "reopen" and (sink.events or report["before"] != report["after"]
                        or report["working_before"] != report["working_after"]):
                    raise AssertionError("terminal reopening changed state or invoked a model")
            if options.action == "reopen":
                journal_after = options.budget_journal.read_bytes() if options.budget_journal.exists() else b""
                if journal_before != journal_after:
                    raise AssertionError("terminal reopening changed the physical-request budget journal")
        report["status"] = "retained_for_review"
    except BaseException as exc:
        report["error_type"] = type(exc).__name__
        raise
    finally:
        report["events"] = [event.to_dict() for event in sink.events]
        _write_new(report_path, report)
        print(json.dumps({"report": str(report_path), "status": report["status"],
                          "events": len(sink.events)}), flush=True)


def _record_decision(human, options, pins: dict[str, ArtifactReference], report: dict) -> None:
    definition = pins["component_definition"]
    working_id = _working_id(human, definition)
    current = human.read(working_id)
    attempt = None
    if options.action in {"adopt", "reject"}:
        attempt = next((item for item in current.attempts if item.reservation_id == options.reservation_id), None)
        if attempt is None or attempt.implementation_ref is None or attempt.report_ref is None:
            raise ValueError("decision requires an exact reservation with its checked implementation and report")
    action = {"select": "select_version", "accept": "accept_meaning",
              "authorize": "authorize_work"}.get(options.action, options.action)
    command = ComponentDecisionCommand(operation_key=options.label,
        expected_revision=current.revision, definition_ref=definition,
        action=action,
        rationale="Explicit synthetic qualification operator decision after independent evidence review",
        formal_report_ref=pins["component_formal_report"] if options.action == "accept" else None,
        budget=AuthoringBudget(max_attempts=authoring_attempt_limit(options.budget_journal), max_wall_time_seconds=300)
            if options.action == "authorize" else None,
        implementation_ref=attempt.implementation_ref if attempt is not None else None,
        report_ref=attempt.report_ref if attempt is not None else None)
    receipt = human.decide(working_id, command)
    report["receipt"] = receipt.model_dump(mode="json")
    report["working"] = human.read(working_id).model_dump(mode="json")


def main() -> None:
    """Record an explicit human decision, execute authorized work, or verify reopening."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("open", "select", "accept", "authorize", "execute", "reopen", "adopt", "reject"))
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--budget-journal", type=Path, required=True)
    parser.add_argument("--image")
    parser.add_argument("--text", help="explicit human execution request, including a same-meaning repair")
    parser.add_argument("--reservation-id", help="exact checked candidate for an explicit adopt or reject command")
    options = parser.parse_args()
    if not options.label.replace("-", "").isalnum():
        parser.error("label must contain only letters, numbers and hyphens")
    if (options.action in {"adopt", "reject"}) != bool(options.reservation_id):
        parser.error("only adopt and reject require --reservation-id")
    if options.text is not None and options.action != "execute":
        parser.error("only execute accepts --text")
    asyncio.run(run_stage(options))


if __name__ == "__main__":
    main()
