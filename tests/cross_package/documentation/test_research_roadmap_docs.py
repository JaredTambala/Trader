"""Repository boundary between executable qualification and development planning.

Subject: The retained research architecture and evidence references.
Level: Cross-package documentation contract.
Collaborators: Local package guides and frozen qualification records.
Guarantees: A reader can distinguish the qualified execution profile and find current planning.
Non-goals: Reviewing or scheduling work in Notion.
"""

import re

from tests.cross_package.documentation.research_doc_support import (
    REPO_ROOT,
    ROADMAP_PATH,
    _current_markdown_docs,
)


def test_active_product_docs_do_not_name_architecture_with_roadmap_ids() -> None:
    """Keep delivery checkpoint identifiers out of active product architecture."""
    checkpoint = re.compile(r"\bORCH-(?:GOV|\d+)\b")
    for path in _current_markdown_docs():
        assert checkpoint.search(path.read_text(encoding="utf-8")) is None, path.relative_to(REPO_ROOT)


def test_historical_qualification_is_reproducible_and_scope_is_explicit() -> None:
    """Require the frozen profile, authority and limits to accompany its revision."""
    record = ROADMAP_PATH.read_text(encoding="utf-8")
    for field in (
        "b1f49bd2e8f71bedc4bd66724df756a5935f3eca",
        "controlled_orchestration_v1",
        "verification_control.orchestration_acceptance_records",
        "verification-57i-freeze-v6",
        "supplied_implementation_to_evidence",
        "Exclusion: model planning",
    ):
        assert field in record
    assert "https://app.notion.com/p/3d0e5fade831819fa43de845d060e46b" in record
    assert "## Active Work Graph" not in record
    assert "## Current Ready Queue" not in record
