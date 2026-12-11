"""Inspect one real authoring conversation a bounded stage at a time.

This qualification driver uses the production PostgreSQL conversation host, MCP
transport and model adapter. It supplies synthetic human turns, never specialist
answers, definitions or source. Public results and call measurements are retained
after each stage; credentials and hidden model reasoning are excluded. Fresh
processes reopen the same owned development schema. This is development evidence,
not release acceptance or a claim about trading performance.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
import argparse
import asyncio
from hashlib import sha256
import json
import os
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

import trader_agents
from trader_agents import development_model_profiles, first_slice_programs
from trader_agents.contracts.domain import AgentRole
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.observability.console import CompositeObservabilityEventSink
from trader_agents.observability.events import RecordingObservabilityEventSink
from tests.cross_package.qualification.support.model_budget import (
    qualification_budget, qualification_transport, validate_journal_budget,
)
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.conversation_runtime import _services, open_conversation_runtime
from trader_console_api.conversation_worker_entrypoint import provision
from trader_mcp.catalogue.policy import load_local_environment
from trader_research.foundation import ArtifactReference, json_payload_hash
from trader_research.governance import AgentBudget, ConversationContext, DispatchStatus, PublicIntent, TurnCommand
from trader_research.infrastructure import validate_component_conversation_context
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.development_postgres import development_settings

from tests.cross_package.qualification.support.source_identity import read_source_identity


OWNER = "human:component-model-qualification"
SCOPE = "component-model-qualification"
IDEA = (
    "I want to author a reusable sector momentum signal for XLE, XLP and XLU. "
    "Use completed-session adjusted total-return indices, cross-sectional ranking "
    "into dimensionless signed scores and a 21-session research horizon. "
    "I have not decided the lookback; ask me about that before fixing the definition. "
    "This is rule authoring, not a request for historical data or a backtest. "
    "No code execution or adoption is authorized yet."
)
# Preserve the twelve-call limit while funding each call's pinned context window.
BUDGET = AgentBudget(max_model_calls=12, max_tool_calls=24, max_tokens=393_216,
                     max_duration_seconds=600, max_mutations=12, max_revisions=2,
                     concurrency_limit=1)


def _write_new(path: Path, payload: dict) -> None:
    with path.open("x", encoding="utf-8") as target:
        target.write(json.dumps(payload, indent=2) + "\n")


def _identity() -> tuple[Path, dict]:
    """Verify the exact source/lock record prepared by the tracked setup helper."""
    root = Path(trader_agents.__file__).resolve().parents[2]
    return root, read_source_identity(root)


def _campaign_pins(identity: dict, model_profile_id: str) -> dict:
    return {
        "source_sha256": identity["source_sha256"],
        "dependency_lock_sha256": identity["dependency_lock_sha256"],
        "model_profile": development_model_profiles().get(model_profile_id).to_dict(),
        "program_manifest": first_slice_programs(model_profile_id=model_profile_id).public_manifest(),
        "validator_sha256": component_validator_digest(),
        "oracle_file_sha256": sha256((Path(identity["source_root"])
            / "tests/trader_research/experiments/fixtures/component_reference_v1.json").read_bytes()).hexdigest(),
    }


def _driver_pins(directory: Path | None = None) -> dict:
    files = ("component_model_campaign.py", "component_engineering_campaign.py", "console_model_campaign.py",
             "native_capability_gate.py", "model_budget.py", "native_agenda_campaign.py", "native_tool_smoke.py",
             "campaign_control.py")
    root = Path(__file__).parent if directory is None else directory
    return {name: sha256((root / name).read_bytes()).hexdigest() for name in files}


def _load_campaign(directory: Path, identity: dict) -> dict:
    campaign = json.loads((directory / "campaign.json").read_text())
    profile = development_model_profiles().get(campaign["model_profile"]["profile_id"])
    if any(campaign.get(key) != value for key, value in _campaign_pins(identity, profile.profile_id).items()):
        raise ValueError("campaign source, lock, profile, programme, validator or oracle changed")
    stage = "full_authoring" if campaign.get("full_authoring") else "methods"
    budget = qualification_budget(profile, stage)
    if "profile_id" in budget:
        if campaign.get("model_budget") != budget or campaign.get("drivers") != _driver_pins():
            raise ValueError("campaign budget or exact qualification drivers changed")
        prerequisite = campaign["choice_prerequisite"]
        if sha256(Path(prerequisite["evidence"]).read_bytes()).hexdigest() != prerequisite["evidence_sha256"]:
            raise ValueError("campaign choice prerequisite evidence changed")
        validate_journal_budget(Path(campaign["budget_journal"]), budget, require_existing=True)
    return campaign


def load_full_authoring_campaign(directory: Path, identity: dict, journal: Path,
                                 image: str | None = None) -> dict:
    """Resolve one full authoring campaign before using its schema, image or journal."""
    campaign = _load_campaign(directory, identity)
    if (campaign.get("full_authoring") is not True
            or campaign["budget_journal"] != str(journal.resolve())
            or not campaign.get("coding_image")
            or (image is not None and campaign["coding_image"] != image)):
        raise ValueError("full campaign requires its original physical journal and coding image")
    for link_name, path_key, hash_key in (
        ("parent_campaign", "path", "sha256"), ("methods_prerequisite", "review_path", "review_sha256"),
        ("reviewed_source_continuation", "review_path", "review_sha256"),
        ("reviewed_source_continuation", "evidence_path", "evidence_sha256"),
    ):
        link = campaign.get(link_name)
        if link is not None and sha256(Path(link[path_key]).read_bytes()).hexdigest() != link[hash_key]:
            raise ValueError("linked campaign provenance changed")
    return campaign


def _reviewed_evidence(directory: Path, review_path: Path) -> tuple[dict, dict]:
    review = json.loads(review_path.read_text())
    if review.get("verdict") != "passed" or not review.get("evidence_file"):
        raise ValueError("an explicit passed semantic review naming its evidence file is required")
    evidence_path = directory / review["evidence_file"]
    if evidence_path.resolve().parent != directory.resolve():
        raise ValueError("semantic review must name evidence within the reviewed campaign")
    evidence_bytes = evidence_path.read_bytes()
    if sha256(evidence_bytes).hexdigest() != review.get("evidence_sha256"):
        raise ValueError("reviewed evidence changed")
    return review, json.loads(evidence_bytes)


def _reviewed_pins(directory: Path, review_path: Path) -> dict[str, ArtifactReference]:
    review, evidence = _reviewed_evidence(directory, review_path)
    records = evidence.get("canonical_artifacts", {})
    if "definition_uri" in review:
        definition_uri = review["definition_uri"]
    else:
        definitions = [uri for uri, record in records.items()
                       if record["reference"]["artifact_type"] == "component_definition"]
        if len(definitions) != 1:
            raise ValueError("semantic review must name the exact definition_uri among competing definitions")
        definition_uri = definitions[0]
    try:
        definition = records[definition_uri]
        reports = [record for record in records.values()
                   if record["reference"]["artifact_type"] == "component_formal_report"
                   and record["payload"]["valid"] is True
                   and record["payload"]["definition"]["uri"] == definition_uri
                   and record["payload"]["definition"]["metadata"]["payload_sha256"]
                       == definition["reference"]["metadata"]["payload_sha256"]]
        if len(reports) != 1:
            raise ValueError("semantic review must include one passed formal report for the exact definition")
        case_pin = reports[0]["payload"]["reference_cases"]
        cases = records[case_pin["uri"]]
    except KeyError as error:
        raise ValueError("review lacks the exact definition, report or independent case manifest") from error
    pins = {}
    for kind, record in zip(("component_definition", "component_formal_report", "component_reference_cases"),
                            (definition, reports[0], cases), strict=True):
        reference = ArtifactReference(**record["reference"])
        if reference.artifact_type != kind or json_payload_hash(record["payload"]) != reference.metadata["payload_sha256"]:
            raise ValueError("reviewed artifact does not match its exact type and digest")
        pins[kind] = reference
    if pins["component_reference_cases"].metadata["payload_sha256"] != case_pin["metadata"]["payload_sha256"]:
        raise ValueError("formal report and reviewed independent cases differ")
    if (pins["component_definition"].uri != definition_uri
            or pins["component_reference_cases"].uri != case_pin["uri"]
            or cases["payload"].get("definition_digest") != pins["component_definition"].metadata["payload_sha256"]
            or cases["payload"].get("validator_sha256") != reports[0]["payload"].get("validator_sha256")):
        raise ValueError("reviewed evidence does not belong to one exact definition and validator")
    return pins


def _methods_program(manifest: dict) -> dict:
    program, = (entry for entry in manifest["programs"] if entry["role"] == AgentRole.QUANTITATIVE_METHODS.value)
    return program


def _reviewed_source_parent(
    parent_dir: Path, artifact_review: Path, continuation_review: Path, current: dict,
) -> tuple[dict, dict]:
    """Verify a reviewed canonical Methods handoff without loading its old runtime state."""
    parent_file = parent_dir / "campaign.json"
    parent_bytes = parent_file.read_bytes()
    parent = json.loads(parent_bytes)
    review_bytes = continuation_review.read_bytes()
    continuation = json.loads(review_bytes)
    artifact_review_bytes = artifact_review.read_bytes()
    review, evidence = _reviewed_evidence(parent_dir, artifact_review)
    expected = {
        "verdict": "canonical_methods_artifacts_unchanged",
        "original_source_sha256": parent["source_sha256"],
        "current_source_sha256": current["source_sha256"],
        "parent_campaign_sha256": sha256(parent_bytes).hexdigest(),
        "artifact_review_sha256": sha256(artifact_review_bytes).hexdigest(),
        "evidence_sha256": review["evidence_sha256"],
    }
    if (any(continuation.get(key) != value for key, value in expected.items())
            or not isinstance(continuation.get("original_source_root"), str) or not continuation["original_source_root"]
            or not isinstance(continuation.get("rationale"), str) or not continuation["rationale"].strip()):
        raise ValueError("source continuation review does not bind the exact sources and Methods evidence")
    original_root = Path(continuation["original_source_root"]).resolve()
    original = read_source_identity(original_root)
    original_drivers = original_root / "tests/cross_package/qualification/support"
    # Historical evidence is checked against its own frozen file inventory, not
    # today's inventory. This does not execute an old runtime or rewrite its pins.
    original_driver_pins = {name: sha256((original_drivers / name).read_bytes()).hexdigest()
        for name in parent["drivers"] if Path(name).name == name}
    if (original["source_sha256"] != parent["source_sha256"]
            or original["dependency_lock_sha256"] != parent["dependency_lock_sha256"]
            or original_driver_pins != parent["drivers"]
            or parent["drivers"]["component_model_campaign.py"] != parent["driver_sha256"]):
        raise ValueError("the original source and driver pins must still match their frozen bundle")
    policy_keys = ("dependency_lock_sha256", "model_profile", "model_budget", "budget_journal",
                   "validator_sha256", "oracle_file_sha256", "budget", "owner", "scope")
    if (any(parent.get(key) != current[key] for key in policy_keys)
            or _methods_program(parent["program_manifest"]) != _methods_program(current["program_manifest"])):
        raise ValueError("source continuation changes the original Methods programme or qualification policy")
    if (evidence.get("source_sha256") != parent["source_sha256"]
            or evidence.get("driver_sha256") != parent["driver_sha256"]
            or evidence.get("model_profile") != parent["model_profile"]
            or evidence.get("model_budget") != parent["model_budget"]
            or review.get("source_sha256") != parent["source_sha256"]
            or review.get("profile_id") != parent["model_profile"]["profile_id"]):
        raise ValueError("reviewed Methods report differs from its original campaign pins")

    pins = _reviewed_pins(parent_dir, artifact_review)
    conversation = json.loads((parent_dir / "conversation.json").read_text())
    _verify_live_methods_handoff(parent["schema"], conversation["conversation_id"], evidence["after"], pins)
    return parent, {
        **expected, "review_path": str(continuation_review.resolve()), "review_sha256": sha256(review_bytes).hexdigest(),
        "evidence_path": str((parent_dir / review["evidence_file"]).resolve()),
        "original_source_root": str(original_root),
        "artifacts": {kind: pin.to_dict() for kind, pin in pins.items()},
    }


def _verify_live_methods_handoff(
    schema: str, conversation_id: str, recorded: dict, pins: dict[str, ArtifactReference],
) -> None:
    from tests.cross_package.qualification.support.component_engineering_campaign import _working_id

    if recorded.get("conversation_id") != conversation_id or recorded.get("active_attempt_id") is not None:
        raise ValueError("reviewed Methods conversation must be the exact settled original")
    settings = _settings(schema)
    definition = pins["component_definition"]
    with psycopg.connect(settings.database_url.get_secret_value(), autocommit=True, row_factory=dict_row) as connection:
        artifacts, decisions, conversations = _services(connection, settings, OWNER, actor="qualification_host")
        try:
            state = conversations.read(conversation_id)
            original_turns = recorded["turns"]
            if (not original_turns or [turn.model_dump(mode="json") for turn in state.turns[:len(original_turns)]] != original_turns
                    or state.active_attempt_id is not None
                    or any(item.status in {DispatchStatus.READY, DispatchStatus.QUEUED} for item in state.dispatches)):
                raise ValueError("the settled original conversation changed or has pending work")
            validate_component_conversation_context(
                artifacts, ConversationContext(selected_ref=definition, evidence_refs=tuple(pins.values())),
                requested_by=OWNER, scope_id=SCOPE,
            )
            working = decisions.read(_working_id(decisions, definition))
            if (working.definition_ref != definition
                    or any(item.status in {"reserved", "ambiguous"} for item in working.attempts)):
                raise ValueError("the reviewed working definition changed or has uncertain source effects")
        finally:
            artifacts.close()


def _begin_context(options, campaign: dict, identity: dict) -> ConversationContext:
    paths = [*options.ingredient_review]
    if options.predecessor_review is not None:
        paths.append(options.predecessor_review)
    references = []
    selected = None
    for path in paths:
        source = _load_campaign(path.resolve().parent, identity)
        if (not campaign.get("full_authoring") or source["schema"] != campaign["schema"]
                or source["model_profile"] != campaign["model_profile"]):
            raise ValueError("ingredients and predecessor must come from the same full authoring schema and profile")
        if ("profile_id" in campaign.get("model_budget", {}) and source["budget_journal"] != campaign["budget_journal"]):
            raise ValueError("linked stronger-model evidence must share the original physical journal")
        pins = _reviewed_pins(path.resolve().parent, path)
        if path == options.predecessor_review:
            selected = pins["component_definition"]
        for pin in pins.values():
            if pin not in references:
                references.append(pin)
    return ConversationContext(selected_ref=selected, evidence_refs=tuple(references))


@asynccontextmanager
async def open_campaign_model(profile, *, journal: Path, inference: bool, full_authoring: bool = False):
    """Use the native provider with a durable stage cap and no fallback."""
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise ValueError("the selected OpenRouter inference credential is not configured")
    stage = "full_authoring" if full_authoring else "methods"
    validate_journal_budget(journal, qualification_budget(profile, stage))
    transport = qualification_transport(profile, stage, journal, inference=inference)
    sink = RecordingObservabilityEventSink()
    async with open_chat_model(profile, environment={"TRADER_AGENTS_LLM_API_KEY": key}, transport=transport) as model:
        yield model, sink


def _settings(schema: str) -> ConsoleApiSettings:
    connection = development_settings()
    if connection is None:
        raise ValueError("select the owned disposable development Postgres manifest")
    if not schema.startswith("component_campaign_") or not schema.removeprefix("component_campaign_").isalnum():
        raise ValueError("invalid qualification schema identity")
    return ConsoleApiSettings.from_environment({
        "TRADER_CONSOLE_DATABASE_URL": make_conninfo(**connection, options=f"-c search_path={schema}"),
        "TRADER_CONSOLE_SCOPE_ID": SCOPE, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})


async def _setup(directory: Path, identity: dict, journal: Path,
                 prerequisite_review: Path | None = None, *, model_profile_id: str, full_authoring: bool = False,
                 image: str | None = None, share_schema_with: Path | None = None,
                 resume_reviewed_methods: Path | None = None,
                 reviewed_source_continuation: Path | None = None) -> None:
    if (directory / "campaign.json").exists():
        raise ValueError("campaign already exists; retain and reopen its exact records")
    if full_authoring and (not image or "@sha256:" not in image
            or len(image.rsplit("@sha256:", 1)[1]) != 64
            or any(char not in "0123456789abcdef" for char in image.rsplit("@sha256:", 1)[1])):
        raise ValueError("full authoring requires an immutable digest-pinned coding image")
    if not full_authoring and any(value is not None for value in (image, share_schema_with, resume_reviewed_methods)):
        raise ValueError("coding image and linked campaign options require full authoring")
    if share_schema_with is not None and resume_reviewed_methods is not None:
        raise ValueError("choose one schema source")
    if reviewed_source_continuation is not None and not (full_authoring and resume_reviewed_methods):
        raise ValueError("reviewed source continuation requires a full campaign and a reviewed Methods proposal")
    profile = development_model_profiles().get(model_profile_id)
    budget = qualification_budget(profile, "full_authoring" if full_authoring else "methods")
    shared_journal = "profile_id" in budget
    validate_journal_budget(journal, budget, require_existing=shared_journal)
    prerequisite_path = Path(os.environ["TRADER_MODEL_CHOICE_EVIDENCE"]) / "choice-summary.json"
    prerequisite = json.loads(prerequisite_path.read_text())
    if (prerequisite["verdict"] != "four_case_choice_prerequisite_passed"
            or prerequisite["profile_id"] != profile.profile_id):
        raise ValueError("current source/profile lacks the reviewed Supervisor choice prerequisite")
    if shared_journal and (prerequisite.get("profile_digest") != profile.profile_digest
            or prerequisite.get("budget_journal") != str(journal.resolve())
            or prerequisite.get("model_budget") != budget
            or prerequisite.get("driver_sha256") != _driver_pins()["native_capability_gate.py"]):
        raise ValueError("choice prerequisite must share this exact model, gate driver and physical journal")
    qualification = {"evidence": str(prerequisite_path.resolve()),
        "evidence_sha256": sha256(prerequisite_path.read_bytes()).hexdigest(),
        "source_sha256": prerequisite["source_sha256"]}
    if prerequisite["source_sha256"] != identity["source_sha256"]:
        if prerequisite_review is None:
            raise ValueError("changed source requires an explicit review of the unaffected choice prerequisite")
        review = json.loads(prerequisite_review.read_text())
        if (review.get("verdict") != "unaffected_choice_prerequisite"
                or review.get("original_source_sha256") != prerequisite["source_sha256"]
                or review.get("current_source_sha256") != identity["source_sha256"]
                or review.get("prerequisite_sha256") != qualification["evidence_sha256"]
                or not review.get("changed_files") or not review.get("rationale")):
            raise ValueError("prerequisite review does not bind this exact source and original evidence")
        qualification["review"] = {"path": str(prerequisite_review.resolve()),
                                  "sha256": sha256(prerequisite_review.read_bytes()).hexdigest()}
    payload = {
        **_campaign_pins(identity, profile.profile_id),
        "budget_journal": str(journal.resolve()),
        "choice_prerequisite": qualification,
        "owner": OWNER, "scope": SCOPE,
        "driver_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "budget": BUDGET.to_dict(),
        "model_budget": budget,
        "drivers": _driver_pins(),
        "acceptance": "development only; each semantic stage requires human review; no automatic adoption",
    }
    if full_authoring:
        payload.update(full_authoring=True, coding_image=image)
    if share_schema_with is not None:
        parent_dir = share_schema_with.resolve()
        parent = load_full_authoring_campaign(parent_dir, identity, journal, image)
        if parent["model_profile"] != profile.to_dict():
            raise ValueError("linked full campaign uses a different model profile")
        payload["schema"] = parent["schema"]
    elif resume_reviewed_methods is not None:
        parent_dir = resume_reviewed_methods.resolve().parent
        if reviewed_source_continuation is None:
            parent = _load_campaign(parent_dir, identity)
            _reviewed_pins(parent_dir, resume_reviewed_methods)
        else:
            parent, continuation = _reviewed_source_parent(
                parent_dir, resume_reviewed_methods, reviewed_source_continuation, payload,
            )
            payload["reviewed_source_continuation"] = continuation
        if parent.get("full_authoring") or parent["model_profile"] != profile.to_dict():
            raise ValueError("a reviewed independent Methods prerequisite for this exact profile is required")
        same_journal = parent["budget_journal"] == str(journal.resolve())
        if same_journal != shared_journal:
            raise ValueError("the Methods prerequisite does not use the expected original journal")
        conversation = json.loads((parent_dir / "conversation.json").read_text())
        _, evidence = _reviewed_evidence(parent_dir, resume_reviewed_methods)
        if evidence.get("after", {}).get("conversation_id") != conversation["conversation_id"]:
            raise ValueError("Methods prerequisite review belongs to a different conversation")
        payload["schema"] = parent["schema"]
        payload["methods_prerequisite"] = {
            "review_path": str(resume_reviewed_methods.resolve()),
            "review_sha256": sha256(resume_reviewed_methods.read_bytes()).hexdigest(),
            "conversation_id": conversation["conversation_id"],
        }
        _write_new(directory / "conversation.json", conversation)
    else:
        parent_dir = None
        schema = "component_campaign_" + uuid4().hex
        settings = _settings(schema)
        with psycopg.connect(**development_settings(), autocommit=True) as connection:
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        await provision(settings=settings, checkpoint_dsn=settings.database_url.get_secret_value())
        payload["schema"] = schema
    if parent_dir is not None:
        parent_path = parent_dir / "campaign.json"
        payload["parent_campaign"] = {
            "path": str(parent_path), "sha256": sha256(parent_path.read_bytes()).hexdigest(),
        }
    _write_new(directory / "campaign.json", payload)


async def _stage(options, identity: dict, root: Path) -> None:
    directory = options.directory
    campaign = _load_campaign(directory, identity)
    profile = development_model_profiles().get(campaign["model_profile"]["profile_id"])
    if (campaign["budget_journal"] != str(options.budget_journal.resolve())
            or campaign["driver_sha256"] != sha256(Path(__file__).read_bytes()).hexdigest()):
        raise ValueError("campaign inputs changed; declare a new campaign, preserving previous evidence")
    full_authoring = campaign.get("full_authoring") is True
    if full_authoring:
        load_full_authoring_campaign(directory, identity, options.budget_journal)
    if options.action != "setup" and any((options.full_authoring, options.image,
            options.share_schema_with, options.resume_reviewed_methods, options.prerequisite_review,
            options.model_profile_id, options.reviewed_source_continuation)):
        raise ValueError("campaign admission options belong to setup")
    if options.action != "begin" and (options.ingredient_review or options.predecessor_review is not None):
        raise ValueError("ingredient and predecessor selection is captured when the conversation begins")
    report_path = directory / f"{options.label}.json"
    if report_path.exists():
        raise ValueError("stage evidence already exists; never overwrite a prior outcome")
    inference = options.action not in {"reopen", "inspect"}
    if inference and os.environ.get("TRADER_RUN_COMPONENT_MODEL_CAMPAIGN") != "1":
        raise ValueError("explicit component model campaign opt-in required")
    settings = _settings(campaign["schema"])
    report = {"action": options.action, "status": "failed", "source_sha256": identity["source_sha256"],
              "driver_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
              "model_profile": profile.to_dict(), "model_budget": qualification_budget(
                  profile, "full_authoring" if full_authoring else "methods")}
    journal_before = options.budget_journal.read_bytes() if options.budget_journal.exists() else b""
    sink = RecordingObservabilityEventSink()
    policy = AuthoringHostPolicy(model_profile_id=profile.profile_id, validator_sha256=component_validator_digest(),
                                 budget=BUDGET, python_quality_guide=(root / "src/trader_research/coding/component_authoring.md").read_text())
    try:
        async with open_campaign_model(profile, journal=options.budget_journal, inference=inference,
                full_authoring=full_authoring) as (model, sink), \
                open_conversation_runtime(settings=settings, requested_by=OWNER,
                    environment=load_local_environment(root / "env.template"), policy=policy,
                    checkpoint_dsn=settings.database_url.get_secret_value(), model_environment={}, model=model) as worker:
            worker.event_emitter.sink = CompositeObservabilityEventSink((worker.event_emitter.sink, sink))
            if options.action == "begin":
                if (directory / "conversation.json").exists():
                    raise ValueError("conversation already exists")
                context = _begin_context(options, campaign, identity)
                state, _ = worker.conversations.start(TurnCommand(
                    operation_key=options.label if full_authoring else "momentum-idea",
                    expected_revision=0, intent=PublicIntent.PROPOSE, text=options.text or IDEA, context=context))
                _write_new(directory / "conversation.json", {"conversation_id": state.conversation_id})
            else:
                identity = json.loads((directory / "conversation.json").read_text())["conversation_id"]
                state = worker.conversations.read(identity)
            report["before"] = state.model_dump(mode="json")
            if options.action == "answer":
                questions = [turn for turn in state.turns if turn.question is not None
                             and turn.role == "quant_methods_agent"]
                if not questions or options.text is None:
                    raise ValueError("answer requires an actual Methods question and explicit human text")
                worker.conversations.submit(state.conversation_id, TurnCommand(
                    operation_key=options.label, expected_revision=state.revision,
                    intent=PublicIntent.ANSWER, text=options.text, context=state.context,
                    question=questions[-1].question))
            try:
                if options.action != "inspect":
                    await worker.run_pending(state.conversation_id)
            finally:
                retained = worker.conversations.read(state.conversation_id)
                report["after"] = retained.model_dump(mode="json")
                artifacts = {}
                for turn in retained.turns:
                    for reference in turn.context.evidence_refs:
                        payload = worker.decisions.artifacts.load_artifact(
                            reference.artifact_type, reference.uri.rsplit("/", 1)[-1])
                        if json_payload_hash(payload) != reference.metadata["payload_sha256"]:
                            raise AssertionError("retained artifact no longer matches its complete content pin")
                        artifacts[reference.uri] = {"reference": reference.to_dict(), "payload": payload}
                report["canonical_artifacts"] = artifacts
            if options.action == "reopen":
                journal_after = options.budget_journal.read_bytes() if options.budget_journal.exists() else b""
                if report["before"] != report["after"] or sink.events or journal_before != journal_after:
                    raise AssertionError("terminal reopening changed retained state or attempted inference")
            report["status"] = "retained_for_semantic_review"
    except BaseException as exc:
        report["error_type"] = type(exc).__name__
        raise
    finally:
        report["events"] = [event.to_dict() for event in sink.events]
        _write_new(report_path, report)
        print(json.dumps({"report": str(report_path), "status": report["status"],
                          "events": len(sink.events)}), flush=True)


def main() -> None:
    """Set up, execute or reopen one explicit public stage; never auto-continue."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("setup", "begin", "answer", "inspect", "reopen"))
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--label", default="stage")
    parser.add_argument("--text")
    parser.add_argument("--budget-journal", type=Path, required=True)
    parser.add_argument("--prerequisite-review", type=Path)
    parser.add_argument("--model-profile-id", help="explicit approved profile, required at setup")
    parser.add_argument("--full-authoring", action="store_true", help="declare complete component authoring")
    parser.add_argument("--image", help="immutable coding image for full authoring setup")
    parser.add_argument("--share-schema-with", type=Path, help="existing full campaign directory for a new component")
    parser.add_argument("--resume-reviewed-methods", type=Path, help="passed independent Methods prerequisite review")
    parser.add_argument("--reviewed-source-continuation", type=Path,
                        help="explicit review of unchanged Methods artifacts across exact source identities")
    parser.add_argument("--ingredient-review", type=Path, action="append", default=[])
    parser.add_argument("--predecessor-review", type=Path)
    options = parser.parse_args()
    if not options.label.replace("-", "").isalnum():
        parser.error("label must contain only letters, numbers and hyphens")
    if options.action == "setup" and not options.model_profile_id:
        parser.error("--model-profile-id is required at setup")
    if options.action != "setup" and options.model_profile_id is not None:
        parser.error("--model-profile-id belongs to setup")
    options.directory.mkdir(parents=True, exist_ok=True)
    root, identity = _identity()
    if options.action == "setup":
        if options.ingredient_review or options.predecessor_review is not None:
            parser.error("ingredient and predecessor selection belongs to begin")
        asyncio.run(_setup(options.directory, identity, options.budget_journal, options.prerequisite_review,
            model_profile_id=options.model_profile_id, full_authoring=options.full_authoring,
            image=options.image, share_schema_with=options.share_schema_with,
            resume_reviewed_methods=options.resume_reviewed_methods,
            reviewed_source_continuation=options.reviewed_source_continuation))
    else:
        asyncio.run(_stage(options, identity, root))


if __name__ == "__main__":
    main()
