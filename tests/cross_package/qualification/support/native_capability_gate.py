"""Run one explicitly bounded native capability and Supervisor-choice gate."""

from __future__ import annotations

import argparse
import asyncio
from hashlib import sha256
import json
import os
from pathlib import Path

from trader_agents.contracts.domain import AgentRole
from trader_agents.model_runtime.profiles import development_model_profiles
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.model_runtime.programs import first_slice_programs
from trader_agents.observability.events import RecordingObservabilityEventSink
from tests.cross_package.qualification.support.component_model_campaign import _identity, _write_new
from tests.cross_package.qualification.support.model_budget import (
    qualification_budget, qualification_transport, validate_journal_budget,
)
from tests.cross_package.qualification.support.native_agenda_campaign import run_native_agenda_campaign
from tests.cross_package.qualification.support.native_tool_smoke import run_native_tool_smoke


async def run_gate(directory: Path, journal: Path, plan: Path, *, model_profile_id: str,
                   passed_smoke: Path | None = None) -> None:
    """Freeze provenance, run actual MCP then unchanged choices, and stop on failure."""
    if os.environ.get("TRADER_RUN_COMPONENT_MODEL_CAMPAIGN") != "1":
        raise ValueError("the explicit native qualification opt-in is required")
    root, identity = _identity()
    baseline = json.loads(plan.read_text())
    for name, digest in baseline["acceptance_inputs"].items():
        if sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError("an unchanged acceptance input differs from its frozen baseline")
    profile = development_model_profiles().get(model_profile_id)
    budget = qualification_budget(profile, "capability")
    journal = journal.resolve()
    validate_journal_budget(journal, budget)
    credential = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not credential:
        raise ValueError("the selected OpenRouter inference credential is not configured")
    path = directory / "capability-gate.json"
    if path.exists():
        raise ValueError("gate evidence already exists and must not be overwritten")
    directory.mkdir(parents=True, exist_ok=True)
    transport = qualification_transport(profile, "capability", journal)
    sink = RecordingObservabilityEventSink()
    report = {"status": "failed", "source_sha256": identity["source_sha256"],
        "dependency_lock_sha256": identity["dependency_lock_sha256"], "profile": profile.to_dict(),
        "programs": first_slice_programs(model_profile_id=profile.profile_id).public_manifest(),
        "acceptance_inputs": baseline["acceptance_inputs"], "budget_journal": str(journal), "model_budget": budget,
        "driver_sha256": sha256(Path(__file__).read_bytes()).hexdigest()}
    if passed_smoke is not None:
        previous = json.loads(passed_smoke.read_text())
        smoke = previous["tool_smoke"]
        methods = first_slice_programs(model_profile_id=profile.profile_id).for_role(AgentRole.QUANTITATIVE_METHODS)
        if (smoke["status"] != "passed" or not all(smoke["checks"].values())
                or previous["profile"] != profile.to_dict()
                or previous["dependency_lock_sha256"] != identity["dependency_lock_sha256"]
                or previous["acceptance_inputs"] != baseline["acceptance_inputs"]
                or ("profile_id" in budget and (previous.get("model_budget") != budget
                    or previous.get("budget_journal") != str(journal)))
                or smoke["program_digest"] != methods.program_digest):
            raise ValueError("the retained smoke does not qualify this profile, Methods program and acceptance baseline")
        report["tool_smoke"] = smoke
        report["retained_tool_smoke"] = {
            "evidence": str(passed_smoke), "evidence_sha256": sha256(passed_smoke.read_bytes()).hexdigest(),
            "source_sha256": previous["source_sha256"],
            "scope": "Earlier actual MCP proof; current run repeats only the affected Supervisor-choice prerequisite.",
        }
    try:
        async with open_chat_model(profile, environment={"TRADER_AGENTS_LLM_API_KEY": credential}, transport=transport) as model:
            if passed_smoke is None:
                report["tool_smoke"] = await run_native_tool_smoke(model, profile)
            if report["tool_smoke"]["status"] != "passed":
                raise RuntimeError("the actual native MCP capability gate failed")
            report["choices"] = await run_native_agenda_campaign(model=model, profile=profile, sink=sink)
            if not report["choices"]["passed"]:
                raise RuntimeError("the unchanged Supervisor-choice prerequisite failed")
        report["status"] = "passed"
        _write_new(directory / "choice-summary.json", {
            "verdict": "four_case_choice_prerequisite_passed", "source_sha256": identity["source_sha256"],
            "profile_id": profile.profile_id, "profile_digest": profile.profile_digest,
            "budget_journal": str(journal), "model_budget": budget, "driver_sha256": report["driver_sha256"],
            "cases": report["choices"]["cases"],
        })
    except BaseException as error:
        report["error_type"] = type(error).__name__
        raise
    finally:
        report["events"] = [event.to_dict() for event in sink.events]
        _write_new(path, report)
        print(json.dumps({"report": str(path), "status": report["status"]}), flush=True)


def main() -> None:
    """Require explicit evidence locations and original campaign accounting."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--budget-journal", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--model-profile-id", required=True)
    parser.add_argument("--passed-smoke", type=Path,
                        help="Retain an unaffected passed MCP smoke with its original source identity.")
    options = parser.parse_args()
    asyncio.run(run_gate(options.directory, options.budget_journal, options.plan,
                         model_profile_id=options.model_profile_id, passed_smoke=options.passed_smoke))


if __name__ == "__main__":
    main()
