"""Unit contracts for the public-behavior documentation guard.

Subject: Changed-file classification for the pull-request documentation gate.
Level: Documentation verifier unit contract.
Collaborators: Pure path classification; no Git repository mutation.
Guarantees: Public package Python changes require a same-change documentation
or executable journey update, while tests and package-owned docs are ignored.
Non-goals: Judging prose quality or proving that a journey is scientifically
valid.
"""

from tests.cross_package.documentation.support.verify_journey_updates import REPO_ROOT, classify


ROOT = REPO_ROOT


def test_public_source_requires_documentation() -> None:
    """Reject a public source-only diff and accept it with a docs page."""
    source = ROOT / "src" / "trader" / "strategies" / "host.py"
    assert not classify((source,)).passed
    assert classify((source, ROOT / "docs" / "system_architecture.md")).passed


def test_tests_and_package_docs_do_not_trigger_the_guard() -> None:
    """Ignore test-only changes and changes already inside package docs."""
    paths = (
        ROOT / "tests" / "trader" / "test_host.py",
        ROOT / "src" / "trader" / "docs" / "runtime.md",
    )
    result = classify(paths)
    assert result.passed
    assert not result.source_paths
