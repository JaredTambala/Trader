"""Warmup cannot enlarge the approved Data observation window.

Subject: Native Data admission for scoped observation and acquisition tools.
Level: Agent/MCP contract.
Collaborators: Real framework, initialized MCP and Data services, with
    scripted model choices and a local empty event store.
Guarantees: Equivalent instants reach the tool unchanged and earlier dates fail
    under nonzero warmup, including during dry-run and snapshot operations.
Non-goals: Live model judgment and downstream strategy history sufficiency.
"""

from datetime import timedelta, timezone

import anyio
import pytest

from trader_research.data import DataEnsureLoadedPolicy
from trader_research.foundation import InMemoryResearchArtifactStore
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader_agents.support.native_data import (
    INVENTORY, LOAD, QUALITY, SNAPSHOT, SCOPE, START, conclusion, data_agent, data_request,
    dry_run, inventory, phase, quality, snapshot,
)
from tests.trader_agents.support.native_model import native_tool_call


@pytest.mark.parametrize("tool_name", [INVENTORY, QUALITY, LOAD, SNAPSHOT])
@pytest.mark.parametrize(("start", "accepted"), [
    (SCOPE["start"], True),
    (START.astimezone(timezone(timedelta(hours=-5))).isoformat(), True),
    ((START - timedelta(hours=1)).isoformat(), False),
])
def test_warmup_does_not_extend_approved_tool_window(tmp_path, tool_name, start, accepted):
    """The original start stays pinned regardless of displayed offset or warmup."""
    request = data_request(loading=True)
    calls = []
    steps = []
    if tool_name in {LOAD, SNAPSHOT}:
        steps = [inventory(), quality(), phase("remediate" if tool_name == LOAD else "review")]
    original_args = {
        LOAD: dry_run().tool_calls[0]["args"],
        SNAPSHOT: snapshot().tool_calls[0]["args"],
    }.get(tool_name, SCOPE)
    choice = native_tool_call(tool_name, {**original_args, "start": start}, call_id="warmup-window")
    steps.extend([choice, conclusion("partial")])
    events = DuckDBEventStore(str(tmp_path / "warmup.duckdb"))

    async def exercise():
        async with data_agent(events, InMemoryResearchArtifactStore(), request, steps, calls,
                              policy=DataEnsureLoadedPolicy(allow_data_loading=True)) as (agent, _):
            return await agent.run(**request)

    try:
        result = anyio.run(exercise)
    finally:
        events.close()

    assert request["scope"].items[0].warmup_bars == 2
    assert request["scope"].items[0].start == SCOPE["start"]
    prior_calls = [INVENTORY, QUALITY] if tool_name in {LOAD, SNAPSHOT} else []
    assert [name for name, _, _ in calls] == [*prior_calls, *([tool_name] if accepted else [])]
    if accepted:
        assert result.status.value == "partial", result.blockers
        assert calls[-1][1]["start"] == start
    else:
        assert result.status.value == "blocked"
        assert result.blockers[0].code == "data_scope_mismatch"
