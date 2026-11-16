"""Aggregate model deadline and transport cancellation contracts.

Subject: Shared identity/generation/repair deadline and retained failure charges.
Level: Adapter integration and deterministic unit contract.
Collaborators: Real clients/runner, controlled async delays and a loopback HTTP server.
Guarantees: Time cannot reset between physical operations; cancellation closes the socket.
Non-goals: Actual model inference, semantic qualification and graph recovery.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace

import anyio
import pytest

from trader_agents import (
    AgentRole, BudgetLedger, BudgetUsage, DataAgentTurn, LlmTokenUsage,
    StaticJsonLlmClient, StructuredModelRunner, development_model_profiles, first_slice_programs,
)
from trader_agents.mcp.policy import PolicyViolation
from trader_agents.model_runtime.client import (
    AsyncJsonHttpTransport, LlmConfiguration, LlmJsonRequest, LlmMessage, OllamaJsonLlmClient,
)
from tests.trader_agents.support.runtime_contracts import _budget, _correlation


def test_identity_and_generation_share_remaining_time() -> None:
    """A slow identity lookup reduces generation time instead of resetting it."""
    class Transport:
        async def get_json(self, *args, **kwargs):
            await asyncio.sleep(.04)
            return {"models": [{"name": "exact", "digest": "a" * 64}]}

        async def post_json(self, *args, **kwargs):
            assert 0 < kwargs["timeout_seconds"] < .07
            await asyncio.sleep(1)
            pytest.fail("expired generation returned")

    async def run():
        client = OllamaJsonLlmClient(LlmConfiguration(
            provider="ollama", model="exact", base_url="http://127.0.0.1", model_revision="a" * 64,
            timeout_seconds=.1,
        ), transport=Transport())
        with pytest.raises(TimeoutError):
            await client.complete_json(LlmJsonRequest(
                messages=(LlmMessage("user", "bounded"),), response_schema={"type": "object"},
            ))
    anyio.run(run)


def test_repair_shares_deadline_and_failed_call_stays_charged() -> None:
    """The second physical call has only the remainder and keeps failure usage."""
    class Delayed(StaticJsonLlmClient):
        async def complete_json_with_usage(self, request):
            await asyncio.sleep(.06)
            return await super().complete_json_with_usage(request)

    async def run():
        program = first_slice_programs().for_role(AgentRole.DATA_RESEARCH)
        profile = development_model_profiles().get(program.model_profile_id)
        ledger = BudgetLedger(_budget(), BudgetUsage(duration_ms=599_900))
        client = Delayed(({}, {}), (LlmTokenUsage(5, 2), LlmTokenUsage(7, 3)))
        with pytest.raises(TimeoutError):
            await StructuredModelRunner(client).invoke(
                program=program, profile=profile, output_type=DataAgentTurn,
                instruction="Choose one action", public_context={}, ledger=ledger,
                correlation=_correlation(program.program_id),
            )
        assert ledger.usage.model_calls == 2
        assert ledger.usage.duration_ms >= 599_990
        assert ledger.usage.input_tokens == 5
    anyio.run(run)


def test_overrun_is_retained_before_budget_failure() -> None:
    """Measured failed work remains visible even when it crosses the ceiling."""
    ledger = BudgetLedger(replace(_budget(), max_duration_seconds=1))
    with pytest.raises(PolicyViolation, match="duration"):
        ledger.record_model_call(input_tokens=2, output_tokens=3, duration_ms=1_025)
    assert ledger.usage == BudgetUsage(model_calls=1, input_tokens=2, output_tokens=3, duration_ms=1_025)
    with pytest.raises(PolicyViolation, match="duration"):
        ledger.ensure_model_call_available()


@pytest.mark.parametrize("cancel", [False, True])
def test_async_transport_closes_socket_on_timeout_or_cancellation(cancel: bool) -> None:
    """A real stalled loopback response cannot leave an abandoned HTTP worker."""
    async def run():
        connected, disconnected = asyncio.Event(), asyncio.Event()

        async def serve(reader, writer):
            try:
                await reader.readuntil(b"\r\n\r\n")
                connected.set()
                await reader.read()
                disconnected.set()
            finally:
                writer.close()
                await writer.wait_closed()

        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        async with server:
            port = server.sockets[0].getsockname()[1]
            task = asyncio.create_task(AsyncJsonHttpTransport().get_json(
                f"http://127.0.0.1:{port}/slow", headers={}, timeout_seconds=.3,
            ))
            await asyncio.wait_for(connected.wait(), 1)
            if cancel:
                task.cancel()
            with pytest.raises(asyncio.CancelledError if cancel else TimeoutError):
                await task
            await asyncio.wait_for(disconnected.wait(), 1)
    anyio.run(run)
