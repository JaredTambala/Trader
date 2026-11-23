"""Closed local inference settings and consistent production role selection.

Subject: Model-profile identity, runtime selection and role binding.
Level: In-process profile and composition contracts.
Collaborators: Real registries, session validation and runtime factory; resource
    acquisition is replaced only in the factory test, with no inference.
Guarantees: Typed options are pinned, defaults stay unchanged, and every role
    uses the selected profile or fails before model work.
Non-goals: Model qualification, transport deadlines, database persistence and
    successful GPU allocation.
"""

from contextlib import asynccontextmanager
from dataclasses import replace
import json

import anyio
import pytest

from trader_agents import (
    AgentRole, OllamaRuntimeOptions, QWEN27_EVALUATION_MODEL_PROFILE_ID, OPENAI_MODEL_PROFILE_ID,
    development_model_profiles, first_slice_programs, first_slice_tool_catalogue,
    runtime_manifest, validate_runtime_pins,
    BudgetLedger, DataAgentTurn, RuntimeConfiguredLlmClient, StructuredModelRunner,
    profile_environment,
)
from trader_agents.application import runtime as runtime_module
from trader_agents.application.cli import _validate_session
from trader_agents.contracts.inputs import SessionInputError
from trader_agents.model_runtime.profiles import DEVELOPMENT_MODEL_PROFILE_ID
from tests.trader_agents.support.runtime_contracts import _budget, _correlation, _session


@pytest.mark.parametrize("options", [
    {"num_gpu": True}, {"num_gpu": -1}, {"num_gpu": 1025}, {"num_gpu": "16"},
    {"keep_alive_seconds": 0.5}, {"keep_alive_seconds": -1}, {"keep_alive_seconds": 3601},
])
def test_local_options_reject_coercion_and_unbounded_values(options):
    """Only bounded integers or explicit unspecified values enter provider settings."""
    with pytest.raises(ValueError):
        OllamaRuntimeOptions(**options)


def test_candidate_options_are_part_of_immutable_public_identity():
    """GPU and residency settings cannot drift behind the same profile digest."""
    profile = development_model_profiles().get(QWEN27_EVALUATION_MODEL_PROFILE_ID)
    assert profile.ollama_options == OllamaRuntimeOptions(num_gpu=22, keep_alive_seconds=60)
    assert profile.to_dict()["ollama_options"] == {"num_gpu": 22, "keep_alive_seconds": 60}
    assert (profile.timeout_seconds, profile.context_window_tokens, profile.max_output_tokens) == (300, 8192, 2048)
    assert profile.model_revision == "7653528ba5cba4dd8e19da24aaddc7f4d0b5ecd93571c0825dfd4137958ec06e"
    changed = replace(profile, ollama_options=OllamaRuntimeOptions(num_gpu=0, keep_alive_seconds=60))
    assert profile.profile_digest != changed.profile_digest
    with pytest.raises(ValueError, match="typed"):
        replace(profile, ollama_options={"num_gpu": 16})
    with pytest.raises(ValueError, match="require the ollama"):
        replace(profile, provider="openai_compatible")
    with pytest.raises(TypeError):
        OllamaRuntimeOptions(arbitrary_provider_setting=1)


def test_manifest_and_program_factory_bind_selected_profile_without_promotion():
    """Selection changes every role binding and digest while preserving default choice."""
    default = runtime_manifest({})
    candidate = runtime_manifest({"TRADER_AGENTS_MODEL_PROFILE_ID": QWEN27_EVALUATION_MODEL_PROFILE_ID})
    assert default["selected_model_profile_id"] == DEVELOPMENT_MODEL_PROFILE_ID
    assert {item["model_profile_id"] for item in default["agent_programs"]["programs"]} == {DEVELOPMENT_MODEL_PROFILE_ID}
    assert {item["model_profile_id"] for item in candidate["agent_programs"]["programs"]} == {QWEN27_EVALUATION_MODEL_PROFILE_ID}
    assert default["agent_programs"]["registry_id"] != candidate["agent_programs"]["registry_id"]
    assert default["selected_model_profile_id"] == first_slice_programs().for_role(AgentRole.DATA_RESEARCH).model_profile_id
    with pytest.raises(ValueError, match="not admitted"):
        runtime_manifest({"TRADER_AGENTS_MODEL_PROFILE_ID": "unknown"})
    with pytest.raises(ValueError, match="not admitted"):
        runtime_manifest({"TRADER_AGENTS_MODEL_PROFILE_ID": "ollama-qwen35-27b-gpu16-json-eval-v1"})


def test_candidate_session_requires_matching_roles_before_execution():
    """A registered session profile cannot silently leave specialists on the default."""
    session = replace(_session(), model_profile_id=QWEN27_EVALUATION_MODEL_PROFILE_ID)
    arguments = {"model_profiles": development_model_profiles(), "tool_catalogue": first_slice_tool_catalogue()}
    with pytest.raises(SessionInputError, match="every agent program"):
        validate_runtime_pins(session, agent_programs=first_slice_programs(), **arguments)
    validate_runtime_pins(session, agent_programs=first_slice_programs(model_profile_id=session.model_profile_id), **arguments)
    _validate_session(session)


@pytest.mark.parametrize("profile_id,model", [
    (QWEN27_EVALUATION_MODEL_PROFILE_ID, "qwen3.5:27b"),
    (OPENAI_MODEL_PROFILE_ID, "gpt-6.1-sol"),
])
def test_production_runtime_factory_uses_selected_profile_for_every_role(monkeypatch, profile_id, model):
    """Actual composition binds its client and all roles before any graph executes."""
    from langgraph.checkpoint.memory import InMemorySaver

    @asynccontextmanager
    async def resource(**kwargs):
        yield InMemorySaver()

    monkeypatch.setattr(runtime_module, "_mcp_client", resource)
    monkeypatch.setattr(runtime_module, "open_postgres_checkpointer", resource)

    async def inspect():
        async with runtime_module.runtime_from_environment({
            "TRADER_AGENTS_MODEL_PROFILE_ID": profile_id,
            "TRADER_AGENTS_LLM_API_KEY": "test-secret",
            "TRADER_AGENTS_MLFLOW_TRACE_ENABLED": "false",
        }) as runtime:
            assert {runtime.programs.for_role(role).model_profile_id for role in AgentRole} == {profile_id}
            assert runtime.coordinator.model_runner.client.env["TRADER_AGENTS_LLM_MODEL"] == model
            assert runtime.coordinator.model_runner.client.env["TRADER_AGENTS_LLM_API_KEY"] == "test-secret"
            assert runtime.coordinator.data_agent.model_runner.client is runtime.coordinator.model_runner.client
    anyio.run(inspect)


@pytest.mark.parametrize("profile_id", [DEVELOPMENT_MODEL_PROFILE_ID, QWEN27_EVALUATION_MODEL_PROFILE_ID])
def test_production_runner_and_client_forward_only_the_selected_typed_settings(profile_id):
    """The ordinary provider adapter emits profile settings without payload injection."""
    profile = development_model_profiles().get(profile_id)
    program = first_slice_programs(model_profile_id=profile_id).for_role(AgentRole.DATA_RESEARCH)
    calls = []

    class RecordingTransport:
        async def get_json(self, url, **kwargs):
            calls.append(("GET", url, None))
            return {"models": [{"name": profile.model, "digest": profile.model_revision}]}

        async def post_json(self, url, payload, **kwargs):
            calls.append(("POST", url, payload))
            return {"message": {"content": json.dumps({"action": "change_phase",
                "public_rationale": "The available evidence can be reviewed.", "next_phase": "review"})},
                "prompt_eval_count": 10, "eval_count": 5}

    runner = StructuredModelRunner(RuntimeConfiguredLlmClient(
        env=profile_environment(profile), transport=RecordingTransport()))

    async def invoke():
        return await runner.invoke(program=program, profile=profile, output_type=DataAgentTurn,
            instruction="Choose the next evidence-producing action.", public_context={"observations": []},
            ledger=BudgetLedger(_budget()), correlation=replace(_correlation(program.program_id), model_profile_id=profile_id))

    result = anyio.run(invoke)
    assert result.output.next_phase == "review"
    assert [item[0] for item in calls] == ["GET", "POST"]
    payload = calls[1][2]
    expected = {"temperature": 0.0, "num_ctx": 8192, "num_predict": 2048}
    if profile_id == QWEN27_EVALUATION_MODEL_PROFILE_ID:
        expected["num_gpu"] = 22
        assert payload["keep_alive"] == 60
    else:
        assert "keep_alive" not in payload
    assert payload["options"] == expected
    assert payload["model"] == profile.model
    assert payload["think"] is False
    assert payload["format"]["title"] == "DataAgentTurn"
