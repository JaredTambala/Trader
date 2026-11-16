"""Warmup requirements cannot enlarge delegated Data authority.

Subject: Exact observation-window admission for Data tool proposals.
Level: Unit boundary checks.
Collaborators: Real scope and proposal models and Data domain validator.
Guarantees: Nonzero warmup preserves approved boundaries for every scoped tool;
    equivalent UTC encodings remain valid and earlier queries are rejected.
Non-goals: Model interpretation, actual MCP effects, or history sufficiency for
    a particular downstream strategy.
"""

import pytest

from trader_agents import composite_data_scope_from_session
from trader_agents.contracts.domain import ToolCallProposal
from trader_agents.specialists.data_research import _validate_data_tool_scope
from tests.trader_agents.support.runtime_contracts import _session


@pytest.mark.parametrize(
    "tool_name",
    [
        "data_get_inventory",
        "data_summarize_quality",
        "data_ensure_loaded",
        "data_create_research_snapshot",
    ],
)
@pytest.mark.parametrize(
    "start,accepted",
    [
        ("2024-01-01T00:00:00Z", True),
        ("2023-12-31T19:00:00-05:00", True),
        ("2023-12-31T00:00:00Z", False),
    ],
)
def test_warmup_does_not_extend_approved_tool_window(tool_name, start, accepted):
    """A 24-bar requirement neither grants earlier access nor rejects equivalent UTC."""
    scope = composite_data_scope_from_session(_session())
    item = scope.items[0].model_copy(update={"warmup_bars": 24})
    scope = scope.model_copy(update={"items": [item]})
    proposal = ToolCallProposal(
        call_id="warmup-window",
        tool_name=tool_name,
        purpose="Inspect the approved window with a warmup requirement.",
        expected_evidence=["Exact scope coverage"],
        arguments={
            "symbols": item.symbols,
            "asset_class": item.asset_class,
            "timeframe": item.timeframe,
            "start": start,
            "end": item.end,
        },
    )
    if accepted:
        _validate_data_tool_scope(proposal, scope)
    else:
        with pytest.raises(ValueError, match="inside one exact approved scope item"):
            _validate_data_tool_scope(proposal, scope)
    assert proposal.arguments["start"] == start
    assert scope.items[0].start == "2024-01-01T00:00:00Z"
