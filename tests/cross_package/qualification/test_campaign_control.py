"""Protect the operator-declared qualification campaign across physical requests.

Subject: Aggregate stopping and reviewed outcomes, not the agent runtime.
Level: Qualification adapter contract.
Collaborators: Real locked journal, file digests, native HTTP requests; mocked network.
Guarantees: No label/reset escape, no unknown-request retry, bounded tokens/time,
independent outcome records and explicit unmeasured cost.
Non-goals: Model quality, reviewer honesty, real provider pricing or production admission.
"""

from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import anyio
import httpx
import pytest

from trader_agents.model_runtime.profiles import NEMOTRON_ULTRA_MODEL_PROFILE_ID, OPENROUTER_GPT55_MODEL_PROFILE_ID, development_model_profiles
from tests.cross_package.qualification.support import campaign_control as control
from tests.cross_package.qualification.support.model_budget import qualification_budget, qualification_transport


def _campaign(tmp_path: Path, *, profile_id=OPENROUTER_GPT55_MODEL_PROFILE_ID, remove_call_quota=False, **changes):
    profile = development_model_profiles().get(profile_id)
    journal = tmp_path / "physical.jsonl"
    limits = qualification_budget(profile, "full_authoring", remove_call_quota=remove_call_quota)
    journal.write_text(json.dumps({"kind": "limits", **limits}) + "\n")
    oracle = tmp_path / "oracle.json"
    oracle.write_text('{"independent": true}')
    digest = sha256(oracle.read_bytes()).hexdigest()
    plan = control.CampaignPlan(deliverable="One independently correct component",
        inputs={str(oracle): digest}, oracle_sha256=digest, authorization="operator-test-authority",
        rationale="Test the frozen implementation path", permitted_repairs="One implementation correction",
        attempts=("direct", "supervised"), max_calls=6, max_cost_usd=Decimal("4.95"), max_tokens=1_000_000,
        max_seconds=600, max_repairs=1, repeated_failure_limit=1,
        attempt_max_calls=6, attempt_max_cost_usd=Decimal("4.95"), attempt_max_tokens=1_000_000,
        attempt_max_seconds=600).model_dump(mode="python")
    plan = {**plan, **changes}
    for suffix in ("calls", "cost_usd", "tokens", "seconds"):
        plan.setdefault("attempt_max_" + suffix, plan["max_" + suffix])
    plan = control.CampaignPlan.model_validate(plan)
    control.declare_campaign(journal, plan)
    return journal, profile, plan


def _request(journal, profile, calls, *, fail=False):
    def network(request):
        calls.append(request)
        if fail:
            raise httpx.ReadError("private-provider-detail")
        return httpx.Response(200, json={"usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.001}})
    meter = qualification_transport(profile, "full_authoring", journal, transport=httpx.MockTransport(network))
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions", json={"messages": [], "max_tokens": profile.max_output_tokens})
    return anyio.run(meter.handle_async_request, request)


def _result(plan, **changes):
    values = dict(attempt="direct", verdict="pass", evidence=plan.inputs, reviewer="independent-test-reviewer", repairs=0)
    return control.AttemptResult(**{**values, **changes})


def test_public_transport_refuses_missing_plan_and_active_attempt(tmp_path):
    """All production campaign entrypoints require a declaration before physical dispatch."""
    journal, profile, plan = _campaign(tmp_path)
    calls = []
    with pytest.raises(RuntimeError, match="active predeclared"):
        _request(journal, profile, calls)
    with pytest.raises(ValueError, match="frozen campaign plan"):
        _request(tmp_path / "new-label.jsonl", profile, calls)
    assert calls == []


def test_recreation_shares_attempt_and_cannot_reset_declaration(tmp_path):
    """Recreated transports consume the same counters; duplicate labels do not start again."""
    journal, profile, plan = _campaign(tmp_path, max_calls=2)
    control.start_attempt(journal, "direct")
    calls = []
    _request(journal, profile, calls)
    _request(journal, profile, calls)
    with pytest.raises(RuntimeError, match="aggregate"):
        _request(journal, profile, calls)
    with pytest.raises(ValueError, match="replace"):
        control.declare_campaign(journal, plan)
    with pytest.raises(ValueError, match="recover"):
        control.start_attempt(journal, "supervised")
    assert len(calls) == 2


def test_closed_dispatch_preserves_unused_budget_for_independent_review(tmp_path):
    """A first outcome stops new physical requests and still admits an independent verdict."""
    journal, profile, plan = _campaign(tmp_path)
    control.start_attempt(journal, "direct")
    control.close_attempt_dispatch(journal, "direct")
    calls = []
    with pytest.raises(RuntimeError, match="closed physical dispatch"):
        _request(journal, profile, calls)
    control.record_attempt_result(journal, _result(plan))
    assert not calls and control.campaign_report(journal)["independently_correct_deliveries"] == 1


def test_token_reservation_blocks_before_network(tmp_path):
    """An insufficient token grant cannot dispatch even when money and calls remain."""
    journal, profile, plan = _campaign(tmp_path, max_tokens=100)
    control.start_attempt(journal, "direct")
    calls = []
    with pytest.raises(RuntimeError, match="aggregate"):
        _request(journal, profile, calls)
    assert not calls


def test_one_free_attempt_can_observe_usage_beyond_either_quota(tmp_path):
    """Cross both historical quotas, retain exact usage and deny dispatch after the first outcome."""
    journal, profile, _ = _campaign(tmp_path, profile_id=NEMOTRON_ULTRA_MODEL_PROFILE_ID,
        remove_call_quota=True, max_calls=None, max_tokens=None, attempt_max_calls=None, attempt_max_tokens=None,
        max_cost_usd=Decimal(0), attempt_max_cost_usd=Decimal(0), attempts=("supervised",), max_repairs=0)
    control.start_attempt(journal, "supervised")
    def accepted(request):
        return httpx.Response(200, json={"usage": {"prompt_tokens": 12_000, "completion_tokens": 50, "cost": 0}})
    meter = qualification_transport(profile, "full_authoring", journal, transport=httpx.MockTransport(accepted),
                                    remove_call_quota=True)
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions",
                            json={"messages": [], "max_tokens": profile.max_output_tokens})
    for _ in range(13):
        anyio.run(meter.handle_async_request, request)
    usage = control.campaign_report(journal)["physical_usage_including_prior_attempts"]
    assert (usage["calls"], usage["tokens_or_reserved"]) == (13, 156_650)
    control.close_attempt_dispatch(journal, "supervised")
    with pytest.raises(RuntimeError, match="first outcome"):
        anyio.run(meter.handle_async_request, request)


def test_deadline_stops_inference_but_allows_failure_record(tmp_path, monkeypatch):
    """Expired execution can record its inconclusive outcome without funding more work."""
    journal, profile, plan = _campaign(tmp_path)
    control.start_attempt(journal, "direct")
    rows = [json.loads(line) for line in journal.read_text().splitlines()]
    from tests.cross_package.qualification.support import model_budget
    monkeypatch.setattr(model_budget, "time", lambda: rows[1]["started_at"] + 600)
    calls = []
    with pytest.raises(RuntimeError, match="time limit"):
        _request(journal, profile, calls)
    control.record_attempt_result(journal, _result(plan, verdict="inconclusive", classification="insufficient_evidence",
        failure_signature="deadline", unresolved_claim="No admitted candidate"))
    assert not calls
    assert control.campaign_report(journal)["results"][0]["verdict"] == "inconclusive"


def test_unknown_provider_dispatch_is_charged_and_never_retried(tmp_path):
    """A lost reply remains charged and blocks even a recreated native transport."""
    journal, profile, plan = _campaign(tmp_path)
    control.start_attempt(journal, "direct")
    calls = []
    with pytest.raises(httpx.ReadError):
        _request(journal, profile, calls, fail=True)
    with pytest.raises(RuntimeError, match="unsettled"):
        _request(journal, profile, calls)
    usage = control.campaign_report(journal)["physical_usage_including_prior_attempts"]
    assert len(calls) == usage["calls"] == usage["unmeasured_usage_calls"] == 1
    assert Decimal(usage["charged_usd"]) > 0
    assert "private-provider-detail" not in journal.read_text()


def test_remaining_deadline_cancels_a_pending_request_and_preserves_charge(tmp_path, monkeypatch):
    """The campaign deadline bounds a slow request rather than only checking the next one."""
    journal, profile, plan = _campaign(tmp_path)
    control.start_attempt(journal, "direct")
    rows = [json.loads(line) for line in journal.read_text().splitlines()]
    from tests.cross_package.qualification.support import model_budget
    monkeypatch.setattr(model_budget, "time", lambda: rows[1]["started_at"] + 599.99)

    async def slow(request):
        await anyio.sleep(1)
        return httpx.Response(200)

    meter = qualification_transport(profile, "full_authoring", journal, transport=httpx.MockTransport(slow))
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions", json={"messages": [], "max_tokens": profile.max_output_tokens})
    with pytest.raises(TimeoutError):
        anyio.run(meter.handle_async_request, request)
    report = control.campaign_report(journal)
    assert report["physical_usage_including_prior_attempts"]["unmeasured_usage_calls"] == 1
    assert Decimal(report["physical_usage_including_prior_attempts"]["charged_usd"]) > 0


def test_frozen_input_change_stops_before_network(tmp_path):
    """A source or oracle change cannot silently reuse the old declared experiment."""
    journal, profile, plan = _campaign(tmp_path)
    control.start_attempt(journal, "direct")
    Path(next(iter(plan.inputs))).write_text("changed")
    calls = []
    with pytest.raises(ValueError, match="frozen digest"):
        _request(journal, profile, calls)
    assert not calls


@pytest.mark.parametrize("classification,verdict,limit", [("numerical", "fail", 1), ("infrastructure", "inconclusive", 2)])
def test_failure_stop_prevents_next_predeclared_arm(tmp_path, classification, verdict, limit):
    """Repeated numerical failure or one infrastructure failure halts the declared campaign."""
    journal, profile, plan = _campaign(tmp_path, repeated_failure_limit=limit)
    control.start_attempt(journal, "direct")
    control.record_attempt_result(journal, _result(plan, verdict=verdict, classification=classification,
        failure_signature="same-boundary", unresolved_claim="No independently correct delivery"))
    with pytest.raises(RuntimeError, match="failure"):
        control.start_attempt(journal, "supervised")


def test_repairs_require_predeclared_remaining_allowance(tmp_path):
    """An explicit repair is reserved once and results cannot hide its count."""
    journal, profile, plan = _campaign(tmp_path)
    control.start_attempt(journal, "direct")
    control.authorize_repair(journal, reason="Correct one diagnosed indexing defect")
    with pytest.raises(RuntimeError, match="repair allowance"):
        control.authorize_repair(journal, reason="Try again")
    with pytest.raises(ValueError, match="preauthorized"):
        control.record_attempt_result(journal, _result(plan, repairs=2))
    control.record_attempt_result(journal, _result(plan, repairs=1))
    assert control.campaign_report(journal)["repairs"] == 1


def test_authoring_grants_cannot_expand_or_reset_reserved_repairs(tmp_path):
    """Existing Trader reservation limits enforce the exact campaign repair allowance."""
    journal, profile, plan = _campaign(tmp_path)
    control.start_attempt(journal, "direct")
    assert control.authoring_attempt_limit(journal) == 1
    working = {"working_id": "momentum", "authorization_receipt_id": "accepted-work",
        "receipts": [{"receipt_id": "accepted-work", "command": {"budget": {"max_attempts": 2}}}]}
    with pytest.raises(ValueError, match="repair allowance"):
        control.bind_authoring_grant(journal, working)
    control.authorize_repair(journal, reason="One declared implementation correction")
    assert control.authoring_attempt_limit(journal) == 2
    control.bind_authoring_grant(journal, working)
    original = journal.read_bytes()
    control.bind_authoring_grant(journal, working)
    assert journal.read_bytes() == original
    with pytest.raises(ValueError, match="replace"):
        control.bind_authoring_grant(journal, {**working, "working_id": "another-working-version"})


def test_report_counts_failed_calls_and_keeps_cost_claims_separate(tmp_path):
    """The denominator is independently correct deliveries and unmeasured cost stays unknown."""
    journal, profile, plan = _campaign(tmp_path, repeated_failure_limit=2)
    control.start_attempt(journal, "direct")
    calls = []
    _request(journal, profile, calls)
    control.record_attempt_result(journal, _result(plan, verdict="fail", classification="numerical",
        failure_signature="wrong-weights", unresolved_claim="Allocator exceeds cap"))
    control.start_attempt(journal, "supervised")
    _request(journal, profile, calls)
    control.record_attempt_result(journal, _result(plan, attempt="supervised"))
    report = control.campaign_report(journal)
    assert report["attempts"] == ["direct", "supervised"]
    assert report["independently_correct_deliveries"] == 1
    assert report["provider_cost_per_correct_delivery_usd"] == "0.002"
    assert report["total_cost_usd"] is None and report["compute_cost_usd"] is None
    assert report["coding_agent_usage"] == "unmeasured"
    assert report["active_attempt"] is None
    with pytest.raises(ValueError, match="recover"):
        control.start_attempt(journal, "direct")


def test_previous_requests_count_without_inventing_reviewed_attempts(tmp_path):
    """Adding controls to an existing journal retains past charged usage as unclassified."""
    journal, profile, plan = _campaign(tmp_path)
    rows = [json.loads(line) for line in journal.read_text().splitlines()]
    rows.insert(1, {"kind": "dispatch", "request_id": "old", "reserved_usd": "0.40960"})
    journal.write_text("".join(json.dumps(row) + "\n" for row in rows))
    report = control.campaign_report(journal)
    assert report["prior_unclassified_calls"] == 1
    assert report["physical_usage_including_prior_attempts"]["tokens_or_reserved"] == 40960
    assert report["attempts"] == [] and report["provider_cost_per_correct_delivery_usd"] is None


@pytest.mark.parametrize("verdict,classification", [("pass", "numerical"), ("fail", "infrastructure"), ("inconclusive", "semantics")])
def test_verdicts_cannot_confuse_wrong_results_with_missing_evidence(tmp_path, verdict, classification):
    """An incorrect answer and inability to assess the answer remain different outcomes."""
    journal, profile, plan = _campaign(tmp_path)
    with pytest.raises(ValueError):
        _result(plan, verdict=verdict, classification=classification, failure_signature="boundary", unresolved_claim="claim")
