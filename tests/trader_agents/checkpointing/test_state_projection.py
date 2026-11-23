"""Checkpoint contracts for bounded Agent state and in-process recovery.

Subject: Public checkpoint projection, thread isolation, redaction, digest stability, and replay-safe specialist continuation.
Level: In-process checkpoint contract.
Collaborators: Real checkpoint schemas, native Data and MCP, in-memory saver, and scripted model.
Guarantees: Stored state excludes raw content and fresh graph instances resume without repeating an accepted tool call.
Non-goals: PostgreSQL connections, coordinator decision recovery, live providers, and release qualification."""

from __future__ import annotations
import json
import anyio
from langgraph.checkpoint.memory import InMemorySaver
import pytest
from trader_agents import (
    AgentRole,
    ToolObservation,
    agent_checkpoint_digest,
    build_agent_checkpoint_state,
    coordinator_thread_config,
    checkpoint_safe_observation,
    specialist_thread_config,
    validate_agent_checkpoint_state,
)
from trader_agents.contracts.domain import BudgetUsage
from trader_agents.model_runtime.native_state import AgentInvocationPins, initial_agent_state
from tests.trader_agents.support.runtime_contracts import _session

from trader_research.foundation import InMemoryResearchArtifactStore
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader_agents.support.native_model import ScriptedChatModel
from tests.trader_agents.support.native_data import (
    INVENTORY, QUALITY, SNAPSHOT, conclusion, data_agent, data_request, inventory, phase, quality, seed_bars, snapshot,
)


def test_checkpoint_state_is_bounded_redacted_and_thread_isolated() -> None:
    """Operational resume state excludes raw/private content by construction."""
    session = _session()
    state = build_agent_checkpoint_state(
        session_id=session.session_id,
        session_digest=session.session_digest,
        branch_id="root",
        coordinator_program_id="research-coordinator-v25",
        model_profile_id=session.model_profile_id,
        tool_catalog_id=session.tool_catalog_id,
    )
    validate_agent_checkpoint_state(state)
    assert len(agent_checkpoint_digest(state)) == 64
    coordinator = coordinator_thread_config(session.session_id)["configurable"]
    specialist = specialist_thread_config(
        session_id=session.session_id,
        delegation_id="delegation-1",
    )["configurable"]
    assert coordinator["thread_id"] != specialist["thread_id"]
    assert coordinator["thread_id"].endswith(":coordinator")
    assert ":specialist:delegation-1" in specialist["thread_id"]
    unsafe = dict(state)
    unsafe["terminal_result"] = {"api_key": "not-allowed"}
    with pytest.raises(ValueError, match="forbidden"):
        validate_agent_checkpoint_state(unsafe)


def test_specialist_checkpoint_redacts_source_and_raw_command_output() -> None:
    """Specialist recovery stores hashes and refs, never complete source text."""
    session = _session()
    raw = ToolObservation(
        call_id="package-1",
        tool_name="coding_package_candidate",
        ok=True,
        command="coding_package_candidate",
        agent_owner="Strategy Engineering Agent",
        side_effect="read_only",
        summary={
            "candidate_package": {
                "package_id": "package-1",
                "source_code": "raise RuntimeError('must not persist')",
                "source_hash": "a" * 64,
                "content": "private candidate content",
                "stdout": "raw command output",
            }
        },
    )
    safe = checkpoint_safe_observation(raw)
    package = safe.summary["candidate_package"]
    assert package == {"package_id": "package-1", "source_hash": "a" * 64}

    pins = AgentInvocationPins(
        session_id=session.session_id, session_digest=session.session_digest,
        invocation_id="strategy-redaction", role=AgentRole.STRATEGY_ENGINEERING,
        program_id="strategy-engineering-v28", program_digest="b" * 64,
        model_profile_id=session.model_profile_id, model_profile_digest="c" * 64,
        tool_catalog_id=session.tool_catalog_id,
    )
    state = initial_agent_state(pins, {"observations": [safe.model_dump(mode="json")]})
    assert state["pins"] == pins.model_dump(mode="json")
    encoded = json.dumps(state)
    assert "must not persist" not in encoded
    assert "private candidate content" not in encoded
    assert "raw command output" not in encoded

    with pytest.raises(ValueError, match="inadmissible field"):
        initial_agent_state(pins, {"observations": [raw.model_dump(mode="json")]})
    for key in ("content", "excerpt", "raw_tool_payload", "public_rationale", "provider_credential"):
        with pytest.raises(ValueError, match="inadmissible field"):
            initial_agent_state(pins, {"observations": [{"summary": {key: "private"}}]})


@pytest.mark.parametrize(("reserved_tokens", "funded"), [(140_000, True), (65_000, False)],
                         ids=["funded", "exhausted"])
def test_data_specialist_recovers_in_fresh_instance_without_repeating_tool(tmp_path, reserved_tokens, funded) -> None:
    """Recovery keeps a completed inventory and the original charge for unobserved inference."""
    payload = data_request(reserved_tokens=reserved_tokens)
    config = specialist_thread_config(session_id=payload["session"].session_id,
                                      delegation_id=payload["delegation"].delegation_id)
    recorder = InMemorySaver()
    events = DuckDBEventStore(str(tmp_path / "recovery.duckdb"))
    artifacts = InMemoryResearchArtifactStore()
    seed_bars(events)
    first_calls, recovered_calls = [], []

    class ModelInterrupted(BaseException):
        pass

    class InterruptedModel(ScriptedChatModel):
        """Simulate process loss at the tool-bound model invocation boundary."""

        async def ainvoke(self, input, config=None, **kwargs):
            return self._generate(input, **kwargs).generations[0].message

    def interrupt(_):
        raise ModelInterrupted("private provider cancellation sentinel")

    async def exercise():
        with pytest.raises(BaseExceptionGroup) as caught:
            async with data_agent(events, artifacts, payload, [], first_calls) as (agent, _):
                model = InterruptedModel(model_name=payload["profile"].model, steps=[inventory(), interrupt])
                agent.model = model
                unexpected = await agent.run(**payload, checkpointer=recorder)
                pytest.fail(f"Data returned before the simulated provider interruption: {unexpected.blockers}")
        assert caught.value.subgroup(ModelInterrupted) is not None
        assert len(model.requests) == 2
        saved = (await recorder.aget_tuple(config)).checkpoint["channel_values"]
        assert saved["pending_command"] is None
        assert saved["budget_reservation"]["operation"] == "model"
        assert saved["role_state"]["checks"] == {"prices": [INVENTORY]}
        assert "private provider cancellation sentinel" not in repr(saved)
        charged = BudgetUsage.model_validate(saved["budget_usage"])

        steps = [quality(), phase("review"), snapshot(), conclusion("ready")] if funded else []
        async with data_agent(events, artifacts, payload, steps, recovered_calls) as (agent, model):
            result = await agent.run(**payload, checkpointer=recorder)
            assert len(model.requests) == len(steps)
        return result, charged

    try:
        result, charged = anyio.run(exercise)
    finally:
        events.close()
    assert [name for name, _, _ in first_calls] == [INVENTORY]
    if not funded:
        assert result.status.value == "blocked"
        assert result.blockers[0].code == "request_budget_exhausted"
        assert result.budget_used.total_tokens == charged.total_tokens
        assert not recovered_calls
    else:
        assert result.status.value == "ready", result.blockers
        assert [name for name, _, _ in recovered_calls] == [QUALITY, SNAPSHOT]
        assert result.budget_used.model_calls == 6
        assert result.budget_used.total_tokens > charged.total_tokens
