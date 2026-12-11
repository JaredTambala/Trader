"""Replay accepted bar-signal authoring and account for every prepared request.

Subject: Console Supervisor and Engineering candidate handoff at the native Nemotron wire.
Level: Cross-package qualification on guarded PostgreSQL with the pinned Docker check runner.
Collaborators: Actual Console host, checkpointing, role graphs, native SDK, MCP,
    Coding Workspace, independent admission, and a fresh reopening process.
Guarantees: The strict cap covers a checked candidate and final review while
    preserving the correction allowance, with immutable evidence after reopen.
Non-goals: Hosted model quality, provider token estimates, and human adoption.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path

from jsonschema import Draft202012Validator
import httpx
import pytest

from trader_agents import development_model_profiles, first_slice_programs, open_postgres_checkpointer
from trader_agents.checkpointing import coordinator_thread_config
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_agents.mcp.runtime import MUTATION_REASON_FIELD
from trader_agents.model_runtime import middleware
from trader_agents.model_runtime.profiles import NEMOTRON_ULTRA_MODEL_PROFILE_ID
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.model_runtime.request_budget import context_breakdown, prepared_request_body, wire_input_bound
from trader_agents.observability.console import CompositeObservabilityEventSink
from trader_agents.observability.events import AgentEventName, RecordingObservabilityEventSink
from trader_console_api.conversation_runtime import _services, open_conversation_runtime
from trader_research.foundation import json_payload_hash
from trader_research.governance import AttemptStatus
from trader_research.methodology.component_reference import component_validator_digest
from tests.cross_package.qualification.support.accepted_momentum import accepted_bar_turn
from tests.cross_package.qualification.support import paired_authoring_campaign as campaign
from tests.cross_package.qualification.support.source_identity import source_inventory
from tests.trader_agents.model_runtime.test_native_provider_models import _hosted_response
from tests.trader_console_api.application.test_conversation_runtime_postgres import (
    OWNER, SCOPE, _fresh_process_reopen, authoring_host as authoring_host,
)

pytestmark = pytest.mark.postgres

STRICT_TOKENS = 150_000
STRICT_CALLS = 12
IMAGE_VARIABLE = "TRADER_OFFLINE_AUTHORING_CHECK_IMAGE"
REPORT_VARIABLE = "TRADER_OFFLINE_AUTHORING_REPORT_DIRECTORY"
REVIEW_SUMMARY = (
    "The two-close change signal passed the rising-price, falling-price and insufficient-history cases. "
    "The checked implementation is available for human review and has no adoption receipt."
)

# Matching model choices use prior responses retained by the native
# Nemotron diagnostic. Later settlements use a deterministic wire-size sensitivity
# assumption, with no claim about provider usage on these inputs.
RETAINED_USAGE = {
    "task": (18_504, 572),
    "choose_build": (14_187, 46),
}


def _supervisor_choice(public, offered):
    if not public["specialist_returns"]:
        return "task", {"task": {
            "task_id": "implement-accepted-signal", "role": "strategy_engineering",
            "work_kind": "construct",
            "required_evidence": ["implementation_version", "implementation_validation_report"],
            "expected_information_gain": "Determine whether the accepted signal passes its independent checks.",
        }}
    specialist, = public["specialist_returns"]
    decision = {"reviewed_delegation_ids": [specialist["delegation_id"]],
                "criteria_applied": ["Exact accepted meaning, current work authority and independent full-output checks."]}
    if specialist["status"] == "ready":
        assert offered == {"AuthoringDecision"}
        assert public["verified_delegation_ids"] == [specialist["delegation_id"]]
        assert public["checked_build"] == {"delegation_id": specialist["delegation_id"], "fulfilled_delegation_ids": []}
        decision.update(action="conclude", summary=REVIEW_SUMMARY, cited_evidence_refs=specialist["evidence_refs"])
    else:
        assert specialist["blockers"][0]["code"] == "request_budget_exhausted", specialist
        assert offered == {"AuthoringDecision"}
        decision.update(action="stop_fail_closed", summary="The required Engineering request exceeds the admitted budget.",
                        blockers=specialist["blockers"])
    return "AuthoringDecision", decision


def _engineering_choice(index, public, receipts, source):
    mutation_reason = {MUTATION_REASON_FIELD: "Perform the authorized offline fixture source check."}
    if index == 0:
        assert any(name == "research_search_implementations" and result["ok"] for name, result in receipts)
        return "choose_build", {"build_decision": "author"}
    if index == 1:
        assert any(name == "coding_create_workspace" and result["ok"] for name, result in receipts)
        return "coding_write_candidate_file", {
            "workspace_id": public["lifecycle"]["workspace_id"], "relative_path": "implementation.py",
            "content": source, **mutation_reason,
        }
    assert index == 2
    return "ready_to_check", {"implementation_path": "implementation.py", "version": "offline-fixture-v1",
                              "factory_name": "build_component", "timeout_seconds": 300}


def _token_rows(requests, prepared, hold, budget):
    elapsed_tokens = 0
    for row, (stage, prepared_total) in zip(requests, prepared, strict=True):
        assert row["stage"] == stage
        assert row["wire_input_bound"] + row["wire_output_limit"] <= prepared_total
        slots_held = {"supervisor_initial": 0, "engineering": 2, "supervisor_review": 1}[stage]
        if stage == "supervisor_review" and row["offered_delegation"]:
            # With a larger fixture grant the Supervisor may still have the work
            # menu. Such a request is outside the two separately held review slots.
            slots_held = 2
        peak = elapsed_tokens + prepared_total + hold * slots_held
        row.update(settled_before=elapsed_tokens, prepared_total=prepared_total, held_review_slots=slots_held,
                   held_tokens=hold * slots_held, peak_tokens=peak, margin_to_150000=STRICT_TOKENS - peak,
                   peak_calls=row["number"] + slots_held,
                   margin_to_12=STRICT_CALLS - row["number"] - slots_held)
        assert peak <= budget.max_tokens
        elapsed_tokens += row["settlement"]["input_tokens"] + row["settlement"]["output_tokens"]
    return elapsed_tokens


@pytest.mark.parametrize("reject_final_review", [False, True], ids=["accepted-review", "invalid-review"])
def test_offline_supervised_candidate_handoff(authoring_host, tmp_path, monkeypatch, reject_final_review):
    """Run the actual worker through the funded review, then reopen with no dispatch."""
    image = os.environ.get(IMAGE_VARIABLE)
    if not image:
        pytest.skip(f"{IMAGE_VARIABLE} must select the pinned isolated workspace image")
    host, artifacts = authoring_host
    _, human, _ = _services(host.decisions.store._connection, host.settings, OWNER, actor=OWNER)
    state, working_id, brief = accepted_bar_turn(host.conversations, human, artifacts, owner=OWNER, scope=SCOPE)
    source = brief.data["signal_interface"]["example"]
    candidate_sha256 = sha256(source.encode()).hexdigest()
    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    programs = first_slice_programs(model_profile_id=profile.profile_id)
    budget = replace(campaign.BUDGET, max_model_calls=STRICT_CALLS, max_tokens=STRICT_TOKENS)
    source_sha256 = json_payload_hash(source_inventory(campaign.ROOT))
    guide = campaign.ROOT / "src/trader_research/coding/component_authoring.md"
    policy = AuthoringHostPolicy(model_profile_id=profile.profile_id, budget=budget,
                                 validator_sha256=component_validator_digest(),
                                 python_quality_guide=guide.read_text())
    environment = replace(host.environment, allow_coding_workspace=True, coding_container_image=image,
                          coding_workspace_root=tmp_path / "isolated-workspaces", coding_repository_root=campaign.ROOT,
                          coding_repository_revision=source_sha256)
    requests, prepared, receipts = [], [], []
    sink = RecordingObservabilityEventSink()
    physical_stage = {
        (True, False): "engineering", (False, False): "supervisor_initial", (False, True): "supervisor_review",
    }

    real_prepared = middleware.prepared_request_bound

    def observe_preparation(messages, tools, final_schema, **kwargs):
        bound = real_prepared(messages, tools, final_schema, **kwargs)
        public = json.loads(messages[1].content)
        stage = physical_stage["build_contract" in public, bool(public.get("specialist_returns"))]
        detail = context_breakdown(prepared_request_body(messages, tools, final_schema, **kwargs))
        prepared.append((stage, bound, detail))
        return bound

    monkeypatch.setattr(middleware, "prepared_request_bound", observe_preparation)

    task_declaration = {}

    def reply(request):
        assert request.url.host == "openrouter.ai"
        wire = json.loads(request.content)
        assert wire["tool_choice"] == "auto"
        public = json.loads(wire["messages"][1]["content"])
        stage = physical_stage["build_contract" in public, bool(public.get("specialist_returns"))]
        offered = {tool["function"]["name"] for tool in wire["tools"]}
        expected_output = min(3_072, profile.max_output_tokens) if offered == {"AuthoringDecision"} else profile.max_output_tokens
        assert wire["max_tokens"] == expected_output
        if stage == "engineering":
            index = sum(row["stage"] == stage for row in requests)
            if index == 2:
                assert offered == {"ready_to_check", "coding_read_candidate_file", "coding_write_candidate_file", "SpecialistConclusion"}
                assert "Trader recorded a nonempty implementation.py" in public["assignment"]["continuation"]
            name, args = _engineering_choice(index, public, receipts, source)
        else:
            name, args = _supervisor_choice(public, offered)
            if reject_final_review and stage == "supervisor_review":
                args = {**args, "operator_question": "Adopt this version?"}
        assert name in offered
        if name == "task":
            task_declaration.update(next(tool for tool in wire["tools"] if tool["function"]["name"] == name))
            schema = task_declaration["function"]["parameters"]
            validator = Draft202012Validator(schema)
            assert schema["required"] == ["task"] and schema["additionalProperties"] is False
            assert set(schema["properties"]) == {"task"}
            branches = {branch["properties"]["role"]["const"]: branch for branch in schema["properties"]["task"]["oneOf"]}
            methods_only = {"question", "component_kind", "evidence_notes", "unresolved_fields", "mutation_requested", "signal_interface"}
            engineering = branches["strategy_engineering"]
            assert engineering["additionalProperties"] is False
            assert set(branches["quant_methods_agent"]["properties"]) - set(engineering["properties"]) == methods_only
            assert methods_only.isdisjoint(engineering["properties"])
            assert engineering["properties"]["required_evidence"]["items"]["type"] == "string"
            assert not validator.is_valid({**args, "component_kind": "signal"})
            assert not validator.is_valid({"task": {**args["task"], "component_kind": "signal"}})
            assert validator.is_valid(args)
            assert not validator.is_valid(args["task"])
            assert not validator.is_valid({"subagent_type": "strategy_engineering", "description": json.dumps(args)})
        if name in RETAINED_USAGE:
            input_tokens, output_tokens = RETAINED_USAGE[name]
            usage_basis = "indicated prior Nemotron choice; historical request was different"
        else:
            input_tokens = len(request.content) * 19 // 100
            output_tokens = max(60, len(json.dumps(args).encode()) // 3)
            usage_basis = "sensitivity: floor(0.19 × wire bytes) input, max(60, floor(argument bytes / 3)) output"
        answer = _hosted_response(profile.model, upstream=profile.openrouter_route.upstream,
                                  content=None, tool_name=name, arguments=args)
        answer["usage"] = {"prompt_tokens": input_tokens, "completion_tokens": output_tokens,
                           "total_tokens": input_tokens + output_tokens}
        requests.append({
            "number": len(requests) + 1, "stage": stage, "choice": name, "phase": public.get("phase"),
            "context_breakdown": context_breakdown(wire),
            "wire_bytes": len(request.content), "wire_sha256": sha256(request.content).hexdigest(),
            "wire_input_bound": wire_input_bound(request.content), "wire_output_limit": wire["max_tokens"],
            "offered_delegation": "task" in offered,
            "settlement": {"input_tokens": input_tokens, "output_tokens": output_tokens, "basis": usage_basis},
        })
        return httpx.Response(200, json=answer)

    dsn = host.settings.database_url.get_secret_value()

    async def execute():
        async with open_postgres_checkpointer(dsn=dsn, setup=True):
            pass
        async with (
            open_chat_model(profile, environment={"TRADER_AGENTS_LLM_API_KEY": "offline-fixture"},
                            transport=httpx.MockTransport(reply)) as model,
            open_conversation_runtime(settings=host.settings, requested_by=OWNER, environment=environment,
                                      policy=policy, checkpoint_dsn=dsn, model_environment={}, model=model) as worker,
        ):
            worker.event_emitter.sink = CompositeObservabilityEventSink((worker.event_emitter.sink, sink))
            open_mcp = worker.open_mcp

            @asynccontextmanager
            async def observe_mcp(context, invocation):
                async with open_mcp(context, invocation) as binding:
                    call_tool = binding.session.call_tool

                    async def call_and_record(name, *args, **kwargs):
                        result = await call_tool(name, *args, **kwargs)
                        receipts.append((name, result.structuredContent))
                        return result

                    binding.session.call_tool = call_and_record
                    yield binding

            worker.open_mcp = observe_mcp
            result = await worker.run_pending(state.conversation_id)
            attempt, = result.attempts
            checkpoint = await worker._checkpoint(attempt.session_id)
            return result, checkpoint

    result, checkpoint = asyncio.run(execute())
    specialist, = checkpoint["specialist_returns"]
    # The initial authoring context derives one review grant and retains it in the
    # actual delegation. Recover the hold from that reservation and reconcile the
    # first preparation against the current sizing policy.
    work_grant, = checkpoint["delegations"]
    held_review = (budget.max_tokens - sum(RETAINED_USAGE["task"]) - work_grant["reserved_tokens"]) // 2
    assert held_review == checkpoint["authoring"]["review_request_tokens"]
    assert work_grant["reserved_model_calls"] == STRICT_CALLS - 3
    starts = [event for event in sink.events if event.name == AgentEventName.MODEL_CALL_STARTED]
    dispatched_prepared = []
    if len(requests) != len(starts) or len(starts) != len(prepared):
        failure = {"blockers": specialist["blockers"], "held_review": held_review,
                   "source_tree_sha256": source_sha256, "programs": programs.public_manifest(),
                   "prepared_input_bounds": prepared, "wire_requests": requests,
                   "started_requests": [event.fields for event in starts]}
        if destination := os.environ.get(REPORT_VARIABLE):
            with (Path(destination) / "unfunded-or-incomplete.json").open("x", encoding="utf-8") as report:
                json.dump(failure, report, indent=2, sort_keys=True)
        pytest.fail(f"Prepared, started and answered model requests differ. {failure['blockers']}")

    for (stage, input_bound, _), event, row in zip(prepared, starts, requests, strict=True):
        assert event.fields["output_limit_tokens"] == row["wire_output_limit"]
        total_bound = input_bound + row["wire_output_limit"]
        assert event.fields["reserved_tokens"] == total_bound
        dispatched_prepared.append((stage, total_bound))
    total = _token_rows(requests, dispatched_prepared, held_review, budget)
    settled = checkpoint["budget_usage"]
    assert total == settled["input_tokens"] + settled["output_tokens"]
    assert settled["model_calls"] == len(requests)
    attempt, = result.attempts
    working = host.decisions.read(working_id)
    pins = list(state.context.evidence_refs)
    if reject_final_review:
        assert attempt.status is AttemptStatus.FAILED
        assert checkpoint["decision"]["blockers"][0]["code"] == "model_contract_invalid"
        assert specialist["findings"][0] in result.turns[-1].text
        assert "decide whether to adopt" in result.turns[-1].text
        assert checkpoint["decision"]["summary"] == result.turns[-1].text
    else:
        assert attempt.status is AttemptStatus.SUCCEEDED, (attempt, specialist, [name for name, _ in receipts])
        assert result.turns[-1].text == REVIEW_SUMMARY
    final_request = requests[-1]
    assert final_request["choice"] == "AuthoringDecision"
    assert final_request["held_review_slots"] == (2 if final_request["offered_delegation"] else 1)
    expected_reviews = 2 if reject_final_review else 1
    assert [row["choice"] for row in requests] == [
        "task", "choose_build", "coding_write_candidate_file", "ready_to_check",
        *(["AuthoringDecision"] * expected_reviews),
    ]
    assert all(row["margin_to_150000"] >= 0 and row["margin_to_12"] >= 0 for row in requests)
    reservation, = working.attempts
    assert reservation.status == "completed"
    assert 0 < reservation.timeout_seconds <= 60
    assert not working.adoption_receipt_id
    pins.extend((reservation.implementation_ref, reservation.report_ref))
    expected_checks = ("coding_write_candidate_file", "coding_run_check", "coding_package_candidate",
                       "research_submit_python_revision", "coding_destroy_workspace")
    effects = [(name, value) for name, value in receipts if name in expected_checks]
    assert tuple(name for name, _ in effects) == expected_checks
    assert all(value["ok"] for _, value in effects)
    checked = effects[1][1]["data"]["check"]
    assert checked["check_name"] == "compile" and checked["status"] == "passed"
    assert checked["metadata"]["runner"] == "docker" and not checked["metadata"]["network_enabled"]
    admission = effects[3][1]["data"]["implementation_validation_report"]
    assert admission["status"] == "passed"
    cases = admission["fixture"]["case_results"]
    assert admission["fixture"]["runtime_contract"] == "trader.signals.Signal"
    assert {case["name"] for case in cases} == {"up", "down", "insufficient_history"}
    assert all(case["status"] == "passed" for case in cases)
    assert admission["source_hash"] == candidate_sha256
    by_name = {case["name"]: case for case in cases}
    for name, expected in (("up", 2.0), ("down", -0.1)):
        assert [row["value"] for row in by_name[name]["actual"]] == pytest.approx([expected, expected])
    short_history = by_name["insufficient_history"]
    assert not short_history["actual"] and len(short_history["failure_receipts"]) == 2
    check_evidence = {"isolated_check": checked, "independent_report": admission,
                      "write_receipt": effects[0][1]["data"], "package_receipt": effects[2][1]["data"]}
    assert check_evidence["write_receipt"]["content_sha256"] == candidate_sha256
    assert check_evidence["package_receipt"]["candidate_package"]["source_hash"] == candidate_sha256

    def artifact_digests():
        return {pin.uri: json_payload_hash(artifacts.load_artifact(pin.artifact_type, pin.uri.rsplit("/", 1)[-1]))
                for pin in pins}

    before_reopen = artifact_digests()
    assert before_reopen == {pin.uri: pin.metadata["payload_sha256"] for pin in pins}
    recovery = _fresh_process_reopen(dsn, policy, result.conversation_id)
    assert recovery == {"conversation_sha256": json_payload_hash(result.model_dump(mode="json")),
                        "decision_receipt_uri": checkpoint["decision_receipt_ref"]["uri"],
                        "model_calls": 0, "sdk_connections": 0}
    assert host.decisions.read(working_id) == working
    assert artifact_digests() == before_reopen

    async def retained_checkpoint():
        async with open_postgres_checkpointer(dsn=dsn) as saver:
            reopened = await saver.aget_tuple(coordinator_thread_config(attempt.session_id))
            return reopened.checkpoint["channel_values"]

    assert asyncio.run(retained_checkpoint()) == checkpoint
    assert json_payload_hash(source_inventory(campaign.ROOT)) == source_sha256
    recovery.update(canonical_artifact_digests=before_reopen, working_unchanged=True, checkpoint_unchanged=True)
    if destination := os.environ.get(REPORT_VARIABLE):
        path = Path(destination) / ("invalid-review.json" if reject_final_review else "strict.json")
        data = {
            "scenario": "strict-two-close-bar-signal", "externally_dispatched_model_calls": 0, "fixture_source_sha256": candidate_sha256,
            "source_tree_sha256": source_sha256, "driver_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
            "dependency_lock_sha256": sha256((campaign.ROOT / "uv.lock").read_bytes()).hexdigest(),
            "oracle_sha256": json_payload_hash(brief.data["reference_cases"]),
            "effective_host_budget": budget.to_dict(), "original_ceiling": {"calls": STRICT_CALLS, "tokens": STRICT_TOKENS},
            "profile": profile.to_dict(), "programs": programs.public_manifest(), "review_and_correction_each": held_review,
            "retained_usage_source": "nemotron-concrete-authoring-01/budget.jsonl",
            "model_facing_task": task_declaration, "requests": requests, "blocked_preparations": [], "settled_tokens": total,
            "mcp_sequence": [{"tool": name, "ok": value["ok"]} for name, value in receipts],
            "specialist": specialist, "working": working.model_dump(mode="json"), "conversation": result.model_dump(mode="json"),
            "checks": check_evidence, "fresh_process": recovery,
        }
        with path.open("x", encoding="utf-8") as report:
            json.dump(data, report, indent=2, sort_keys=True)
            report.write("\n")
