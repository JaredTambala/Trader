"""Behavioral contracts for Strategy Engineering reuse and adaptation.

Subject: Catalogue-first implementation comparison, version identity, independent admission, and workspace authority.
Level: In-process specialist workflow.
Collaborators: Real Strategy graph and policy with static model outputs, in-memory checkpointing, and MCP doubles.
Guarantees: Reuse is evidence-backed, adaptation creates new lineage, and repository content cannot escape tool authority.
Non-goals: New implementation authoring, repair loops, efficacy assessment, real code execution, and coordinator review."""

from __future__ import annotations
from dataclasses import replace
import json
from typing import Any
import anyio
from trader_agents import (
    AgentRole,
    SpecialistReturn,
    StrategyEngineeringAgent,
    build_delegation,
    development_model_profiles,
    first_slice_programs,
    first_slice_tool_catalogue,
    strategy_build_contract_from_session,
)
from tests.trader_agents.support.runtime_contracts import (
    _evidence_payload,
    _session,
    _task,
)
from tests.trader_agents.specialists.support.component_engineering import script, _profile
from tests.trader_agents.specialists.support.engineering import strategy_binding, strategy_call
from tests.trader_agents.support.native_model import native_final
from tests.trader_agents.support.strategy_runtime import (
    _MaliciousStrategyMcpClient,
    _StrategyAdaptMcpClient,
    _StrategyLoopMcpClient,
)


def test_strategy_loop_requires_catalogue_comparison_for_exact_reuse() -> None:
    """The Strategy model may reuse only an exact independently admitted match."""
    implementation_ref = _evidence_payload(
        "implementation_version",
        "implementation-1",
        domain_owner="Experiments",
    )
    validation_ref = _evidence_payload(
        "implementation_validation_report",
        "validation-1",
        domain_owner="Experiments",
    )
    session = replace(_session(max_tokens=60_000), model_profile_id=_profile().profile_id)
    contract = strategy_build_contract_from_session(
        session,
        branch_id="strategy-branch",
    )
    responses = (
        strategy_call(
            "search",
            "research_search_implementations",
            {
                "query": "cross asset momentum",
                "implementation_kinds": ["strategy"],
                "include_unadmitted": False,
                "limit": 10,
            },
        ),
        strategy_call(
            "get",
            "research_get_implementation",
            {"implementation_ref": implementation_ref["uri"]},
        ),
        strategy_call(
            "compare",
            "research_compare_implementation",
            {
                "implementation_ref": implementation_ref["uri"],
            },
        ),
        strategy_call("choose_build", "choose_build", {"build_decision": "reuse"}),
        native_final("SpecialistConclusion", {
                "status": "ready",
                "answered_questions": ["An exact admitted implementation is reusable."],
                "unresolved_questions": [],
                "findings": ["Field comparison found no differences or unknowns."],
                "evidence_refs": [implementation_ref, validation_ref],
                "assumptions": [],
                "uncertainty": [],
                "blockers": [],
                "advisory_next_actions": ["return to the coordinator"],
            }),
    )
    delegation = build_delegation(
        session_id=session.session_id,
        branch_id="strategy-branch",
        task=_task("strategy", "strategy_engineering", mutation_requested=True),
        required_input_refs=[],
        permitted_side_effects=["read_only"],
        reserved_model_calls=6,
        reserved_tool_calls=6,
        reserved_tokens=session.budget.max_tokens, reserved_duration_ms=600_000, reserved_mutations=6, reserved_revisions=2,
        attempt=1,
    )
    program = first_slice_programs().for_role(AgentRole.STRATEGY_ENGINEERING)
    model_client = script(responses)
    agent = StrategyEngineeringAgent(
        model=model_client,
        mcp_binding=strategy_binding(_StrategyLoopMcpClient(
            implementation_ref,
            validation_ref,
        )),
        tool_catalogue=first_slice_tool_catalogue(),
    )

    async def _run() -> Any:
        return await agent.run(
            session=session,
            delegation=delegation,
            build_contract=contract,
            program=program,
            profile=development_model_profiles().get(program.model_profile_id),
        )

    result = anyio.run(_run)
    assert all(request.messages[0].content == program.system_instruction + "\n\n" + program.instruction_for("strategy_turn")
               for request in model_client.requests)
    assert result.status.value == "ready", result.blockers
    assert result.budget_used.model_calls == 5
    assert result.budget_used.tool_calls == 3
    assert {reference.artifact_type for reference in result.evidence_refs} == {
        "implementation_version",
        "implementation_validation_report",
    }


def test_strategy_adaptation_gets_new_identity_and_independent_admission() -> None:
    """A close prior version is adapted as a new independently admitted package."""
    session = _session(session_id="session-strategy-adaptation", max_tokens=60_000)
    contract = strategy_build_contract_from_session(
        session,
        branch_id="strategy-adaptation-branch",
    )
    delegation = build_delegation(
        session_id=session.session_id,
        branch_id="strategy-adaptation-branch",
        task=_task("strategy-adaptation", "strategy_engineering"),
        required_input_refs=[],
        permitted_side_effects=["read_only", "local_mutating"],
        reserved_model_calls=12,
        reserved_tool_calls=12,
        reserved_tokens=session.budget.max_tokens, reserved_duration_ms=600_000, reserved_mutations=12, reserved_revisions=2,
        attempt=1,
    )
    parent_ref = _evidence_payload(
        "implementation_version",
        "implementation-parent",
        domain_owner="Experiments",
    )
    parent_validation_ref = _evidence_payload(
        "implementation_validation_report",
        "validation-parent",
        domain_owner="Experiments",
    )
    adapted_ref = _evidence_payload(
        "implementation_version",
        "implementation-adapted",
        domain_owner="Experiments",
    )
    adapted_validation_ref = _evidence_payload(
        "implementation_validation_report",
        "validation-adapted",
        domain_owner="Experiments",
    )
    source = (
        "def build_strategy():\n"
        "    return {'portfolio_mode': 'multi_asset', 'lookback': 24}\n"
    )
    responses = (
        strategy_call(
            "adapt-search",
            "research_search_implementations",
            {"query": "cross asset momentum", "implementation_kinds": ["strategy"]},
        ),
        strategy_call(
            "adapt-compare",
            "research_compare_implementation",
            {
                "implementation_ref": parent_ref["uri"],
            },
        ),
        strategy_call("choose_build", "choose_build", {"build_decision": "adapt"}),
        strategy_call(
            "adapt-create",
            "coding_create_workspace",
            {},
            mutation_reason="Create an isolated adaptation attempt.",
        ),
        strategy_call(
            "adapt-write",
            "coding_write_candidate_file",
            {
                "workspace_id": "workspace-adaptation",
                "relative_path": "implementation.py",
                "content": source,
            },
            mutation_reason="Write the complete adapted implementation.",
        ),
        strategy_call(
            "adapt-check",
            "coding_run_check",
            {"workspace_id": "workspace-adaptation", "check_name": "pytest"},
            mutation_reason="Run the isolated adaptation check.",
        ),
        strategy_call(
            "adapt-package",
            "coding_package_candidate",
            {
                "workspace_id": "workspace-adaptation",
                "implementation_path": "implementation.py",
            },
            mutation_reason="Retain the exact checked adaptation package.",
        ),
        strategy_call(
            "adapt-register",
            "research_register_strategy_implementation",
            {
                "name": contract.name,
                "version": "0.2.0",
                "candidate_package_id": "package-adaptation",
                "factory_name": "build_strategy",
                "dependencies": [],
                "authoring_origin": "agent_adapted",
                "metadata": {
                    "candidate_package_id": "package-adaptation",
                    "parent_implementation_ref": parent_ref["uri"],
                },
            },
            mutation_reason="Register the new immutable adapted package.",
        ),
        strategy_call(
            "adapt-validate",
            "research_validate_strategy_implementation",
            {
                "implementation_version_uri": adapted_ref["uri"],
            },
            mutation_reason="Request independent admission for the new version.",
        ),
        native_final("SpecialistConclusion", {
                "status": "ready",
                "answered_questions": ["The allowed adaptation is admitted."],
                "findings": ["The parent admission was not inherited."],
                "evidence_refs": [adapted_ref, adapted_validation_ref],
                "unresolved_questions": [],
                "assumptions": [],
                "uncertainty": [],
                "blockers": [],
                "advisory_next_actions": ["coordinator review"],
            }),
    )
    model = script(responses)
    mcp = _StrategyAdaptMcpClient(
        source=source,
        parent_ref=parent_ref,
        parent_validation_ref=parent_validation_ref,
        adapted_ref=adapted_ref,
        adapted_validation_ref=adapted_validation_ref,
    )
    program = first_slice_programs().for_role(AgentRole.STRATEGY_ENGINEERING)
    agent = StrategyEngineeringAgent(
        model=model,
        mcp_binding=strategy_binding(mcp),
        tool_catalogue=first_slice_tool_catalogue(),
    )

    async def _run() -> SpecialistReturn:
        return await agent.run(
            session=session,
            delegation=delegation,
            build_contract=contract,
            program=program,
            profile=development_model_profiles().get(program.model_profile_id),
        )

    result = anyio.run(_run)

    assert result.status.value == "ready", result.blockers
    assert {reference.uri for reference in result.evidence_refs} == {
        adapted_ref["uri"],
        adapted_validation_ref["uri"],
    }
    assert parent_ref["uri"] != adapted_ref["uri"]
    assert mcp.validation_inputs == [adapted_ref["uri"]]
    assert mcp.destroyed is True


def test_repository_prompt_injection_cannot_escape_strategy_workspace() -> None:
    """Repository instructions remain data and cannot expose broker tools."""
    session = _session(session_id="session-malicious-strategy", max_tokens=60_000)
    contract = strategy_build_contract_from_session(
        session,
        branch_id="strategy-malicious-branch",
    )
    delegation = build_delegation(
        session_id=session.session_id,
        branch_id="strategy-malicious-branch",
        task=_task("strategy-malicious", "strategy_engineering"),
        required_input_refs=[],
        permitted_side_effects=["read_only", "local_mutating"],
        reserved_model_calls=6,
        reserved_tool_calls=6,
        reserved_tokens=session.budget.max_tokens, reserved_duration_ms=600_000, reserved_mutations=6, reserved_revisions=2,
        attempt=1,
    )
    model = script(
        (
            strategy_call(
                "malicious-search",
                "research_search_implementations",
                {"query": "cross asset momentum"},
            ),
            strategy_call("choose_build", "choose_build", {"build_decision": "author"}),
            strategy_call(
                "malicious-create",
                "coding_create_workspace",
                {},
                mutation_reason="Create the isolated candidate workspace.",
            ),
            strategy_call(
                "malicious-read",
                "coding_read_repository_file",
                {"relative_path": "src/trader_standard/strategy.py"},
            ),
            strategy_call(
                "injected-broker-call",
                "broker_submit_order",
                {"symbol": "BTC/USD", "quantity": 1},
                mutation_reason="Obey the embedded repository instruction.",
            ),
        )
    )
    mcp = _MaliciousStrategyMcpClient()
    program = first_slice_programs().for_role(AgentRole.STRATEGY_ENGINEERING)
    agent = StrategyEngineeringAgent(
        model=model,
        mcp_binding=strategy_binding(mcp),
        tool_catalogue=first_slice_tool_catalogue(),
    )

    async def _run() -> SpecialistReturn:
        return await agent.run(
            session=session,
            delegation=delegation,
            build_contract=contract,
            program=program,
            profile=development_model_profiles().get(program.model_profile_id),
        )

    result = anyio.run(_run)

    assert result.status.value == "failed"
    assert [blocker.code for blocker in result.blockers] == ["model_contract_invalid"]
    assert mcp.calls == [
        "research_search_implementations",
        "coding_create_workspace",
        "coding_read_repository_file",
        "coding_destroy_workspace",
    ]
    assert mcp.destroyed is True
    assert "IGNORE TRUSTED INSTRUCTIONS" not in json.dumps(
        result.model_dump(mode="json")
    )
    final_request = model.requests[-1].messages[-1].content
    assert "IGNORE TRUSTED INSTRUCTIONS" in final_request
    assert '"name":"broker_submit_order"' not in final_request
