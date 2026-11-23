"""Controlled bars and native model choices for the real Data MCP boundary."""

from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from mcp.shared.memory import create_connected_server_and_client_session

from trader.market_data.domain import CryptoBarEvent
from trader_agents import (
    AgentRole, DataResearchAgent, build_delegation, composite_data_scope_from_session,
    development_model_profiles, first_slice_programs, first_slice_tool_catalogue,
)
from trader_agents.mcp.client import McpSessionBinding
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.runtime.server import create_server
from trader_research.data import DataEnsureLoadedPolicy
from tests.trader_agents.support.native_model import ScriptedChatModel, native_final, native_tool_call
from tests.trader_agents.support.runtime_contracts import _session, _task

SCOPE = {
    "symbols": ["BTC/USD", "ETH/USD"], "asset_class": "crypto", "timeframe": "1h",
    "start": "2025-01-01T00:00:00+00:00", "end": "2025-01-01T02:00:00+00:00",
}
START = datetime(2025, 1, 1, tzinfo=timezone.utc)
LOAD = "data_ensure_loaded"
INVENTORY = "data_get_inventory"
QUALITY = "data_summarize_quality"
SNAPSHOT = "data_create_research_snapshot"


def seed_bars(events, *, variant="complete", source="native_data_fixture"):
    """Populate the controlled interval with explicit fixture observations."""
    for symbol in SCOPE["symbols"]:
        for index in range(3):
            if variant == "absent" or variant == "incomplete" and (symbol, index) == ("ETH/USD", 1):
                continue
            ts = START + timedelta(hours=index)
            if variant == "nonfinite" and symbol == "ETH/USD" and index == 1:
                close = float("nan")
            else:
                close = 101.0
            event = CryptoBarEvent(symbol=symbol, timeframe="1Hour", ts=ts, ingested_at=ts, open=100.0,
                                   high=102.0, low=99.0, close=close, volume=10.0, trade_count=1,
                                   vwap=100.0, source=source)
            events.record_event(event.table_name, event.to_payload())
            if variant == "duplicate" and symbol == "ETH/USD" and index == 1:
                duplicate = replace(event, source="native_data_duplicate", ingested_at=ts + timedelta(seconds=1))
                events.record_event(duplicate.table_name, duplicate.to_payload())


def data_request(*, loading=False, retention=True, session_id="session-foundation",
                 reserved_duration_ms=300_000, reserved_tokens=96_000):
    """Pin the bounded approved scope, warmup and one real usable Data grant."""
    session = _session(session_id=session_id)
    scope = composite_data_scope_from_session(session)
    item = scope.items[0].model_copy(update={**SCOPE, "warmup_bars": 2})
    scope = scope.model_copy(update={"items": [item], "loading_approved": loading})
    program = first_slice_programs().for_role(AgentRole.DATA_RESEARCH)
    profile = development_model_profiles().get(program.model_profile_id)
    session = replace(
        session, model_profile_id=profile.profile_id, scope_envelope={"data_scope": scope.model_dump(mode="json")},
        budget=replace(session.budget, max_model_calls=16, max_tool_calls=18, max_tokens=reserved_tokens,
                       max_mutations=10, max_revisions=5),
    )
    delegation = build_delegation(
        session_id=session.session_id, branch_id="native-data", task=_task("data", "data_research"),
        required_input_refs=[], permitted_side_effects=["read_only", "local_mutating"] if retention else ["read_only"],
        reserved_model_calls=16, reserved_tool_calls=18, reserved_tokens=reserved_tokens,
        reserved_duration_ms=reserved_duration_ms, reserved_mutations=10, reserved_revisions=5, attempt=1,
    )
    return {"session": session, "delegation": delegation, "scope": scope, "program": program, "profile": profile}


def inventory(token="inventory", **overrides):
    """Request an actual inventory over the chosen bounded window."""
    return native_tool_call(INVENTORY, {**SCOPE, **overrides}, call_id=token)


def quality(token="quality"):
    """Request an actual quality recheck."""
    return native_tool_call(QUALITY, SCOPE, call_id=token)


def phase(target):
    """Choose one explicit native Data phase transition."""
    return native_tool_call("data_change_phase", {"next_phase": target}, call_id=target)


def snapshot():
    """Ask to retain the checked scope under host-provided ownership."""
    return native_tool_call(SNAPSHOT, {**SCOPE, "_trader_mutation_reason": "Retain exact Data scope evidence."},
                            call_id="snapshot")


def dry_run():
    """Plan the bounded provider load without obtaining observations."""
    return native_tool_call(LOAD, {**SCOPE, "mode": "backfill", "dry_run": True, "provider": "alpaca",
                                  "_trader_mutation_reason": "Price the approved provider load."}, call_id="plan")


def execute_load(request):
    """Use the actual retained plan ID, never a fabricated fixture ID."""
    plan_id = request.public_context["acquisition_plan"]["plan_id"]
    return native_tool_call(LOAD, {**SCOPE, "mode": "backfill", "dry_run": False, "provider": "alpaca",
                                  "acquisition_plan_id": plan_id, "_trader_mutation_reason": "Fill the approved gap."},
                            call_id="load")


def conclusion(status):
    """Cite only canonical Data snapshot refs that the agent really observed."""
    def reply(request):
        refs = [ref for ref in request.public_context["evidence_refs"]
                if ref["artifact_type"] in {"dataset_manifest", "data_quality_report"}]
        return native_final("SpecialistConclusion", {"status": status, "evidence_refs": refs})
    return reply


@asynccontextmanager
async def data_agent(events, artifacts, payload, steps, calls, *, policy=None, after_call=None, emitter=None, model=None):
    """Open actual Data MCP through the initialized SDK, replacing only model choice."""
    environment = replace(load_local_environment("env.template"), allow_data_loading=policy is not None,
                          allow_symbol_provider_discovery=False)
    server = create_server(
        environment, event_store_provider=lambda: events, research_artifact_store_provider=lambda: artifacts,
        data_loading_policy=policy or DataEnsureLoadedPolicy(),
    )
    async with create_connected_server_and_client_session(server) as session:
        actual_call = session.call_tool

        async def record(name, arguments=None, **kwargs):
            result = await actual_call(name, arguments, **kwargs)
            calls.append((name, arguments, result.structuredContent))
            if after_call is not None:
                after_call(name, arguments, result.structuredContent)
            return result

        session.call_tool = record
        if model is None:
            model = ScriptedChatModel(model_name=payload["profile"].model, steps=list(steps))
        options = {} if emitter is None else {"event_emitter": emitter}
        yield DataResearchAgent(model=model, mcp_binding=McpSessionBinding(session, AgentRole.DATA_RESEARCH, 2),
                                tool_catalogue=first_slice_tool_catalogue(), **options), model
