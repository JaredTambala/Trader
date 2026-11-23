"""Actual managed component admission through the controlled MCP source boundary.

Subject: Retained Coding Workspace package to authorized pure-component admission.
Level: MCP/application integration with the real Linux managed worker.
Collaborators: Actual in-memory stores, independent Methodology oracle, explicit
synthetic operator receipts and real process isolation; no fake model or worker.
Guarantees: Source custody, retained technical outcomes, exact replay and scope.
Non-goals: Real user approval, trading quality, market data or database durability.
"""

from dataclasses import replace
import sys

import pytest

from tests.trader_mcp.tools.experiments.test_authoring_tools import _setup, _call
from tests.trader_research.experiments.support.component_authoring import SIGNAL
from tests.trader_research.governance.support.component_decisions import command


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual managed admission requires Linux isolation")


def _package(server, current, ctx, source):
    created = _call(server, "coding_create_workspace", {"attempt_id": current[0].attempt_id,
        "build_contract_id": ctx["working_id"]})
    assert created["ok"], created
    workspace = created["data"]["workspace"]["workspace_id"]
    written = _call(server, "coding_write_candidate_file", {"workspace_id": workspace,
        "relative_path": "implementation.py", "content": source})
    assert written["ok"], written
    packaged = _call(server, "coding_package_candidate", {"workspace_id": workspace})
    assert packaged["ok"] and packaged["side_effect"] == "local_mutating", packaged
    assert "source_code" not in packaged["data"]["candidate_package"]
    return packaged["data"]["candidate_package"]["package_id"]


def test_mcp_managed_submission_retains_public_result_and_replays_after_revocation(tmp_path, monkeypatch):
    """Exact authorized source passes actual cases and never relaunches on retained replay."""
    ctx, server, current, _, _, _ = _setup(tmp_path, "strategy_engineering_agent", accepted=True, selected=True, timeout=120)
    package_id = _package(server, current, ctx, SIGNAL)
    args = {"name": "Momentum", "version": "1", "implementation_kind": "signal",
        "candidate_package_id": package_id, "factory_name": "build_component",
        "definition_ref": ctx["definition"].to_dict(), "formal_report_ref": ctx["formal"].to_dict(),
        "expected_revision": 2, "operation_key": "source-1", "timeout_seconds": 120}
    result = _call(server, "research_submit_python_revision", args)
    assert result["ok"], result
    assert result["data"]["implementation_validation_report"]["valid"] is True
    assert set(result["data"]["implementation_version"]) <= {
        "implementation_version_id", "implementation_kind", "name", "version", "source_hash"}
    state = ctx["human"].read(ctx["working_id"])
    assert len(state.attempts) == 1 and state.adoption_receipt_id is None
    pins = state.attempts[0].pins.model_dump(mode="json")
    comparison = _call(server, "research_compare_implementation", {
        "implementation_ref": result["artifacts"]["implementation_version"]["uri"], "component_pins": pins})
    assert comparison["ok"] and comparison["data"]["component_disposition"] == "human_review", comparison
    attempt = _call(server, "research_get_component_attempt", {"reservation_id": state.attempts[0].reservation_id})
    assert attempt["ok"] and attempt["data"]["attempt"]["status"] == "completed"
    recovered = _call(server, "research_get_component_attempt", {"operation_key": "source-1"})
    assert recovered["artifacts"] == result["artifacts"]
    assert recovered["data"] == attempt["data"]
    work = _call(server, "research_get_component_work")["data"]["working"]
    assert work["authorization_budget"]["remaining_attempts"] == 1
    assert work["latest_attempt"]["reservation_id"] == state.attempts[0].reservation_id
    ctx["human"].decide(ctx["working_id"], command(ctx, "revoke_authority"))
    def forbidden(*args, **kwargs):
        raise AssertionError("exact replay attempted to launch another managed worker")
    monkeypatch.setattr("trader_research.experiments.implementations.isolation.process.ManagedProcess", forbidden)
    repeated = _call(server, "research_submit_python_revision", args)
    assert repeated["ok"] and repeated["artifacts"] == result["artifacts"], repeated
    assert len(ctx["human"].read(ctx["working_id"]).attempts) == 1
    assert not _call(server, "research_submit_python_revision", {**args, "version": "changed"})["ok"]
    implementation = result["artifacts"]["implementation_version"]["uri"]
    own = _call(server, "research_get_implementation", {"implementation_ref": implementation})
    assert own["ok"] and own["data"]["implementation"]["direct_reuse_eligible"] is False, own
    current[0] = replace(current[0], requested_by="human:other")
    assert not _call(server, "research_get_implementation", {"implementation_ref": implementation})["ok"]


def test_coding_package_cannot_be_submitted_under_a_foreign_attempt(tmp_path):
    """Known package IDs cannot grant another delegation custody of retained source."""
    ctx, server, current, _, _, _ = _setup(tmp_path, "strategy_engineering_agent", accepted=True, selected=True, timeout=120)
    package_id = _package(server, current, ctx, SIGNAL)
    current[0] = replace(current[0], attempt_id="other_attempt")
    args = {"name": "Momentum", "version": "1", "implementation_kind": "signal",
        "candidate_package_id": package_id, "factory_name": "build_component",
        "definition_ref": ctx["definition"].to_dict(), "formal_report_ref": ctx["formal"].to_dict(),
        "expected_revision": 2, "operation_key": "source-1", "timeout_seconds": 120}
    rejected = _call(server, "research_submit_python_revision", args)
    assert not rejected["ok"] and rejected["errors"][0]["code"] == "authoring_access_denied"
    assert ctx["human"].read(ctx["working_id"]).attempts == ()


def test_retained_check_binds_original_author_bytes_and_new_checker(tmp_path):
    """Only a submission-only checker may consume the exact prior author's package."""
    from hashlib import sha256
    from trader_mcp.protocol.authoring import RetainedCandidate

    ctx, server, current, _, _, _ = _setup(tmp_path, "strategy_engineering_agent", accepted=True, selected=True, timeout=120)
    original = current[0]
    package = _package(server, current, ctx, SIGNAL)
    command = "research_submit_python_revision"
    match = RetainedCandidate(package, sha256(SIGNAL.encode()).hexdigest(), original.attempt_id)
    with pytest.raises(ValueError, match="submission-only"):
        replace(original, attempt_id="checker", retained_candidate=match)
    checker = replace(original, attempt_id="checker", actor="agent:checker", capabilities=frozenset({command}),
                      retained_candidate=match)
    args = {"name": "Momentum", "version": "1", "implementation_kind": "signal", "candidate_package_id": package,
            "factory_name": "build_component", "definition_ref": ctx["definition"].to_dict(),
            "formal_report_ref": ctx["formal"].to_dict(), "expected_revision": 2, "operation_key": "checked", "timeout_seconds": 120}
    for wrong in (replace(match, package_id="another"), replace(match, author_attempt_id="other"),
                  replace(match, source_hash="0" * 64)):
        current[0] = replace(checker, retained_candidate=wrong)
        assert not _call(server, command, args)["ok"]
    assert not ctx["human"].read(ctx["working_id"]).attempts
    current[0] = checker
    assert _call(server, command, args)["ok"]
    receipt, = ctx["human"].read(ctx["working_id"]).attempts
    assert receipt.actor == checker.actor and receipt.status == "completed"
