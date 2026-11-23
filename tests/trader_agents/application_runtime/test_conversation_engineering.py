"""Conversation recovery through genuine Engineering and managed component checks.

Subject: A human-authorized source attempt whose successful MCP reply is lost.
Level: Agent application integration across actual SDK MCP and Linux workers.
Collaborators: Actual Coordinator/Engineering graphs, scoped Research services,
    independent cases, coding files and in-memory checkpoints; scripted model
    choices and an explicitly non-executing candidate-container check double.
Guarantees: An uncertain conversation preserves its exact pending submission,
    a fresh worker recovers checked evidence without executing source again,
    an owner stop closes completed work without more agent calls, and public
    role attribution never becomes human adoption. Four independent authority
    reads remain model-visible together before the actual delegation.
Non-goals: Real-model quality, Docker candidate-check isolation, PostgreSQL
    durability and production human approval; those have separate qualifications.
Cohesion: The four-read, recovery and stop cases share the same real source
    execution and deliberately lost reply; keeping their transport and scripted
    collaborator here makes the no-second-execution guarantee inspectable.
"""

from contextlib import asynccontextmanager
from dataclasses import replace
import json
import sys

import anyio
import pytest

from trader_agents import SpecialistDelegation, StructuredModelRunner
from trader_agents.checkpointing import specialist_thread_config
from trader_agents.contracts.authoring import AuthoringCheckpoint
from trader_agents.contracts.component_engineering import ComponentEngineeringRequest
from trader_agents.mcp.client import SessionMcpToolClient
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.runtime.authoring_transport import open_authoring_session
from trader_mcp.runtime.composition import build_authoring_service_provider
from trader_research.coding import CodingWorkspacePolicy, CodingWorkspaceService
from trader_research.governance import AgentBudget, AttemptStatus, ConversationContext, PublicIntent, TurnCommand
from tests.trader_agents.application_runtime.support.conversation import delegate, setup, start
from tests.trader_agents.specialists.support.component_engineering import conclusion
from tests.trader_agents.specialists.test_managed_component_engineering import (
    _CandidateCheckDouble,
    _ScriptedAuthor,
)
from tests.trader_research.governance.support.component_decisions import authorize


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual managed worker requires Linux")


class _ObservedAdmission:
    """Record real MCP facts and inject one lost acknowledgement after completion."""

    def __init__(self):
        self.data = {}
        self.calls = []
        self.contexts = []
        self.implementation_pin = None
        self.report_pin = None
        self.lost_reply = False

    async def call(self, client, trusted, name, arguments):
        """Execute the real tool before hiding only its first successful source reply."""
        result = await client.call_tool(name, arguments)
        value = result["structuredContent"]
        self.calls.append((trusted.role, name, arguments, value))
        self.data[name] = value["data"]
        if name == "research_submit_python_revision":
            assert value["ok"], value
            self.implementation_pin = value["artifacts"]["implementation_version"]
            self.report_pin = value["artifacts"]["implementation_validation_report"]
            assert not self.lost_reply, "the source operation must not be dispatched twice"
            self.lost_reply = True
            raise ConnectionError("synthetic lost acknowledgement after actual managed checks")
        return result


class _ConversationScript:
    """Select real graph/tool actions using only actual public context and MCP facts."""

    def __init__(self, observed, *, recovery=False, read_authority=False):
        self.observed = observed
        self.recovery = recovery
        self.read_authority = read_authority
        self.author = None
        self.contexts = []

    async def complete_json(self, request):
        """Drive deterministic engineering verification without a language-model call."""
        content = request.messages[1].content
        public = json.loads(content.split("Public context:\n", 1)[1].split("\n\nReturn only JSON", 1)[0])
        self.contexts.append(public)
        if "build_contract" in public:
            if self.recovery:
                pins = {ref["uri"] for observation in public["observations"]
                        for ref in observation["evidence_refs"]}
                assert self.observed.implementation_pin["uri"] in pins
                assert self.observed.report_pin["uri"] in pins
                return conclusion(self.observed)
            if self.author is None:
                self.author = _ScriptedAuthor(self.observed,
                    ComponentEngineeringRequest.model_validate(public["build_contract"]),
                    SpecialistDelegation.model_validate(public["delegation"]))
            return await self.author.complete_json(request)
        if not public["specialist_returns"]:
            assert not self.recovery, "recovery must retain the original delegation"
            if self.read_authority:
                invocation = public["turn"]
                receipt = self.observed.data.get("research_get_component_receipt", {}).get("receipt")
                reads = [
                    ("research_get_component_receipt", {"receipt_id": invocation["authorization_receipt_id"]}),
                    ("research_get_component_receipt", {"receipt_id": invocation["meaning_receipt_id"]}),
                    ("research_get_component_brief", {"definition_ref": invocation["context"]["selected_ref"],
                        "formal_report_ref": receipt["pins"]["formal_report_ref"] if receipt else None}),
                    ("research_get_component_work", {}),
                ]
                count = len(self.observed.calls)
                completed = [call for call in self.observed.calls
                             if call[1] in {name for name, _ in reads}]
                if len(completed) < len(reads):
                    name, arguments = reads[len(completed)]
                    return {"invocation_id": public["invocation_id"],
                        "explanation": "Read actual authority and independently pinned meaning before delegating.",
                        "action": "call_tool", "tool_call": {"call_id": f"authority-read-{count}",
                            "tool_name": name, "arguments": arguments,
                            "purpose": "Verify the current authorization and exact independent evidence.",
                            "expected_evidence": ["Actual scoped authority and canonical evidence"]}}
                assert [item["tool_name"] for item in public["observations"]] == [name for name, _ in reads]
                assert all(item["ok"] for item in public["observations"])
                assert public["observations"][0]["summary"]["receipt"]["receipt_id"] == invocation["authorization_receipt_id"]
                assert public["observations"][1]["summary"]["receipt"]["receipt_id"] == invocation["meaning_receipt_id"]
            choice = delegate(public, role="strategy_engineering", kind=None, mutation=True)
            choice["explanation"] = "Engineering implements the actual accepted meaning under its bounded work receipt."
            choice["delegation"]["task"].update(task_id="author-accepted-signal",
                question="Implement this accepted signal and return its actual independent source checks.",
                required_evidence=["implementation_version", "implementation_validation_report"])
            return choice
        assert all(item["status"] == "ready" for item in public["specialist_returns"])
        return {"invocation_id": public["invocation_id"], "explanation": "The original source attempt has real checked evidence.",
            "action": "return_result", "decision": {"action": "ask_operator",
                "summary": "The checked signal is available for your review; it has not been adopted.",
                "reviewed_delegation_ids": [item["delegation_id"] for item in public["specialist_returns"]],
                "cited_evidence_refs": public["evidence_refs"][-24:],
                "criteria_applied": ["Independent full-output checks and exact source identity"],
                "operator_question": "Would you like to adopt this checked signal?"}}


def _coding_transport(worker, canonical, coding, observed):
    """Use initialized SDK streams with actual role-specific services and coding files."""
    environment = replace(load_local_environment("env.template"), allow_coding_workspace=True)
    provider = build_authoring_service_provider(artifact_store_provider=lambda: canonical["artifacts"],
        component_decision_store=canonical["store"], conversation_store=worker.conversations.store,
        coding_workspace_service_provider=lambda: coding)

    @asynccontextmanager
    async def open_mcp(trusted, invocation):
        observed.contexts.append((trusted, invocation))
        async with open_authoring_session(environment=environment, context_provider=lambda: trusted,
            service_provider=provider, artifact_store_provider=lambda: canonical["artifacts"],
            coding_workspace_service_provider=lambda: coding, timeout_seconds=150) as session:
            client = SessionMcpToolClient(session, 150)

            class RecordedClient:

                read_timeout_seconds = client.read_timeout_seconds
                async def list_tools(self):
                    return await client.list_tools()

                async def call_tool(self, name, arguments):
                    return await observed.call(client, trusted, name, arguments)

            yield RecordedClient()

    return open_mcp


@pytest.mark.parametrize("stop_after_completion,read_authority", [(False, False), (True, False), (False, True)],
                         ids=["recover", "stop_after_check", "four_authority_reads"])
def test_conversation_recovers_actual_checked_source_without_second_execution(tmp_path, stop_after_completion, read_authority):
    """Recovery joins checked evidence, or an owner stop closes it without more agent calls."""
    canonical, service, worker, _, _, _ = setup([])
    if read_authority:
        worker.policy = replace(worker.policy, budget=AgentBudget(**{
            **worker.policy.budget.to_dict(), "max_tokens": 300_000}))
    authority = authorize(canonical, timeout=120)
    repository = tmp_path / "repository"
    repository.mkdir()
    coding = CodingWorkspaceService(CodingWorkspacePolicy(workspace_root=tmp_path / "workspaces",
        repository_root=repository, repository_revision="conversation-test-revision",
        container_image="test@sha256:" + "a" * 64))
    coding.runner = _CandidateCheckDouble()
    observed = _ObservedAdmission()
    first_script = _ConversationScript(observed, read_authority=read_authority)
    worker.model_runner = StructuredModelRunner(first_script)
    worker.open_mcp = _coding_transport(worker, canonical, coding, observed)
    text = "Implement this accepted momentum signal within my existing work authorization, then show me its checks."
    if read_authority:
        initial, _ = service.start(TurnCommand(operation_key="initial-idea", expected_revision=0,
            intent=PublicIntent.PROPOSE, text=text,
            context=ConversationContext(selected_ref=canonical["definition"], evidence_refs=(
                authority.pins.definition_ref, authority.pins.formal_report_ref, authority.pins.case_set_ref))))
    else:
        initial = start(service, selected=canonical["definition"], text=text)

    async def exercise():
        uncertain = await worker.run_turn(initial.conversation_id, initial.turns[0].turn_id)
        attempt = uncertain.attempts[0]
        assert attempt.status is AttemptStatus.AMBIGUOUS, uncertain
        assert uncertain.active_attempt_id == attempt.attempt_id
        parent = await worker._checkpoint(attempt.session_id)
        invocation = AuthoringCheckpoint.model_validate(parent["authoring"]).invocation
        delegation = SpecialistDelegation.model_validate(parent["active_delegations"][0])
        if read_authority:
            assert delegation.reserved_tokens > 60_000
        retained = await worker.checkpointer.aget_tuple(specialist_thread_config(
            session_id=attempt.session_id, delegation_id=delegation.delegation_id))
        lifecycle = retained.checkpoint["channel_values"]["lifecycle"]
        pending = lifecycle["pending_submission"]
        assert pending["definition_ref"] == canonical["definition"].to_dict()
        assert "source" not in pending and "source_code" not in pending
        assert "authorization_receipt_id" not in pending
        completed = canonical["human"].read(canonical["working_id"]).attempts[0]
        assert completed.status == "completed"
        assert completed.operation_key == pending["operation_key"]
        assert completed.authorization_receipt_id == invocation.authorization_receipt_id
        assert completed.actor == "agent:" + delegation.attempt_id
        assert await worker.reconciliation_ready(invocation)
        first_calls = len(observed.calls)
        first_connections = len(observed.contexts)
        if stop_after_completion:
            service.submit(initial.conversation_id, TurnCommand(operation_key="stop-after-completed-check",
                expected_revision=uncertain.revision, intent=PublicIntent.STOP,
                text="Stop this attempt now; retain any completed source checks.", context=uncertain.context))
        recovered_script = _ConversationScript(observed, recovery=True)
        replacement = replace(worker, model_runner=StructuredModelRunner(recovered_script))
        recovered = await replacement.run_pending(initial.conversation_id)
        if stop_after_completion:
            assert len(observed.contexts) == first_connections
        return recovered, delegation, first_calls, recovered_script, replacement

    result, delegation, first_calls, recovered_script, replacement = anyio.run(exercise)
    assert result.active_attempt_id is None, result
    assert len(result.attempts) == 1
    working = canonical["human"].read(canonical["working_id"])
    assert len(working.attempts) == 1 and working.attempts[0].status == "completed"
    assert working.attempts[0].actor == "agent:" + delegation.attempt_id
    assert working.adoption_receipt_id is None
    names = [name for _, name, _, _ in observed.calls]
    assert names.count("research_submit_python_revision") == 1
    assert not {"coding_write_candidate_file", "coding_package_candidate", "research_submit_python_revision"} & set(names[first_calls:])
    if stop_after_completion:
        assert result.attempts[0].status is AttemptStatus.CANCELLED
        assert result.attempts[0].stop_requested
        assert "completed" in result.attempts[0].outcome.lower()
        assert "retained" in result.attempts[0].outcome.lower()
        assert names[first_calls:] == [] and recovered_script.contexts == []
        assert names.count("research_record_agent_decision") == 0
        assert all(turn.role in {"human", "system"} for turn in result.turns)
        assert working.attempts[0].implementation_ref.to_dict() == observed.implementation_pin
        assert working.attempts[0].report_ref.to_dict() == observed.report_pin
    else:
        assert result.attempts[0].status is AttemptStatus.SUCCEEDED
        assert names.count("research_record_agent_decision") == 1
        assert "research_get_component_attempt" in names[first_calls:]
        assert "coding_destroy_workspace" in names[first_calls:]
        assert [turn.role for turn in result.turns] == ["human", "strategy_engineering", "research_coordinator"]
        assert {pin.uri for pin in result.turns[1].context.evidence_refs} == {
            working.attempts[0].implementation_ref.uri, working.attempts[0].report_ref.uri}
        assert len(recovered_script.contexts) == 2
    assert all(trusted.role != "quant_methods_agent" for trusted, _ in observed.contexts)
    before = len(observed.calls)
    replay = anyio.run(replacement.run_turn, initial.conversation_id, initial.turns[0].turn_id)
    assert replay == result and len(observed.calls) == before
