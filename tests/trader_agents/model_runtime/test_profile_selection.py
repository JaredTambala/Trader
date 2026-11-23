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
from types import SimpleNamespace

import anyio
import pytest

from trader_agents import (
    AgentRole, OllamaRuntimeOptions, QWEN27_EVALUATION_MODEL_PROFILE_ID, OPENAI_MODEL_PROFILE_ID,
    development_model_profiles, first_slice_programs, first_slice_tool_catalogue,
    runtime_manifest, validate_runtime_pins,
)
from trader_agents.application import runtime as runtime_module
from trader_agents.application.cli import _validate_session
from trader_agents.contracts.inputs import SessionInputError
from trader_agents.model_runtime.profiles import DEVELOPMENT_MODEL_PROFILE_ID, NEMOTRON_ULTRA_MODEL_PROFILE_ID
from trader_agents.mcp.client import McpSessionBinding
from tests.trader_agents.support.runtime_contracts import _session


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
    with pytest.raises(ValueError, match="must choose openai"):
        replace(profile, provider="openai_compatible")
    with pytest.raises(TypeError):
        OllamaRuntimeOptions(arbitrary_provider_setting=1)


def test_nemotron_automatic_tool_choice_is_a_hard_profile_cutover():
    """Old forced-tool sessions cannot silently acquire the corrected response strategy."""
    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    assert profile.response_strategy == "tool_strategy_auto"
    assert profile.profile_digest != replace(profile, response_strategy="tool_strategy").profile_digest
    with pytest.raises(ValueError, match="not admitted"):
        runtime_manifest({"TRADER_AGENTS_MODEL_PROFILE_ID": "openrouter-nemotron3-ultra-free-medium-native-v2"})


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
    """Actual composition owns one native model and isolated role bindings without passing secrets to MCP."""
    from langgraph.checkpoint.memory import InMemorySaver

    opened = []
    closed = []

    @asynccontextmanager
    async def role_session(*, role, env, read_timeout_seconds, **kwargs):
        assert "TRADER_AGENTS_LLM_API_KEY" not in env
        assert "TRADER_AGENTS_CHECKPOINT_DSN" not in env
        assert "OPENAI_API_KEY" not in env
        assert env["TRADER_MCP_TRANSPORT"] == "stdio"
        opened.append(role)
        try:
            yield McpSessionBinding(SimpleNamespace(), role, read_timeout_seconds)
        finally:
            closed.append(role)

    @asynccontextmanager
    async def checkpoint(**kwargs):
        assert kwargs["environ"]["TRADER_AGENTS_CHECKPOINT_DSN"] == "fixture-dsn"
        yield InMemorySaver()

    monkeypatch.setattr(runtime_module, "open_stdio_role_session", role_session)
    monkeypatch.setattr(runtime_module, "open_postgres_checkpointer", checkpoint)
    # Isolate resource composition from role execution and each role's own admission checks.
    monkeypatch.setattr(runtime_module, "ResearchCoordinator", SimpleNamespace)
    monkeypatch.setattr(runtime_module, "DataResearchAgent", SimpleNamespace)
    monkeypatch.setattr(runtime_module, "StrategyEngineeringAgent", SimpleNamespace)

    async def inspect():
        async with runtime_module.runtime_from_environment({
            "TRADER_AGENTS_MODEL_PROFILE_ID": profile_id,
            "TRADER_AGENTS_LLM_API_KEY": "test-secret",
            "TRADER_AGENTS_CHECKPOINT_DSN": "fixture-dsn",
            "OPENAI_API_KEY": "ambient-test-secret",
            "TRADER_MCP_TRANSPORT": "stdio",
            "TRADER_AGENTS_MLFLOW_TRACE_ENABLED": "false",
        }) as runtime:
            assert {runtime.programs.for_role(role).model_profile_id for role in AgentRole} == {profile_id}
            coordinator = runtime.coordinator
            chat = coordinator.model
            assert (getattr(chat, "model_name", None) or chat.model) == model
            for agent, role in (
                (coordinator, AgentRole.RESEARCH_COORDINATOR),
                (coordinator.data_agent, AgentRole.DATA_RESEARCH),
                (coordinator.strategy_agent, AgentRole.STRATEGY_ENGINEERING),
            ):
                assert agent.model is chat
                assert agent.mcp_binding.role is role
    anyio.run(inspect)
    assert opened == [AgentRole.RESEARCH_COORDINATOR, AgentRole.DATA_RESEARCH, AgentRole.STRATEGY_ENGINEERING]
    assert closed == list(reversed(opened))
