"""Locate a malformed field in a native Supervisor-to-Engineering handoff.

Subject: The public reason for rejecting the research task in the structured delegation.
Level: Console qualification on a guarded PostgreSQL database.
Collaborators: Actual Nemotron SDK adapter, MCP brief read, validator and checkpoints.
    HTTPX supplies two scripted responses and cannot reach the provider.
Guarantees: Diagnostics survive reopening, sensitive inputs stay out of public state,
    and an invalid task cannot dispatch Engineering.
Non-goals: Reconstructing a historical response or qualifying model judgment.
"""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from trader_agents import development_model_profiles
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_agents.model_runtime.profiles import NEMOTRON_ULTRA_MODEL_PROFILE_ID
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.observability.events import AgentEventName, RecordingObservabilityEventSink
from trader_console_api.conversation_runtime import _services, open_conversation_runtime
from trader_console_api.conversation_worker_entrypoint import provision
from trader_research.foundation import json_payload_hash
from trader_research.governance import AttemptStatus
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.accepted_momentum import accepted_bar_turn
from tests.cross_package.qualification.support.component_model_campaign import BUDGET
from tests.trader_agents.model_runtime.test_native_provider_models import _hosted_response
from tests.trader_console_api.application.test_conversation_runtime_postgres import (
    OWNER, SCOPE, _fresh_process_reopen, authoring_host as authoring_host,
)

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("failure", ["nested-field-errors", "missing-task-wrapper", "engineering-methods-field"])
def test_invalid_engineering_handoff_preserves_public_field_findings(authoring_host, failure):
    """A missing field and wrong evidence type identify the break without executing the task."""
    host, artifacts = authoring_host
    _, human, _ = _services(host.decisions.store._connection, host.settings, OWNER, actor=OWNER)
    state, working_id, _ = accepted_bar_turn(host.conversations, human, artifacts, owner=OWNER, scope=SCOPE)
    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    policy = AuthoringHostPolicy(model_profile_id=profile.profile_id, budget=BUDGET,
        validator_sha256=component_validator_digest(),
        python_quality_guide=Path("src/trader_research/coding/component_authoring.md").read_text())
    dsn = host.settings.database_url.get_secret_value()
    sink = RecordingObservabilityEventSink()
    calls = []
    secret = "private-untrusted-task-diagnostic-canary"

    def reply(request):
        body = json.loads(request.content)
        public = json.loads(body["messages"][1]["content"])
        assert request.url.host == "openrouter.ai" and public["purpose"] == "component_authoring"
        if not calls:
            name = "research_get_component_brief"
            pins = {item["artifact_type"]: item for item in public["turn"]["context"]["evidence_refs"]}
            arguments = {"definition_ref": pins["component_definition"], "formal_report_ref": pins["component_formal_report"]}
        else:
            assert calls == ["research_get_component_brief"]
            name = "task"
            arguments = {"task": {
                "task_id": "implement-accepted-signal", "role": "strategy_engineering", "work_kind": "construct",
                "required_evidence": secret, secret: secret,
            }}
            if failure == "engineering-methods-field":
                task = arguments["task"]
                del task[secret]
                task.update(required_evidence=["implementation_version"], expected_information_gain="Check the rule.",
                            component_kind="signal")
            if failure == "missing-task-wrapper":
                arguments = arguments["task"]
        assert name in {tool["function"]["name"] for tool in body["tools"]}
        calls.append(name)
        return httpx.Response(200, json=_hosted_response(profile.model, upstream=profile.openrouter_route.upstream,
                                                        content=None, tool_name=name, arguments=arguments))

    async def run():
        await provision(settings=host.settings, checkpoint_dsn=dsn)
        async with (
            open_chat_model(profile, environment={"TRADER_AGENTS_LLM_API_KEY": "offline"}, transport=httpx.MockTransport(reply)) as model,
            open_conversation_runtime(settings=host.settings, requested_by=OWNER, environment=host.environment,
                                      policy=policy, checkpoint_dsn=dsn, model_environment={}, model=model) as worker,
        ):
            worker.event_emitter.sink = sink
            result = await worker.run_pending(state.conversation_id)
            return result, await worker._checkpoint(result.attempts[-1].session_id)

    result, checkpoint = asyncio.run(run())
    assert calls == ["research_get_component_brief", "task"]
    assert result.attempts[-1].status is AttemptStatus.FAILED
    assert not checkpoint["delegations"] and not checkpoint["task_attempts"] and not human.read(working_id).attempts
    assert any(event.name is AgentEventName.TOOL_EXECUTION_COMPLETED
               and event.fields.get("tool_name") == calls[0] for event in sink.events)
    failures = [event.error for event in sink.events if event.name in {
        AgentEventName.ACTION_DOMAIN_REJECTED, AgentEventName.MODEL_SCHEMA_REJECTED}]
    assert len(failures) == 2
    for error in failures:
        assert error.code == "authoring_delegation_task_invalid" and not error.retryable
        assert error.message == result.turns[-1].text
        if failure == "engineering-methods-field":
            assert "task.component_kind — contains an unexpected field" in error.message
        elif failure == "missing-task-wrapper":
            assert "task — required field was missing" in error.message
            assert "response — contains an unexpected field" in error.message
        else:
            assert "for strategy_engineering" in error.message
            assert "task.required_evidence — expected array, received string" in error.message
            assert "task.expected_information_gain — required field was missing" in error.message
            assert "task — contains an unexpected field" in error.message
    assert secret not in result.model_dump_json() + json.dumps(checkpoint) + repr([event.to_dict() for event in sink.events])
    reopened = _fresh_process_reopen(dsn, policy, state.conversation_id)
    assert reopened["model_calls"] == reopened["sdk_connections"] == 0
    assert reopened["decision_receipt_uri"] == checkpoint["decision_receipt_ref"]["uri"]
    assert reopened["conversation_sha256"] == json_payload_hash(result.model_dump(mode="json"))
