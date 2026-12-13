"""Lifecycle contracts for the Research Coordinator graph.

Subject: Parallel dispatch, hard joins, canonical review, interruption and receipt recovery.
Level: In-process coordination workflow.
Collaborators: Real Coordinator, SDK MCP, canonical storage and checkpoints. A native model fixture scripts
decisions and independent typed handoffs isolate the parent scheduler from specialist model behavior.
Guarantees: One parent writer joins exact returns, verifies evidence, and commits one replay-safe decision.
Non-goals: Live model quality, specialist construction mechanics and PostgreSQL durability.
"""

from dataclasses import dataclass
import asyncio

import anyio
from langgraph.checkpoint.memory import InMemorySaver
import pytest

from trader_agents import AgentRole, CanonicalEvidenceRef, OperatorResponse, RecordingTraceSink, coordinator_thread_config
from trader_agents.contracts.domain import BudgetUsage, SpecialistConclusion, build_specialist_return
from tests.trader_agents.support.coordinator_runtime import CoordinatorTools, clarification_steps, lifecycle_session
from tests.trader_agents.support.native_model import native_final
from tests.trader_agents.support.runtime_contracts import _task


@dataclass
class _Handoff:
    references: list[CanonicalEvidenceRef]
    entered: dict[str, asyncio.Event]
    delegates: dict[str, str]

    async def run(self, *, session, delegation, program, profile, **_):
        """Model a completed specialist port while enforcing a dual-role rendezvous."""
        role = delegation.task.role
        self.delegates[role] = delegation.delegation_id
        self.entered[role].set()
        await asyncio.gather(*(ready.wait() for ready in self.entered.values()))
        return build_specialist_return(
            delegation=delegation, role=role, program_id=program.program_id, model_profile_id=profile.profile_id,
            tool_catalog_id=session.tool_catalog_id, conclusion=SpecialistConclusion(
                status="ready", findings=["This test handoff supplies exact retained evidence."], evidence_refs=self.references),
            budget_used=BudgetUsage(model_calls=1), available_evidence_refs=self.references,
        )


def _canonical_reference(tools, kind, owner):
    record = tools.artifacts.save_artifact(artifact_type=kind, artifact_id=f"test-{kind}", domain_owner=owner,
        producer_tool="test_fixture", payload={"fixture": kind}, status="passed")
    return CanonicalEvidenceRef(artifact_type=kind, artifact_id=record.artifact_id, domain_owner=owner,
        uri=record.uri, payload_sha256=record.reference().metadata["payload_sha256"])


def test_coordinator_graph_parallel_joins_verifies_and_concludes() -> None:
    """Both independently dispatched specialists rejoin one writer before a grounded conclusion."""
    session = lifecycle_session("session-parallel-join")
    tools = CoordinatorTools()
    refs = [_canonical_reference(tools, kind, owner) for kind, owner in (
        ("dataset_manifest", "Data"), ("data_quality_report", "Data"),
        ("implementation_version", "Experiments"), ("implementation_validation_report", "Experiments"),
    )]
    tasks = [_task("data", "data_research", scope_item_ids=["prices"]), _task("strategy", "strategy_engineering")]
    delegates = {}
    traces = RecordingTraceSink()

    def review(request):
        public = request.public_context
        assert public["session"]["implementation_specification"] == session.implementation_specification
        assert public["scope_contracts"]["data_scope"] == session.scope_envelope["data_scope"]
        assert public["authority_facts"]["data_evidence_retention"]["authorized"] is True
        assert {artifact["reference"]["uri"] for artifact in public["verified_artifacts"]} == {ref.uri for ref in refs}
        for artifact in public["verified_artifacts"]:
            assert "producer_tool" not in artifact
            assert ("payload" in artifact) is (artifact["reference"]["domain_owner"] == "Data")
        assert {item["delegation_id"] for item in public["all_specialist_returns"]} == set(delegates.values())
        return native_final("CoordinatorDecision", {
            "action": "conclude", "summary": "The approved scope and admitted strategy have exact evidence.",
            "reviewed_delegation_ids": list(delegates.values()), "cited_evidence_refs": [r.model_dump(mode="json") for r in refs],
            "criteria_applied": ["complete Data scope and independent strategy admission"],
            "affected_task_ids": [task.task_id for task in tasks],
        })

    async def exercise():
        roles = {r.value: asyncio.Event() for r in (AgentRole.DATA_RESEARCH, AgentRole.STRATEGY_ENGINEERING)}
        async with tools.runtime(
            session, (native_final("StrategyResearchAgenda", {
                "objective_summary": "Assess the supported evidence for the research session.",
                "material_ambiguities": [], "tasks": [task.model_dump(mode="json") for task in tasks],
            }), review), trace_sink=traces,
            data=_Handoff(refs[:2], roles, delegates), strategy=_Handoff(refs[2:], roles, delegates),
        ) as runtime:
            with anyio.fail_after(10):
                result = await runtime.start(session)
            assert result.status == "completed"
            assert result.data_return is not None and result.strategy_return is not None
            assert set(result.decision.cited_evidence_refs) == set(refs)
            assert result.budget_used.model_calls == 4
            assert len(runtime.coordinator.model.requests) == 2
            graph = runtime.coordinator.build_graph(session=session, checkpointer=runtime.checkpointer)
            saved = await graph.aget_state(coordinator_thread_config(session.session_id))
            assert "verified_artifacts" not in saved.values

    anyio.run(exercise)
    assert tools.tool_calls.count("research_read_artifact") == 4
    assert len(tools.decision_payloads) == 1
    names = {span["name"] for span in traces.spans}
    assert {"agent.mcp.research_read_artifact", "agent.mcp_result.research_read_artifact",
            "agent.coordinator.commit_decision"} <= names
    assert all(span["attributes"]["trader.session_id"] == session.session_id for span in traces.spans)
    assert all("prompt" not in str(span) for span in traces.spans)


def test_coordinator_interrupt_resumes_with_a_fresh_graph_instance() -> None:
    """One typed answer resumes the exact retained Coordinator thread."""
    tools = CoordinatorTools()
    session = lifecycle_session("session-coordinator-review-resume")
    agenda, ask = clarification_steps()

    def stop(request):
        assert request.public_context["operator_response"]["answer"] == "Stop; do not add a rule."
        return native_final("CoordinatorDecision", {
            "action": "stop_fail_closed", "summary": "The operator declined to add a material rule.",
            "reviewed_delegation_ids": [], "cited_evidence_refs": [], "affected_task_ids": [],
            "criteria_applied": ["retain immutable session meaning"],
            "blockers": [{"code": "material_rule_unapproved", "message": "The operator declined a new rule."}],
        })

    async def exercise():
        async with tools.runtime(session, (agenda, ask)) as runtime:
            assert (await runtime.start(session)).kind == "operator_clarification_required"
            saver = runtime.checkpointer
        async with tools.runtime(session, (agenda, stop), checkpointer=saver) as replacement:
            result = await replacement.resume(session, OperatorResponse(
                approved=False, answer="Stop; do not add a rule.", operator_id=session.operator_id))
            assert result.status == "blocked"
            assert result.decision.action.value == "stop_fail_closed"

    anyio.run(exercise)
    assert len(tools.decision_payloads) == 2


def test_coordinator_replays_checkpointed_decision_after_lost_receipt_response() -> None:
    """A lost canonical acknowledgement cannot cause a second provider decision."""
    tools = CoordinatorTools()
    session = lifecycle_session("session-coordinator-receipt-recovery")
    saver = InMemorySaver()

    def lose_reply(_receipt):
        if len(tools.decision_payloads) == 1:
            raise asyncio.CancelledError()

    async def exercise():
        tools.after_decision = lose_reply
        async with tools.runtime(session, clarification_steps(), checkpointer=saver) as runtime:
            with pytest.raises(asyncio.CancelledError):
                await runtime.start(session)
            assert len(runtime.coordinator.model.requests) == 2
        async with tools.runtime(session, (), checkpointer=saver) as replacement:
            assert (await replacement.start(session)).kind == "operator_clarification_required"
            assert not replacement.coordinator.model.requests

    anyio.run(exercise)
    assert len(tools.decision_payloads) == 2 and tools.decision_payloads[0] == tools.decision_payloads[1]


def test_native_schema_correction_has_reserved_time_after_slow_first_response(monkeypatch):
    """A charged near-timeout schema rejection leaves the documented repair allowance available."""
    from trader_agents.model_runtime import middleware
    from trader_agents import development_model_profiles

    session = lifecycle_session("session-slow-schema-correction")
    tools = CoordinatorTools()
    agenda, ask = clarification_steps()
    profile = development_model_profiles().get(session.model_profile_id)
    elapsed = [100.0]
    monkeypatch.setattr(middleware, "perf_counter", lambda: elapsed[0])

    def malformed(_request):
        elapsed[0] += profile.timeout_seconds - 1
        return native_final("StrategyResearchAgenda", {})

    async def exercise():
        async with tools.runtime(session, (malformed, agenda, ask)) as runtime:
            result = await runtime.start(session)
            assert result.kind == "operator_clarification_required"
            assert len(runtime.coordinator.model.requests) == 3
            graph = runtime.coordinator.build_graph(session=session, checkpointer=runtime.checkpointer)
            checkpoint = await graph.aget_state(coordinator_thread_config(session.session_id))
            assert checkpoint.values["budget_usage"]["model_calls"] == 3
            assert checkpoint.values["budget_usage"]["duration_ms"] >= (profile.timeout_seconds - 1) * 1000

    anyio.run(exercise)
