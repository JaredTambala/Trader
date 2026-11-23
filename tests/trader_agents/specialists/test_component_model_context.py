"""Bounded component context at the construction-to-admission boundary.

Subject: Meaning retention, transient source visibility and runtime-owned submission identities.
Level: Offline policy and projection contracts.
Collaborators: Real projection/binding functions with explicit synthetic tool observations.
Guarantees: Accepted meaning remains visible, older source is omitted during admission,
    fresh authorized reads remain usable, and models cannot choose submission custody.
Non-goals: Model competence, actual MCP execution and durable database recovery.
"""

import json

from langchain_core.messages import HumanMessage, SystemMessage
import pytest

from trader_agents.checkpointing import checkpoint_safe_observation
from trader_agents.contracts.domain import AgentPhase, AgentRole, SpecialistConclusion, ToolObservation
from trader_agents.mcp.policy import PolicyViolation
from trader_agents.model_runtime.programs import first_slice_programs
from trader_agents.model_runtime.request_budget import prepared_request_bound
from trader_agents.specialists.component_engineering import prepare_submission
from trader_agents.specialists.strategy_engineering import (
    _fit_model_observations, _model_observations, _safe_observation, _retain_model_observations, _retain_observation_history, _update_lifecycle,
)
from tests.trader_agents.specialists.support.component_engineering import context


def _observation(name, number, summary):
    return ToolObservation(call_id=f"call-{number}", tool_name=name, ok=True,
                           command=name, agent_owner="strategy_engineering_agent",
                           side_effect="read_only", summary=summary)


def test_admission_keeps_meaning_while_removing_old_source_and_preserving_package():
    """Admission retains the complete brief after twelve reads without replaying repository source."""
    brief = _observation("research_get_component_brief", 0,
                         {"definition": {"parameters": {"lookback_sessions": 63}},
                          "reference_cases": {"cases": [{"expected": "unchanged"}]}})
    reads = [_observation("coding_read_repository_file", n,
                          {"content": "untrusted-repository-text " * 500, "content_sha256": str(n)})
             for n in range(1, 13)]
    package = _observation("coding_package_candidate", 13,
                           {"candidate_package": {"package_id": "exact-package",
                                                  "declared_functions": ["build_component"]}})
    raw = [brief, *reads, package]
    safe = [checkpoint_safe_observation(item) for item in raw]
    transient = {item.call_id: item for item in raw}
    construction = _model_observations(safe, transient, component=True, phase=AgentPhase.CONSTRUCT)
    admission = _model_observations(safe, transient, component=True, phase=AgentPhase.ADMIT)
    assert len(admission) == 12
    assert admission[0]["summary"] == brief.summary
    assert admission[-1]["summary"] == package.summary
    assert "untrusted-repository-text" not in json.dumps(admission)
    assert len(json.dumps(admission)) < len(json.dumps(construction)) / 4
    assert _model_observations(safe, {}, component=True, phase=AgentPhase.ADMIT) == admission
    program = first_slice_programs().for_role(AgentRole.STRATEGY_ENGINEERING)
    instruction = SystemMessage(program.system_instruction_for("component_turn") + "\n\n"
                                + program.instruction_for("component_turn"))
    assignment = {"phase": "admit", "interface": "exact pinned interface", "authority": "exact work receipt"}

    def request_bound(observations):
        context = HumanMessage(json.dumps({**assignment, "observations": observations}))
        return prepared_request_bound([instruction, context], (), SpecialistConclusion)

    replayed = [item.model_dump(mode="json") for item in raw]
    assert admission[0] == replayed[0] and admission[-1] == replayed[-1]
    assert request_bound(admission) < request_bound(replayed)


def test_admission_explicit_candidate_reread_remains_visible_only_in_current_process():
    """A requested fresh source read informs the next choice without persisting its contents."""
    source = _observation("coding_read_candidate_file", 1, {"content": "def authored_factory(p): pass"})
    safe = checkpoint_safe_observation(source)
    visible = _model_observations([safe], {source.call_id: source}, component=True, phase=AgentPhase.ADMIT)
    reopened = _model_observations([safe], {}, component=True, phase=AgentPhase.ADMIT)
    assert visible[0]["summary"] == source.summary
    assert "authored_factory" not in json.dumps(reopened)


def test_written_candidate_releases_old_repository_text_but_fresh_read_is_visible():
    """Checking a written candidate needs its receipt, not repeated construction excerpts."""
    source = _observation("coding_read_repository_file", 1, {"content": "old repository excerpt"})
    written = _observation("coding_write_candidate_file", 2, {"content_bytes": 100, "content_sha256": "a" * 64})
    fresh = _observation("coding_read_repository_file", 3, {"content": "new purposeful read"})
    safe = [checkpoint_safe_observation(item) for item in (source, written, fresh)]
    transient = {item.call_id: item for item in (source, written, fresh)}
    visible = _model_observations(safe[:2], transient, component=True, phase=AgentPhase.CONSTRUCT)
    assert "old repository excerpt" not in json.dumps(visible)
    assert visible[-1]["summary"]["content_bytes"] == 100
    reread = _model_observations(safe, transient, component=True, phase=AgentPhase.CONSTRUCT)
    assert reread[-1]["summary"]["content"] == "new purposeful read"


def test_repository_observation_retention_preserves_the_prompt_byte_ceiling():
    """Several legal reads keep the newest excerpts within the aggregate byte limit."""
    reads = [_observation("coding_read_repository_file", index,
        {"relative_path": f"path_{index}.py", "content": str(index) * 30_300})
        for index in range(3)]
    retained = {}
    history = []
    for read in reads:
        safe = checkpoint_safe_observation(read)
        history.append(safe.model_dump(mode="json"))
        retained = _retain_model_observations(retained, history, read, safe)
    assert set(retained) == {read.call_id for read in reads[-2:]}


def test_required_brief_survives_both_history_and_model_projection_pressure():
    """Optional source excerpts cannot evict exact meaning or work authority from a later request."""
    brief = _observation("research_get_component_brief", 0,
                         {"definition": {"missing": "stop", "units": "score"}, "interface": "exact"})
    work = _observation("research_get_component_work", 1, {"working": {"revision": 3}})
    history = [item.model_dump(mode="json") for item in (brief, work)]
    for number in range(2, 35):
        history = _retain_observation_history([*history, _observation("coding_read_repository_file", number,
            {"bounded_file_text": "x" * 10_000}).model_dump(mode="json")], component=True)
    assert history[:2] == [brief.model_dump(mode="json"), work.model_dump(mode="json")]
    projected = _model_observations([ToolObservation.model_validate(item) for item in history], {}, component=True)
    fitted = _fit_model_observations({"build_contract": "x" * 60_000}, projected, component=True)
    assert fitted[:2] == history[:2]
    assert fitted[-1] == history[-1]
    assert len(json.dumps({"build_contract": "x" * 60_000, "observations": fitted}).encode()) < 90_000


def test_required_context_overflow_stops_instead_of_silently_removing_meaning():
    """An oversized mandatory brief produces an actionable pre-inference stop."""
    brief = _observation("research_get_component_brief", 0, {"definition": "x" * 31_000})
    work = _observation("research_get_component_work", 1, {"working": "x" * 31_000})
    current = _observation("coding_run_check", 2, {"check": "x" * 31_000})
    required = [item.model_dump(mode="json") for item in (brief, work, current)]
    with pytest.raises(PolicyViolation, match="Required meaning"):
        _fit_model_observations({}, required, component=True)
    with pytest.raises(PolicyViolation, match="Required meaning"):
        _retain_observation_history(required, component=True)


@pytest.mark.parametrize("write_tool", ["coding_write_candidate_file", "coding_get_candidate_write_status"])
def test_candidate_and_check_survive_unrelated_reads_but_not_candidate_mutation(write_tool):
    """Current actionable source and check detail stay usable until the candidate changes."""
    candidate = _observation("coding_read_candidate_file", 1, {"content": "def value(): return 1"})
    check = _observation("coding_run_check", 2, {"check": {"stdout": "expected 2, found 1"}})
    unrelated = _observation("research_search_strategy_catalogue", 3, {"results": []})
    written = _observation(write_tool, 4, {"relative_path": "implementation.py", "content_bytes": 24, "content_sha256": "a" * 64})
    history, transient = [], {}
    for actual in (candidate, check, unrelated):
        safe = checkpoint_safe_observation(actual)
        history.append(safe.model_dump(mode="json"))
        transient = _retain_model_observations(transient, history, actual, safe)
    assert set(transient) == {candidate.call_id, check.call_id}
    assert "expected 2, found 1" in json.dumps(transient[check.call_id].summary)
    projected = _model_observations([ToolObservation.model_validate(item) for item in history],
                                    transient, component=True, phase=AgentPhase.ADMIT)
    assert "expected 2, found 1" in json.dumps(projected)
    safe = checkpoint_safe_observation(written)
    history.append(safe.model_dump(mode="json"))
    assert _retain_model_observations(transient, history, written, safe) == {}
    reopened = _model_observations([ToolObservation.model_validate(item) for item in history],
                                   {}, component=True, phase=AgentPhase.ADMIT)
    assert {item["call_id"] for item in reopened} == {unrelated.call_id, written.call_id}
    lifecycle = {"checks_passed": ["compile"], "package_id": "old-package", "package_source_hash": "old-source"}
    _update_lifecycle(lifecycle, name=written.tool_name, observation=written, component=True)
    assert lifecycle == {"checks_passed": [], "package_id": None, "package_source_hash": None,
                         "check_handoff": None, "candidate_files": {"implementation.py": "a" * 64}}


@pytest.mark.parametrize("field", ["candidate_package_id", "name", "implementation_kind", "definition_ref",
                                   "formal_report_ref", "expected_revision", "operation_key",
                                   "previous_implementation_ref"])
def test_model_cannot_supply_runtime_owned_submission_fields(field):
    """Submission rejects caller-supplied custody rather than silently translating the proposal."""
    *_, request = context()
    arguments = {"version": "1", "factory_name": "authored_factory", "timeout_seconds": 30, field: "injected"}
    with pytest.raises(PolicyViolation, match="Trader supplies package and authority identities"):
        prepare_submission(arguments, request, {})


def test_rejected_attempt_keeps_actionable_failure_across_reads_and_reopening():
    """Failure evidence remains required and source-free until a newer attempt supersedes it."""
    failed = _observation("research_get_component_attempt", 0, {
        "attempt": {"status": "failed", "operation_key": "original"},
        "implementation_validation_report": {"valid": False, "blockers": ["output differs"],
            "fixture": {"case_results": [{"name": "normal", "status": "blocked",
                "actual": [{"scores": {"XLE": "0.800000000000"}}],
                "blockers": ["complete output differs"], "source_code": "must-not-persist"}]}}})
    safe = _safe_observation(failed)
    history = [safe.model_dump(mode="json")]
    for index in range(1, 22):
        history = _retain_observation_history([*history, _observation("research_get_implementation", index,
            {"implementation": {"source_hash": str(index)}}).model_dump(mode="json")], component=True)
    projected = _model_observations([ToolObservation.model_validate(item) for item in history], {},
                                    component=True, phase=AgentPhase.ADMIT)
    fitted = _fit_model_observations({}, projected, component=True)
    assert fitted[0] == safe.model_dump(mode="json")
    assert "0.800000000000" in json.dumps(fitted)
    assert "complete output differs" in json.dumps(fitted)
    assert "must-not-persist" not in json.dumps(fitted)


def test_failed_implementation_read_stays_transiently_visible_across_other_reads():
    """One explicit source read survives diagnosis but never enters a checkpoint or new candidate."""
    source = _observation("research_get_implementation", 1, {"implementation": {
        "implementation_uri": "research://postgres/implementation_version/failed",
        "source_hash": "a" * 64, "source_code": "def rejected(): return 0.8"}})
    attempt = _observation("research_get_component_attempt", 2, {"attempt": {"status": "failed"}})
    history, transient = [], {}
    for actual in (source, attempt):
        safe = _safe_observation(actual)
        history.append(safe.model_dump(mode="json"))
        transient = _retain_model_observations(transient, history, actual, safe)
    observations = [ToolObservation.model_validate(item) for item in history]
    visible = _model_observations(observations, transient, component=True, phase=AgentPhase.ADMIT)
    assert "def rejected()" in json.dumps(visible)
    assert "def rejected()" not in json.dumps(history)
    assert "def rejected()" not in json.dumps(_model_observations(observations, {}, component=True, phase=AgentPhase.ADMIT))
    written = _observation("coding_write_candidate_file", 3, {"content_bytes": 30})
    safe = _safe_observation(written)
    assert _retain_model_observations(transient, [*history, safe.model_dump(mode="json")], written, safe) == {}
