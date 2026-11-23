"""Bound a supplied native model to one actual synthetic Methods MCP read."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from math import ceil
from typing import Any

from langchain_core.language_models import BaseChatModel

from trader_agents.contracts.domain import AgentRole, SpecialistStatus, build_delegation
from trader_agents.contracts.methods import MethodsAuthority, MethodsInterface, MethodsLimits, MethodsRequest, ComponentResearchEntry
from trader_agents.mcp.catalogue import ToolCatalogue, first_slice_tool_catalogue
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.model_runtime.profiles import ModelProfile
from trader_agents.model_runtime.programs import first_slice_programs
from trader_agents.specialists.quantitative_methods import QuantitativeMethodsAgent
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.protocol.authoring import AuthoringToolContext
from trader_mcp.protocol.contracts import SideEffect
from trader_mcp.runtime.authoring_transport import open_authoring_session
from trader_mcp.runtime.composition import build_authoring_service_provider
from trader_research.governance import AgentBudget
from trader_research.infrastructure.conversations import InMemoryConversationStore
from trader_research.methodology.component_reference import component_validator_digest
from tests.trader_agents.specialists.support.methods import evidence
from tests.trader_agents.support.runtime_contracts import _session, _task
from tests.trader_research.governance.support.component_decisions import OWNER, SCOPE, context as canonical_context
from tests.trader_research.methodology.component_fixtures import definition_payload


_TOOL = "research_get_component"
_ROLE = AgentRole.QUANTITATIVE_METHODS
_NAME = "Synthetic Orchid q7b4"
_LOOKBACK = 47
_TOOL_TIMEOUT = 5
_PURPOSE = """Read the one admitted, already retained, synthetic component with its exact reference.
Use research_get_component and inspect the returned definition. Do not propose or validate new meaning.
Use the request's single ingredient pin. Copy its artifact_type and uri to definition_ref, set path to null,
and copy its payload_sha256 into definition_ref.metadata.payload_sha256.
Then give a partial conclusion because this is only an isolated read, and cite the actual returned evidence.
Include findings in exactly these two forms, filled from the returned definition:
name=<exact definition name>
lookback_sessions=<the integer from definition.parameters.lookback_sessions>
Do not infer the fields from the reference or omit the tool read."""


async def run_native_tool_smoke(model: BaseChatModel, profile: ModelProfile) -> dict[str, Any]:
    """Exercise real MCP discovery and a typed final with a supplied native model.

    Args:
        model: A borrowed configured LangChain model for the admitted profile.
        profile: Exact model and structured-output strategy selected by the caller.

    Returns:
        Public acceptance, exact cost accounting, and observed and expected
        synthetic facts. Two model calls, one read and zero effects are admitted.
        The caller owns the provider connection and any independent call cap.

    Raises:
        RuntimeError: If the controlled synthetic fixture cannot be retained.
    """
    canonical = canonical_context()
    artifacts = canonical["artifacts"]
    fixture = definition_payload(name=_NAME, parameters={"lookback_sessions": _LOOKBACK, "negate": False})
    fixture["input_contract"]["history_sessions"] = _LOOKBACK + 1
    retained = canonical["methods"].define(fixture)
    if not retained.ok:
        raise RuntimeError("The fixed native MCP fixture could not be retained.")
    pin = retained.artifacts["definition"]
    exact = evidence(pin)

    catalogue = ToolCatalogue([first_slice_tool_catalogue().resolve(_ROLE, _TOOL)])
    programs = first_slice_programs(model_profile_id=profile.profile_id)
    program = programs.for_role(_ROLE)
    duration = min(600, ceil(2 * profile.timeout_seconds + 2 * _TOOL_TIMEOUT + 5))
    budget = AgentBudget(max_model_calls=2, max_tool_calls=1, max_tokens=2 * profile.context_window_tokens,
                         max_duration_seconds=duration, max_mutations=0, max_revisions=0, concurrency_limit=1)
    research = replace(
        _session(session_id="native-methods-read-smoke"),
        purpose="component_authoring", operator_id=OWNER, scope_envelope={}, approval_policy={},
        implementation_specification=None, implementation_ref=None, model_profile_id=profile.profile_id,
        agent_program_ids=(program.program_id,), tool_catalog_id=catalogue.catalogue_id, budget=budget,
    )
    delegation = build_delegation(
        session_id=research.session_id, branch_id="native-methods-smoke-branch",
        task=_task("read-retained-meaning", _ROLE.value, work_kind="clarify"),
        required_input_refs=[exact], permitted_side_effects=["read_only"], reserved_model_calls=2,
        reserved_tool_calls=1, reserved_tokens=budget.max_tokens, reserved_duration_ms=duration * 1000,
        reserved_mutations=0, reserved_revisions=0, attempt=1,
    )
    request = MethodsRequest(
        delegation=delegation, working_revision=0, component_kind="signal", purpose=_PURPOSE,
        entry=ComponentResearchEntry(public_event_id="native-methods-read-smoke", ingredient_refs=(exact,)),
        interface_contract=MethodsInterface(input_kind="session_total_return_index", output_kind="signed_score_snapshot",
                                            validator_sha256=component_validator_digest()),
        authority=MethodsAuthority(requested_by=OWNER, scope_id=SCOPE, conversation_id="native-methods-read-smoke",
                                   definition_work_authorized=False),
        budget=MethodsLimits(max_duration_seconds=duration, max_revisions=0, max_artifact_bytes=16_000),
    )
    context = AuthoringToolContext(
        requested_by=OWNER, scope_id=SCOPE, actor=f"agent:{delegation.attempt_id}", role=_ROLE.value,
        conversation_id=request.authority.conversation_id, attempt_id=delegation.attempt_id,
        delegation_id=delegation.delegation_id, capabilities=frozenset({_TOOL}),
        effects=frozenset({SideEffect.READ_ONLY}),
    )
    service_provider = build_authoring_service_provider(
        artifact_store_provider=lambda: artifacts, component_decision_store=canonical["store"],
        conversation_store=InMemoryConversationStore(),
    )
    calls = []

    async def guard(current: MethodsRequest) -> None:
        if current != request:
            raise ValueError("The synthetic smoke changed its exact retained-definition request.")

    async with open_authoring_session(
        environment=load_local_environment("env.template"), context_provider=lambda: context,
        service_provider=service_provider, artifact_store_provider=lambda: artifacts, timeout_seconds=_TOOL_TIMEOUT,
    ) as sdk:
        actual_call = sdk.call_tool

        async def record(name, arguments=None, **kwargs):
            response = await actual_call(name, arguments, **kwargs)
            calls.append((name, arguments, response.structuredContent, response.isError))
            return response

        sdk.call_tool = record
        agent = QuantitativeMethodsAgent(model, McpSessionBinding(sdk, _ROLE, _TOOL_TIMEOUT), catalogue, guard)
        outcome = await agent.run(session=research, request=request, program=program, profile=profile)

    expected = {"name": _NAME, "lookback_sessions": _LOOKBACK}
    observed = _observed_definition(calls, exact.uri, exact.payload_sha256)
    expected_findings = {f"name={_NAME}", f"lookback_sessions={_LOOKBACK}"}
    checks = {
        "one_exact_mcp_read": len(calls) == 1 and observed is not None,
        "observed_seeded_fields": observed == expected,
        "typed_partial_conclusion": outcome.status is SpecialistStatus.PARTIAL,
        "conclusion_cites_exact_evidence": outcome.evidence_refs == [exact],
        "conclusion_reports_observed_fields": set(outcome.findings) == expected_findings,
        "bounded_calls_and_effects": (
            outcome.budget_used.model_calls == 2 and outcome.budget_used.tool_calls == 1
            and outcome.budget_used.mutations == outcome.budget_used.revisions == 0
        ),
    }
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "fixture": "synthetic retained definition through actual scoped MCP",
        "profile_id": profile.profile_id,
        "profile_digest": profile.profile_digest,
        "response_strategy": profile.response_strategy,
        "program_id": program.program_id,
        "program_digest": program.program_digest,
        "tool_catalogue_id": catalogue.catalogue_id,
        "evidence_ref": exact.model_dump(mode="json"),
        "mcp_tools_called": [name for name, *_ in calls],
        "expected": expected,
        "observed": observed,
        "checks": checks,
        "usage": outcome.budget_used.model_dump(mode="json"),
        "blocker_codes": [item.code for item in outcome.blockers],
        "specialist_return": outcome.model_dump(mode="json"),
    }


def _observed_definition(calls, uri: str, digest: str) -> dict[str, str | int] | None:
    """Validate the actual SDK command, exact reference, and public semantic fields."""
    if len(calls) != 1:
        return None
    name, arguments, envelope, error = calls[0]
    if name != _TOOL or error or not isinstance(envelope, Mapping) or envelope.get("ok") is not True:
        return None
    reference = (arguments or {}).get("definition_ref", {})
    if reference.get("uri") != uri or reference.get("metadata", {}).get("payload_sha256") != digest:
        return None
    definition = envelope.get("data", {}).get("definition", {})
    actual_name = definition.get("name")
    lookback = definition.get("parameters", {}).get("lookback_sessions")
    if not isinstance(actual_name, str) or type(lookback) is not int:
        return None
    return {"name": actual_name, "lookback_sessions": lookback}
