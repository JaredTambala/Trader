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

from trader_agents import development_model_profiles, first_slice_programs
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_console_api.conversation_runtime import _services, open_conversation_runtime
from trader_mcp.catalogue.policy import load_local_environment
from trader_research.foundation import ArtifactReference, json_payload_hash
from trader_research.governance import (
    AgentBudget, AuthoringBudget, ComponentDecisionCommand, ConversationContext, PublicIntent, TurnCommand,
)
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.component_model_campaign import (
    OWNER, PROFILE, ObservedRunner, _identity, _settings, _write_new,
)


BUDGET = AgentBudget(max_model_calls=40, max_tool_calls=48, max_tokens=300_000,
                     max_duration_seconds=600, max_mutations=24, max_revisions=2,
                     concurrency_limit=1)


def _reviewed_pins(directory: Path, review_path: Path) -> dict[str, ArtifactReference]:
    review = json.loads(review_path.read_text())
    if review.get("verdict") != "passed" or not review.get("evidence_file"):
        raise ValueError("an explicit passed semantic review naming its evidence file is required")
    evidence_path = directory / review["evidence_file"]
    if evidence_path.resolve().parent != directory.resolve():
        raise ValueError("semantic review must name evidence within this campaign")
    if sha256(evidence_path.read_bytes()).hexdigest() != review["evidence_sha256"]:
        raise ValueError("reviewed evidence changed")
    evidence = json.loads(evidence_path.read_text())
    pins = {}
    for record in evidence.get("canonical_artifacts", {}).values():
        reference = ArtifactReference(**record["reference"])
        if json_payload_hash(record["payload"]) != reference.metadata["payload_sha256"]:
            raise ValueError("reviewed artifact digest does not match")
        if reference.artifact_type in pins:
            raise ValueError("review contains competing versions; select exact evidence explicitly")
        pins[reference.artifact_type] = reference
    required = {"component_definition", "component_formal_report", "component_reference_cases"}
    if set(pins) != required:
        raise ValueError("review must contain one actual definition, formal report and case manifest")
    return pins


async def run_stage(options) -> None:
    """Execute one requested stage against exact reviewed meaning and current authority."""
    root, identity = _identity()
    directory = options.directory.resolve()
    campaign = json.loads((directory / "campaign.json").read_text())
    if (campaign["source_sha256"] != identity["source_sha256"]
            or campaign["program_manifest"] != first_slice_programs(model_profile_id=PROFILE).public_manifest()):
        raise ValueError("source/program pins differ from the Methods campaign")
    pins = _reviewed_pins(directory, options.review)
    definition = pins["component_definition"]
    working_id = definition.uri.rsplit("/", 1)[-1]
    conversation_id = json.loads((directory / "conversation.json").read_text())["conversation_id"]
    report_path = directory / f"{options.label}.json"
    if report_path.exists():
        raise ValueError("stage evidence already exists; do not overwrite outcomes")
    settings = _settings(campaign["schema"])
    report = {"action": options.action, "source_sha256": identity["source_sha256"],
              "driver_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
              "status": "failed", "scope": "synthetic human decisions; actual specialist and source checks",
              "budget": BUDGET.to_dict(), "coding_image": options.image}
    try:
        if options.action in {"accept", "authorize"}:
            with psycopg.connect(settings.database_url.get_secret_value(), autocommit=True,
                                 row_factory=dict_row) as connection:
                artifacts, human, _ = _services(connection, settings, OWNER, actor=OWNER)
                try:
                    current = human.read(working_id)
                    command = ComponentDecisionCommand(operation_key=options.label,
                        expected_revision=current.revision, definition_ref=definition,
                        action="accept_meaning" if options.action == "accept" else "authorize_work",
                        rationale="Explicit synthetic qualification operator decision after retained semantic review; no real-user adoption claimed",
                        formal_report_ref=pins["component_formal_report"] if options.action == "accept" else None,
                        budget=AuthoringBudget(max_attempts=3, max_wall_time_seconds=300)
                            if options.action == "authorize" else None)
                    receipt = human.decide(working_id, command)
                    report["receipt"] = receipt.model_dump(mode="json")
                    report["working"] = human.read(working_id).model_dump(mode="json")
                finally:
                    artifacts.close()
        else:
            if not options.image:
                raise ValueError("execution and reopening require the exact pinned coding image")
            inference = options.action == "execute"
            if inference and os.environ.get("TRADER_RUN_COMPONENT_MODEL_CAMPAIGN") != "1":
                raise ValueError("explicit model campaign opt-in required")
            profile = development_model_profiles().get(PROFILE)
            runner = ObservedRunner(profile, inference=inference)
            report["model_calls"] = runner.calls
            environment = replace(load_local_environment(root / "env.template"), allow_coding_workspace=True,
                coding_workspace_root=directory / "coding-workspaces", coding_repository_root=root,
                coding_repository_revision=identity["source_sha256"], coding_container_image=options.image)
            policy = AuthoringHostPolicy(model_profile_id=PROFILE, validator_sha256=component_validator_digest(),
                budget=BUDGET, python_quality_guide=(root / "docs/python_code_quality.md").read_text())
            async with open_conversation_runtime(settings=settings, requested_by=OWNER, environment=environment,
                    policy=policy, checkpoint_dsn=settings.database_url.get_secret_value(),
                    model_environment=os.environ, model_runner=runner) as worker:
                state = worker.conversations.read(conversation_id)
                report["before"] = state.model_dump(mode="json")
                report["working_before"] = worker.decisions.read(working_id).model_dump(mode="json")
                if inference:
                    worker.conversations.submit(conversation_id, TurnCommand(operation_key=options.label,
                        expected_revision=state.revision, intent=PublicIntent.EXECUTE,
                        text="Implement the exact reviewed component under my existing bounded work authorization. Use the real coding workspace and independent checks. Return the actual result for review; do not change its meaning, expected cases or adopt it.",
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
                if options.action == "reopen" and (runner.calls or report["before"] != report["after"]
                        or report["working_before"] != report["working_after"]):
                    raise AssertionError("terminal reopening changed state or invoked a model")
        report["status"] = "retained_for_review"
    except BaseException as exc:
        report["error_type"] = type(exc).__name__
        raise
    finally:
        _write_new(report_path, report)
        print(json.dumps({"report": str(report_path), "status": report["status"],
                          "model_calls": len(report.get("model_calls", []))}), flush=True)


def main() -> None:
    """Record an explicit human decision, execute authorized work, or verify reopening."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("accept", "authorize", "execute", "reopen"))
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--image")
    options = parser.parse_args()
    if not options.label.replace("-", "").isalnum():
        parser.error("label must contain only letters, numbers and hyphens")
    asyncio.run(run_stage(options))


if __name__ == "__main__":
    main()
