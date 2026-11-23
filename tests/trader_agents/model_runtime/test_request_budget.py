"""Check prepared and physical request admission without contacting a provider.

Subject: Token exposure at the native provider boundary.
Level: Adapter contract, using real SDK serialization and mocked HTTP.
Collaborators: Native Nemotron adapter, HTTPX, and the request allowance context.
Guarantees: Small requests avoid full-window holds; oversized or uncapped requests
    fail before dispatch; only sizes enter context diagnostics.
Non-goals: Exact provider tokenization, model quality, or numerical qualification.
"""

import asyncio
import json

import httpx
import pytest
from langchain_core.messages import HumanMessage

from trader_agents.model_runtime.profiles import NEMOTRON_ULTRA_MODEL_PROFILE_ID, development_model_profiles
from trader_agents.model_runtime.providers import capture_model_response, open_chat_model
from trader_agents.model_runtime.request_budget import context_breakdown, request_token_allowance, wire_input_bound


@pytest.mark.parametrize("text,admitted", [("Read this bounded request.", True), ("large input " * 2_000, False)])
def test_actual_request_must_fit_saved_allowance_before_network(text, admitted):
    """The exact SDK body, not a character estimate, is checked before physical dispatch."""
    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    seen = []

    def network(request):
        seen.append(request)
        # Deliberately lose the response: this test inspects dispatch admission.
        raise httpx.ReadError("response lost")

    async def invoke():
        async with open_chat_model(profile, environment={"TRADER_AGENTS_LLM_API_KEY": "fixture"},
                                   transport=httpx.MockTransport(network)) as model:
            with capture_model_response() as capture, request_token_allowance(15_000):
                with pytest.raises(Exception):
                    await model.ainvoke([HumanMessage(text)])
                assert capture.submitted is admitted

    asyncio.run(invoke())
    assert len(seen) == int(admitted)
    if admitted:
        assert wire_input_bound(seen[0].content) < profile.context_window_tokens
        assert json.loads(seen[0].content)["max_tokens"] == profile.max_output_tokens


def test_context_breakdown_distinguishes_instructions_tools_and_work_without_text():
    """Per-field sizes identify duplication without saving prompts, code or credentials."""
    body = {"messages": [{"role": "system", "content": "private-system-canary"},
        {"role": "user", "content": json.dumps({"brief": "private-brief-canary", "observations": ["private-code-canary"]})}],
        "tools": [{"name": "private-tool-canary"}]}
    report = context_breakdown(body)
    assert set(report["public_field_bytes"]) == {"brief", "observations"}
    assert report["tool_schema_bytes"] > 0
    assert "canary" not in json.dumps(report)


def test_media_cannot_bypass_text_accounting():
    """An image URL cannot be budgeted as only its few transport bytes."""
    with pytest.raises(ValueError, match="text messages only"):
        wire_input_bound(json.dumps({"messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": "https://example.invalid/image.png"}},
        ]}]}).encode())


def test_review_output_limit_is_enforced_even_when_input_has_room():
    """Unused input headroom cannot pay for a longer unapproved review response."""
    from trader_agents.mcp.policy import PolicyViolation
    from trader_agents.model_runtime.request_budget import validate_wire_allowance

    body = b'{"messages": [{"role": "user", "content": "Review the checked result."}]}'
    with request_token_allowance(50_000, output_limit=3_072):
        assert validate_wire_allowance(body, output_tokens=3_072) == wire_input_bound(body)
        with pytest.raises(PolicyViolation, match="admitted token allowance"):
            validate_wire_allowance(body, output_tokens=8_192)
