"""Durable bounds around native model qualification HTTP calls.

Subject: Physical campaign request/spend limits across process recreation.
Level: Adapter contract.
Collaborators: Real httpx request/response and on-disk journal; mocked network.
Guarantees: Unknown requests remain charged, later callers inherit caps, and
retained accounting excludes credentials, prompts and responses.
Non-goals: Provider pricing accuracy, model quality or trading behavior.
"""

from decimal import Decimal
from hashlib import sha256
import json

import anyio
import httpx
import pytest

from trader_agents.model_runtime.profiles import (
    HY4_FLASH_EVALUATION_MODEL_PROFILE_ID, OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID,
    OPENROUTER_GPT55_MODEL_PROFILE_ID, development_model_profiles,
)
from tests.cross_package.qualification.support.model_budget import (
    BoundedModelTransport, amend_model_campaign_call_limit, qualification_budget, qualification_transport,
    validate_journal_budget,
)
from tests.cross_package.qualification.support.campaign_control import CampaignPlan, declare_campaign, start_attempt


def transport(path, network, *, calls=2, cost="1"):
    """Build one fixed inexpensive test campaign with a native HTTP collaborator."""
    return BoundedModelTransport(journal=path, max_calls=calls, max_cost_usd=Decimal(cost),
        input_rate=Decimal("0.000000070"), output_rate=Decimal("0.000000281"),
        context_tokens=8192, output_tokens=1024, transport=httpx.MockTransport(network))


def request():
    """Include private canaries that must never enter the accounting journal."""
    return httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": "Bearer credential-canary"}, json={"messages": [{"role": "user", "content": "prompt-canary"}], "max_tokens": 1024})


def test_uncertain_dispatch_consumes_original_call_budget_after_recreation(tmp_path):
    """A lost network acknowledgement cannot be funded again by a new process object."""
    calls = []
    def fail(value):
        calls.append(value)
        raise httpx.ReadError("provider-private-canary")
    journal = tmp_path / "calls.jsonl"
    first = transport(journal, fail, calls=1)
    with pytest.raises(httpx.ReadError):
        anyio.run(first.handle_async_request, request())
    second = transport(journal, fail, calls=1)
    with pytest.raises(RuntimeError, match="ceiling"):
        anyio.run(second.handle_async_request, request())
    assert len(calls) == 1
    assert "canary" not in journal.read_text()
    assert [json.loads(row)["kind"] for row in journal.read_text().splitlines()] == ["limits", "dispatch", "failure"]


def test_observed_usage_settles_cost_without_losing_physical_call_count(tmp_path):
    """Measured usage releases cost while the physical request cap remains unchanged."""
    def reply(value):
        return httpx.Response(200, json={"usage": {"prompt_tokens": 10, "completion_tokens": 5,
            "cost": 0.000001, "completion_tokens_details": {"reasoning_tokens": 2}}, "content": "response-canary"})
    journal = tmp_path / "calls.jsonl"
    for _ in range(2):
        anyio.run(transport(journal, reply).handle_async_request, request())
    with pytest.raises(RuntimeError, match="ceiling"):
        anyio.run(transport(journal, reply).handle_async_request, request())
    rows = [json.loads(row) for row in journal.read_text().splitlines()]
    result = rows[-1]
    assert result["input_tokens"] == 10 and result["output_tokens"] == 5
    assert result["reasoning_tokens"] == 2 and Decimal(result["charged_usd"]) == Decimal("0.000002105")
    assert "canary" not in journal.read_text()


def test_insufficient_spend_or_changed_ceiling_stops_before_network(tmp_path):
    """Neither a low balance nor changed configuration permits an unrecorded request."""
    calls = []
    def reply(value):
        calls.append(value)
        return httpx.Response(503)
    journal = tmp_path / "calls.jsonl"
    with pytest.raises(RuntimeError, match="ceiling"):
        anyio.run(transport(journal, reply, cost="0.000001").handle_async_request, request())
    with pytest.raises(ValueError, match="cannot be changed"):
        anyio.run(transport(journal, reply, cost="1").handle_async_request, request())
    assert not calls


def test_choice_diagnostics_retain_only_offered_missing_fields(tmp_path):
    """Missing nested arguments are visible without storing source, prose or unknown names."""
    value = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions", json={
        "messages": [{"role": "user", "content": "prompt-canary"}], "max_tokens": 1024, "tools": [{"type": "function", "function": {
            "name": "fixture_nested_tool", "parameters": {"type": "object", "properties": {
                "choice": {"type": "object", "required": ["task"], "properties": {"task": {"type": "object"}}},
                "source": {"type": "string"}}, "required": ["choice"]}}}]})
    def reply(_request):
        return httpx.Response(200, json={"choices": [{"finish_reason": "tool_calls", "message": {
            "content": "response-canary", "reasoning": "private-canary", "tool_calls": [
                {"function": {"name": "fixture_nested_tool", "arguments": json.dumps({
                    "choice": {}, "source": "source-canary", "unknown-canary": "value-canary"})}},
                {"function": {"name": "unoffered-canary", "arguments": "{}"}}]}}]})
    journal = tmp_path / "calls.jsonl"
    anyio.run(transport(journal, reply).handle_async_request, value)
    result = json.loads(journal.read_text().splitlines()[-1])
    assert result["native_tool_count"] == 2
    assert result["native_tools"][0]["missing_required_fields"] == ["choice.task"]
    assert result["native_tools"][1] == {"name": "unoffered_tool"}
    assert result["offered_tool_names"] == ["fixture_nested_tool"]
    assert "canary" not in journal.read_text()


@pytest.mark.parametrize("code,expected", [("insufficient_quota", "insufficient_quota"),
                                          ("rate_limit_exceeded", "rate_limit_exceeded"),
                                          ("private-canary", "unclassified")])
def test_provider_failure_keeps_safe_code_without_private_error_text(tmp_path, code, expected):
    """Quota and rate-limit diagnoses survive without storing provider messages or account data."""
    def reply(value):
        return httpx.Response(429, headers={"retry-after": "30"}, json={"error": {
            "code": code, "message": "private-canary", "organization": "private-canary"}})

    journal = tmp_path / "calls.jsonl"
    anyio.run(transport(journal, reply).handle_async_request, request())
    row = json.loads(journal.read_text().splitlines()[-1])
    assert row["provider_error_code"] == expected and row["retry_after_seconds"] == 30
    assert "canary" not in journal.read_text()



def test_approved_call_limit_amendment_keeps_original_dispatches(tmp_path):
    """The approved increase gives the same journal only the additional call allowance."""
    calls = []

    def reply(value):
        calls.append(value)
        return httpx.Response(200, json={"usage": {"prompt_tokens": 1, "completion_tokens": 1}})

    journal = tmp_path / "calls.jsonl"
    anyio.run(transport(journal, reply, calls=1).handle_async_request, request())
    original = journal.read_bytes()
    with pytest.raises(ValueError, match="cannot be changed"):
        anyio.run(transport(journal, reply, calls=2).handle_async_request, request())
    with pytest.raises(ValueError, match="previous call limit"):
        amend_model_campaign_call_limit(
            journal, previous_max_calls=2, max_calls=3, approval_reference="TRD-775",
        )
    with pytest.raises(ValueError, match="approval reference"):
        amend_model_campaign_call_limit(journal, previous_max_calls=1, max_calls=2, approval_reference="")
    assert journal.read_bytes() == original

    amend_model_campaign_call_limit(journal, previous_max_calls=1, max_calls=2, approval_reference="TRD-775")
    assert journal.read_bytes().startswith(original)
    amendment = json.loads(journal.read_text().splitlines()[-1])
    assert amendment == {
        "kind": "call_limit_amendment", "previous_max_calls": 1, "max_calls": 2, "approval_reference": "TRD-775",
    }
    with pytest.raises(ValueError, match="cannot be changed"):
        anyio.run(transport(journal, reply, calls=1).handle_async_request, request())
    anyio.run(transport(journal, reply, calls=2).handle_async_request, request())
    with pytest.raises(RuntimeError, match="ceiling"):
        anyio.run(transport(journal, reply, calls=2).handle_async_request, request())
    assert len(calls) == 2


def test_amendment_keeps_inflight_settlement_and_spend_ceiling(tmp_path):
    """An original request can settle under the new call cap and its cost still counts."""
    journal = tmp_path / "calls.jsonl"
    calls = []

    def reply(value):
        calls.append(value)
        amend_model_campaign_call_limit(journal, previous_max_calls=1, max_calls=2, approval_reference="TRD-775")
        return httpx.Response(200, json={"usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0.0007}})

    anyio.run(transport(journal, reply, calls=1, cost="0.001").handle_async_request, request())
    rows = [json.loads(row) for row in journal.read_text().splitlines()]
    assert [row["kind"] for row in rows] == ["limits", "dispatch", "call_limit_amendment", "response"]
    assert rows[-1]["charged_usd"] == "0.0007"
    with pytest.raises(RuntimeError, match="ceiling"):
        anyio.run(transport(journal, reply, calls=2, cost="0.001").handle_async_request, request())
    with pytest.raises(ValueError, match="cannot be changed"):
        anyio.run(transport(journal, reply, calls=2, cost="0.002").handle_async_request, request())
    assert len(calls) == 1


@pytest.mark.parametrize("profile_id,expected_cap,expected_cost", [
    (OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID, "5.00", "0.00003"),
    (OPENROUTER_GPT55_MODEL_PROFILE_ID, "4.95", "0.00020"),
])
def test_stronger_model_shares_unchanged_qualification_journal(tmp_path, profile_id, expected_cap, expected_cost):
    """Prerequisite, Methods, Engineering and Console share the same profile-bound budget."""
    profiles = development_model_profiles()
    profile = profiles.get(profile_id)
    hy4 = profiles.get(HY4_FLASH_EVALUATION_MODEL_PROFILE_ID)
    journal = tmp_path / "shared.jsonl"
    requests = []

    def reply(value):
        requests.append(value)
        return httpx.Response(200, json={"usage": {"prompt_tokens": 10, "completion_tokens": 5}})

    limits = qualification_budget(profile, "capability")
    assert limits["max_calls"] == 200 and Decimal(limits["max_cost_usd"]) == Decimal(expected_cap)
    journal.write_text(json.dumps({"kind": "limits", **limits}) + "\n")
    oracle = tmp_path / "oracle.json"
    oracle.write_text("{}")
    digest = sha256(oracle.read_bytes()).hexdigest()
    declare_campaign(journal, CampaignPlan(deliverable="Shared allowance across stages", inputs={str(oracle): digest},
        oracle_sha256=digest, authorization="test-operator", rationale="Verify aggregate accounting",
        permitted_repairs="None", attempts=("shared",), max_calls=200, max_cost_usd=Decimal(expected_cap),
        max_tokens=1_000_000, max_seconds=600, max_repairs=0, repeated_failure_limit=1,
        attempt_max_calls=200, attempt_max_cost_usd=Decimal(expected_cap),
        attempt_max_tokens=1_000_000, attempt_max_seconds=600))
    start_attempt(journal, "shared")
    for stage in ("capability", "methods", "full_authoring", "full_authoring"):
        assert qualification_budget(profile, stage) == limits
        meter = qualification_transport(profile, stage, journal, transport=httpx.MockTransport(reply))
        anyio.run(meter.handle_async_request, request())
    original = journal.read_bytes()
    validate_journal_budget(journal, limits, require_existing=True)
    with pytest.raises(ValueError, match="cannot be changed"):
        validate_journal_budget(journal, qualification_budget(hy4, "capability"))
    with pytest.raises(ValueError, match="profile-bound"):
        amend_model_campaign_call_limit(journal, previous_max_calls=200, max_calls=201, approval_reference="TRD-788")
    assert journal.read_bytes() == original
    rows = [json.loads(line) for line in original.splitlines()]
    assert rows[0]["profile_digest"] == profile.profile_digest
    assert len(requests) == sum(row["kind"] == "dispatch" for row in rows) == 4
    assert Decimal(rows[-1]["charged_usd"]) == Decimal(expected_cost)


def test_requested_input_capture_is_exact_and_excludes_credentials_and_replies(tmp_path):
    """Explicit input inspection retains the body privately, bound to its accounting row."""
    value = request()
    meter = BoundedModelTransport(journal=tmp_path / "calls.jsonl", max_calls=1, max_cost_usd=Decimal("1"),
        input_rate=Decimal("0"), output_rate=Decimal("0"), context_tokens=8192, output_tokens=1024,
        request_directory=tmp_path / "inputs", transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json={"response": "private-response"})))
    anyio.run(meter.handle_async_request, value)
    saved, = (tmp_path / "inputs").glob("*.json")
    assert saved.read_bytes() == value.content
    assert saved.stat().st_mode & 0o777 == 0o600
    assert "credential-canary" not in saved.read_text() and "private-response" not in saved.read_text()
    rows = [json.loads(line) for line in meter.journal.read_text().splitlines()]
    snapshot, = [row for row in rows if row["kind"] == "request_snapshot"]
    dispatch, = [row for row in rows if row["kind"] == "dispatch"]
    assert snapshot["request_id"] == dispatch["request_id"]
    assert snapshot["sha256"] == sha256(value.content).hexdigest()
    assert "prompt-canary" not in meter.journal.read_text()
