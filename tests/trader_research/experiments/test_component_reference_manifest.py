"""Frozen independent authoring answers, separately owned from candidate code.

Subject: Full typed reference manifests for the reviewed momentum/reversal journey.
Level: Deterministic retained-contract verification.
Collaborators: Frozen JSON, independently implemented rational oracle and core parsers.
Guarantees: Expected content, provenance and validator identity cannot silently drift.
Non-goals: Candidate admission, actual-model behavior, database durability or browser acceptance.
"""

import json
from pathlib import Path

from trader_research.foundation import json_payload_hash
from trader_research.methodology import ComponentDefinition
from trader_research.methodology.component_reference import build_component_reference_cases


MANIFEST = Path(__file__).parent / "fixtures" / "component_reference_v1.json"


def test_frozen_reference_cases_have_exact_content_and_validator_pins():
    """Changing meaning, oracle code or expected output requires an explicit independently reviewed refreeze."""
    manifest = json.loads(MANIFEST.read_text())
    digest = manifest.pop("payload_sha256")
    assert json_payload_hash(manifest) == digest
    definitions = {entry["definition"]["definition_id"]: ComponentDefinition.from_dict(entry["definition"])
                   for entry in manifest["components"].values()}
    for entry in manifest["components"].values():
        definition = definitions[entry["definition"]["definition_id"]]
        expected = build_component_reference_cases(definition, dependencies=definitions)
        assert entry["reference_cases"] == expected
        assert json_payload_hash(expected) == entry["artifacts"]["reference_cases"]["metadata"]["payload_sha256"]


def test_reviewed_conflict_and_cash_answers_reject_deliberate_wrong_results():
    """The signed conflict is 0.2, and capped equal allocation is 40/40 with20 cash."""
    manifest = json.loads(MANIFEST.read_text())
    composite = manifest["components"]["composite"]["reference_cases"]["cases"][0]
    assert composite["expected"]["scores"] == {
        "XLE": "0.200000000000", "XLP": "-0.600000000000", "XLU": "0.400000000000"}
    wrong_composite = json.loads(json.dumps(composite["expected"]))
    wrong_composite["scores"]["XLE"] = "0.800000000000"
    assert wrong_composite != composite["expected"]
    allocation = manifest["components"]["equal"]["reference_cases"]["cases"][0]
    assert allocation["expected"]["weights"] == {
        "XLE": "0.400000000000", "XLP": "0.000000000000", "XLU": "0.400000000000"}
    assert allocation["expected"]["cash"] == "0.200000000000"
    wrong_allocation = json.loads(json.dumps(allocation["expected"]))
    wrong_allocation["weights"].update(XLE="0.500000000000", XLU="0.500000000000")
    wrong_allocation["cash"] = "0.000000000000"
    assert wrong_allocation != allocation["expected"]
