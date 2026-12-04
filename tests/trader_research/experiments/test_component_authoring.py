"""Authorized pure-component source revisions and managed complete-output checks.

Subject: The existing Python authoring lifecycle extended to reusable components.
Level: Application and actual Linux-worker integration.
Collaborators: Real core types, immutable in-memory artifacts, atomic decision
    store, explicit synthetic human decisions and independently frozen answers.
Guarantees: Whole-output conformance, exact meaning/source/oracle pins, bounded
    execution, immutable repairs and no relaunch after an acknowledged reservation.
Non-goals: Real human acceptance, historical fitness, profitability or Postgres durability.
"""

from copy import deepcopy
import json
import sys

import pytest

from trader_research.experiments.implementations import (
    ImplementationVersion,
    load_passed_implementation, retained_component_submission_digest, submit_python_revision,
    get_implementation, search_implementations, ImplementationSearchRequest,
    compare_implementation, ImplementationComparisonRequest,
)
from trader_research.experiments.implementations.component_checks import validate_component_cases
from trader_research.foundation import ArtifactReference
from trader_research.governance.orchestration.component_decisions import (
    ComponentDecisionCommand, ComponentDecisionDenied,
    ComponentPins,
)
from tests.trader_research.governance.support.component_decisions import decision_service
from tests.trader_research.experiments.support.component_authoring import (
    ALLOCATION, COMPOSITE, FIXTURES, SCOPE, _arguments, _setup,
)


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="managed pure components require Linux isolation")


def test_session_caller_rejects_an_unrelated_evaluate_method():
    """A matching method name cannot admit a scalar result for a session score request."""
    context = _setup("momentum")
    source = "class Wrong:\n    def evaluate(self, inputs): return 1\ndef build_component(parameters): return Wrong()"
    result = submit_python_revision(**_arguments(context, source=source))
    assert not result.ok
    fixture = result.data["implementation_validation_report"]["fixture"]
    assert fixture["runtime_contract"] == "trader.predictions.SessionSignal"
    assert fixture["caller_check"] == "blocked"
    assert "typed core result" in str(fixture["case_results"][0]["blockers"])


@pytest.mark.parametrize("profile", ["momentum", "reversal", "composite", "equal", "proportional"])
def test_all_pure_kinds_match_the_independent_frozen_whole_outputs(profile):
    """Real isolated producers pass every frozen value and required invalid-input case."""
    context = _setup(profile)
    interface = context["brief"].data.get("signal_interface")
    result = submit_python_revision(**_arguments(context, source=interface["example"] if interface else None))
    assert result.ok, result
    report = result.data["implementation_validation_report"]
    if interface:
        assert report["fixture"]["runtime_contract"] == interface["contract"]
        assert report["fixture"]["caller_check"] == "passed"
    manifest = context["brief"].data["reference_cases"]
    assert [row["name"] for row in report["fixture"]["case_results"]] == manifest["required_case_names"]
    implementation, _ = load_passed_implementation(context["artifacts"], report["validation_id"],
        expected_kind=context["brief"].data["definition"]["kind"], component_authority=context["executor"])
    reservation = context["executor"].read(context["working_id"]).attempts[0]
    assert retained_component_submission_digest(implementation) == reservation.request_digest
    assert reservation.status == "completed"
    assert context["executor"].read(context["working_id"]).adoption_receipt_id is None
    comparison_request = ImplementationComparisonRequest(
        implementation.implementation_version_id,
        component_pins=ComponentPins(definition_ref=context["definition"], formal_report_ref=context["formal"],
                                    case_set_ref=reservation.pins.case_set_ref),
    )
    comparison = compare_implementation(context["artifacts"], comparison_request, component_authority=context["executor"])
    assert comparison.ok and comparison.data["component_disposition"] == "human_review"
    assert not comparison.data["direct_reuse_eligible"]
    report_ref = ArtifactReference(**result.artifacts["implementation_validation_report"])
    implementation_ref = ArtifactReference(**result.artifacts["implementation_version"])
    bad_ref = ArtifactReference(artifact_type=report_ref.artifact_type, uri=report_ref.uri,
                               metadata={"payload_sha256": "0" * 64})
    with pytest.raises(ComponentDecisionDenied):
        context["human"].decide(context["working_id"], ComponentDecisionCommand(
            operation_key="bad-adoption", expected_revision=reservation.revision, action="adopt",
            definition_ref=context["definition"], implementation_ref=implementation_ref, report_ref=bad_ref,
            rationale="Synthetic tampered-evidence rejection check"))
    adopted = context["human"].decide(context["working_id"], ComponentDecisionCommand(
        operation_key="adopt", expected_revision=reservation.revision, action="adopt",
        definition_ref=context["definition"], implementation_ref=implementation_ref, report_ref=report_ref,
        rationale="Explicit synthetic test-operator adoption after independent technical checks"))
    assert context["human"].read(context["working_id"]).adoption_receipt_id == adopted.receipt_id
    comparison = compare_implementation(context["artifacts"], comparison_request, component_authority=context["executor"])
    assert comparison.ok and comparison.data["component_disposition"] == "direct_reuse"
    assert comparison.data["adoption_receipt_id"] == adopted.receipt_id
    context["human"].decide(context["working_id"], ComponentDecisionCommand(
        operation_key="reject-adopted", expected_revision=adopted.revision, action="reject",
        definition_ref=context["definition"], implementation_ref=implementation_ref, report_ref=report_ref,
        rationale="Explicit synthetic withdrawal of adoption preserves technical evidence"))
    comparison = compare_implementation(context["artifacts"], comparison_request, component_authority=context["executor"])
    assert comparison.ok and comparison.data["component_disposition"] == "human_review"
    assert not comparison.data["direct_reuse_eligible"]


@pytest.mark.parametrize("profile,fixture", [("composite", "wrong_composite.py.txt"), ("equal", "wrong_allocator.py.txt")])
def test_wrong_score_or_uncapped_cash_is_retained_then_repaired_against_the_same_oracle(profile, fixture):
    """The deliberate .8 and 50/50 errors fail; corrected source preserves the answer key."""
    context = _setup(profile)
    failed = submit_python_revision(**_arguments(context, source=(FIXTURES / fixture).read_text()))
    assert not failed.ok and failed.data["implementation_validation_report"]["status"] == "blocked", failed
    original = deepcopy(failed.data)
    fixed = submit_python_revision(**_arguments(context, operation="repair-2",
        previous=ArtifactReference(**failed.artifacts["implementation_version"])))
    assert fixed.ok, fixed
    old = original["implementation_version"]
    new = fixed.data["implementation_version"]
    assert old["implementation_version_id"] != new["implementation_version_id"]
    assert old["runtime_requirements"]["component"]["reference_cases"] == new["runtime_requirements"]["component"]["reference_cases"]
    assert failed.data == original
    assert [item.status for item in context["executor"].read(context["working_id"]).attempts] == ["failed", "completed"]


def test_completed_retry_reopens_exact_receipts_without_worker_relaunch(monkeypatch):
    """A lost reply cannot consume another budget unit or run the same source again."""
    context = _setup("composite")
    arguments = _arguments(context)
    first = submit_python_revision(**arguments)
    assert first.ok, first
    def forbidden(*args, **kwargs):
        raise AssertionError("replay tried to launch a worker")
    monkeypatch.setattr("trader_research.experiments.implementations.isolation.process.ManagedProcess", forbidden)
    second = submit_python_revision(**arguments)
    assert second.ok and second.data == first.data
    assert len(context["executor"].read(context["working_id"]).attempts) == 1


def test_missing_human_authority_prevents_registration_and_execution():
    """A formally valid meaning alone cannot authorize an authored source attempt."""
    context = _setup("equal", authorize=False)
    result = submit_python_revision(**_arguments(context))
    assert not result.ok and not result.artifacts
    assert not context["executor"].read(context["working_id"]).attempts


def test_caller_cannot_supply_a_more_convenient_component_oracle():
    """Representative order fixtures cannot replace the retained component answer key."""
    context = _setup("equal")
    arguments = _arguments(context)
    arguments["behavior_cases"] = []
    result = submit_python_revision(**arguments)
    assert not result.ok and not context["executor"].read(context["working_id"]).attempts


def test_static_import_failure_retains_exact_source_and_scope_without_runtime_results():
    """Forbidden imports produce an immutable blocked report after one authorized reservation."""
    context = _setup("equal")
    result = submit_python_revision(**_arguments(context, source="import os\n" + ALLOCATION))
    assert not result.ok and result.data["implementation_validation_report"]["fixture"]["status"] == "not_run", result
    report = result.data["implementation_validation_report"]
    assert report["fixture"]["case_results"] == []
    assert context["executor"].read(context["working_id"]).attempts[0].status == "failed"


def test_required_rejection_and_closed_case_fields_cannot_be_removed():
    """The checker refuses missing nonfinite coverage and old case field names before workers."""
    manifest = deepcopy(_setup("composite")["brief"].data["reference_cases"])
    manifest["rejections"] = []
    with pytest.raises(ValueError, match="nonempty"):
        validate_component_cases(manifest, "composite")
    manifest = deepcopy(_setup("composite")["brief"].data["reference_cases"])
    manifest["cases"][0]["expected_output"] = manifest["cases"][0].pop("expected")
    with pytest.raises(ValueError, match="closed contract"):
        validate_component_cases(manifest, "composite")


def test_component_identity_rejects_the_replaced_scalar_registry_contract():
    """Retained scalar registry identities cannot silently become session-score implementations."""
    context = _setup("equal")
    result = submit_python_revision(**_arguments(context, source="import os\n" + ALLOCATION))
    payload = deepcopy(result.data["implementation_version"])
    payload["entrypoint"]["runtime_contract"] = "trader.signals.Signal"
    with pytest.raises(ValueError, match="runtime contract"):
        ImplementationVersion.from_dict(payload)


def test_component_catalogue_requires_scope_and_never_confuses_checking_with_adoption():
    """New component source is visible only to its trusted scope and never implicitly reusable."""
    context = _setup("equal")
    result = submit_python_revision(**_arguments(context, source="import os\n" + ALLOCATION))
    reference = result.artifacts["implementation_version"]["uri"]
    assert not get_implementation(context["artifacts"], reference, include_source=True).ok
    owned = get_implementation(context["artifacts"], reference, include_source=True, component_authority=context["executor"])
    assert owned.ok and not owned.data["implementation"]["direct_reuse_eligible"]
    wrong = decision_service(context["executor"].store, context["artifacts"], requested_by="human:other",
                                      scope_id=SCOPE, actor="strategy_engineering")
    assert not get_implementation(context["artifacts"], reference, component_authority=wrong).ok
    query = ImplementationSearchRequest(implementation_kinds=("allocation",), include_unadmitted=True)
    assert search_implementations(context["artifacts"], query).data["result_count"] == 0
    results = search_implementations(context["artifacts"], query, component_authority=context["executor"]).data
    assert results["result_count"] == 1
    row = results["implementations"][0]
    assert row["implementation_uri"] == reference and not row["direct_reuse_eligible"]
    assert "runtime_requirements" not in row
    assert "python_bundle" in owned.data["implementation"]["runtime_requirements"]


def test_component_catalogue_reports_rows_omitted_for_size(monkeypatch):
    """A large discovery page keeps a ranked prefix and discloses the omitted matches."""
    context = _setup("equal")
    submit_python_revision(**_arguments(context, source="import os\n" + ALLOCATION))
    query = ImplementationSearchRequest(implementation_kinds=("allocation",), include_unadmitted=True)

    def search():
        return search_implementations(context["artifacts"], query, component_authority=context["executor"])

    row = search().data["implementations"][0]
    rows = [
        {**row, "catalogue_ref": f"implementation:{index:02}", "description": "d" * 2000,
         "runtime_requirements": {"manifest": "m" * 8000}}
        for index in reversed(range(20))
    ]
    monkeypatch.setattr("trader_research.experiments.implementations.catalog._canonical_rows", lambda *_: rows)
    result = search().data
    count = result["result_count"]
    assert 0 < count < 20 and result["omitted_for_size"] == 20 - count
    assert [item["catalogue_ref"] for item in result["implementations"]] == [
        f"implementation:{index:02}" for index in range(count)
    ]
    assert len(json.dumps(result, separators=(",", ":")).encode()) < 32_000
    rows[-1]["description"] = "x" * 32_000
    assert not search().ok


@pytest.mark.parametrize("body,expected_code", [("return {}", "user_exception"), ("while True: pass", "request_timeout")])
def test_malformed_or_nonreturning_component_is_bounded_and_retains_failure_receipts(body, expected_code):
    """Bad typed output and a stuck callback cannot escape the aggregate authorized worker budget."""
    context = _setup("composite")
    source = COMPOSITE.replace("return weighted_score_sum(inputs, weights=self.weights)", body)
    arguments = _arguments(context, source=source, bounds={"request_timeout_seconds": 3, "wall_time_seconds": 8})
    arguments["timeout_seconds"] = 8
    result = submit_python_revision(**arguments)
    assert not result.ok and result.data["implementation_validation_report"]["status"] == "blocked", result
    rows = result.data["implementation_validation_report"]["fixture"]["case_results"]
    codes = [receipt["code"] for row in rows for receipt in row["failure_receipts"]]
    assert expected_code in codes
    assert context["executor"].read(context["working_id"]).attempts[0].status == "failed"


def test_missing_isolation_does_not_fall_back_to_host_component_execution(monkeypatch):
    """Unavailable worker isolation retains blocked evidence without invoking source locally."""
    context = _setup("composite")
    arguments = _arguments(context)
    monkeypatch.setattr("trader_research.experiments.implementations.isolation.process.shutil.which", lambda _: None)
    result = submit_python_revision(**arguments)
    assert not result.ok and result.data["implementation_validation_report"]["status"] == "blocked", result
    assert all(not row["actual"] for row in result.data["implementation_validation_report"]["fixture"]["case_results"])
