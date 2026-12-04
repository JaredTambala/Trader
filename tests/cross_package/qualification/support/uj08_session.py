"""Real session lifecycle and fresh-process pause recovery for UJ-08."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
import json
import os
import sys
from typing import Any

from pydantic import PrivateAttr

from trader_agents import (
    AgentEventEmitter, AgentRole, OperatorInterruption, OperatorResponse,
    development_model_profiles, first_slice_programs, open_postgres_checkpointer,
)
from trader_agents.model_runtime.profiles import NEMOTRON_ULTRA_MODEL_PROFILE_ID
from trader_agents.mcp.client import McpSessionBinding, open_stdio_role_session
from tests.cross_package.qualification.support.local_data_loop import compose_data_runtime
from tests.cross_package.qualification.support.local_data_replay import NoExternalWork
from tests.trader_agents.support.native_model import ScriptedChatModel, native_final
from tests.trader_agents.support.runtime_contracts import _session
from tests.cross_package.qualification.support.uj08_campaign import (
    REPO_ROOT,
    checkout_commit,
)
from tests.cross_package.qualification.support.realistic_optimization_fixture import (
    build_realistic_optimization_fixture,
)


class PausedModel(ScriptedChatModel):
    """Hold one native model invocation until the owning runtime interrupts it."""

    _entered: asyncio.Event = PrivateAttr(default_factory=asyncio.Event)

    async def ainvoke(self, input, config=None, **kwargs):
        """Expose the active call to the operator fixture without a provider."""
        self._entered.set()
        await asyncio.Event().wait()


def campaign_session():
    """Build the exact approved UJ-08 scope without initializing a runtime."""
    base_session = _session(session_id="workflow-uj08-real")
    # Both the paused caller and its replacement are scripted. Use the same
    # bounded profile in both processes to fund the full Coordinator context.
    programs = first_slice_programs(model_profile_id=NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    program = programs.for_role(AgentRole.RESEARCH_COORDINATOR)
    profile_id = program.model_profile_id
    profile = development_model_profiles().get(profile_id)
    # Fund the unobserved original grant, fresh planning, and review.
    token_budget = 3 * (1 + program.max_schema_repairs) * profile.context_window_tokens
    fixture_scope = dict(base_session.scope_envelope["data_scope"])
    fixture_scope["scope_id"] = "uj08-session-scope"
    selection = build_realistic_optimization_fixture().selection
    fixture_scope["items"] = [
        {
            **fixture_scope["items"][0],
            "symbols": ["ALPHA", "BETA", "GAMMA"],
            "asset_class": "stocks",
            "timeframe": "1Hour",
            "start": selection.start.isoformat(),
            "end": selection.end.isoformat(),
            "permitted_providers": ["fixture"],
            "requirement_sources": ["UJ-08 retained operator brief"],
        }
    ]
    return replace(
        base_session,
        budget=replace(base_session.budget, max_tokens=token_budget),
        model_profile_id=profile_id,
        agent_program_ids=tuple(programs.for_role(role).program_id for role in AgentRole),
        operator_id="operator:jared",
        objective="Review the approved experiment and its independent-evidence blockers.",
        success_definition="Retain exact evidence and ask the human when independent review is unavailable.",
        scope_envelope={"data_scope": fixture_scope},
        implementation_specification={
            **base_session.implementation_specification,
            "repository_revision": checkout_commit(),
        },
    )


@asynccontextmanager
async def campaign_runtime(dsn: str, saver: Any, *, model=None):
    """Compose the native Coordinator with a real persistent UJ-08 MCP session."""
    session = campaign_session()
    programs = first_slice_programs(model_profile_id=session.model_profile_id)
    profiles = development_model_profiles()
    if model is None:
        model = ScriptedChatModel(
            model_name=profiles.get(session.model_profile_id).model,
            steps=[
                native_final("StrategyResearchAgenda", {
                    "objective_summary": session.objective,
                    "material_ambiguities": [
                        "Independent review of the approved single-backtest scope is unavailable."
                    ],
                    "tasks": [],
                }),
                native_final("CoordinatorDecision", {
                    "action": "ask_operator",
                    "summary": "Independent review is required before a stronger claim.",
                    "reviewed_delegation_ids": [],
                    "cited_evidence_refs": [],
                    "criteria_applied": ["Preserve independent evidence blockers."],
                    "affected_task_ids": [],
                    "operator_question": "Review the retained blocked outcome before authorising more research.",
                    "blockers": [],
                    "permitted_next_actions": ["answer or cancel"],
                }),
            ],
        )
    async with open_stdio_role_session(
        role=AgentRole.RESEARCH_COORDINATOR, command=sys.executable,
        args=["-m", "tests.cross_package.qualification.support.mcp_uj08_server"],
        cwd=REPO_ROOT, env={**os.environ, "UJ08_DSN": dsn}, read_timeout_seconds=60,
    ) as coordinator_binding:
        unused = NoExternalWork()
        runtime = compose_data_runtime(
            coordinator_binding=coordinator_binding,
            data_binding=McpSessionBinding(unused, AgentRole.DATA_RESEARCH, 60),
            strategy_binding=McpSessionBinding(unused, AgentRole.STRATEGY_ENGINEERING, 60),
            model=model, programs=programs, profiles=profiles, checkpointer=saver, emitter=AgentEventEmitter(),
        )
        yield runtime, session


async def pause_session(dsn: str, client: Any) -> dict[str, Any]:
    """Interrupt real active work and leave a durable operator-owned pause."""
    from tests.cross_package.qualification.support.uj08_campaign import call

    session = campaign_session()
    profile = development_model_profiles().get(session.model_profile_id)
    gate = PausedModel(model_name=profile.model, steps=[])
    async with (
        open_postgres_checkpointer(dsn=dsn, setup=True) as saver,
        campaign_runtime(dsn, saver, model=gate) as (runtime, session),
    ):
        await call(
            client, "research_create_agent_session", {"session": session.to_dict()}
        )
        running = asyncio.create_task(runtime.start(session))
        entered = asyncio.create_task(gate._entered.wait())
        try:
            await asyncio.wait((running, entered), timeout=30, return_when=asyncio.FIRST_COMPLETED)
            if running.done():
                raise AssertionError(f"Session ended before the pause point: {running.result()!r}")
            assert entered.done(), "Session did not enter the scripted model"
            paused = await runtime.interrupt(
                session,
                OperatorInterruption(
                    operator_id=session.operator_id,
                    reason="Review the exact approved experiment before continuing.",
                ),
            )
            assert paused.kind == "operator_pause"
            assert running.cancelled()
            inspected = await runtime.inspect(session)
            assert inspected["status"] == "awaiting_operator"
            return {
                "session_id": session.session_id,
                "branch_id": inspected["branch_id"],
                "kind": paused.kind,
            }
        finally:
            entered.cancel()
            if not running.done():
                running.cancel()
            await asyncio.gather(running, entered, return_exceptions=True)


async def resume_session(dsn: str) -> dict[str, Any]:
    """Resume the same paused graph from a new process using public authority."""
    async with (
        open_postgres_checkpointer(dsn=dsn) as saver,
        campaign_runtime(dsn, saver) as (runtime, session),
    ):
        prior = await runtime.inspect(session)
        assert prior["pending_interrupt"]["kind"] == "operator_pause"
        try:
            await runtime.resume(
                session,
                response=OperatorResponse(
                    approved=True,
                    answer="Unauthorized continuation",
                    operator_id="foreign-operator",
                ),
            )
        except ValueError as exc:
            assert "operator response identity" in str(exc)
        else:
            raise AssertionError("Foreign resume authority must fail closed")
        resumed = await runtime.resume(
            session,
            response=OperatorResponse(
                approved=True,
                answer="Continue only within the existing approved protocol.",
                operator_id=session.operator_id,
            ),
        )
        after = await runtime.inspect(session)
        assert after["branch_id"] == prior["branch_id"]
        assert after["operator_response"] == {}  # Accepted input is consumed once.
        assert after["status"] == "awaiting_operator"
        assert resumed.kind == "operator_clarification_required"
        return {
            "session_id": session.session_id,
            "branch_id": after["branch_id"],
            "status": after["status"],
            "decision_receipt_ref": after["decision_receipt_ref"],
            "model_calls": len(runtime.coordinator.model.requests),
        }


def main() -> None:
    """Apply one real fresh-process resume without retaining private model data."""
    from tests.cross_package.qualification.support.mcp_uj08_server import campaign_dsn

    print(json.dumps(asyncio.run(resume_session(campaign_dsn())), sort_keys=True))


if __name__ == "__main__":
    main()
