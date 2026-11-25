"""Verify the published documentation as a reader following local destinations.

Subject: Rendered article routes, fragments, source paths and local navigation.
Level: Documentation verifier unit tests.
Collaborators: Temporary HTML pages, static files and repository source paths.
Guarantees: Diagnostics identify the referring page and its broken destination.
Non-goals: MkDocs rendering, hosted branch availability or editorial assessment.
"""

from pathlib import Path

from tests.cross_package.documentation.support.verify_site_links import verify_site


def test_reference_chooser_must_be_in_the_home_reference_menu(tmp_path: Path) -> None:
    """A working body link or a link under Concepts cannot substitute for the Reference entry."""
    site = tmp_path / "site"
    (site / "reference").mkdir(parents=True)
    (site / "reference" / "index.html").write_text('<main id="lookup">contracts</main>')
    home = site / "index.html"
    page = (
        '<ul><li><a href="#" role="button">{label}</a>'
        '<ul><li><a href="reference/#{fragment}">Contract lookup</a></li></ul></li></ul>'
        '<main><a href="reference/">Contracts</a></main>'
    )
    for label, fragment in [("Concepts", "lookup"), ("Reference", "absent")]:
        home.write_text(page.format(label=label, fragment=fragment))
        assert verify_site(site, tmp_path) == ["Homepage Reference menu does not link to reference/index.html"]
    home.write_text(page.format(label="Reference", fragment="lookup"))
    assert verify_site(site, tmp_path) == []


def test_article_links_resolve_against_their_own_page_and_checkout(tmp_path: Path) -> None:
    """Accept valid section/file links and distinguish missing fragments, missing files and wrong source kinds."""
    site = tmp_path / "site"
    chapter = site / "reference"
    chapter.mkdir(parents=True)
    (site / "index.html").write_text(
        '<ul><li><a role="button" href="#">Reference</a><ul><li><a href="reference/">Lookup</a>'
        '</li></ul></li></ul><main id="home">Home</main>'
    )
    (site / "example.txt").write_text("data")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "api.py").write_text("")
    github = "https://github.com/JaredTambala/Trader"
    valid = ["#two%20words", "../index.html#home", "../example.txt?raw=1", f"{github}/tree/main/src", f"{github}/blob/main/src/api.py"]
    broken = ["#home", "absent/", f"{github}/blob/main/src"]
    links = "".join(f'<a href="{href}">read</a>' for href in valid + broken)
    (chapter / "index.html").write_text(f'<div role="main"><a name="two words"></a>{links}</div>')
    failures = verify_site(site, tmp_path)
    assert len(failures) == len(broken)
    for href in broken:
        assert any(item.startswith(f"reference/index.html: {href} (") for item in failures)


def test_nested_primary_and_utility_links_use_the_rendered_page_as_their_base(tmp_path: Path) -> None:
    """Catch a menu target or fragment that fails from a nested page."""
    site = tmp_path / "site"
    chooser = site / "reference"
    chooser.mkdir(parents=True)
    (site / "index.html").write_text(
        '<ul class="nav navbar-nav"><li><a href="#" role="button">Reference</a>'
        '<ul><li><a href="reference/">Contract lookup</a></li></ul></li></ul><main>Home</main>'
    )
    (chooser / "index.html").write_text(
        '<ul class="nav navbar-nav"><li><a href="../#absent">Home section</a></li></ul>'
        '<ul class="nav navbar-nav ms-md-auto"><li><a href="capability_status/">Capability status</a></li></ul>'
        '<main>Reference</main>'
    )
    assert verify_site(site, tmp_path) == [
        "reference/index.html: ../#absent (missing HTML fragment 'absent')",
        "reference/index.html: capability_status/ (missing site file)",
    ]
