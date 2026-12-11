"""One matched direct/supervised authoring diagnostic using real native graphs.

Both arms use actual MCP services, Docker workspace checks and protected managed
admission. In-memory stores isolate the arms; this is not durability or Console
qualification. No candidate code or model response is supplied by the driver.
"""

from __future__ import annotations

import argparse
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import shutil
from time import perf_counter

from dotenv import dotenv_values
from langgraph.checkpoint.memory import InMemorySaver

from trader_agents import AgentRole, build_delegation, first_slice_programs, first_slice_tool_catalogue
from trader_agents.application.authoring_binding import BoundAuthoringExecution
from trader_agents.application.conversation import ConversationAuthoringWorker
from trader_agents.application.ownership import hold_execution_writer
from trader_agents.contracts.authoring import AuthoringDelegationChoice, AuthoringHostPolicy, EngineeringAuthoringTask
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.model_runtime.profiles import development_model_profiles
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.events import RecordingObservabilityEventSink
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.runtime.authoring_transport import open_authoring_session
from trader_mcp.runtime.composition import build_authoring_service_provider
from trader_research.coding import CodingWorkspacePolicy, CodingWorkspaceService, DockerContainerRunner
from trader_research.foundation import stable_research_id
from trader_research.governance import (
    AgentBudget, AuthoringBudget, ComponentDecisionCommand, ConversationContext, ConversationService, PublicIntent, TurnCommand,
)
from trader_research.infrastructure.conversations import InMemoryConversationStore, validate_component_conversation_context
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.campaign_control import (
    CampaignPlan, bind_authoring_grant, declare_campaign, start_attempt,
)
from tests.cross_package.qualification.support.model_budget import qualification_budget, qualification_transport
from tests.cross_package.qualification.support.source_identity import source_inventory
from tests.trader_research.experiments.support.component_authoring import OWNER, SCOPE, _setup, bar_context


ROOT = Path(__file__).resolve().parents[4]
BUDGET = AgentBudget(24, 48, 768_000, 600, 24, 2, 1)
BRIEF = (
    "Implement the exact accepted 63-completed-session momentum signal for XLE, XLP and XLU. "
    "It uses 64 adjusted total-return index observations, average cross-sectional ranks mapped to signed "
    "dimensionless scores, no skipped recent sessions, and a separate 21-session research horizon. "
    "Read its exact definition, formal report and independent reference cases. Preserve invalid versus "
    "unavailable inputs, information timing, complete output and partial-tie behavior. Use the supported "
    "pure-component interface and actual coding workspace to author and independently submit one implementation. "
    "Return the actual checked result for review. Do not alter meaning, change the oracle, repair a rejected "
    "candidate, acquire market data, run a backtest or adopt the implementation."
)


CLOSE_CHANGE_BRIEF = (
    "Implement the accepted two-session change in closing price as a Trader Signal. "
    "Evaluate the latest completed close minus the preceding completed close. "
    "Use the reviewed examples and short-history rule. Return the checked implementation for human review."
)


def _write(path: Path, value: dict) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)


def prepare(directory: Path, *, image: str, model_profile: str, authorization: str) -> None:
    """Freeze shared inputs and both bounded arms without contacting a provider."""
    directory.mkdir(parents=True, exist_ok=False)
    repository = directory / "repository"
    repository.mkdir()
    for name in ("src", "docs", "tests"):
        shutil.copytree(ROOT / name, repository / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("pyproject.toml", "uv.lock", "README.md"):
        shutil.copy2(ROOT / name, repository / name)
    profile = development_model_profiles().get(model_profile)
    calibration = ROOT / "artifacts/m1/framework-cutover/paired-preflight-calibration-02"
    summary = json.loads((calibration / "summary.json").read_text())
    if not summary["passed"] or summary["numerically_detected_faults"] != 2:
        raise ValueError("the protected verifier calibration must pass first")
    manifest = {"profile": profile.to_dict(), "budget": BUDGET.to_dict(), "brief": BRIEF,
        "image": image, "repository": str(repository.resolve()), "source": source_inventory(ROOT),
        "programs": first_slice_programs(model_profile_id=profile.profile_id).public_manifest(),
        "dependency_lock_sha256": sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "drivers": {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "tests/cross_package/qualification/support").glob("*.py")},
        "calibration": {str(path.resolve()): sha256(path.read_bytes()).hexdigest() for path in calibration.glob("*.json")}}
    _write(directory / "manifest.json", manifest)
    limits = qualification_budget(profile, "full_authoring")
    journal = directory / "budget.jsonl"
    journal.write_text(json.dumps({"kind": "limits", **limits}) + "\n")
    oracle = ROOT / "tests/trader_research/experiments/fixtures/component_reference_v1.json"
    inputs = {str(path.resolve()): sha256(path.read_bytes()).hexdigest()
              for path in (directory / "manifest.json", oracle, calibration / "summary.json")}
    declare_campaign(journal, CampaignPlan(deliverable="Matched 63-session momentum authoring comparison",
        inputs=inputs, oracle_sha256=inputs[str(oracle)], authorization=authorization,
        rationale="One paired diagnostic after runtime readiness and independent verifier calibration",
        permitted_repairs="None; preserve the first candidate's independently checked outcome",
        attempts=("direct", "supervised"), max_calls=48, max_cost_usd=min(Decimal("1.50"), Decimal(limits["max_cost_usd"])),
        max_tokens=1_536_000, max_seconds=1800, max_repairs=0, repeated_failure_limit=2,
        attempt_max_calls=24, attempt_max_cost_usd=min(Decimal("0.75"), Decimal(limits["max_cost_usd"]) / 2),
        attempt_max_tokens=768_000, attempt_max_seconds=600))


def compose_close_change(directory: Path, arm: str, model, manifest: dict):
    """Exercise current authoring with a reviewed OHLCV definition for both arms."""
    return compose(directory, arm, model, manifest, canonical=bar_context(with_grant=False), brief=CLOSE_CHANGE_BRIEF)


def compose(directory: Path, arm: str, model, manifest: dict, *, canonical, brief: str):
    """Create identical accepted meaning, real services and human authority in isolation."""
    human = canonical["human"]
    for operation, action in (("meaning", "accept_meaning"), ("work", "authorize_work")):
        state = human.read(canonical["working_id"])
        human.decide(state.working_id, ComponentDecisionCommand(operation_key=operation, action=action,
            expected_revision=state.revision, definition_ref=canonical["definition"],
            rationale="Explicit synthetic qualification operator instruction; no real adoption",
            formal_report_ref=canonical["formal"] if action == "accept_meaning" else None,
            budget=AuthoringBudget(max_attempts=1, max_wall_time_seconds=300) if action == "authorize_work" else None))
    store = InMemoryConversationStore()
    service = ConversationService(store, requested_by=OWNER, scope_id=SCOPE,
        validate_context=lambda value: validate_component_conversation_context(canonical["artifacts"], value,
            requested_by=OWNER, scope_id=SCOPE))
    repository = Path(manifest["repository"])
    coding_policy = CodingWorkspacePolicy(workspace_root=directory / arm / "workspaces",
        repository_root=repository, repository_revision=sha256(json.dumps(manifest["source"], sort_keys=True).encode()).hexdigest(),
        container_image=manifest["image"])
    coding = CodingWorkspaceService(coding_policy, runner=DockerContainerRunner(coding_policy.container_image))
    provider = build_authoring_service_provider(artifact_store_provider=lambda: canonical["artifacts"],
        component_decision_store=canonical["executor"].store, conversation_store=store,
        coding_workspace_service_provider=lambda: coding)
    calls = []

    @asynccontextmanager
    async def open_mcp(trusted, invocation):
        environment = replace(load_local_environment(ROOT / "env.template"), allow_coding_workspace=True,
            coding_workspace_root=coding_policy.workspace_root, coding_repository_root=coding_policy.repository_root,
            coding_repository_revision=coding_policy.repository_revision, coding_container_image=coding_policy.container_image)
        async with open_authoring_session(environment=environment,
            context_provider=lambda: trusted, service_provider=provider,
            artifact_store_provider=lambda: canonical["artifacts"]) as sdk:
            original = sdk.call_tool

            async def observe(name, arguments=None, **kwargs):
                result = await original(name, arguments, **kwargs)
                value = result.structuredContent or {}
                calls.append({"role": trusted.role, "tool": name, "ok": value.get("ok"), "errors": value.get("errors", [])})
                return result

            sdk.call_tool = observe
            role = AgentRole.STRATEGY_ENGINEERING if trusted.role == "strategy_engineering_agent" else AgentRole(trusted.role)
            yield McpSessionBinding(sdk, role, 120)

    profile = development_model_profiles().get(manifest["profile"]["profile_id"])
    events = RecordingObservabilityEventSink()
    worker = ConversationAuthoringWorker(conversations=service, decisions=canonical["executor"], checkpointer=InMemorySaver(),
        model=model, tool_catalogue=first_slice_tool_catalogue(), model_profiles=development_model_profiles(),
        programs=first_slice_programs(model_profile_id=profile.profile_id), open_mcp=open_mcp,
        policy=AuthoringHostPolicy(model_profile_id=profile.profile_id, budget=BUDGET,
            validator_sha256=component_validator_digest(),
            python_quality_guide=(repository / "src/trader_research/coding/component_authoring.md").read_text()),
        event_emitter=AgentEventEmitter(sink=events))
    authority = human.read(canonical["working_id"]).receipts[-1]
    context = ConversationContext(selected_ref=canonical["definition"], evidence_refs=(
        authority.pins.definition_ref, authority.pins.formal_report_ref, authority.pins.case_set_ref))
    conversation, _ = service.start(TurnCommand(operation_key="implement", expected_revision=0,
        intent=PublicIntent.PROPOSE, text=brief, context=context))
    return worker, canonical, conversation, calls, events


async def run_direct(worker, conversation, *, task_id="implement-accepted-signal"):
    """Invoke the existing Engineering graph through the normal bound authority adapter."""
    turn = conversation.turns[-1]
    writer = stable_research_id("conversation_writer", {"conversation_id": conversation.conversation_id, "turn_id": turn.turn_id})
    attempt = worker.conversations.reserve_attempt(conversation.conversation_id, turn_id=turn.turn_id,
        writer_id=writer, expected_revision=conversation.revision)
    invocation = worker._invocation(worker.conversations.read(conversation.conversation_id), turn, attempt.attempt_id, writer)
    session = worker._session(invocation)
    binding = BoundAuthoringExecution(invocation, worker.conversations, worker.decisions, worker)
    task = EngineeringAuthoringTask(task_id=task_id, role="strategy_engineering", work_kind="construct",
        required_evidence=["implementation_version", "implementation_validation_report"],
        expected_information_gain="Whether this accepted rule has a conforming reusable implementation")
    choice = AuthoringDelegationChoice(task=task)
    delegation = build_delegation(session_id=session.session_id, branch_id="direct-engineering", task=choice.agenda_task(),
        required_input_refs=list(binding.initial_evidence), permitted_side_effects=["read_only", "local_mutating"],
        reserved_model_calls=BUDGET.max_model_calls, reserved_tool_calls=min(24, BUDGET.max_tool_calls),
        reserved_tokens=BUDGET.max_tokens, reserved_duration_ms=BUDGET.max_duration_seconds * 1000,
        reserved_mutations=BUDGET.max_mutations, reserved_revisions=BUDGET.max_revisions, attempt=1)
    async with hold_execution_writer(worker.checkpointer, session.session_id):
        returned = await binding.run_specialist(session=session, choice=choice, delegation=delegation,
            remaining=BUDGET, checkpointer=worker.checkpointer)
    return returned.model_dump(mode="json")


async def run_arm(directory: Path, arm: str) -> None:
    """Run one predeclared arm once and retain its outcome for independent review."""
    manifest = json.loads((directory / "manifest.json").read_text())
    profile = development_model_profiles().get(manifest["profile"]["profile_id"])
    if (manifest["source"] != source_inventory(ROOT) or manifest["source"] != source_inventory(Path(manifest["repository"]))
            or manifest["profile"] != profile.to_dict()):
        raise ValueError("the paired source or profile changed")
    for name, digest in {**manifest["drivers"], **manifest["calibration"], "uv.lock": manifest["dependency_lock_sha256"]}.items():
        if sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError("a frozen paired input changed: " + name)
    credential_name = "OPENROUTER_API_KEY" if profile.provider == "openrouter" else "TRADER_AGENTS_LLM_API_KEY"
    key = dotenv_values(ROOT / ".env").get(credential_name)
    if not key:
        raise ValueError("the configured credential is missing: " + credential_name)
    output = directory / arm
    output.mkdir(exist_ok=False)
    journal = directory / "budget.jsonl"
    start_attempt(journal, arm)
    transport = qualification_transport(profile, "full_authoring", journal,
                                        request_directory=output / "model-inputs")
    report = {"arm": arm, "status": "retained_for_review", "profile": profile.to_dict(), "budget": BUDGET.to_dict()}
    started = perf_counter()
    async with open_chat_model(profile, environment={"TRADER_AGENTS_LLM_API_KEY": key}, transport=transport) as model:
        worker, canonical, conversation, calls, events = compose(
            directory, arm, model, manifest, canonical=_setup("momentum", authorize=False), brief=manifest["brief"])
        bind_authoring_grant(journal, canonical["human"].read(canonical["working_id"]).model_dump(mode="json"))
        try:
            async with asyncio.timeout(600):
                outcome = (await run_direct(worker, conversation, task_id="implement-momentum") if arm == "direct" else
                           (await worker.run_pending(conversation.conversation_id)).model_dump(mode="json"))
            report["outcome"] = outcome
        except Exception as error:
            report.update(status="inconclusive", failure_type=type(error).__name__, failure=str(error)[:1000])
        finally:
            state = canonical["human"].read(canonical["working_id"])
            report.update(working=state.model_dump(mode="json"), calls=calls, events=[event.to_dict() for event in events.events],
                elapsed_seconds=perf_counter() - started, definition=canonical["brief"].data["definition"],
                reference_cases=canonical["brief"].data["reference_cases"], artifacts={})
            for attempt in state.attempts:
                for pin in (attempt.implementation_ref, attempt.report_ref):
                    if pin is not None:
                        report["artifacts"][pin.uri] = canonical["artifacts"].load_artifact(pin.artifact_type, pin.uri.rsplit("/", 1)[-1])
            _write(output / "result.json", report)


def main() -> None:
    """Prepare or execute only an explicitly selected diagnostic arm."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "direct", "supervised"))
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--image")
    parser.add_argument("--model-profile")
    parser.add_argument("--authorization")
    options = parser.parse_args()
    directory = options.directory.resolve()
    if options.action == "prepare":
        if not all((options.image, options.model_profile, options.authorization)):
            parser.error("prepare requires the exact coding image, model profile and authorization")
        prepare(directory, image=options.image, model_profile=options.model_profile, authorization=options.authorization)
    else:
        asyncio.run(run_arm(directory, options.action))


if __name__ == "__main__":
    main()
