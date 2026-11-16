"""Trusted component authoring adapters and bounded public context.

Subject: MCP role/effect/delegation policy over canonical M1 services.
Level: Adapter integration with actual mathematical, decision and conversation services.
Collaborators: Real in-memory repositories and controlled file-backed coding packages;
no model, container-check stub, fabricated admission or operator database.
Guarantees: Context isolation, exact pins, immutable replay and no human decision tools.
Non-goals: Real model judgment, managed source execution and Postgres durability.
Cohesion: One fixture crosses the scoped MCP/service seam so authority checks,
public reads and retained package custody are reviewed against identical owners.
"""

from dataclasses import replace

import anyio
import pytest

from trader_mcp.catalogue.definitions import COMPONENT_TOOL_NAMES
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.protocol.authoring import AuthoringToolContext, ROLE_TOOL_POLICY
from trader_mcp.protocol.contracts import SideEffect
from trader_mcp.runtime.composition import build_authoring_service_provider
from trader_mcp.runtime.server import create_server
from trader_research.coding import CodingWorkspacePolicy, CodingWorkspaceService
from trader_research.governance import ConversationService
from trader_research.governance.agentic import PublicIntent, TurnCommand
from trader_research.infrastructure.conversations import InMemoryConversationStore
from tests.trader_research.governance.support.component_decisions import (
    OWNER, SCOPE, authorize, command, context as decision_context,
)
from tests.trader_research.methodology.component_fixtures import definition_payload


def _setup(tmp_path, role="quant_methods_agent", *, accepted=False, selected=False, timeout=30):
    ctx = decision_context()
    grant = authorize(ctx, timeout=timeout) if accepted else None
    conversations = InMemoryConversationStore()
    human_conversation = ConversationService(conversations, requested_by=OWNER, scope_id=SCOPE, validate_context=lambda _: None)
    state, _ = human_conversation.start(TurnCommand(operation_key="idea", expected_revision=0,
        intent=PublicIntent.PROPOSE, text="Combine momentum and reversal, then cap allocations"))
    repo = tmp_path / "repository"
    repo.mkdir(exist_ok=True)
    coding = CodingWorkspaceService(CodingWorkspacePolicy(workspace_root=tmp_path / "workspaces",
        repository_root=repo, repository_revision="test-revision", container_image="test@sha256:" + "a" * 64))
    trusted = AuthoringToolContext(requested_by=OWNER, scope_id=SCOPE, actor="agent:test-specialist", role=role,
        conversation_id=state.conversation_id, attempt_id="attempt_test", delegation_id="delegation_test",
        capabilities=frozenset(ROLE_TOOL_POLICY[role]), effects=frozenset({SideEffect.READ_ONLY, SideEffect.LOCAL_MUTATING}),
        definition_ref=ctx["definition"] if selected else None, working_id=ctx["working_id"],
        authorization_receipt_id=grant.receipt_id if grant else None, seeds={"research": 17})
    current = [trusted]
    provider = build_authoring_service_provider(artifact_store_provider=lambda: ctx["artifacts"],
        component_decision_store=ctx["store"], conversation_store=conversations,
        coding_workspace_service_provider=lambda: coding)
    server = create_server(replace(load_local_environment("env.template"), allow_coding_workspace=True),
        research_artifact_store_provider=lambda: ctx["artifacts"], coding_workspace_service_provider=lambda: coding,
        authoring_context_provider=lambda: current[0], authoring_service_provider=provider)
    return ctx, server, current, provider, human_conversation, coding


def _call(server, name, arguments=None):
    async def run():
        result = await server.call_tool(name, arguments or {})
        assert result.structuredContent is not None, result
        return result.structuredContent
    return anyio.run(run)


def test_new_tools_fail_closed_without_any_trusted_context():
    """Registration never makes absent trusted runtime authority implicitly available."""
    server = create_server(load_local_environment("env.template"))
    result = _call(server, "research_define_component", {"definition": definition_payload()})
    assert not result["ok"] and result["errors"][0]["code"] == "authoring_access_denied"


@pytest.mark.parametrize("role,tool,args", [
    ("research_coordinator", "research_define_component", {"definition": definition_payload()}),
    ("strategy_engineering_agent", "research_validate_component", {"definition_ref": {}}),
    ("quant_methods_agent", "coding_create_workspace", {"attempt_id": "attempt_test", "build_contract_id": "anything"}),
])
def test_actual_role_denies_foreign_tools_before_argument_resolution(tmp_path, role, tool, args):
    """Direct MCP calls cannot borrow a different specialist's ownership authority."""
    _, server, _, _, _, _ = _setup(tmp_path, role)
    result = _call(server, tool, args)
    assert not result["ok"] and result["errors"][0]["code"] == "authoring_access_denied"


def test_delegation_effect_and_capability_intersection_are_checked_each_call(tmp_path):
    """A previously configured server cannot widen a newly narrowed delegation."""
    _, server, current, _, _, _ = _setup(tmp_path)
    current[0] = replace(current[0], effects=frozenset({SideEffect.READ_ONLY}))
    assert not _call(server, "research_define_component", {"definition": definition_payload()})["ok"]
    current[0] = replace(current[0], capabilities=frozenset())
    assert not _call(server, "research_get_conversation")["ok"]
    current[0] = None
    assert not _call(server, "research_get_conversation")["ok"]


@pytest.mark.parametrize("field", ["requested_by", "scope_id", "actor"])
def test_definition_payload_cannot_override_server_owned_identity(tmp_path, field):
    """Spoofed identity fields are rejected by canonical definition normalization."""
    _, server, _, _, _, _ = _setup(tmp_path)
    result = _call(server, "research_define_component", {"definition": definition_payload(**{field: "impostor"})})
    assert not result["ok"]


def test_semantic_content_replay_returns_original_definition_and_formal_refs(tmp_path):
    """Exact repeated mathematical content retains one immutable identity without command aliases."""
    _, server, _, _, _, _ = _setup(tmp_path)
    payload = {"definition": definition_payload(name="New idea")}
    first = _call(server, "research_define_component", payload)
    second = _call(server, "research_define_component", payload)
    assert first["ok"] and first["artifacts"] == second["artifacts"]
    pin = first["artifacts"]["definition"]
    validation = _call(server, "research_validate_component", {"definition_ref": pin})
    repeated = _call(server, "research_validate_component", {"definition_ref": pin})
    assert validation["ok"] and validation["artifacts"] == repeated["artifacts"]
    assert validation["side_effect"] == "local_mutating"
    changed = _call(server, "research_define_component", {"definition": definition_payload(name="Different idea")})
    assert changed["artifacts"]["definition"] != pin


def test_exact_selection_and_owner_scope_guard_canonical_reads(tmp_path):
    """Known content IDs and changed digests cannot bypass selection or owner checks."""
    ctx, server, current, _, _, _ = _setup(tmp_path, selected=True)
    args = {"definition_ref": ctx["definition"].to_dict()}
    assert _call(server, "research_get_component", args)["ok"]
    altered = {**args["definition_ref"], "metadata": {"payload_sha256": "b" * 64}}
    assert not _call(server, "research_get_component", {"definition_ref": altered})["ok"]
    current[0] = replace(current[0], requested_by="human:other")
    assert not _call(server, "research_get_component", args)["ok"]
    assert not _call(server, "research_get_conversation")["ok"]


def test_public_history_is_cursor_bounded_and_never_the_operational_ledger(tmp_path):
    """Conversation tools expose public turns and snapshots without dispatch or provider state."""
    _, server, current, _, human, _ = _setup(tmp_path, "research_coordinator")
    identity = current[0].conversation_id
    human.submit(identity, TurnCommand(operation_key="second", expected_revision=1,
        intent=PublicIntent.EXPLAIN, text="What do we currently know?"))
    snapshot = _call(server, "research_get_conversation")["data"]
    assert set(snapshot) == {"conversation_id", "snapshot"}
    page = _call(server, "research_get_conversation_history", {"limit": 1})["data"]
    assert len(page["turns"]) == 1 and page["next_after_sequence"] == 1
    next_page = _call(server, "research_get_conversation_history", {"limit": 1, "after_sequence": 1})["data"]
    assert next_page["next_after_sequence"] == 2
    assert not _call(server, "research_get_conversation_history", {"limit": 11})["ok"]


def test_engineering_brief_requires_current_human_authority(tmp_path):
    """Technical formal success alone cannot grant the Engineering implementation brief."""
    ctx, server, current, _, _, _ = _setup(tmp_path, "strategy_engineering_agent", selected=True)
    args = {"definition_ref": ctx["definition"].to_dict(), "formal_report_ref": ctx["formal"].to_dict()}
    assert not _call(server, "research_get_component_brief", args)["ok"]
    grant = authorize(ctx)
    current[0] = replace(current[0], authorization_receipt_id=grant.receipt_id)
    brief = _call(server, "research_get_component_brief", args)
    assert brief["ok"] and brief["data"]["definition"]["name"] == "Momentum"
    assert brief["data"]["reference_cases"]["required_case_names"]
    import json
    assert len(json.dumps(brief).encode()) < 32_000
    ctx["human"].decide(ctx["working_id"], command(ctx, "revoke_authority"))
    assert not _call(server, "research_get_component_brief", args)["ok"]


def test_coding_lineage_is_bound_and_cleanup_survives_revocation(tmp_path):
    """An agent cannot retarget another workspace and may clean its own revoked work."""
    ctx, server, current, _, _, coding = _setup(tmp_path, "strategy_engineering_agent", accepted=True, selected=True)
    trusted = current[0]
    create = {"attempt_id": trusted.attempt_id, "build_contract_id": ctx["working_id"]}
    assert not _call(server, "coding_create_workspace", {**create, "attempt_id": "different"})["ok"]
    own = _call(server, "coding_create_workspace", create)
    assert own["ok"]
    workspace_id = own["data"]["workspace"]["workspace_id"]
    foreign = coding.create_workspace(attempt_id="other", build_contract_id=ctx["working_id"])
    assert not _call(server, "coding_get_workspace", {"workspace_id": foreign.data["workspace"]["workspace_id"]})["ok"]
    ctx["human"].decide(ctx["working_id"], command(ctx, "revoke_authority"))
    assert not _call(server, "coding_write_candidate_file", {"workspace_id": workspace_id,
        "relative_path": "implementation.py", "content": "pass\n"})["ok"]
    assert _call(server, "coding_destroy_workspace", {"workspace_id": workspace_id})["ok"]


def test_work_and_receipt_reads_are_exact_without_human_command_registration(tmp_path):
    """Agents inspect retained human facts but cannot manufacture acceptance or adoption."""
    _, server, current, _, _, _ = _setup(tmp_path, "research_coordinator", accepted=True)
    work = _call(server, "research_get_component_work")["data"]["working"]
    assert "receipts" not in work and "attempts" not in work
    receipt = _call(server, "research_get_component_receipt", {"receipt_id": current[0].authorization_receipt_id})
    assert receipt["ok"] and receipt["data"]["receipt"]["command"]["action"] == "authorize_work"
    assert not _call(server, "research_get_component_receipt", {"receipt_id": "unknown"})["ok"]
    async def inspect():
        tools = await server.list_tools()
        names = {tool.name for tool in tools}
        assert set(COMPONENT_TOOL_NAMES) <= names
        assert not {"research_accept_meaning", "research_authorize_work", "research_adopt_component", "research_submit_turn"} & names
        for tool in tools:
            if tool.name in COMPONENT_TOOL_NAMES:
                assert not {"requested_by", "scope_id", "actor", "role", "capabilities"} & set(tool.inputSchema.get("properties", {}))
    anyio.run(inspect)


def test_new_tool_arguments_reject_unknown_authority_and_unused_operation_keys(tmp_path):
    """Unknown top-level authority and operation fields cannot be silently ignored."""
    from mcp.server.fastmcp.exceptions import ToolError
    _, server, _, _, _, _ = _setup(tmp_path)
    for field in ("requested_by", "operation_key"):
        with pytest.raises(ToolError, match="Extra inputs"):
            _call(server, "research_define_component", {"definition": definition_payload(), field: "injected"})


def test_direct_registered_function_still_enforces_actual_role(tmp_path):
    """Calling the adapter directly cannot bypass trusted role and capability checks."""
    _, server, _, _, _, _ = _setup(tmp_path, "research_coordinator")
    tool = server._tool_manager.get_tool("research_define_component")
    result = tool.fn(definition=definition_payload())
    assert result.isError and result.structuredContent["errors"][0]["code"] == "authoring_access_denied"


def test_registered_schemas_describe_canonical_definitions_and_exact_pins(tmp_path):
    """Published schemas guide real model arguments without duplicating mathematical contracts."""
    _, server, _, _, _, _ = _setup(tmp_path)
    define = server._tool_manager.get_tool("research_define_component").parameters
    definition = define["properties"]["definition"]
    assert definition["required"] == ["name", "purpose", "kind"]
    assert definition["additionalProperties"] is False
    assert not {"requested_by", "scope_id"} & set(definition["properties"])
    read = server._tool_manager.get_tool("research_get_component").parameters
    pin = read["properties"]["definition_ref"]
    assert pin["properties"]["metadata"]["required"] == ["payload_sha256"]
    assert pin["additionalProperties"] is False


@pytest.mark.parametrize("origin", ["human said 63", {"origin": "operator"},
    {"origin": "trader_proposed", "reference": "request", "accepted": True}])
def test_published_definition_schema_rejects_malformed_field_attribution(tmp_path, origin):
    """A model sees the same closed origin objects that canonical retention requires."""
    from jsonschema import Draft202012Validator

    _, server, _, _, _, _ = _setup(tmp_path)
    schema = server._tool_manager.get_tool("research_define_component").parameters
    valid = definition_payload()
    validator = Draft202012Validator(schema)
    assert validator.is_valid({"definition": valid})
    valid["field_origins"]["parameters"] = origin
    assert not validator.is_valid({"definition": valid})
    fields = schema["properties"]["definition"]["properties"]
    assert all(operation in fields["operation"]["description"] for operation in
               ("ranked_session_return", "weighted_score_sum", "capped_positive"))
    assert all(key in fields["parameters"]["description"] for key in
               ("lookback_sessions", "negate", "weights", "sizing", "max_positions", "cap", "redistribute"))


def test_attempt_recovery_distinguishes_absence_and_rejects_ambiguous_selectors(tmp_path):
    """A lost response can be reconciled by key without dumping or inventing attempts."""
    _, server, _, _, _, _ = _setup(tmp_path, "strategy_engineering_agent", accepted=True, selected=True)
    absent = _call(server, "research_get_component_attempt", {"operation_key": "not-dispatched"})
    assert not absent["ok"] and absent["errors"][0]["code"] == "authoring_attempt_not_found"
    for args in ({}, {"operation_key": "key", "reservation_id": "id"}):
        result = _call(server, "research_get_component_attempt", args)
        assert not result["ok"] and result["errors"][0]["code"] == "authoring_request_invalid"
    work = _call(server, "research_get_component_work")["data"]["working"]
    assert work["authorization_budget"]["remaining_attempts"] == 2
    assert work["latest_attempt"] is None


def test_large_report_projection_preserves_actual_verdict_coverage_and_refs():
    """Wire-size reduction omits large actual outputs without losing failure evidence."""
    from trader_mcp.tools.components import _public_result
    from trader_research.foundation import ApplicationResult
    report = {"validation_id": "validation_example", "valid": False, "status": "blocked",
        "blockers": ["wrong score"], "fixture": {"status": "blocked", "kind": "component_reference",
            "case_results": [{"name": "conflicting signals", "status": "blocked", "blockers": ["wrong score"],
                              "actual": ["x" * 70_000]}]}}
    result = _public_result(ApplicationResult(ok=False, operation="research_submit_python_revision",
        data={"implementation_validation_report": report}, artifacts={"example": {"uri": "retained"}}))
    summary = result.structuredContent["data"]["implementation_validation_report"]
    assert summary["valid"] is False and summary["status"] == "blocked"
    assert summary["fixture"]["case_count"] == 1
    assert summary["fixture"]["case_results"][0]["blockers"] == ["wrong score"]
    assert result.structuredContent["artifacts"] == {"example": {"uri": "retained"}}
    assert "actual" not in summary["fixture"]["case_results"][0]
