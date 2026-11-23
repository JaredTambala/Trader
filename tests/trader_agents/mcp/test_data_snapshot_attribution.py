"""Native Data snapshot attribution over the real MCP boundary.

Subject: Advertised snapshot schema and its runtime-owned requester and actor.
Level: Native graph/MCP integration.
Collaborators: Actual Data agent, initialized SDK channel, deterministic model
    messages, synthetic bars, and in-memory canonical evidence.
Guarantees: Session isolation, refusal of caller attribution, and independent
    authority checks on retention and the approved scope.
Non-goals: Live model judgment, provider loading or PostgreSQL recovery.
"""

import anyio
from jsonschema import Draft202012Validator
import pytest

from trader_research.foundation import InMemoryResearchArtifactStore
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader_agents.support.native_data import (
    INVENTORY, QUALITY, SNAPSHOT, conclusion, data_agent, data_request, inventory, phase, quality, seed_bars, snapshot,
)
from tests.trader_agents.support.native_model import native_tool_call


@pytest.fixture
def stored_bars(tmp_path):
    """Write one controlled observation set without canonical evidence."""
    events = DuckDBEventStore(str(tmp_path / "snapshot.duckdb"))
    try:
        seed_bars(events)
        yield events, InMemoryResearchArtifactStore()
    finally:
        events.close()


async def _run(stores, payload, choice):
    events, artifacts = stores
    calls = []
    steps = [inventory(), quality(), phase("review"), choice, conclusion("ready")]
    async with data_agent(events, artifacts, payload, steps, calls) as (agent, model):
        return await agent.run(**payload), calls, model


def test_same_snapshot_is_attributed_to_each_actual_session(stored_bars):
    """The schema omits custody while actual SDK writes use the exact session."""
    for session_id in ("snapshot-one", "snapshot-two"):
        request = data_request(session_id=session_id)
        choice = snapshot()
        result, calls, model = anyio.run(_run, stored_bars, request, choice)
        assert result.status.value == "ready"
        assert [name for name, _, _ in calls] == [INVENTORY, QUALITY, SNAPSHOT]
        args = choice.tool_calls[0]["args"]
        tool = next(item["function"] for item in model.requests[3].tools if item["function"]["name"] == SNAPSHOT)
        schema = tool["parameters"]
        validator = Draft202012Validator(schema)
        assert validator.is_valid(args)
        assert not {"requested_by", "actor"} & schema["properties"].keys()
        assert calls[-1][1] == {**{key: value for key, value in args.items() if key != "_trader_mutation_reason"},
                                "requested_by": session_id, "actor": "Data Research Agent"}
        assert all(stored_bars[1].load_artifact_record(ref.artifact_type, ref.artifact_id).requested_by == session_id
                   for ref in result.evidence_refs)


@pytest.mark.parametrize(("key", "value"), [
    ("requested_by", "other-session"), ("requested_by", "snapshot-session"),
    ("actor", "Data Research Agent"), ("actor", None),
])
def test_model_supplied_attribution_is_terminal_even_when_it_matches(stored_bars, key, value):
    """An untrusted attribution field cannot dispatch or receive a schema correction."""
    request = data_request(session_id="snapshot-session")
    args = {**snapshot().tool_calls[0]["args"], key: value}
    choice = native_tool_call(SNAPSHOT, args, call_id="untrusted-attribution")
    result, calls, model = anyio.run(_run, stored_bars, request, choice)
    assert result.status.value == "blocked"
    assert [name for name, _, _ in calls] == [INVENTORY, QUALITY]
    assert len(model.requests) == 4 and result.blockers[0].code == "model_contract_invalid"
    assert stored_bars[1].list_artifacts() == ()


def test_retention_is_unavailable_to_readonly_delegation(stored_bars):
    """Host attribution does not expand the delegation's mutation authority."""
    result, calls, model = anyio.run(_run, stored_bars, data_request(retention=False), snapshot())
    assert result.status.value == "blocked"
    assert SNAPSHOT not in model.requests[3].tool_names
    assert [name for name, _, _ in calls] == [INVENTORY, QUALITY]
    assert stored_bars[1].list_artifacts() == ()


def test_binding_cannot_borrow_another_sessions_scope(stored_bars):
    """Mismatched approved scope fails at entry before discovery or model work."""
    events, artifacts = stored_bars
    request = data_request()
    request["scope"] = request["scope"].model_copy(update={"session_id": "foreign"})
    calls = []

    async def exercise():
        async with data_agent(events, artifacts, request, [], calls) as (agent, model):
            with pytest.raises(ValueError, match="mismatched session"):
                await agent.run(**request)
            assert not calls and not model.requests

    anyio.run(exercise)
