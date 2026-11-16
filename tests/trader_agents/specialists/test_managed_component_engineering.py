"""Engineering graph through actual MCP component admission and lost-reply recovery.

Subject: One exact accepted component from inert source to checked handoff.
Level: Specialist integration through real MCP adapters and managed Linux workers.
Collaborators: Real canonical definitions, explicit synthetic human receipts,
    actual Coding Workspace files, actual immutable checks and in-memory checkpoint;
    scripted model choices and an explicitly non-executing candidate-check runner.
Guarantees: Trusted delegation custody, whole-output oracle checks, no repeated
    source execution after lost acknowledgement, exact reviewable evidence.
Non-goals: Docker candidate-check isolation, actual model competence, database
    durability and production human approval; their qualifications are separate.
"""

from dataclasses import replace
import json
import sys

import anyio
from jsonschema import Draft202012Validator
from langgraph.checkpoint.memory import InMemorySaver
import pytest

from trader_agents import (
    AgentRole,
    McpToolDescription,
    StaticJsonLlmClient,
    StrategyEngineeringAgent,
    StructuredModelRunner,
    build_delegation,
    first_slice_tool_catalogue,
)
from trader_agents.contracts.component_engineering import ComponentEngineeringRequest
from trader_agents.specialists.component_engineering import ComponentSubmissionUncertain
from trader_research.coding import ContainerExecution
from trader_research.governance import AgentBudget, ComponentPins
from tests.trader_agents.specialists.support.component_engineering import (
    conclusion,
    turn,
)
from tests.trader_agents.specialists.test_component_engineering import agent_run
from tests.trader_agents.support.runtime_contracts import _session, _task
from tests.trader_mcp.tools.experiments.test_authoring_tools import _setup
from tests.trader_research.experiments.support.component_authoring import SIGNAL


pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="actual managed worker requires Linux"
)


class _CandidateCheckDouble:
    """Do not execute candidate source; independent managed checks below are real."""

    def run(self, **kwargs):
        """Return an explicit non-executing candidate-check fixture result."""
        return ContainerExecution(0, "Explicit candidate-check fixture only", "")


class _ActualMcpClient:
    """Call the real server, retaining only returned facts to script the test model."""

    read_timeout_seconds = 120.0

    def __init__(self, server):
        self.server = server
        self.data = {}
        self.calls = []
        self.implementation_pin = self.report_pin = None

    async def list_tools(self):
        """Expose actual server schemas without a test-only tool catalogue."""
        return tuple(
            McpToolDescription(tool.name, tool.description, tool.inputSchema)
            for tool in await self.server.list_tools()
        )

    async def call_tool(self, name, arguments):
        """Dispatch real tools and lose only the first successful source acknowledgement."""
        self.calls.append(name)
        result = await self.server.call_tool(name, arguments)
        value = result.structuredContent
        assert value is not None
        self.data[name] = value["data"]
        if name == "research_submit_python_revision":
            assert value["ok"], value
            self.implementation_pin = value["artifacts"]["implementation_version"]
            self.report_pin = value["artifacts"]["implementation_validation_report"]
            raise ConnectionError(
                "synthetic lost response after real managed check completed"
            )
        return result.model_dump(mode="json")


class _ScriptedAuthor:
    """Choose fixed source/actions using IDs from actual preceding MCP responses."""

    def __init__(self, client, request, delegation):
        self.client, self.request, self.delegation = client, request, delegation
        self.step = 0

    async def complete_json(self, request):
        """Emit the next scripted model choice, using previously observed tool identities."""
        self.step += 1
        pins = self.request.pins
        if self.step == 1:
            return turn("research_get_component_work")
        if self.step == 2:
            return turn(
                "research_get_component_brief",
                {
                    "definition_ref": pins.definition_ref.to_dict(),
                    "formal_report_ref": pins.formal_report_ref.to_dict(),
                },
            )
        if self.step == 3:
            public = json.loads(request.messages[1].content.split("Public context:\n", 1)[1]
                                .split("\n\nReturn only JSON", 1)[0])
            schema = next(tool["input_schema"] for tool in public["available_tools"]
                          if tool["name"] == "research_search_implementations")
            validator = Draft202012Validator(schema)
            assert validator.is_valid({"implementation_kinds": ["signal"], "include_unadmitted": True})
            for arguments in ({}, {"implementation_kinds": []}, {"implementation_kinds": ["allocation"]}):
                assert not validator.is_valid(arguments)
            return turn(
                "research_search_implementations", {"implementation_kinds": ["signal"]}
            )
        if self.step == 4:
            return {
                "action": "choose_build",
                "public_rationale": "No exact implementation exists.",
                "build_decision": "author",
            }
        if self.step == 5:
            public = json.loads(request.messages[1].content.split("Public context:\n", 1)[1]
                                .split("\n\nReturn only JSON", 1)[0])
            assert public["phase"] == "construct"
            assert "research_submit_python_revision" not in {tool["name"] for tool in public["available_tools"]}
            schema = next(tool["input_schema"] for tool in public["available_tools"]
                          if tool["name"] == "coding_create_workspace")
            validator = Draft202012Validator(schema)
            assert validator.is_valid({})
            for key in ("attempt_id", "build_contract_id"):
                assert key not in schema["properties"]
                assert not validator.is_valid({key: "model-chosen"})
            return turn("coding_create_workspace")
        workspace = self.client.data["coding_create_workspace"]["workspace"][
            "workspace_id"
        ]
        if self.step == 6:
            created = self.client.data["coding_create_workspace"]["workspace"]
            assert created["attempt_id"] == self.delegation.attempt_id
            assert created["build_contract_id"] == self.request.contract_id
            return turn(
                "coding_write_candidate_file",
                {
                    "workspace_id": workspace,
                    "relative_path": "implementation.py",
                    "content": SIGNAL,
                },
            )
        if self.step == 7:
            return turn(
                "coding_run_check", {"workspace_id": workspace, "check_name": "pytest"}
            )
        if self.step == 8:
            return turn("coding_package_candidate", {"workspace_id": workspace})
        assert self.step == 9
        public = json.loads(request.messages[1].content.split("Public context:\n", 1)[1]
                            .split("\n\nReturn only JSON", 1)[0])
        assert public["phase"] == "admit"
        assert "research_submit_python_revision" in {tool["name"] for tool in public["available_tools"]}
        package = self.client.data["coding_package_candidate"]["candidate_package"][
            "package_id"
        ]
        return turn(
            "research_submit_python_revision",
            {
                "candidate_package_id": package,
                "factory_name": "build_component",
                "version": "1",
                "timeout_seconds": 120,
            },
        )


def test_actual_component_graph_recovers_checked_source_without_reexecution(tmp_path):
    """A fresh specialist graph resolves real admitted evidence after transport loss, then cleans up."""
    ctx, server, trusted, _, _, coding = _setup(
        tmp_path,
        "strategy_engineering_agent",
        accepted=True,
        selected=True,
        timeout=120,
    )
    coding.runner = _CandidateCheckDouble()
    catalogue = first_slice_tool_catalogue()
    session = replace(
        _session(),
        purpose="component_authoring",
        implementation_specification=None, implementation_ref=None, scope_envelope={},
        tool_catalog_id=catalogue.catalogue_id,
        budget=AgentBudget(
            max_model_calls=24,
            max_tool_calls=24,
            max_tokens=60_000,
            max_duration_seconds=600,
            max_mutations=20,
            max_revisions=2,
            concurrency_limit=1,
        ),
    )
    delegation = build_delegation(
        session_id=session.session_id,
        branch_id="actual-component",
        task=_task(
            "component", AgentRole.STRATEGY_ENGINEERING.value, mutation_requested=True
        ),
        required_input_refs=[],
        permitted_side_effects=["read_only", "local_mutating"],
        reserved_model_calls=24,
        reserved_tool_calls=24,
        reserved_tokens=60_000, reserved_duration_ms=600_000, reserved_mutations=24, reserved_revisions=2,
        attempt=1,
    )
    trusted[0] = replace(
        trusted[0],
        delegation_id=delegation.delegation_id,
        attempt_id=delegation.attempt_id,
    )
    accepted = ctx["human"].read(ctx["working_id"])
    authorization = accepted.receipts[-1]
    request = ComponentEngineeringRequest(
        session_id=session.session_id,
        branch_id=delegation.branch_id,
        conversation_id=trusted[0].conversation_id,
        working_id=ctx["working_id"],
        pins=ComponentPins.model_validate(authorization.pins.model_dump(mode="json")),
        expected_revision=2,
        authorization_receipt_id=authorization.receipt_id,
        max_repairs=1,
    )
    client = _ActualMcpClient(server)
    model = _ScriptedAuthor(client, request, delegation)
    first = StrategyEngineeringAgent(StructuredModelRunner(model), client, catalogue)
    saver = InMemorySaver()

    async def run():
        with pytest.raises(ComponentSubmissionUncertain):
            await agent_run(first, session, delegation, request, checkpointer=saver)
        second = StrategyEngineeringAgent(
            StructuredModelRunner(StaticJsonLlmClient([conclusion(client)])),
            client,
            catalogue,
        )
        return await agent_run(second, session, delegation, request, checkpointer=saver)

    result = anyio.run(run)
    assert result.status.value == "ready", result.blockers
    assert client.calls.count("research_submit_python_revision") == 1
    state = ctx["human"].read(ctx["working_id"])
    assert len(state.attempts) == 1 and state.attempts[0].status == "completed"
    assert state.adoption_receipt_id is None
    assert client.calls[-1] == "coding_destroy_workspace"
    assert {ref.uri for ref in result.evidence_refs} == {
        state.attempts[0].implementation_ref.uri,
        state.attempts[0].report_ref.uri,
    }
