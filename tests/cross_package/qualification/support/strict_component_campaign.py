"""Prepare a single offline-qualified Console authoring attempt, then run it only by explicit command."""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import shutil
from uuid import uuid4

from dotenv import dotenv_values
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from trader_agents import development_model_profiles, first_slice_programs
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_agents.model_runtime.profiles import NEMOTRON_ULTRA_MODEL_PROFILE_ID
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.observability.events import RecordingObservabilityEventSink
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.conversation_runtime import _services, open_conversation_runtime
from trader_console_api.conversation_worker_entrypoint import provision
from trader_mcp.catalogue.policy import load_local_environment
from trader_research.foundation import json_payload_hash
from trader_research.governance import AgentBudget
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.accepted_momentum import accepted_momentum_turn
from tests.cross_package.qualification.support.campaign_control import (
    CampaignPlan, bind_authoring_grant, campaign_report, close_attempt_dispatch, declare_campaign, start_attempt,
)
from tests.cross_package.qualification.support.component_model_campaign import _identity, _write_new
from tests.cross_package.qualification.support.console_model_campaign import _retained_evidence
from tests.cross_package.qualification.support.development_postgres import MANIFEST_ENV, development_settings
from tests.cross_package.qualification.support.model_budget import qualification_budget, qualification_transport
from tests.trader_console_api.application.test_conversation_runtime_postgres import OWNER, SCOPE, _fresh_process_reopen


BUDGET = AgentBudget(12, 48, 150_000, 600, 24, 2, 1)
PROFILE = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
PROGRAMS = first_slice_programs(model_profile_id=PROFILE.profile_id)
ORACLE = Path("tests/trader_research/experiments/fixtures/component_reference_v1.json")
ARM = "supervised-first-candidate"


def _hash(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _inputs(paths) -> dict[str, str]:
    return {str(path.resolve()): _hash(path) for path in paths}


def _check_readiness(root, identity, evidence):
    proof = json.loads(evidence.read_text())
    if (proof["source_tree_sha256"] != identity["source_sha256"]
            or proof["dependency_lock_sha256"] != identity["dependency_lock_sha256"]
            or proof["programs"] != PROGRAMS.public_manifest() or proof["profile"] != PROFILE.to_dict()
            or proof["oracle_sha256"] != _hash(root / ORACLE) or proof["effective_host_budget"] != BUDGET.to_dict()
            or proof["driver_sha256"] != _hash(root / "tests/cross_package/qualification/test_offline_supervised_component.py")
            or proof["blocked_preparations"] or proof["externally_dispatched_model_calls"] != 0
            or not proof["requests"] or max(row["peak_tokens"] for row in proof["requests"]) > BUDGET.max_tokens
            or max(row["peak_calls"] for row in proof["requests"]) > BUDGET.max_model_calls
            or proof["checks"]["independent_report"]["status"] != "passed"
            or proof["fresh_process"]["model_calls"] or proof["fresh_process"]["sdk_connections"]):
        raise ValueError("the strict offline replay does not qualify these exact inputs")
    return proof["checks"]["isolated_check"]["metadata"]["container_image"]


def _settings(runtime: Path, schema: str):
    # Verify the actual owned server, including the per-run marker, before any database activity.
    settings = development_settings({MANIFEST_ENV: str(runtime)})
    dsn = make_conninfo(**settings, options=f"-c search_path={schema}")
    console = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": dsn,
        "TRADER_CONSOLE_SCOPE_ID": SCOPE, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
    return settings, dsn, console


async def prepare(directory: Path, runtime: Path, evidence: Path) -> None:
    """Pin the offline inputs and bind one accepted idea in a fresh guarded database schema."""
    root, identity = _identity()
    image = _check_readiness(root, identity, evidence)
    schema = "component_campaign_" + uuid4().hex
    settings, dsn, console = _settings(runtime, schema)
    directory.mkdir(parents=True, exist_ok=False)
    # Reference tools may inspect the public component interfaces. Keep qualification
    # fixtures, past candidates, oracle files and all credentials outside that root.
    reference_root = directory / "reference"
    reference_files = [root / "src/trader_research/coding/component_authoring.md",
        root / "src/trader_research/experiments/implementations/runtime.py",
        *(root / "src/trader").rglob("*.py"), *(root / "src/trader_standard").rglob("*.py")]
    for source in reference_files:
        target = reference_root / source.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    with psycopg.connect(**settings, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    await provision(settings=console, checkpoint_dsn=dsn)
    with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as connection:
        artifacts, human, conversations = _services(connection, console, OWNER, actor=OWNER)
        try:
            conversation, working, _, _ = accepted_momentum_turn(conversations, human, artifacts, owner=OWNER, scope=SCOPE)
            initial_work = human.read(working)
        finally:
            artifacts.close()
    inputs = _inputs([root / ORACLE, root / "uv.lock", root / "env.template", evidence, runtime,
        root / "verification-source-identity.json", *reference_files,
        *(reference_root / path.relative_to(root) for path in reference_files),
        *(root / "tests/cross_package/qualification/support").glob("*.py"),
        root / "tests/trader_console_api/application/test_conversation_runtime_postgres.py",
        root / "tests/trader_research/methodology/component_fixtures.py"])
    _write_new(directory / "manifest.json", {"schema": schema, "runtime": str(runtime), "readiness": str(evidence),
        "root": str(root), "inputs": inputs, "source_sha256": identity["source_sha256"],
        "conversation_id": conversation.conversation_id, "turn_id": conversation.turns[0].turn_id,
        "conversation_sha256": json_payload_hash(conversation.model_dump(mode="json")),
        "working_id": working, "working_sha256": json_payload_hash(initial_work.model_dump(mode="json")),
        "reference_files": sorted(str(path.relative_to(root)) for path in reference_files),
        "budget": BUDGET.to_dict(), "model": PROFILE.to_dict(), "programs": PROGRAMS.public_manifest(),
        "image": image, "oracle_sha256": _hash(root / ORACLE), "spend_usd": "0"})


async def run_once(directory: Path, credential_file: Path, authorization: str, *,
                   remove_aggregate_quotas: bool = False) -> None:
    """Execute the single separately authorised arm and preserve its first outcome, including failures."""
    root, identity = _identity()
    manifest_file = directory / "manifest.json"
    manifest = json.loads(manifest_file.read_text())
    image = _check_readiness(root, identity, Path(manifest["readiness"]))
    if (manifest["root"] != str(root) or manifest["source_sha256"] != identity["source_sha256"]
            or manifest["budget"] != BUDGET.to_dict() or manifest["model"] != PROFILE.to_dict()
            or manifest["programs"] != PROGRAMS.public_manifest() or manifest["image"] != image
            or manifest["inputs"] != _inputs(Path(path) for path in manifest["inputs"])
            or manifest["oracle_sha256"] != _hash(root / ORACLE)):
        raise ValueError("prepared campaign pin mismatch")
    reference_root = directory / "reference"
    if any(path.is_symlink() for path in reference_root.rglob("*")) or sorted(
            str(path.relative_to(reference_root)) for path in reference_root.rglob("*") if path.is_file()
    ) != manifest["reference_files"]:
        raise ValueError("the checked coding reference directory changed")
    _, dsn, console = _settings(Path(manifest["runtime"]), manifest["schema"])
    key = dotenv_values(credential_file).get("OPENROUTER_API_KEY")
    if not key:
        raise ValueError("no credential is configured for the pinned provider")
    limits = qualification_budget(PROFILE, "full_authoring", remove_call_quota=remove_aggregate_quotas)
    if Decimal(limits["max_cost_usd"]) != 0 or Decimal(limits["input_rate"]) != 0 or Decimal(limits["output_rate"]) != 0:
        raise ValueError("the first proof requires the exact zero-cost route")
    # Production grants and checkpoints carry positive integer counters. Use the
    # largest interoperable counters for the 600-second observation, while the
    # actual HTTP journal explicitly records no aggregate quota in this mode.
    host_budget = (replace(BUDGET, max_model_calls=2**31 - 1, max_tokens=2**53 - 1)
                   if remove_aggregate_quotas else BUDGET)
    call_quota = None if remove_aggregate_quotas else BUDGET.max_model_calls
    token_quota = None if remove_aggregate_quotas else BUDGET.max_tokens
    executed_support = Path(__file__).resolve().parent
    executed_inputs = _inputs(executed_support / name for name in
        ("strict_component_campaign.py", "campaign_control.py", "model_budget.py"))
    plan = CampaignPlan(deliverable="First model-authored 63-session component and checked Supervisor return",
        inputs={**manifest["inputs"], str(manifest_file): _hash(manifest_file), **executed_inputs},
        oracle_sha256=manifest["oracle_sha256"], authorization=authorization,
        rationale=("TRD-758 single observed attempt with no aggregate model-call or token quota"
                   if remove_aggregate_quotas else "TRD-758 first candidate on the strict offline grant"),
        permitted_repairs="No candidate repair; one protected structural final review correction",
        attempts=(ARM,), max_calls=call_quota, attempt_max_calls=call_quota,
        max_tokens=token_quota, attempt_max_tokens=token_quota,
        max_seconds=600, attempt_max_seconds=600, max_cost_usd=Decimal(0), attempt_max_cost_usd=Decimal(0),
        max_repairs=0, repeated_failure_limit=1)
    journal = directory / "budget.jsonl"
    # An interrupted arm is an outcome. A new process cannot silently start it again.
    with journal.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps({"kind": "limits", **limits}) + "\n")
    declare_campaign(journal, plan)
    start_attempt(journal, ARM)
    transport = qualification_transport(PROFILE, "full_authoring", journal, remove_call_quota=remove_aggregate_quotas)
    policy = AuthoringHostPolicy(model_profile_id=PROFILE.profile_id, validator_sha256=component_validator_digest(),
        budget=host_budget, python_quality_guide=(root / "src/trader_research/coding/component_authoring.md").read_text())
    env = replace(load_local_environment(root / "env.template"), allow_coding_workspace=True,
        coding_workspace_root=directory / "workspaces", coding_repository_root=directory / "reference",
        coding_repository_revision=identity["source_sha256"], coding_container_image=image)
    sink = RecordingObservabilityEventSink()
    report = {"status": "inconclusive", "attempt": ARM}
    try:
        async with open_chat_model(PROFILE, environment={"TRADER_AGENTS_LLM_API_KEY": key}, transport=transport) as model:
            async with open_conversation_runtime(settings=console, requested_by=OWNER, environment=env,
                    policy=policy, checkpoint_dsn=dsn, model_environment={}, model=model) as worker:
                worker.event_emitter.sink = sink
                current = worker.conversations.read(manifest["conversation_id"])
                working = worker.decisions.read(manifest["working_id"])
                if (json_payload_hash(current.model_dump(mode="json")) != manifest["conversation_sha256"]
                        or json_payload_hash(working.model_dump(mode="json")) != manifest["working_sha256"]):
                    raise ValueError("the accepted turn or its original work grant changed")
                bind_authoring_grant(journal, working.model_dump(mode="json"))
                try:
                    async with asyncio.timeout(BUDGET.max_duration_seconds):
                        await worker.run_turn(current.conversation_id, manifest["turn_id"])
                finally:
                    after = worker.conversations.read(current.conversation_id)
                    report["conversation"] = after.model_dump(mode="json")
                    report["working"], report["artifacts"] = _retained_evidence(worker, after)
                    if after.attempts:
                        report["checkpoint"] = await worker._checkpoint(after.attempts[-1].session_id)
                if after.active_attempt_id is None and after.attempts:
                    before = _hash(journal)
                    reopened = await asyncio.to_thread(_fresh_process_reopen, dsn, policy, after.conversation_id)
                    if (reopened["model_calls"] or reopened["sdk_connections"] or before != _hash(journal)
                            or reopened["conversation_sha256"] != json_payload_hash(after.model_dump(mode="json"))
                            or reopened["decision_receipt_uri"] != report["checkpoint"]["decision_receipt_ref"]["uri"]
                            or _retained_evidence(worker, after) != (report["working"], report["artifacts"])
                            or await worker._checkpoint(after.attempts[-1].session_id) != report["checkpoint"]):
                        raise ValueError("terminal reopen changed retained evidence or invoked the model")
                    report["reopened"] = reopened
                admissions = [item["payload"]["status"] for item in report["artifacts"].values()
                              if item["reference"]["artifact_type"] == "implementation_validation_report"]
                if admissions == ["passed"] and report.get("reopened"):
                    report["status"] = "independently_checked_awaiting_supervisor_review"
                elif admissions:
                    report["status"] = "independent_check_did_not_qualify"
                else:
                    report["status"] = "inconclusive_without_independent_admission"
    except BaseException as error:
        report["failure_type"] = type(error).__name__
        raise
    finally:
        close_attempt_dispatch(journal, ARM)
        report["events"] = [event.to_dict() for event in sink.events]
        report["accounting"] = campaign_report(journal)
        _write_new(directory / "outcome.json", report)


def main() -> None:
    """Prepare offline or explicitly execute one bounded, source-pinned qualification."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    prepare_cmd = commands.add_parser("prepare")
    prepare_cmd.add_argument("--runtime", type=Path, required=True)
    prepare_cmd.add_argument("--strict-report", type=Path, required=True)
    run = commands.add_parser("run-once")
    run.add_argument("--authorization", required=True)
    run.add_argument("--remove-aggregate-quotas", action="store_true",
                     help="Meter the single free attempt without an aggregate model-call or token quota.")
    run.add_argument("--credential-file", required=True, type=Path)
    for command in (prepare_cmd, run):
        command.add_argument("--directory", type=Path, required=True)
    options = parser.parse_args()
    if options.action == "prepare":
        asyncio.run(prepare(options.directory.resolve(), options.runtime.resolve(), options.strict_report.resolve()))
    else:
        asyncio.run(run_once(options.directory.resolve(), options.credential_file.resolve(), options.authorization,
                             remove_aggregate_quotas=options.remove_aggregate_quotas))


if __name__ == "__main__":
    main()
