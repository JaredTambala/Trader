"""Runtime-owned attribution at the Data snapshot boundary.

Subject: Model-facing snapshot schema, trusted attribution and authority checks.
Level: In-process adapter contract.
Collaborators: Real role runtime, schema validation and policy; recording MCP
    transport double with the snapshot's required attribution fields.
Guarantees: Models cannot select ownership; sessions stay isolated; retention
    still requires delegation and does not authorize loading.
Non-goals: Actual persistence, model judgment or PostgreSQL restart; the real
    Supervisor/Data qualification covers those seams separately.
"""

from dataclasses import replace

import anyio
from jsonschema import Draft202012Validator
import pytest

from trader_agents import (
    AgentPhase,
    AgentRole,
    BudgetLedger,
    McpToolDescription,
    PolicyContext,
    PolicyViolation,
    RoleScopedMcpRuntime,
    ToolCallProposal,
    build_delegation,
    composite_data_scope_from_session,
    first_slice_tool_catalogue,
)
from tests.trader_agents.support.data_runtime import _DataLoopMcpClient
from tests.trader_agents.support.runtime_contracts import (
    _correlation,
    _evidence_payload,
    _session,
    _task,
)


class SnapshotTransport(_DataLoopMcpClient):
    """Keep required wire attribution visible while recording dispatched values."""

    async def list_tools(self):
        """Expose wire requirements independently of the model-facing projection."""
        descriptions = await super().list_tools()
        return tuple(
            McpToolDescription(
                name=tool.name,
                description=tool.description,
                input_schema={
                    "type": "object",
                    "properties": {
                        "requested_by": {"type": "string"},
                        "actor": {"type": "string"},
                    },
                    "required": ["requested_by", "actor"],
                    "additionalProperties": True,
                },
            )
            if tool.name == "data_create_research_snapshot"
            else tool
            for tool in descriptions
        )


def _boundary(session_id="snapshot-session", *, retention=True):
    session = replace(_session(session_id=session_id), approval_policy={})
    scope = composite_data_scope_from_session(session).model_copy(
        update={"loading_approved": False}
    )
    client = SnapshotTransport(
        _evidence_payload("dataset_manifest", "manifest"),
        _evidence_payload("data_quality_report", "quality"),
    )
    ledger = BudgetLedger(session.budget)
    runtime = RoleScopedMcpRuntime(client, first_slice_tool_catalogue(), ledger)
    delegation = build_delegation(
        session_id=session_id,
        branch_id="snapshot-branch",
        task=_task("snapshot", "data_research", mutation_requested=retention),
        required_input_refs=[],
        permitted_side_effects=["read_only", "local_mutating"]
        if retention
        else ["read_only"],
        reserved_model_calls=2,
        reserved_tool_calls=4,
        reserved_tokens=4000,
        reserved_duration_ms=600000,
        reserved_mutations=4,
        reserved_revisions=1,
        attempt=1,
    )
    context = PolicyContext(
        session=session,
        role=AgentRole.DATA_RESEARCH,
        phase=AgentPhase.REVIEW,
        program_id="data-research-v8",
        tool_catalogue=runtime.catalogue,
        usage=ledger.usage,
        runtime_state={},
        loop_fingerprints={},
        delegation=delegation,
        data_scope=scope,
    )
    item = scope.items[0]
    proposal = ToolCallProposal(
        call_id="snapshot",
        tool_name="data_create_research_snapshot",
        arguments={
            "symbols": item.symbols,
            "asset_class": item.asset_class,
            "timeframe": item.timeframe,
            "start": item.start,
            "end": item.end,
        },
        purpose="Retain exact Data evidence.",
        expected_evidence=["manifest and quality"],
        mutation_reason="Retain canonical evidence within delegated authority.",
    )
    return runtime, context, proposal, client


def test_snapshot_schema_excludes_runtime_attribution_without_changing_wire_contract():
    """The model sees no ownership choice; the transport still requires both identities."""
    runtime, context, proposal, _ = _boundary()
    tools = anyio.run(runtime.available_tools, context)
    schema = next(
        tool["input_schema"] for tool in tools if tool["name"] == proposal.tool_name
    )
    validator = Draft202012Validator(schema)
    assert validator.is_valid(proposal.arguments)
    for key in ("requested_by", "actor"):
        assert key not in schema["properties"]
        assert key not in schema["required"]
        assert not validator.is_valid({**proposal.arguments, key: "invented"})
        assert (
            key in runtime._transport_tools[proposal.tool_name].input_schema["required"]
        )


def test_same_research_proposal_is_attributed_to_each_actual_session():
    """Session identity comes from trusted context without changing scope or the proposal."""

    async def exercise():
        for session_id in ("snapshot-one", "snapshot-two"):
            runtime, context, proposal, client = _boundary(session_id)
            result = await runtime.execute(
                proposal, context=context, correlation=_correlation("data-research-v8")
            )
            actual = result.observation.summary["arguments"]
            assert actual == {
                **proposal.arguments,
                "requested_by": session_id,
                "actor": "Data Research Agent",
            }
            assert "requested_by" not in proposal.arguments
            assert "actor" not in proposal.arguments
            assert client.calls == ["data_create_research_snapshot"]

    anyio.run(exercise)


@pytest.mark.parametrize(
    "key,value",
    [
        ("requested_by", "other-session"),
        ("requested_by", "snapshot-session"),
        ("actor", "Data Research Agent"),
        ("actor", None),
    ],
)
def test_model_supplied_attribution_is_rejected_even_when_it_matches(key, value):
    """There is no compatible caller-owned attribution mode or spoofed-owner path."""
    runtime, context, proposal, client = _boundary()
    proposal = proposal.model_copy(
        update={"arguments": {**proposal.arguments, key: value}}
    )

    async def exercise():
        with pytest.raises(PolicyViolation) as error:
            await runtime.execute(
                proposal, context=context, correlation=_correlation("data-research-v8")
            )
        assert error.value.code == "runtime_owned_attribution"

    anyio.run(exercise)
    assert client.calls == []


@pytest.mark.parametrize("violation", ["retention", "scope_session", "loading"])
def test_binding_does_not_bypass_scope_or_mutation_authority(violation):
    """Bound metadata cannot grant retention, borrow another scope or permit loading."""
    runtime, context, proposal, client = _boundary(retention=violation != "retention")
    if violation == "scope_session":
        context = replace(
            context,
            data_scope=context.data_scope.model_copy(
                update={"session_id": "other-session"}
            ),
        )
    if violation == "loading":
        proposal = proposal.model_copy(
            update={
                "tool_name": "data_ensure_loaded",
                "arguments": {**proposal.arguments, "dry_run": True},
            }
        )
        context = replace(context, phase=AgentPhase.INVESTIGATE)

    async def exercise():
        with pytest.raises(PolicyViolation) as error:
            await runtime.execute(
                proposal, context=context, correlation=_correlation("data-research-v8")
            )
        assert (
            error.value.code
            == {
                "retention": "side_effect_not_delegated",
                "scope_session": "data_scope_session_mismatch",
                "loading": "tool_not_available",
            }[violation]
        )

    anyio.run(exercise)
    assert client.calls == []
