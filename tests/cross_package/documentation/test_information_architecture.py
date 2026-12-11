"""Publication boundary for Trader's quantitative-research manual.

Subject: The ecosystem introduction, Getting Started and package manuals.
Level: Cross-package documentation integration.
Collaborators: The real MkDocs configuration, theme, search plugin, Python
docstrings, Console source, OpenAPI contract and checkout-owned manual sources.
Guarantees: The same formal articles are published, navigable and discoverable.
Package references render from source and excluded material stays outside the site.
Non-goals: Scientific qualification, testing a broker, or judging editorial pacing.
"""

import csv
import json
import os
import re
import subprocess
import sys
from html import escape, unescape
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

import pytest

from tests.cross_package.documentation.support.verify_site_links import _Page, verify_site

REPO_ROOT = Path(__file__).resolve().parents[3]
MANUAL = REPO_ROOT / "docs/manual"
# Representative public entry points let a deleted selection fail even if its
# directive and rendered reference disappear together.
PYTHON_TARGETS = {
    "trader": "trader.backtest.BacktestRunner.run",
    "trader_standard": "trader_standard.catalogue.Catalogue.build_strategy",
    "trader_research": "trader_research.data.get_data_inventory",
    "trader_mcp": "trader_mcp.runtime.server.create_server",
    "trader_agents": "trader_agents.runtime_manifest",
    "trader_mlflow": "trader_mlflow.MLflowPyfuncPredictor.predict",
    "trader_console_api": "trader_console_api.application.create_app",
}
PACKAGES = (*PYTHON_TARGETS, "trader_console")
MENU_ROUTES = {"/", "/getting-started/", *(f"/packages/{name}/" for name in PACKAGES)}
FORMAL_ROUTES = MENU_ROUTES | {f"/packages/{name}/api/" for name in PACKAGES}


@pytest.fixture(scope="module")
def published_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build once through the same strict configuration used by Read the Docs."""
    output = tmp_path_factory.mktemp("trader-manual") / "site"
    run = subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "--strict", "--site-dir", str(output)],
        cwd=REPO_ROOT, capture_output=True, text=True, check=False,
    )
    assert run.returncode == 0, run.stderr + run.stdout
    return output


def test_publication_search_and_sitemap_expose_the_same_articles(published_site: Path) -> None:
    """Require all 18 formal routes in the build, search and sitemap, with a separate 404."""
    html = {path.relative_to(published_site).as_posix() for path in published_site.rglob("*.html")}
    assert html == {route[1:] + "index.html" for route in FORMAL_ROUTES} | {"404.html"}

    search = json.loads((published_site / "search/search_index.json").read_text())["docs"]
    indexed_pages = {"/" + item["location"] for item in search if "#" not in item["location"]}
    assert indexed_pages == FORMAL_ROUTES
    sitemap = ElementTree.parse(published_site / "sitemap.xml")
    assert {urlsplit(loc.text).path for loc in sitemap.findall(".//{*}loc")} == FORMAL_ROUTES


def test_article_links_and_navigation_resolve_at_every_depth(published_site: Path) -> None:
    """Give each reader the ten intended destinations, including from a missing nested URL."""
    assert verify_site(published_site, REPO_ROOT) == []
    for route in sorted(FORMAL_ROUTES | {"/404.html"}):
        filename = "404.html" if route == "/404.html" else route[1:] + "index.html"
        page = _Page(published_site / filename)
        # Hosting serves the 404 document at the originally requested address.
        base = "/missing/deep/link/" if route == "/404.html" else route
        targets = {urlsplit(urljoin(base, href)).path for href in page.local_menu_links}
        assert MENU_ROUTES <= targets <= FORMAL_ROUTES, (route, targets)
    home = _Page(published_site / "index.html")
    assert "/getting-started/" in {urljoin("/", href) for href in home.article_links}


@pytest.mark.parametrize("package", PACKAGES)
def test_package_readers_reach_the_owning_generated_reference(published_site: Path, package: str) -> None:
    """Require the manual's three reader sections and a working route to real source documentation."""
    route = f"/packages/{package}/"
    directory = published_site / route[1:]
    manual = _Page(directory / "index.html")
    assert {"core-concepts", "architecture", "functions"} <= manual.anchors
    assert route + "api/" in {urljoin(route, href) for href in manual.article_links}
    if package in PYTHON_TARGETS:
        reference = _Page(directory / "api/index.html")
        assert PYTHON_TARGETS[package] in reference.anchors
        selection = (MANUAL / "packages" / package / "api.md").read_text()
        directives = re.findall(r"^::: ([\w.]+)$", selection, re.MULTILINE)
        assert directives and set(directives) <= reference.anchors


def test_console_reference_renders_http_and_browser_source(published_site: Path) -> None:
    """Resolve HTTP routes against OpenAPI and a real browser client's signature and JSDoc."""
    api = (published_site / "packages/trader_console_api/api/index.html").read_text()
    browser = (published_site / "packages/trader_console/api/index.html").read_text()
    contract = json.loads((REPO_ROOT / "contracts/trader-console/openapi.json").read_text())
    for path, operations in contract["paths"].items():
        for method in operations.keys() & {"get", "post", "patch", "put", "delete"}:
            assert f"<code>{method.upper()} {escape(path)}</code>" in api
    assert contract["paths"]["/health/live"]["get"]["description"].split("\n")[0] in unescape(api)

    client = (REPO_ROOT / "apps/trader-console/src/features/backtest-authoring/client.ts").read_text()
    declaration = re.search(
        r"/\*\*\s*([^*]+?)\s*\*/\s*export async function (loadCatalogue\([^)]*\): [^\n{]+)", client,
    )
    assert declaration
    comment, signature = declaration.groups()
    assert comment in unescape(browser) and signature.strip() in unescape(browser)
    assert "<code>GET /api/backtests/catalogue</code>" in browser


def test_no_old_sources_or_attachments_enter_the_formal_build(published_site: Path) -> None:
    """Reject accidental source mounts and attachments even when they never enter navigation."""
    source_files = {
        (Path(directory) / name).relative_to(MANUAL).as_posix()
        for directory, _, filenames in os.walk(MANUAL, followlinks=True)
        for name in filenames
    }
    allowed = {"index.md", "getting-started.md", "stylesheets/extra.css"}
    allowed.update(f"packages/{name}/{file}" for name in PACKAGES for file in ("index.md", "api.md"))
    assert source_files == allowed
    checkout_formats = {".md", ".ipynb", ".py", ".sql", ".yaml", ".yml", ".csv", ".tsv", ".parquet", ".pdf", ".zip"}
    attachments = [file for file in published_site.rglob("*") if file.is_file() and file.suffix in checkout_formats]
    assert attachments == []
    json_files = {file.relative_to(published_site).as_posix() for file in published_site.rglob("*.json")}
    assert json_files == {"search/search_index.json"}


def test_search_and_articles_omit_named_experiments_and_programme_records(published_site: Path) -> None:
    """Exclude named studies, work items and status publications while allowing research planning concepts."""
    forbidden = re.compile(
        r"\b(?:E[1-6]|TRD-\d+|Trader Development Roadmap|Capability status matrix)\b", re.IGNORECASE,
    )
    search = json.loads((published_site / "search/search_index.json").read_text())["docs"]
    for record in search:
        assert not forbidden.search(record["title"] + " " + record["text"]), record["location"]
        assert "/" + urlsplit(unquote(record["location"])).path in FORMAL_ROUTES
    for route in FORMAL_ROUTES:
        article = published_site / route[1:] / "index.html"
        assert not forbidden.search(unescape(article.read_text())), route


def test_user_checkout_excludes_internal_guides_and_product_records() -> None:
    """Prevent internal records from returning to Git while allowing ignored local copies."""
    if not (REPO_ROOT / ".git").exists():
        pytest.skip("Checking Git distribution requires a checkout")
    paths = subprocess.check_output(
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, text=True,
    ).split("\0")
    retired = {
        "AGENTS.md", "apps/trader-console/AGENTS.md", "apps/trader-console/CLAUDE.md",
        "docs/product_intent.md", "docs/product_state.md", "docs/capability_status.md",
        "docs/development_harness.md", "docs/test_architecture.md", "docs/python_code_quality.md",
    }
    assert retired.isdisjoint(paths)
    assert not any(path.startswith("agent_docs/") for path in paths)
    for name in ("README.md", "docs/manual/index.md", "docs/manual/getting-started.md"):
        assert name in paths


def test_withheld_sources_have_a_traceable_editorial_disposition() -> None:
    """Keep each former article traceable to its source and any visible draft notice."""
    register = REPO_ROOT / "plans/documentation_reconstruction/packages/TRD-873-page-status.tsv"
    with register.open(encoding="utf-8", newline="") as source:
        records = list(csv.DictReader(source, delimiter="\t"))
    assert len(records) == len({row["former_route"] for row in records}) == 186
    for row in records:
        source = row["checkout_source"]
        if source.startswith("https://"):
            frozen = "https://github.com/JaredTambala/Trader/blob/0019f0c400edabf2c10a3e9425a8a468f4f666d1/"
            assert source.startswith(frozen)
            assert source.removeprefix(frozen).startswith(("docs/", "plans/", "agent_docs/"))
            continue
        owner = REPO_ROOT / source
        assert owner.is_file(), owner
        if row["former_source_status"] == "Work In Progress":
            assert row["notice_at_cutover"] in {"Page and register", "Register (active engineering work)"}
            if row["notice_at_cutover"] == "Page and register":
                assert "**Work In Progress**" in owner.read_text(encoding="utf-8")[:650], owner
