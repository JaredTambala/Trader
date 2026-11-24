"""Reader-task contracts for the concept-first documentation architecture.

Subject: Reader-led navigation and representative Trader documentation journeys.
Level: Cross-package documentation contract.
Collaborators: ``mkdocs.yml`` and the root/package-owned landing pages.
Guarantees: Each representative reader task has a stable entry page, linked
concepts and implementation references, evidence guidance, and limitations.
Non-goals: Judging prose quality, executing a trading run, or replacing package
link, source-excerpt, example, notebook, Mermaid, packaging, and wheel checks.
"""

from pathlib import Path
import re

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


def _read(path: str) -> str:
    """Read one repository documentation source as UTF-8 text."""
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def test_mkdocs_has_one_reader_led_top_level_structure() -> None:
    """Keep the rendered site organized by reader intent and stable concepts."""
    nav = _read("mkdocs.yml")
    for section in (
        "  - What is Trader?: index.md",
        "  - Getting Started:",
        "  - Concepts:",
        "  - Journeys:",
        "  - Architecture:",
        "  - Reference:",
        "  - Operations:",
        "  - Research methods and examples:",
        "  - Capability status and history:",
    ):
        assert section in nav
    assert "  - Operate:" not in nav
    assert "E1–E8 demonstration journeys: _packages/trader_research/demonstration_journeys.md" in nav
    assert "Historical documentation surface inventory (superseded): documentation_surface.md" in nav


def test_published_entry_offers_two_independent_first_tasks() -> None:
    """Keep the site home and both Getting Started tutorials tied to their canonical sources."""
    docs = REPO_ROOT / "docs"
    assert (docs / "index.md").resolve() == (docs / "start_here.md").resolve()
    assert (docs / "documentation_index.md").resolve() == (docs / "README.md").resolve()
    nav = _read("mkdocs.yml")
    first_section = nav.split("  - Getting Started:\n", 1)[1].split("  - Concepts:", 1)[0]
    destinations = [
        line.split(": ", 1)[1] for line in first_section.splitlines() if line.strip()
    ]
    assert destinations == [
        "workflows/getting_started.md",
        "workflows/console_connection.md",
        "_packages/trader/docs/tutorial.md",
    ]
    landing = _read("docs/workflows/getting_started.md")
    assert "](console_connection.md)" in landing
    assert "](../_packages/trader/docs/tutorial.md)" in landing
    assert all((docs / dest).is_file() for dest in destinations)


def test_representative_reader_tasks_have_entry_evidence_and_limits() -> None:
    """Require each D1 reader scenario to expose its next page and boundary."""
    tasks = {
        "mental model": (
            "docs/concepts.md",
            ("concepts.md", "capability", "StrategyHost"),
        ),
        "strategy authoring": (
            "docs/journeys.md",
            ("Strategy authoring", "StrategyHost", "failure", "limit"),
        ),
        "full cycle": (
            "docs/architecture.md",
            ("StrategyHost", "risk", "persistence", "reconciliation"),
        ),
        "evidence review": (
            "docs/journeys.md",
            ("Evidence journey", "signals", "orders", "fills", "metrics"),
        ),
        "recovery": (
            "docs/operations.md",
            ("recovery", "structured", "reconciliation", "duplicate"),
        ),
        "managed Python and MCP": (
            "docs/journeys.md",
            ("Managed Python", "MCP", "worker", "authority"),
        ),
        "E1–E8 demonstration": (
            "docs/research.md",
            ("E1–E8", "reproducibility", "limitations", "qualification"),
        ),
    }
    for task, (path, required_terms) in tasks.items():
        content = _read(path).lower()
        for term in required_terms:
            assert term.lower() in content, (task, path, term)


def test_superseded_inventory_is_labelled_and_replaced_by_the_migration_map() -> None:
    """Prevent the TRD-569 inventory from presenting its old proposal as current."""
    surface = _read("docs/documentation_surface.md")
    assert "Status: superseded as the active navigation proposal" in surface
    assert "documentation_migration_map.md" in surface
    assert "do not use its former navigation proposal as current site structure" in surface
    migration = _read("docs/documentation_migration_map.md")
    assert "145" in migration or "active source map" in migration.lower()
    assert "The map does not authorize deletion" in migration


def test_status_language_is_visible_before_capability_claims() -> None:
    """Keep qualification status visible before presenting any supported capability claims."""
    concepts = _read("docs/concepts.md")
    status = _read("docs/capability_status.md")
    for term in ("Current", "Qualified", "Partial", "Proposed", "Historical"):
        assert term in concepts
    first_task = "](product_state.md#check-a-parameter-optimisation-run)"
    introduction, link, _ = status.partition(first_task)
    assert link, "The status entry must lead to the worked example"
    for dimension in ("Implementation", "Qualification", "Availability"):
        assert dimension in introduction
    product_state = _read("docs/product_state.md")
    headings = re.findall(r"^## (.+)$", product_state, flags=re.MULTILINE)
    assert headings[0] == "How To Read Capability State"
    assert "](product_state.md#capability-matrix)" in status


def test_reader_pages_use_published_routes_for_package_links() -> None:
    """Keep rendered reader pages from linking to checkout-only ``src`` paths."""
    pages = list((REPO_ROOT / "docs").glob("*.md"))
    pages.extend((REPO_ROOT / "docs" / "workflows").glob("*.md"))
    checkout_link = re.compile(r"\]\((?:\.\./)+src/")
    for path in pages:
        content = path.read_text(encoding="utf-8")
        assert checkout_link.search(content) is None, path.relative_to(REPO_ROOT)


def test_mounted_design_workbook_links_to_published_agent_guide(tmp_path: Path) -> None:
    """Resolve a checkout link to its nested site route and leave excluded and external hrefs alone."""
    pytest.importorskip("mkdocs")
    from mkdocs.config.defaults import MkDocsConfig
    from mkdocs.structure.files import File, Files, InclusionLevel
    from mkdocs.structure.pages import Page
    from tools import mkdocs_repository_links

    args = (str(REPO_ROOT / "docs"), str(tmp_path), True)
    workbook = File("_plans/agent_designs.md", *args)
    guide = File("_packages/trader_agents/docs/model_runtime.md", *args)
    flat_alias = File("_packages/trader_agents/model_runtime.md", *args)
    internal = File("_plans/documentation_reconstruction/README.md", *args, inclusion=InclusionLevel.EXCLUDED)
    mkdocs_repository_links.on_files(Files([guide, flat_alias, workbook, internal]))
    config = MkDocsConfig()
    config.docs_dir = args[0]
    config.repo_url = "https://github.com/JaredTambala/Trader"
    config.edit_uri = "edit/main/"
    page = Page("Designs", workbook, config)
    body = (
        '<a href="../src/trader_agents/docs/model_runtime.md#multiple-tool-proposals-in-one-response">Runtime</a>'
        '<a href="documentation_reconstruction/README.md">Internal</a>'
        '<a href="../src/trader_agents/model_runtime/programs.py#L653">Programme</a>'
        '<a href="https://example.org/guide.md">External</a>'
    )
    result = mkdocs_repository_links.on_page_content(body, page=page, config=config)
    assert 'href="../../_packages/trader_agents/docs/model_runtime/#multiple-tool-proposals-in-one-response"' in result
    assert 'href="documentation_reconstruction/README.md"' in result
    assert 'href="https://github.com/JaredTambala/Trader/blob/main/src/trader_agents/model_runtime/programs.py#L653"' in result
    assert 'href="https://example.org/guide.md"' in result


def test_console_app_manual_links_to_demo_api_and_frontend_source(tmp_path: Path) -> None:
    """Resolve links from the mounted app README to published manuals and the canonical UI source."""
    pytest.importorskip("mkdocs")
    from mkdocs.config.defaults import MkDocsConfig
    from mkdocs.structure.files import File, Files
    from mkdocs.structure.pages import Page
    from tools import mkdocs_repository_links

    args = (str(REPO_ROOT / "docs"), str(tmp_path), True)
    app = File("_packages/trader_console/README.md", *args)
    api = File("_packages/trader_console_api/usage.md", *args)
    demo = File("_examples/console_demo/README.md", *args)
    assert "Console app: _packages/trader_console/README.md" in _read("mkdocs.yml")
    assert Path(app.abs_src_path).resolve() == REPO_ROOT / "apps/trader-console/README.md"
    mkdocs_repository_links.on_files(Files([app, api, demo]))
    config = MkDocsConfig()
    config.docs_dir = args[0]
    config.repo_url = "https://github.com/JaredTambala/Trader"
    config.edit_uri = "edit/main/"
    page = Page("Console app", app, config)
    body = (
        '<a href="../../examples/console_demo/README.md">Demo</a>'
        '<a href="../../src/trader_console_api/docs/usage.md">API</a>'
        '<a href="src/features/shell/console-shell.tsx">Shell</a>'
        '<a href="../../contracts/trader-console/openapi.json">OpenAPI</a>'
    )
    result = mkdocs_repository_links.on_page_content(body, page=page, config=config)
    assert 'href="../../_examples/console_demo/"' in result
    assert 'href="../trader_console_api/usage/"' in result
    assert 'href="https://github.com/JaredTambala/Trader/blob/main/contracts/trader-console/openapi.json"' in result
    assert 'href="https://github.com/JaredTambala/Trader/blob/main/apps/trader-console/src/features/shell/console-shell.tsx"' in result
