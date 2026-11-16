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


def _checkout(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "example.py").write_text("VALUE = 1\n")
    (tmp_path / "uv.lock").write_text("version = 1\n")
    return tmp_path


def test_source_pins_round_trip_without_replacing_prior_provenance(tmp_path):
    """A complete record can be verified, but a second capture cannot overwrite it."""
    root = _checkout(tmp_path)
    path = write_source_identity(root)
    retained = path.read_bytes()
    assert read_source_identity(root) == json.loads(retained)
    assert set(read_source_identity(root)["source_files"]) == {"src/example.py"}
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
