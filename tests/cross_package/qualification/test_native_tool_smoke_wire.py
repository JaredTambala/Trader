"""Verify the HY4 qualification fixture's rendered requests without inference.

Subject: Native Methods MCP smoke through the installed OpenRouter model adapter.
Level: Cross-package integration with controlled HTTP responses and real local SDK MCP.
Collaborators: Actual ChatOpenRouter, LangChain, SDK MCP and canonical Methods services;
    test-owned HTTP response sequence.
Guarantees: Actual MCP and typed final functions share automatic tool choice without
    a separate response constraint. Only observed evidence can pass the smoke.
Non-goals: Provider routing, model behavior, transport latency or release qualification.
"""

import asyncio
import json
from typing import Any

import httpx
from jsonschema import Draft202012Validator
import pytest

from trader_agents.contracts.domain import CanonicalEvidenceRef
from trader_agents.model_runtime.profiles import (
    HY4_FLASH_EVALUATION_MODEL_PROFILE_ID, OPENROUTER_GPT55_MODEL_PROFILE_ID, development_model_profiles,
)
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.specialists.methods_policy import tool_reference
from trader_research.foundation import json_payload_hash
from tests.cross_package.qualification.support.native_tool_smoke import run_native_tool_smoke
from tests.trader_agents.model_runtime.test_native_provider_models import _hosted_response


async def inspect_native_tool_smoke_wire(
    *, premature_final: bool = False, profile_id: str = HY4_FLASH_EVALUATION_MODEL_PROFILE_ID,
) -> dict[str, Any]:
    """Use a controlled HTTP exchange and retain only wire contracts and the public outcome."""
    profile = development_model_profiles().get(profile_id)
    route = profile.openrouter_route
    assert route is not None
    wire: list[dict[str, Any]] = []

    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert request.method == "POST" and request.url.path.endswith("/chat/completions")
        assert payload["model"] == profile.model and payload["stream"] is False
        assert payload["provider"] == {
            "only": [route.endpoint], "allow_fallbacks": False, "require_parameters": True,
        }
        assert payload["tool_choice"] == ("auto" if profile.response_strategy == "tool_strategy_auto" else "required")
        assert "response_format" not in payload
        assert all(tool["type"] == "function" for tool in payload["tools"])
        functions = {tool["function"]["name"]: tool["function"]["parameters"] for tool in payload["tools"]}
        assert len(payload["tools"]) == len(functions) == 2
        assert set(functions) == {"research_get_component", "MethodsFinal"}
        final_schema = functions["MethodsFinal"]
        assert set(final_schema["properties"]) == {"question", "conclusion"}
        schema = functions["research_get_component"]
        assert schema["required"] == ["definition_ref"]
        assert set(schema["properties"]) == {"definition_ref"}
        roles = [message["role"] for message in payload["messages"]]
        assert roles == (["system", "user", "assistant", "tool"] if wire else ["system", "user"])
        assert all(isinstance(message["content"], str) for message in payload["messages"] if message["role"] != "assistant")
        human = payload["messages"][1]["content"]
        public = json.loads(human)
        assert public["observations"] == []
        purpose = public["request"]["purpose"]
        assert "Use research_get_component" in purpose and "lookback_sessions=<the integer" in purpose
        reference, = public["request"]["entry"]["ingredient_refs"]
        arguments = {"definition_ref": tool_reference(CanonicalEvidenceRef.model_validate(reference))}
        Draft202012Validator(schema).validate(arguments)
        wire.append({
            "message_roles_and_bytes": [
                {"role": message["role"], "bytes": len((message["content"] or "").encode())}
                for message in payload["messages"]
            ],
            "request_body_bytes": len(request.content),
            "tool_names": list(functions),
            "tool_schema_sha256": json_payload_hash(schema),
            "final_schema_name": "MethodsFinal",
            "final_schema_sha256": json_payload_hash(final_schema),
            "response_format_present": "response_format" in payload,
            "tool_choice": payload["tool_choice"],
            "synthetic_goal_present": True,
            "request_pin_matches_registered_schema": True,
            "mcp_observation_count": roles.count("tool"),
        })
        if len(wire) == 1:
            assert "Synthetic Orchid" not in human
            if premature_final:
                value = {"conclusion": {"status": "partial", "findings": ["Fixture skipped the MCP read."]}}
                return httpx.Response(200, json=_hosted_response(
                    profile.model_revision, content=None, tool_name="MethodsFinal", arguments=value, upstream=route.upstream,
                ))
            return httpx.Response(200, json=_hosted_response(
                profile.model_revision, content=None, tool_name="research_get_component", arguments=arguments, upstream=route.upstream,
            ))
        assert len(wire) == 2
        selected, = payload["messages"][2]["tool_calls"]
        message = payload["messages"][3]
        observed = json.loads(message["content"])
        assert selected["id"] == message["tool_call_id"] == observed["call_id"]
        assert selected["function"]["name"] == "research_get_component"
        assert json.loads(selected["function"]["arguments"]) == arguments
        assert observed["tool_name"] == "research_get_component" and observed["ok"]
        assert observed["evidence_refs"] == [reference]
        definition = observed["summary"]["definition"]
        conclusion = {
            "status": "partial",
            "findings": [f"name={definition['name']}",
                         f"lookback_sessions={definition['parameters']['lookback_sessions']}"],
            "evidence_refs": observed["evidence_refs"],
        }
        return httpx.Response(200, json=_hosted_response(
            profile.model_revision, content=None, tool_name="MethodsFinal", arguments={"conclusion": conclusion},
            upstream=route.upstream,
        ))

    async with open_chat_model(
        profile, environment={"TRADER_AGENTS_LLM_API_KEY": "synthetic-offline-fixture"},
        transport=httpx.MockTransport(respond),
    ) as model:
        result = await run_native_tool_smoke(model, profile)
    return {"source": "installed native OpenRouter adapter with offline HTTP responses", "wire": wire, "smoke": result}


@pytest.mark.parametrize("profile_id", [HY4_FLASH_EVALUATION_MODEL_PROFILE_ID, OPENROUTER_GPT55_MODEL_PROFILE_ID])
def test_native_tool_strategy_pairs_the_exact_mcp_call_and_result(profile_id):
    """Both pinned choice policies send the correlated observation once and accept the typed conclusion."""
    report = asyncio.run(inspect_native_tool_smoke_wire(profile_id=profile_id))
    assert report["smoke"]["status"] == "passed", report["smoke"]
    assert [request["mcp_observation_count"] for request in report["wire"]] == [0, 1]
    assert report["smoke"]["mcp_tools_called"] == ["research_get_component"]
    assert report["smoke"]["specialist_return"]["findings"] == [
        "name=Synthetic Orchid q7b4", "lookback_sessions=47",
    ]


def test_valid_typed_final_without_mcp_evidence_fails_and_retains_the_public_outcome():
    """A premature or unsupported conclusion is observable and earns no smoke pass."""
    report = asyncio.run(inspect_native_tool_smoke_wire(premature_final=True))
    smoke = report["smoke"]
    assert len(report["wire"]) == 1 and smoke["status"] == "failed"
    assert smoke["checks"]["typed_partial_conclusion"] and not smoke["checks"]["one_exact_mcp_read"]
    assert smoke["specialist_return"]["findings"] == ["Fixture skipped the MCP read."]
    assert smoke["specialist_return"]["evidence_refs"] == [] and smoke["mcp_tools_called"] == []
