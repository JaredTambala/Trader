"""Verify that documentation quotes contiguous passages of the current source."""

from pathlib import Path
from textwrap import dedent


def assert_source_excerpt_matches(
    document: Path, source_reference: str, body: str, *, repository_root: Path,
) -> None:
    """Check a reading excerpt without executing it as a standalone program.

    Args:
        document: Markdown file containing the excerpt.
        source_reference: Source path relative to the Markdown file.
        body: Verbatim fenced code, optionally without common leading indentation.
        repository_root: Allowed source boundary for the documentation checkout.

    Raises:
        AssertionError: If provenance is invalid or the quoted source has drifted.
    """
    assert not Path(source_reference).is_absolute(), "Excerpt source must be relative to the document"
    source = (document.parent / source_reference).resolve()
    assert source.is_relative_to(repository_root.resolve()), "Excerpt source escapes repository"
    assert source.is_file() and source.suffix == ".py", f"Missing Python excerpt source: {source}"
    excerpt = dedent(body).strip("\n")
    assert excerpt.strip(), "Source excerpt is empty"
    lines = source.read_text(encoding="utf-8").splitlines()
    length = len(excerpt.splitlines())
    assert any(
        dedent("\n".join(lines[start : start + length])) == excerpt
        for start in range(len(lines) - length + 1)
    ), f"Source excerpt drift in {document}: quoted statements no longer match {source}"
