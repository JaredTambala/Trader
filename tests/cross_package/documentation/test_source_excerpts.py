"""Contracts for faithful production-source quotations in contributor documentation.

Subject: Provenance and verbatim-content checks for non-executable source excerpts.
Level: Documentation verifier unit tests.
Collaborators: Real temporary Markdown/source files, with no application execution.
Guarantees: Contiguous source can be quoted with common indentation removed; drift,
missing sources, path escape, empty passages and invented omissions fail visibly.
Non-goals: Scoring exposition quality or proving the surrounding behavioral claims.
"""

from pathlib import Path

import pytest

from tests.cross_package.documentation.source_excerpt_support import assert_source_excerpt_matches


def test_source_excerpt_preserves_real_statements_without_running_them(tmp_path: Path) -> None:
    """Accept an indented fragment whose referenced state is unavailable standalone."""
    source = tmp_path / "owner.py"
    source.write_text("def advance(owner):\n    owner.commit()\n    return owner.version\n")
    assert_source_excerpt_matches(
        tmp_path / "guide.md", "owner.py", "owner.commit()\nreturn owner.version",
        repository_root=tmp_path,
    )


@pytest.mark.parametrize("body", [
    "owner.flush()\nreturn owner.version",
    "owner.commit()\n...\nreturn owner.version",
    "",
])
def test_source_excerpt_rejects_drift_and_invented_code(tmp_path: Path, body: str) -> None:
    """Reject changed statements, editorial omissions and empty quotations."""
    (tmp_path / "owner.py").write_text("def advance(owner):\n    owner.commit()\n    return owner.version\n")
    with pytest.raises(AssertionError, match="drift|empty"):
        assert_source_excerpt_matches(tmp_path / "guide.md", "owner.py", body, repository_root=tmp_path)


@pytest.mark.parametrize("reference, error", [
    ("missing.py", "Missing Python"),
    ("../outside.py", "escapes repository"),
])
def test_source_excerpt_requires_local_source_provenance(
    tmp_path: Path, reference: str, error: str,
) -> None:
    """Reject missing or external files instead of silently accepting an unchecked quote."""
    with pytest.raises(AssertionError, match=error):
        assert_source_excerpt_matches(
            tmp_path / "guide.md", reference, "owner.commit()", repository_root=tmp_path,
        )


def test_source_excerpt_rejects_checkout_specific_absolute_paths(tmp_path: Path) -> None:
    """Require portable provenance even when an absolute source is inside the checkout."""
    source = tmp_path / "owner.py"
    source.write_text("owner.commit()\n")
    with pytest.raises(AssertionError, match="must be relative"):
        assert_source_excerpt_matches(
            tmp_path / "guide.md", str(source), "owner.commit()", repository_root=tmp_path,
        )
