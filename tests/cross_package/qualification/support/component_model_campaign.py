"""Inspect one real authoring conversation a bounded stage at a time.

This qualification driver uses the production PostgreSQL conversation host, MCP
transport and model adapter. It supplies synthetic human turns, never specialist
answers, definitions or source. Public results and call measurements are retained
after each stage; credentials and hidden model reasoning are excluded. Fresh
processes reopen the same owned development schema. This is development evidence,
not release acceptance or a claim about trading performance.
"""

from __future__ import annotations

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

import trader_agents
from trader_agents import StructuredModelRunner, development_model_profiles, first_slice_programs, profile_environment
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_agents.model_runtime.client import RuntimeConfiguredLlmClient
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.conversation_runtime import open_conversation_runtime
from trader_console_api.conversation_worker_entrypoint import provision
from trader_mcp.catalogue.policy import load_local_environment
from trader_research.foundation import json_payload_hash
from trader_research.governance import AgentBudget, PublicIntent, TurnCommand
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.development_postgres import development_settings

from tests.cross_package.qualification.support.source_identity import read_source_identity


OWNER = "human:component-model-qualification"
SCOPE = "component-model-qualification"
PROFILE = "openai-gpt61-sol-medium-json-v1"
IDEA = (
    "I want to author a reusable sector momentum signal for XLE, XLP and XLU. "
    "Use completed-session adjusted total-return indices, cross-sectional ranking "
    "into dimensionless signed scores and a 21-session research horizon. "
    "I have not decided the lookback; ask me about that before fixing the definition. "
    "This is rule authoring, not a request for historical data or a backtest. "
    "No code execution or adoption is authorized yet."
)
BUDGET = AgentBudget(max_model_calls=12, max_tool_calls=24, max_tokens=120_000,
                     max_duration_seconds=600, max_mutations=12, max_revisions=2,
                     concurrency_limit=1)


def _write_new(path: Path, payload: dict) -> None:
    with path.open("x", encoding="utf-8") as target:
        target.write(json.dumps(payload, indent=2) + "\n")


def _identity() -> tuple[Path, dict]:
    """Verify the exact source/lock record prepared by the tracked setup helper."""
    root = Path(trader_agents.__file__).resolve().parents[2]
    return root, read_source_identity(root)


class ObservedRunner(StructuredModelRunner):
    """Measure actual public actions without changing requests or model choices."""

    def __init__(self, profile, *, inference: bool):
        super().__init__(RuntimeConfiguredLlmClient(env={**os.environ, **profile_environment(profile)}))
        self.inference = inference
        self.calls: list[dict] = []

    async def invoke(self, **kwargs):
        """Retain bounded usage; a reopened terminal conversation must make no call."""
        observation = {"role": kwargs["program"].role.value,
                       "program_id": kwargs["program"].program_id,
                       "output_contract": kwargs["output_type"].__name__,
                       "output_schema_sha256": json_payload_hash(kwargs["output_type"].model_json_schema()),
                       "available_tools_sha256": json_payload_hash(kwargs["public_context"].get("available_tools", []))}
        observation["tool_observation_shapes"] = [
            {"call_id": item["call_id"], "tool_name": item["tool_name"], "ok": item["ok"],
             "summary_keys": sorted(item["summary"]),
             "definition_sha256": json_payload_hash(item["summary"]["definition"])
                 if isinstance(item["summary"].get("definition"), dict) else None}
            for item in kwargs["public_context"].get("observations", [])]
        self.calls.append(observation)
        if not self.inference:
            raise AssertionError("reopening must not invoke a model")
        before_usage = kwargs["ledger"].usage
        try:
            result = await super().invoke(**kwargs)
        except BaseException as exc:
            observation["error_type"] = type(exc).__name__
            if hasattr(exc, "validation_errors"):
                observation["validation_errors"] = exc.validation_errors
            after_usage = kwargs["ledger"].usage
            observation.update(
                physical_model_calls=after_usage.model_calls - before_usage.model_calls,
                input_tokens=after_usage.input_tokens - before_usage.input_tokens,
                output_tokens=after_usage.output_tokens - before_usage.output_tokens,
                duration_ms=after_usage.duration_ms - before_usage.duration_ms)
            raise
        observation.update(input_tokens=result.input_tokens, output_tokens=result.output_tokens,
                           duration_ms=result.duration_ms, schema_repairs=result.schema_repairs,
                           physical_model_calls=result.schema_repairs + 1,
                           action=getattr(result.output, "action", None))
        proposal = getattr(result.output, "tool_call", None)
        if proposal is not None:
            observation["tool_name"] = proposal.tool_name
        return result


def _settings(schema: str) -> ConsoleApiSettings:
    connection = development_settings()
    if connection is None:
        raise ValueError("select the owned disposable development Postgres manifest")
    if not schema.startswith("component_campaign_") or not schema.removeprefix("component_campaign_").isalnum():
        raise ValueError("invalid qualification schema identity")
    return ConsoleApiSettings.from_environment({
        "TRADER_CONSOLE_DATABASE_URL": make_conninfo(**connection, options=f"-c search_path={schema}"),
        "TRADER_CONSOLE_SCOPE_ID": SCOPE, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})


async def _setup(directory: Path, identity: dict, root: Path) -> None:
    if (directory / "campaign.json").exists():
        raise ValueError("campaign already exists; retain and reopen its exact records")
    profile = development_model_profiles().get(PROFILE)
    prerequisite = json.loads((Path(os.environ["TRADER_MODEL_CHOICE_EVIDENCE"]) / "choice-summary.json").read_text())
    if (prerequisite["verdict"] != "four_case_choice_prerequisite_passed"
            or prerequisite["source_sha256"] != identity["source_sha256"]
            or prerequisite["profile_id"] != PROFILE):
        raise ValueError("current source/profile lacks the reviewed Supervisor choice prerequisite")
    schema = "component_campaign_" + uuid4().hex
    settings = _settings(schema)
    with psycopg.connect(**development_settings(), autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    await provision(settings=settings, checkpoint_dsn=settings.database_url.get_secret_value())
    _write_new(directory / "campaign.json", {
        "schema": schema, "owner": OWNER, "scope": SCOPE, "source_sha256": identity["source_sha256"],
        "dependency_lock_sha256": identity["dependency_lock_sha256"],
        "driver_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "model_profile": profile.to_dict(),
        "program_manifest": first_slice_programs(model_profile_id=PROFILE).public_manifest(),
        "validator_sha256": component_validator_digest(), "budget": BUDGET.to_dict(),
        "oracle_file_sha256": sha256((root / "tests/trader_research/experiments/fixtures/component_reference_v1.json").read_bytes()).hexdigest(),
        "acceptance": "development only; each semantic stage requires human review; no automatic adoption",
    })


async def _stage(options, identity: dict, root: Path) -> None:
    directory = options.directory
    campaign = json.loads((directory / "campaign.json").read_text())
    profile = development_model_profiles().get(PROFILE)
    if (campaign["source_sha256"] != identity["source_sha256"]
            or campaign["model_profile"] != profile.to_dict()
            or campaign["driver_sha256"] != sha256(Path(__file__).read_bytes()).hexdigest()
            or campaign["program_manifest"] != first_slice_programs(model_profile_id=PROFILE).public_manifest()):
        raise ValueError("campaign inputs changed; declare a new campaign, preserving previous evidence")
    report_path = directory / f"{options.label}.json"
    if report_path.exists():
        raise ValueError("stage evidence already exists; never overwrite a prior outcome")
    inference = options.action not in {"reopen", "inspect"}
    if inference and os.environ.get("TRADER_RUN_COMPONENT_MODEL_CAMPAIGN") != "1":
        raise ValueError("explicit component model campaign opt-in required")
    settings = _settings(campaign["schema"])
    runner = ObservedRunner(profile, inference=inference)
    report = {"action": options.action, "model_calls": runner.calls, "status": "failed"}
    policy = AuthoringHostPolicy(model_profile_id=PROFILE, validator_sha256=component_validator_digest(),
                                 budget=BUDGET, python_quality_guide=(root / "docs/python_code_quality.md").read_text())
    try:
        async with open_conversation_runtime(settings=settings, requested_by=OWNER,
                environment=load_local_environment(root / "env.template"), policy=policy,
                checkpoint_dsn=settings.database_url.get_secret_value(), model_environment=os.environ,
                model_runner=runner) as worker:
            if options.action == "begin":
                if (directory / "conversation.json").exists():
                    raise ValueError("conversation already exists")
                state, _ = worker.conversations.start(TurnCommand(operation_key="momentum-idea",
                    expected_revision=0, intent=PublicIntent.PROPOSE, text=options.text or IDEA))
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
                if report["before"] != report["after"] or runner.calls:
                    raise AssertionError("terminal reopening changed retained state or attempted inference")
            report["status"] = "retained_for_semantic_review"
    except BaseException as exc:
        report["error_type"] = type(exc).__name__
        raise
    finally:
        _write_new(report_path, report)
        print(json.dumps({"report": str(report_path), "status": report["status"],
                          "model_calls": len(runner.calls)}), flush=True)


def main() -> None:
    """Set up, execute or reopen one explicit public stage; never auto-continue."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("setup", "begin", "answer", "inspect", "reopen"))
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--label", default="stage")
    parser.add_argument("--text")
    options = parser.parse_args()
    if not options.label.replace("-", "").isalnum():
        parser.error("label must contain only letters, numbers and hyphens")
    options.directory.mkdir(parents=True, exist_ok=True)
    root, identity = _identity()
    if options.action == "setup":
        asyncio.run(_setup(options.directory, identity, root))
    else:
        asyncio.run(_stage(options, identity, root))


if __name__ == "__main__":
    main()
