"""Behavioral contracts for the exact admitted local Agent model.

Subject: Coordinator specialist selection, ambiguity handling, and Data readiness judgment by the pinned model.
Level: Opt-in local-model contract.
Collaborators: Real native chat model calls, actual MCP, and controlled
    synthetic bars for the specialist judgment case.
Guarantees: The exact admitted model makes the minimum bounded decisions required by the current Agent slice.
Non-goals: General model quality, provider portability, full runtime execution, Postgres, and release acceptance.
"""

from __future__ import annotations

from dataclasses import replace
import os
from typing import Any

import anyio
import pytest

from tests.cross_package.qualification.support.native_agenda_campaign import (
    AgendaCase, agenda_scenario_session as _scenario_session, frozen_agenda_cases, run_native_agenda_campaign,
)
from trader_agents import (
    AgentRole,
    AgendaTaskProposal,
    SpecialistStatus,
    build_delegation,
    composite_data_scope_from_session,
    development_model_profiles,
    first_slice_programs,
)
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.observability.events import NoOpObservabilityEventSink
from trader_agents.contracts.inputs import scope_timestamps_equal
from trader_research.foundation import InMemoryResearchArtifactStore
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader_agents.application_runtime.support.agentic_fixture import seed_initial_market_data
from tests.trader_agents.contracts_state.support.agentic_scenarios import load_agentic_scenario_inputs
from tests.trader_agents.support.native_data import LOAD, SNAPSHOT, INVENTORY, QUALITY, data_agent


_RUN_LOCAL_MODEL_CONTRACTS_ENV = "TRADER_RUN_LOCAL_MODEL_CONTRACTS"
pytestmark = [
    pytest.mark.local_model,
    pytest.mark.skipif(
        os.environ.get(_RUN_LOCAL_MODEL_CONTRACTS_ENV) != "1",
        reason=f"set {_RUN_LOCAL_MODEL_CONTRACTS_ENV}=1",
    ),
]


def test_coordinator_model_selects_only_data_for_readiness_briefs() -> None:
    """Equivalent Data-only briefs select Data and omit Strategy."""
    report = anyio.run(_run_choice_cases, frozen_agenda_cases()[1:])
    assert report["passed"], report


def test_coordinator_model_interrupts_materially_ambiguous_brief() -> None:
    """A missing material strategy rule yields ambiguity without invented work."""
    report = anyio.run(_run_choice_cases, frozen_agenda_cases()[:1])
    assert report["passed"], report


def test_data_model_judges_complete_multi_asset_scope_ready(tmp_path) -> None:
    """The Data model gathers sufficient evidence without loading or narrowing."""
    programs = first_slice_programs()
    program = programs.for_role(AgentRole.DATA_RESEARCH)
    profile = development_model_profiles().get(program.model_profile_id)
    session = replace(
        _scenario_session("exact_reuse"),
        model_profile_id=profile.profile_id,
        agent_program_ids=tuple(programs.for_role(role).program_id for role in AgentRole),
        objective=(
            "Assess whether every item in the approved BTC/USD and ETH/USD "
            "hourly Data scope is ready for later research. Return only exact "
            "dataset-manifest and quality evidence."
        ),
        success_definition=(
            "Conclude only with canonical manifest and quality evidence for "
            "the complete approved Data scope."
        ),
    )
    scope = composite_data_scope_from_session(session)
    task = AgendaTaskProposal(
        task_id="assess-complete-data-scope",
        role=AgentRole.DATA_RESEARCH.value,
        scope_item_ids=[item.item_id for item in scope.items],
        question=(
            "Is every item in the approved multi-asset Data scope ready for "
            "the declared research use?"
        ),
        required_evidence=[
            "canonical dataset manifest",
            "canonical data quality report",
        ],
        expected_information_gain=(
            "Resolve complete-scope Data readiness from canonical evidence."
        ),
        mutation_requested=True,
    )
    delegation = build_delegation(
        session_id=session.session_id,
        branch_id="ready-data-model-contract",
        task=task,
        required_input_refs=[],
        permitted_side_effects=["read_only", "local_mutating"],
        reserved_model_calls=12,
        reserved_tool_calls=12,
        reserved_tokens=60_000, reserved_duration_ms=600_000, reserved_mutations=12, reserved_revisions=2,
        attempt=1,
    )
    calls = []
    events = DuckDBEventStore(str(tmp_path / "data-model.duckdb"))
    artifacts = InMemoryResearchArtifactStore()
    payload = {"session": session, "scope": scope, "delegation": delegation, "program": program, "profile": profile}

    async def exercise():
        async with open_chat_model(profile, environment=os.environ) as model:
            async with data_agent(events, artifacts, payload, [], calls, model=model) as (agent, _):
                return await agent.run(**payload)

    try:
        seed_initial_market_data(events, load_agentic_scenario_inputs()["exact_reuse"], [session])
        result = anyio.run(exercise)
    finally:
        events.close()

    assert result.status is SpecialistStatus.READY, (result.blockers, [name for name, _, _ in calls])
    records = artifacts.list_artifacts()
    assert {reference.uri for reference in result.evidence_refs} == {record.reference().uri for record in records}
    assert {ref.artifact_type for ref in result.evidence_refs} == {"dataset_manifest", "data_quality_report"}
    names = {name for name, _, _ in calls}
    assert {INVENTORY, QUALITY, SNAPSHOT} <= names
    assert LOAD not in names
    item, = scope.items
    for name, arguments, _ in calls:
        if name in {INVENTORY, QUALITY, SNAPSHOT}:
            assert set(arguments["symbols"]) == set(item.symbols)
            assert arguments["asset_class"] == item.asset_class and arguments["timeframe"] == item.timeframe
            assert scope_timestamps_equal(arguments["start"], item.start)
            assert scope_timestamps_equal(arguments["end"], item.end)


async def _run_choice_cases(cases: tuple[AgendaCase, ...]) -> dict[str, Any]:
    """Run the selected frozen cases on the actual local native provider."""
    program = first_slice_programs().for_role(AgentRole.RESEARCH_COORDINATOR)
    profile = development_model_profiles().get(program.model_profile_id)
    async with open_chat_model(profile, environment=os.environ) as model:
        return await run_native_agenda_campaign(
            model=model, profile=profile, sink=NoOpObservabilityEventSink(), cases=cases,
        )
