"""Test exact evidence and budget binding for staged component qualification.

Subject: The Methods-to-Engineering campaign driver.
Level: Driver contract with real filesystem and immutable reference fixtures.
Collaborators: Retained campaign journals and deterministic qualification controls.
Guarantees: Separate prerequisite accounting, one full journal and exact constituent pins.
Non-goals: PostgreSQL provisioning, live provider choices and implementation admission.
"""

import asyncio
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from trader_agents.model_runtime.profiles import (
    HY4_FLASH_EVALUATION_MODEL_PROFILE_ID, OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID,
    OPENROUTER_GPT55_MODEL_PROFILE_ID, development_model_profiles,
)
from tests.cross_package.qualification.support import component_model_campaign as driver
from tests.cross_package.qualification.support.model_budget import qualification_budget


ROOT = Path(__file__).resolve().parents[3]
ORACLE = ROOT / "tests/trader_research/experiments/fixtures/component_reference_v1.json"
IMAGE = "qualification/coding@sha256:" + "a" * 64


def _definition(component):
    reference = component["artifacts"]["definition"]
    return reference["uri"], {"reference": reference, "payload": component["definition"]}


@pytest.mark.parametrize("profile_id,shared", [
    (HY4_FLASH_EVALUATION_MODEL_PROFILE_ID, False),
    (OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID, True),
    (OPENROUTER_GPT55_MODEL_PROFILE_ID, True),
])
def test_reviewed_methods_link_preserves_full_shared_journal(tmp_path, monkeypatch, profile_id, shared):
    """Reuse only an exact linked proposal and keep every later stage on the same full journal."""
    identity = {"source_root": str(ROOT), "source_sha256": "b" * 64, "dependency_lock_sha256": "c" * 64}
    choice = tmp_path / "choice"
    choice.mkdir()
    profile = development_model_profiles().get(profile_id)
    full = tmp_path / "full"
    full.mkdir()
    journal = full / "calls.jsonl"
    previous = tmp_path / "methods"
    previous.mkdir()
    previous_journal = journal if shared else previous / "calls.jsonl"
    budget = qualification_budget(profile, "methods")
    previous_journal.write_text(json.dumps({"kind": "limits", **budget}) + "\n")
    original = previous_journal.read_bytes()
    prerequisite = choice / "choice-summary.json"
    driver._write_new(prerequisite, {"verdict": "four_case_choice_prerequisite_passed",
        "profile_id": profile_id, "source_sha256": identity["source_sha256"],
        "profile_digest": profile.profile_digest, "budget_journal": str(previous_journal), "model_budget": budget,
        "driver_sha256": driver._driver_pins()["native_capability_gate.py"]})
    monkeypatch.setenv("TRADER_MODEL_CHOICE_EVIDENCE", str(choice))
    driver._write_new(previous / "campaign.json", {
        **driver._campaign_pins(identity, profile_id), "budget_journal": str(previous_journal), "schema": "component_campaign_a",
        "model_budget": budget, "drivers": driver._driver_pins(),
        "choice_prerequisite": {"evidence": str(prerequisite), "evidence_sha256": sha256(prerequisite.read_bytes()).hexdigest()},
    })
    driver._write_new(previous / "conversation.json", {"conversation_id": "conversation_test"})
    components = json.loads(ORACLE.read_text())["components"]
    momentum = components["momentum"]
    definition_uri, definition = _definition(momentum)
    reversal_uri, reversal = _definition(components["reversal"])
    cases_ref = momentum["artifacts"]["reference_cases"]
    report = {
        "valid": True, "definition": definition["reference"], "reference_cases": cases_ref,
        "validator_sha256": momentum["reference_cases"]["validator_sha256"],
    }
    report_ref = {**momentum["artifacts"]["formal_report"],
                  "metadata": {"payload_sha256": driver.json_payload_hash(report)}}
    evidence = previous / "proposal.json"
    driver._write_new(evidence, {"after": {"conversation_id": "conversation_test"}, "canonical_artifacts": {
        definition_uri: definition, report_ref["uri"]: {"reference": report_ref, "payload": report},
        cases_ref["uri"]: {"reference": cases_ref, "payload": momentum["reference_cases"]},
        reversal_uri: reversal,
    }})
    review = previous / "review.json"
    driver._write_new(review, {"verdict": "passed", "evidence_file": evidence.name,
        "evidence_sha256": sha256(evidence.read_bytes()).hexdigest(), "definition_uri": definition_uri})
    asyncio.run(driver._setup(full, identity, journal,
        model_profile_id=profile_id, full_authoring=True, image=IMAGE, resume_reviewed_methods=review))
    campaign = driver.load_full_authoring_campaign(full, identity, journal, IMAGE)
    assert campaign["schema"] == "component_campaign_a"
    assert previous_journal.read_bytes() == original
    assert json.loads((full / "conversation.json").read_text()) == {"conversation_id": "conversation_test"}
    with pytest.raises(ValueError, match="original physical journal"):
        driver.load_full_authoring_campaign(full, identity, tmp_path / "foreign.jsonl", IMAGE)

    composite = tmp_path / "composite"
    composite.mkdir()
    asyncio.run(driver._setup(composite, identity, journal, model_profile_id=profile_id,
        full_authoring=True, image=IMAGE, share_schema_with=full))
    shared = driver.load_full_authoring_campaign(composite, identity, journal, IMAGE)
    context = driver._begin_context(SimpleNamespace(ingredient_review=[review], predecessor_review=None), shared, identity)
    assert {(ref.artifact_type, ref.uri) for ref in context.evidence_refs} == {
        ("component_definition", definition_uri), ("component_formal_report", report_ref["uri"]),
        ("component_reference_cases", cases_ref["uri"]),
    }
    review.write_text("{}")
    with pytest.raises(ValueError, match="linked campaign provenance changed"):
        driver.load_full_authoring_campaign(full, identity, journal, IMAGE)


@pytest.mark.parametrize("mismatch", [None, "source", "evidence", "artifact", "policy", "driver"])
def test_reviewed_source_continuation_pins_original_canonical_handoff(tmp_path, monkeypatch, mismatch):
    """Carry exact reviewed artifacts into a distinct setup and fail closed on any changed pin."""
    profile_id = OPENROUTER_GPT55_MODEL_PROFILE_ID
    profile = development_model_profiles().get(profile_id)
    old = {"source_root": str(ROOT), "source_sha256": "a" * 64, "dependency_lock_sha256": "c" * 64}
    new = {**old, "source_sha256": "b" * 64}
    monkeypatch.setattr(driver, "read_source_identity", lambda root: old)
    budget = qualification_budget(profile, "methods")
    journal = tmp_path / "same-journal.jsonl"
    journal.write_text(json.dumps({"kind": "limits", **budget}) + "\n")
    old_driver_root = tmp_path / "source25"
    support = old_driver_root / "tests/cross_package/qualification/support"
    support.mkdir(parents=True)
    for file in driver._driver_pins():
        (support / file).write_bytes((Path(driver.__file__).parent / file).read_bytes() + b"\n# old fixture\n")
    original_drivers = driver._driver_pins(support)

    choice = tmp_path / "choice"
    choice.mkdir()
    prerequisite = choice / "choice-summary.json"
    driver._write_new(prerequisite, {
        "verdict": "four_case_choice_prerequisite_passed", "profile_id": profile_id,
        "source_sha256": new["source_sha256"], "profile_digest": profile.profile_digest,
        "budget_journal": str(journal), "model_budget": budget,
        "driver_sha256": driver._driver_pins()["native_capability_gate.py"],
    })
    monkeypatch.setenv("TRADER_MODEL_CHOICE_EVIDENCE", str(choice))
    previous = tmp_path / "old-methods"
    previous.mkdir()
    parent = {
        **driver._campaign_pins(old, profile_id),
        "budget_journal": str(journal), "schema": "component_campaign_test",
        "owner": driver.OWNER, "scope": driver.SCOPE, "budget": driver.BUDGET.to_dict(),
        "model_budget": budget, "drivers": original_drivers,
        "driver_sha256": original_drivers["component_model_campaign.py"],
    }
    if mismatch == "policy":
        parent["budget"]["max_model_calls"] += 1
    parent_path = previous / "campaign.json"
    driver._write_new(parent_path, parent)
    driver._write_new(previous / "conversation.json", {"conversation_id": "exact-conversation"})

    momentum = json.loads(ORACLE.read_text())["components"]["momentum"]
    definition_uri, definition = _definition(momentum)
    case_ref = momentum["artifacts"]["reference_cases"]
    report = {"valid": True, "definition": definition["reference"], "reference_cases": case_ref,
              "validator_sha256": momentum["reference_cases"]["validator_sha256"]}
    report_ref = {**momentum["artifacts"]["formal_report"], "metadata": {
        "payload_sha256": driver.json_payload_hash(report)}}
    records = {
        definition_uri: definition, report_ref["uri"]: {"reference": report_ref, "payload": report},
        case_ref["uri"]: {"reference": case_ref, "payload": momentum["reference_cases"]},
    }
    if mismatch == "artifact":
        definition["payload"]["name"] = "Unreviewed change"
    report_path = previous / "original-report.json"
    recorded = {"conversation_id": "exact-conversation", "active_attempt_id": None, "turns": [{"turn_id": "retained"}]}
    driver._write_new(report_path, {
        "after": recorded, "canonical_artifacts": records, "source_sha256": old["source_sha256"],
        "driver_sha256": parent["driver_sha256"], "model_profile": profile.to_dict(), "model_budget": budget,
    })
    review = previous / "artifact-review.json"
    evidence_sha = sha256(report_path.read_bytes()).hexdigest()
    driver._write_new(review, {
        "verdict": "passed", "overall_conversation_qualification": "not_passed",
        "source_sha256": old["source_sha256"], "profile_id": profile_id, "definition_uri": definition_uri,
        "evidence_file": report_path.name, "evidence_sha256": evidence_sha,
    })
    continuation = tmp_path / "continuation.json"
    driver._write_new(continuation, {
        "verdict": "canonical_methods_artifacts_unchanged", "original_source_root": str(old_driver_root),
        "original_source_sha256": old["source_sha256"], "current_source_sha256": new["source_sha256"],
        "parent_campaign_sha256": sha256(parent_path.read_bytes()).hexdigest(),
        "artifact_review_sha256": sha256(review.read_bytes()).hexdigest(), "evidence_sha256": evidence_sha,
        "rationale": "Only the execution path changes. The original failed public wording stays historical.",
    })
    if mismatch == "source":
        value = json.loads(continuation.read_text())
        value["current_source_sha256"] = old["source_sha256"]
        continuation.write_text(json.dumps(value))
    elif mismatch == "evidence":
        report_path.write_bytes(report_path.read_bytes() + b"\n")
    elif mismatch == "driver":
        changed = support / "console_model_campaign.py"
        changed.write_bytes(changed.read_bytes() + b"\n# changed driver\n")

    observed = []
    monkeypatch.setattr(driver, "_verify_live_methods_handoff", lambda *args: observed.append(args))
    fresh = tmp_path / "new-engineering"
    fresh.mkdir()
    original = {path: path.read_bytes() for path in (parent_path, report_path, review, journal)}

    def setup():
        return asyncio.run(driver._setup(fresh, new, journal, model_profile_id=profile_id,
            full_authoring=True, image=IMAGE, resume_reviewed_methods=review, reviewed_source_continuation=continuation))

    if mismatch:
        match = {"source": "exact sources", "evidence": "evidence changed", "artifact": "artifact does not match",
                 "policy": "programme or qualification policy", "driver": "original source and driver pins"}[mismatch]
        with pytest.raises(ValueError, match=match):
            setup()
        assert not observed and not (fresh / "campaign.json").exists()
    else:
        setup()
        assert len(observed) == 1
        assert observed[0][:3] == ("component_campaign_test", "exact-conversation", recorded)
        result = driver.load_full_authoring_campaign(fresh, new, journal)
        assert result["reviewed_source_continuation"]["evidence_sha256"] == evidence_sha
        assert result["source_sha256"] == new["source_sha256"]
        assert result["drivers"] != original_drivers
        assert json.loads((fresh / "conversation.json").read_text()) == {"conversation_id": "exact-conversation"}

    assert {path: path.read_bytes() for path in original} == original
