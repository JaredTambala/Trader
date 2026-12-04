"""Contracts for reproducible qualification source pins.

Subject: The development campaign's source/lock identity record.
Level: Cross-package qualification support contract.
Collaborators: Real temporary source files and dependency locks; no model or DB.
Guarantees: Complete source identity, drift rejection and write-once provenance.
Non-goals: Release qualification, dependency installation or model behavior.
"""

import json

import pytest

from tests.cross_package.qualification.support.source_identity import (
    read_source_identity, write_source_identity,
)


GLOSSARY = "src/trader_agents/model_runtime/glossary.md"
DEFINITION_REVIEW = "src/trader_agents/skills/definition-review/SKILL.md"


def _checkout(tmp_path):
    (tmp_path / GLOSSARY).parent.mkdir(parents=True)
    (tmp_path / GLOSSARY).write_text("Original systematic research glossary.\n")
    (tmp_path / DEFINITION_REVIEW).parent.mkdir(parents=True)
    (tmp_path / DEFINITION_REVIEW).write_text("Original reviewed definition guide.\n")
    (tmp_path / "src" / "example.py").write_text("VALUE = 1\n")
    (tmp_path / "uv.lock").write_text("version = 1\n")
    return tmp_path


def test_source_pins_round_trip_without_replacing_prior_provenance(tmp_path):
    """A complete record can be verified, but a second capture cannot overwrite it."""
    root = _checkout(tmp_path)
    path = write_source_identity(root)
    retained = path.read_bytes()
    assert read_source_identity(root) == json.loads(retained)
    assert set(read_source_identity(root)["source_files"]) == {"src/example.py", GLOSSARY, DEFINITION_REVIEW}
    assert read_source_identity(root)["release_acceptance"] is False
    with pytest.raises(FileExistsError):
        write_source_identity(root)
    assert path.read_bytes() == retained


@pytest.mark.parametrize("path", ["src/example.py", "src/added.py", "uv.lock"])
def test_changed_source_membership_or_lock_is_rejected(tmp_path, path):
    """Editing source, adding a source file or changing the lock invalidates the pin."""
    root = _checkout(tmp_path)
    write_source_identity(root)
    (root / path).write_text("changed\n")
    with pytest.raises(ValueError, match="changed"):
        read_source_identity(root)


def test_missing_identity_cannot_be_silently_created_by_a_reader(tmp_path):
    """Reading an unpinned checkout fails rather than declaring it qualified."""
    root = _checkout(tmp_path)
    with pytest.raises(FileNotFoundError):
        read_source_identity(root)



@pytest.mark.parametrize("resource", [GLOSSARY, DEFINITION_REVIEW])
def test_executed_resource_alone_changes_frozen_identity(tmp_path, resource):
    """A prompt-only edit invalidates retention and gives a new capture a different digest."""
    root = _checkout(tmp_path / "original")
    original = json.loads(write_source_identity(root).read_text())
    edited = root / resource
    edited.write_text("Revised agent instructions.\n")
    with pytest.raises(ValueError, match="changed"):
        read_source_identity(root)

    revised_root = _checkout(tmp_path / "revised")
    (revised_root / resource).write_bytes(edited.read_bytes())
    revised = json.loads(write_source_identity(revised_root).read_text())
    assert original["source_sha256"] != revised["source_sha256"]
    assert original["source_files"]["src/example.py"] == revised["source_files"]["src/example.py"]
    assert original["dependency_lock_sha256"] == revised["dependency_lock_sha256"]


@pytest.mark.parametrize("resource", [GLOSSARY, DEFINITION_REVIEW])
def test_executed_resource_is_required_by_capture_and_verification(tmp_path, resource):
    """An incomplete checkout cannot acquire or verify provenance."""
    root = _checkout(tmp_path)
    required = root / resource
    original = required.read_bytes()
    required.unlink()
    with pytest.raises(ValueError, match=f"requires executed resource {resource}"):
        write_source_identity(root)
    assert not (root / "verification-source-identity.json").exists()

    required.write_bytes(original)
    record = write_source_identity(root)
    retained = record.read_bytes()
    required.unlink()
    with pytest.raises(ValueError, match=f"requires executed resource {resource}"):
        read_source_identity(root)
    assert record.read_bytes() == retained


def test_unexecuted_documentation_is_outside_the_frozen_identity(tmp_path):
    """Editorial changes to other docs cannot invalidate the campaign source pin."""
    root = _checkout(tmp_path)
    record = json.loads(write_source_identity(root).read_text())
    (root / GLOSSARY).with_name("unrelated.md").write_text("Editorial change.\n")
    assert read_source_identity(root) == record
