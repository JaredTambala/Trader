"""Explicit conversation-host startup policy.

Subject: Deployment identities, closed policy parsing and model selection.
Level: Unit tests at host composition entry.
Collaborators: Real policy/profile parsing; no database, model or MCP calls.
Guarantees: Missing limits and mixed role identities fail before connections;
    an explicit hosted profile preserves credential and profile precedence.
Non-goals: Model qualification, database durability and specialist execution.
"""

import asyncio
from contextlib import asynccontextmanager
import json

from langchain_openai import ChatOpenAI
import pytest

from trader_agents import OPENAI_MODEL_PROFILE_ID, QWEN27_EVALUATION_MODEL_PROFILE_ID, first_slice_programs
from trader_console_api import conversation_runtime as runtime_module
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.conversation_runtime import open_conversation_runtime
from trader_console_api.conversation_worker_entrypoint import load_policy, main
from trader_mcp.catalogue.policy import load_local_environment
from trader_research.methodology.component_reference import component_validator_digest


def _policy(tmp_path, **changes):
    payload = {"model_profile_id": first_slice_programs().public_manifest()["programs"][0]["model_profile_id"],
        "validator_sha256": component_validator_digest(), "python_quality_guide": "src/trader_research/coding/component_authoring.md",
        "budget": {"max_model_calls": 8, "max_tool_calls": 16, "max_tokens": 16000,
            "max_duration_seconds": 300, "max_mutations": 4, "max_revisions": 1, "concurrency_limit": 1}}
    payload.update(changes)
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(payload))
    return path


def test_closed_policy_requires_all_limits_and_rejects_unrecognized_grants(tmp_path):
    """A deployment policy cannot infer missing limits or add approval-shaped fields."""
    policy = load_policy(_policy(tmp_path))
    assert policy.budget.max_model_calls == 8
    with pytest.raises(ValueError, match="exactly"):
        load_policy(_policy(tmp_path, approve_everything=True))
    with pytest.raises(ValueError, match="max_tool_calls"):
        load_policy(_policy(tmp_path, budget={"max_model_calls": 8}))


def test_hosted_profile_reaches_composition_with_trusted_credentials(tmp_path, monkeypatch):
    """OpenAI selection overrides ambient model settings without losing the host secret."""
    policy = load_policy(_policy(tmp_path, model_profile_id=OPENAI_MODEL_PROFILE_ID))
    settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": "invalid-database",
        "TRADER_CONSOLE_SCOPE_ID": "test", "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
    captured = []
    model_factory = runtime_module.open_chat_model

    @asynccontextmanager
    async def capture_model(profile, *, environment):
        async with model_factory(profile, environment=environment) as model:
            captured.append(model)
            yield model

    @asynccontextmanager
    async def database_boundary(settings):
        raise RuntimeError("reached database composition")
        yield  # pragma: no cover

    monkeypatch.setattr(runtime_module, "open_chat_model", capture_model)
    monkeypatch.setattr(runtime_module, "_connection", database_boundary)

    async def exercise():
        async with open_conversation_runtime(settings=settings, requested_by="human:test",
            environment=load_local_environment("env.template"), policy=policy,
            checkpoint_dsn="invalid-checkpoint", model_environment={
                "TRADER_AGENTS_LLM_API_KEY": "test-secret",
                "TRADER_AGENTS_LLM_MODEL": "wrong-model",
                "TRADER_AGENTS_LLM_BASE_URL": "https://wrong.example.invalid"}):
            pytest.fail("test must stop before database work")
    with pytest.raises(RuntimeError, match="reached database composition"):
        asyncio.run(exercise())
    model = captured[0]
    assert isinstance(model, ChatOpenAI)
    assert model.model_name == "gpt-6.1-sol"
    assert model.openai_api_base == "https://api.openai.com/v1"
    assert model.openai_api_key.get_secret_value() == "test-secret"
    assert model.http_async_client.is_closed


def test_cli_cannot_execute_with_an_implicit_policy(capsys):
    """Starting a worker without explicit model and resource policy produces an actionable error."""
    with pytest.raises(SystemExit) as error:
        main(["--once"])
    assert error.value.code == 2
    assert "--policy is required" in capsys.readouterr().err


@pytest.mark.parametrize("profile_id", [QWEN27_EVALUATION_MODEL_PROFILE_ID, OPENAI_MODEL_PROFILE_ID])
def test_mixed_role_profiles_fail_before_database_or_provider_connection(tmp_path, profile_id):
    """Explicit candidate selection cannot retain a mismatched default role registry."""
    policy = load_policy(_policy(tmp_path, model_profile_id=profile_id))
    settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": "invalid-database",
        "TRADER_CONSOLE_SCOPE_ID": "test", "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})

    async def exercise():
        async with open_conversation_runtime(settings=settings, requested_by="human:test",
            environment=load_local_environment("env.template"), policy=policy,
            checkpoint_dsn="invalid-checkpoint", model_environment={}, programs=first_slice_programs()):
            pytest.fail("mixed profiles were admitted")
    with pytest.raises(ValueError, match="Every conversation role"):
        asyncio.run(exercise())
