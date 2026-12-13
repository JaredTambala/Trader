"""Subject: A follow-up about a missing observation in a previously reviewed dataset.
Level: Coordinator and Data Research integration.
Collaborators: A controlled HTTP peer, real specialist graph and MCP tools, and local DuckDB bars.
Guarantees: The answer reuses the selected dataset and quality evidence, and replay avoids new work.
Non-goals: Downloading market data or evaluating a hosted model.
"""

from dataclasses import replace
from datetime import datetime, timedelta

import anyio
import pytest
import httpx
from langgraph.checkpoint.memory import InMemorySaver

from trader_agents import OperatorResponse, development_model_profiles
from trader_agents.checkpointing.domain import coordinator_thread_config
from trader_agents.model_runtime.profiles import NEMOTRON_ULTRA_MODEL_PROFILE_ID
from trader_agents.model_runtime.providers import open_chat_model
from trader_research.foundation import InMemoryResearchArtifactStore
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader_agents.support.coordinator_runtime import CoordinatorTools
from tests.trader_agents.support.delegation_wire import WirePeer
from tests.trader_agents.support.native_data import (
    data_agent,
    data_request,
    inventory,
    phase,
    quality,
    seed_bars,
    snapshot,
)
from tests.trader_agents.support.native_model import native_final
from tests.trader_agents.support.runtime_contracts import _task


@pytest.mark.parametrize("ask_again", [False, True])
def test_data_continues_the_reviewed_coverage_result(tmp_path, ask_again):
    """A read-only answer cites the original dataset and quality report and replays without a new operation."""
    anyio.run(_exercise, tmp_path, ask_again)


async def _exercise(tmp_path, ask_again):
    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    initial = "Report hourly coverage for the approved SPY and QQQ dataset."
    follow = "For that dataset, which hourly observation is missing for QQQ?"
    finding = "QQQ is missing its 2025-01-02 16:00 UTC hourly observation."
    payload = data_request(session_id="coverage-assignment")
    old = payload["session"]
    session = replace(
        old,
        objective=initial,
        success_definition="Identify coverage and answer the operator's follow-up.",
        model_profile_id=profile.profile_id,
        approval_policy={},
        implementation_specification=None,
        implementation_ref="research://implementation_version/existing-input",
        budget=replace(
            old.budget,
            max_model_calls=36,
            max_tokens=800_000,
            max_tool_calls=80,
            max_duration_seconds=1800,
            max_mutations=16,
            max_revisions=10,
        ),
    )

    def agenda(prior):
        task = _task(
            "gap-detail" if prior else "coverage",
            "data_research",
            mutation_requested=not prior,
            work_kind="investigate" if prior else "complete",
            scope_item_ids=["prices"],
        )
        task = task.model_copy(update={"question": follow if prior else initial})
        return native_final(
            "StrategyResearchAgenda",
            {
                "objective_summary": task.question,
                "material_ambiguities": [],
                "tasks": [task.model_dump(mode="json")],
            },
        )

    def conclude(public):
        if prior := public["assignment"]["previous_result"]:
            facts = [
                next(
                    fact
                    for fact in prior["findings"]
                    if fact.startswith("QQQ is missing")
                )
            ]
        else:
            snapshot = next(
                row["summary"]
                for row in public["observations"]
                if row["tool_name"] == "data_create_research_snapshot"
            )
            by_symbol = {
                r["symbol"]: r
                for r in snapshot["data_quality_report"]["symbols_detail"]
            }
            spy, qqq = by_symbol["SPY"], by_symbol["QQQ"]
            first_ts, last_ts = (
                datetime.fromisoformat(qqq[k]) for k in ("first_ts", "last_ts")
            )
            assert (
                spy["complete"]
                and qqq["bar_count"] == 2
                and qqq["missing_bar_count"] == 1
            )
            assert last_ts - first_ts == timedelta(hours=2)
            missing = first_ts + timedelta(hours=1)
            facts = [
                f"SPY has {spy['bar_count']} of {spy['expected_bar_count']} bars. QQQ has {qqq['bar_count']} of {qqq['expected_bar_count']}.",
                f"QQQ is missing its {missing:%Y-%m-%d %H:%M} UTC hourly observation.",
            ]
        return native_final(
            "SpecialistConclusion",
            {
                "status": "partial",
                "findings": facts,
                "answered_questions": [public["assignment"]["specialist_question"]],
                "evidence_refs": public["evidence_refs"],
            },
        )

    def review(public):
        returned = public["all_specialist_returns"][-1]
        done = len(public["all_specialist_returns"]) > 1 and not ask_again
        return native_final(
            "CoordinatorDecision",
            {
                "action": "conclude" if done else "ask_operator",
                "summary": returned["findings"][0],
                "reviewed_delegation_ids": [returned["delegation_id"]],
                "cited_evidence_refs": returned["evidence_refs"],
                "criteria_applied": ["Coverage of the exact dataset"],
                "operator_question": None
                if done
                else "Which coverage detail should I examine?",
                "permitted_next_actions": ["inspect the selected dataset"],
            },
        )

    peer = WirePeer(
        [
            lambda _: agenda(False),
            lambda _: inventory(),
            lambda _: quality(),
            lambda _: phase("review"),
            lambda _: snapshot(),
            conclude,
            review,
            lambda _: agenda(True),
            conclude,
            review,
        ]
    )
    events = DuckDBEventStore(str(tmp_path / "bars.duckdb"))
    seed_bars(events, variant="incomplete")
    store = InMemoryResearchArtifactStore()
    saver = InMemorySaver()
    calls = []
    async with open_chat_model(
        profile,
        environment={"TRADER_AGENTS_LLM_API_KEY": "offline-fixture"},
        transport=httpx.MockTransport(peer.reply),
    ) as model:
        async with data_agent(events, store, payload, [], calls, model=model) as (
            data,
            _,
        ):
            fixture = CoordinatorTools(store)
            async with fixture.runtime(
                session, [], checkpointer=saver, data=data
            ) as runtime:
                runtime.coordinator.model = model
                prompt = await runtime.start(session)
                peer.save(tmp_path, "data")
                config = coordinator_thread_config(session.session_id)

                async def checkpoint():
                    return (await saver.aget_tuple(config)).checkpoint["channel_values"]

                state = await checkpoint()
                assert state["pending_interrupt"], state.get("decision")
                (first,) = state["specialist_returns"]
                assert (
                    first["findings"][-1] == finding
                    and len(first["evidence_refs"]) == 2
                )
                (request_id,) = prompt.resume_schema["properties"]["result_request_id"]["enum"]
                assert request_id == first["delegation_id"]
                response = OperatorResponse(
                    approved=True,
                    answer=follow,
                    operator_id=session.operator_id,
                    result_request_id=request_id,
                )
                count = len(calls)
                before = len(peer.exchanges)
                with pytest.raises(ValueError, match="Choose one reviewed"):
                    await runtime.resume(session, response.model_copy(update={"result_request_id": None}))
                assert len(peer.exchanges) == before
                outcome = await runtime.resume(session, response)
                peer.save(tmp_path, "data")
                state = await checkpoint()
                assert state["decision"]["action"] == ("ask_operator" if ask_again else "conclude")
                assert len(state["specialist_returns"]) == 2, state.get("decision")
                second = state["specialist_returns"][-1]
                assert (
                    second["findings"] == [finding]
                    and first["evidence_refs"] == second["evidence_refs"]
                )
                peer.save_results(
                    tmp_path,
                    "data",
                    [(state, first["delegation_id"]), (state, second["delegation_id"])],
                )
                assert count == len(calls)
                before = len(peer.exchanges)
                replay = await runtime.resume(session, response)
                assert replay == outcome
                if ask_again:
                    offered = replay.resume_schema["properties"]["result_request_id"]["enum"]
                    assert offered == [second["delegation_id"]] and request_id not in offered
                    with pytest.raises(ValueError, match="Choose one reviewed"):
                        await runtime.resume(session, response.model_copy(update={"result_request_id": None}))
                    assert (await checkpoint())["specialist_returns"] == state["specialist_returns"]
                else:
                    assert replay.status == "completed"
                    assert replay.data_return.delegation_id == second["delegation_id"]
                assert len(peer.exchanges) == before and len(calls) == count
