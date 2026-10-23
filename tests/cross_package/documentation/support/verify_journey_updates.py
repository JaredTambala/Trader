"""Enforce documentation updates for public Python behavior changes.

This check is intentionally a pull-request guard.  A source change may be an
internal refactor, but the author must make that decision visible by changing
the owning documentation (or an executable example) in the same pull request.
The check does not try to judge prose quality; the documentation suites do
that through links, excerpts, diagrams, and executable material.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import subprocess


REPO_ROOT = Path(__file__).resolve().parents[4]
PUBLIC_SOURCE_PREFIXES = (REPO_ROOT / "src",)
DOCUMENTATION_PREFIXES = (
    REPO_ROOT / "docs",
    REPO_ROOT / "README.md",
    REPO_ROOT / "examples",
)


def is_documentation_path(path: Path) -> bool:
    """Return whether a changed path is an active repository or package document."""

    if path.suffix not in {".md", ".ipynb", ".mmd", ".rst"}:
        return False
    if any(path == prefix or path.is_relative_to(prefix) for prefix in DOCUMENTATION_PREFIXES):
        return True
    return "src" in path.parts and "docs" in path.parts


@dataclass(frozen=True)
class JourneyUpdateResult:
    """The changed source paths and documentation paths found in a diff."""

    source_paths: tuple[Path, ...]
    documentation_paths: tuple[Path, ...]

    @property
    def passed(self) -> bool:
        """Return whether every public source change has a documentation change."""

        return not self.source_paths or bool(self.documentation_paths)


def changed_paths(base: str, head: str = "HEAD") -> tuple[Path, ...]:
    """Return tracked paths changed between two Git revisions."""

    completed = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...{head}"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return tuple(REPO_ROOT / line for line in completed.stdout.splitlines() if line)


def classify(paths: tuple[Path, ...]) -> JourneyUpdateResult:
    """Classify public source and documentation paths in a changed-file list."""

    source_paths = tuple(
        path
        for path in paths
        if path.suffix == ".py"
        and any(path.is_relative_to(prefix) for prefix in PUBLIC_SOURCE_PREFIXES)
        and "/tests/" not in path.as_posix()
        and "/docs/" not in path.as_posix()
    )
    documentation_paths = tuple(
        path
        for path in paths
        if is_documentation_path(path)
    )
    return JourneyUpdateResult(source_paths, documentation_paths)


def main() -> int:
    """Run the pull-request documentation guard."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="base Git revision for the pull request")
    parser.add_argument("--head", default="HEAD", help="head Git revision (default: HEAD)")
    args = parser.parse_args()
    result = classify(changed_paths(args.base, args.head))
    if result.passed:
        print("Public source changes have a documentation or executable-journey update.")
        return 0
    print("Public Python source changed without a documentation or executable-journey update:")
    for path in result.source_paths:
        print(f"  - {path.relative_to(REPO_ROOT)}")
    print("Change an owning docs page, README, notebook, Mermaid diagram, or example in the same pull request.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
