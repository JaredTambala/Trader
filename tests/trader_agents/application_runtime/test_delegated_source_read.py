"""Subject: Delegation of an exact source read to Quantitative Methods.
Level: Conversation worker integration.
Collaborators: A controlled HTTP peer drives the real graph, scoped corpus and MCP transport.
Guarantees: Methods reads the passage and the Coordinator can verify the returned field binding.
Non-goals: Provider reliability, retrieval ranking and interpretation of arbitrary books.
"""

import anyio
import httpx
from dataclasses import replace

from trader_agents import development_model_profiles, first_slice_programs
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.model_runtime.profiles import NEMOTRON_ULTRA_MODEL_PROFILE_ID
from tests.trader_agents.application_runtime.support.conversation import (
    delegate,
    setup,
    start,
)
from tests.trader_agents.support.delegation_wire import WirePeer
from tests.trader_agents.support.native_model import native_final, native_tool_call
from tests.trader_research.governance.support.component_decisions import OWNER, SCOPE
from tests.trader_research.knowledge.test_component_evidence import corpus


def test_delegated_methods_source_read_returns_verifiable_fields(tmp_path):
    """Methods sees the actual passage and the Coordinator receives its verified field binding."""
    evidence, source, chunk = corpus(tmp_path, requested_by=OWNER, scope_id=SCOPE)

    def assign(public):
        call = delegate(public)
        task = call.tool_calls[0]["args"]["task"]
        task.update(
            work_kind="investigate",
            question="Find the documented lookback.",
            unresolved_fields=[],
        )
        return call

    def report(public):
        read = next(
            obs
            for obs in public["observations"]
            if obs["tool_name"] == "research_get_component_evidence"
        )
        assert read["summary"]["chunks"][0]["excerpt"] == chunk.text
        return native_final(
            "MethodsFinal",
            {
                "conclusion": {
                    "status": "partial",
                    "findings": ["The source specifies 63 sessions."],
                }
            },
        )

    def present(public):
        assert "parameters" in str(public["source_review"])
        return native_final(
            "AuthoringDecision",
            {
                "action": "reply",
                "summary": "The source specifies 63 sessions.",
                "criteria_applied": ["Verified source field"],
                "reviewed_delegation_ids": [
                    r["delegation_id"] for r in public["specialist_returns"]
                ],
            },
        )

    peer = WirePeer(
        [
            assign,
            lambda _: native_tool_call(
                "research_search_component_evidence",
                {"query": "lookback_sessions"},
                call_id="search",
            ),
            lambda _: native_tool_call(
                "research_get_component_evidence",
                {"source_id": source.source_id, "chunk_ids": [chunk.chunk_id]},
                call_id="read",
            ),
            report,
            present,
        ]
    )

    async def exercise():
        _, service, worker, _, _, calls = setup(
            [], component_evidence_provider=lambda _: evidence
        )
        profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
        async with open_chat_model(
            profile,
            environment={"TRADER_AGENTS_LLM_API_KEY": "offline-fixture"},
            transport=httpx.MockTransport(peer.reply),
        ) as model:
            worker.model = model
            worker.programs = first_slice_programs(model_profile_id=profile.profile_id)
            worker.policy = replace(worker.policy, model_profile_id=profile.profile_id)
            state = start(
                service, text="Look up the documented lookback in the selected source."
            )
            result = await worker.run_turn(
                state.conversation_id, state.turns[0].turn_id
            )
            assert result.turns[-1].text == "The source specifies 63 sessions.", [
                (t.role, t.text) for t in result.turns
            ]
            assert [
                (role, name)
                for role, name, _ in calls
                if name.endswith("component_evidence")
            ] == [
                ("quant_methods_agent", "research_search_component_evidence"),
                ("quant_methods_agent", "research_get_component_evidence"),
            ]

    anyio.run(exercise)
