"""Render the private TRD-871 comparison from a built copy of the reviewed site."""

import argparse
import json
import os
import shutil
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

PRIMARY = '<ul class="nav navbar-nav">'
UTILITY = '<ul class="nav navbar-nav ms-md-auto">'
MENU_FILE = Path(__file__).with_name("TRD-871-menu.json")


def local_href(target: str, parent: Path) -> str:
    """Return a directory URL relative to the article being rendered."""
    path, _, fragment = target.partition("#")
    relative = os.path.relpath(path or ".", parent)
    return relative + "/" + ("#" + fragment if fragment else "")


def menu_entry(label: str, entries: dict[str, str] | str, parent: Path) -> str:
    """Render one group with the same disclosure control as the reviewed theme."""
    if isinstance(entries, str):
        href = escape(local_href(entries, parent), quote=True)
        return f'<li class="nav-item"><a class="nav-link" href="{href}">{escape(label)}</a></li>'
    links = []
    for title, target in entries.items():
        href = escape(local_href(target, parent), quote=True)
        links.append(f'<li><a class="dropdown-item" href="{href}">{escape(title)}</a></li>')
    return (
        '<li class="nav-item dropdown"><a href="#" class="nav-link dropdown-toggle" '
        'role="button" data-bs-toggle="dropdown" aria-expanded="false">'
        + escape(label)
        + '</a><ul class="dropdown-menu">'
        + "".join(links)
        + "</ul></li>"
    )


def comparison_tree(menu, version: str) -> str:
    """Present the rendered menu as an expandable contents tree for the owner."""
    rows = []
    for item in menu.find_all("li", recursive=False):
        anchor = item.find("a", recursive=False)
        if anchor is None:
            continue
        label = escape(anchor.get_text(" ", strip=True))
        subtree = item.find("ul", recursive=False)
        if subtree:
            rows.append(f"<li><details><summary>{label}</summary>{comparison_tree(subtree, version)}</details></li>")
        else:
            href = anchor.get("href", "")
            if href and not urlsplit(href).scheme and not href.startswith("#"):
                rows.append(f'<li><a href="{version}/{escape(href, quote=True)}">{label}</a></li>')
    return "<ul>" + "".join(rows) + "</ul>"


def comparison_page(output: Path) -> None:
    """Write the side-by-side owner view from the two actual home menus."""
    panels = []
    revision = "revised" if (output / "revised").is_dir() else "proposed"
    for version, title in [("current", "Current menu"), (revision, "Proposed menu")]:
        soup = BeautifulSoup((output / version / "index.html").read_text(), "html.parser")
        primary, utility = soup.select("ul.nav.navbar-nav")[:2]
        tree = comparison_tree(primary, version)
        if version != "current":
            # Only editorial utilities belong in the design comparison.
            for item in list(utility.find_all("li", recursive=False)):
                label = item.find("a", recursive=False).get_text(" ", strip=True)
                if label not in {"Capability status", "Project documentation"}:
                    item.decompose()
            tree += "<hr>" + comparison_tree(utility, version)
        panels.append(f'<section><h2>{title}</h2><p><a href="{version}/">Open full preview</a></p>{tree}</section>')
    style = """
body{font:1rem/1.5 system-ui,sans-serif;margin:0;background:#f5f7f8;color:#182b36}
main{max-width:72rem;margin:auto;padding:2rem}h1,h2{line-height:1.2}h2{margin-top:0}
article{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1.5rem}
section{background:white;border:1px solid #cbd5da;border-radius:.4rem;padding:1.5rem}
ul{list-style:none;padding-left:1.1rem}section>ul{padding-left:0}li{margin:.4rem 0}
summary{cursor:pointer}a{color:#195676}hr{border:0;border-top:1px solid #cbd5da}
@media(max-width:48rem){article{grid-template-columns:1fr}main{padding:1rem}}
"""
    original = '<p><a href="proposed/">First proposal tested</a></p>' if revision == "revised" else ""
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Trader documentation menus</title><style>' + style + '</style><main>'
        '<h1>Trader documentation menus</h1><p>Expand a section to compare its contents, '
        'or open a full preview to read the manual.</p><article>' + "".join(panels) + '</article>' + original + '</main></html>'
    )
    (output / "index.html").write_text(page, encoding="utf-8")


def render(source: Path, output: Path) -> None:
    """Create two local site copies, changing only global navigation in the proposal."""
    if output == source or source in output.parents or output in source.parents:
        raise ValueError("Use a separate, new output directory.")
    if not (source / "index.html").is_file() or not (source / "reference/index.html").is_file():
        raise ValueError("Supply the compiled Trader documentation site.")
    output.mkdir(parents=True, exist_ok=False)
    shutil.copytree(source, output / "current")
    initial = MENU_FILE.with_name("TRD-871-menu-initial.json")
    if initial.is_file():
        render_menu(source, output / "proposed", initial)
        render_menu(source, output / "revised", MENU_FILE)
    else:
        render_menu(source, output / "proposed", MENU_FILE)
    comparison_page(output)


def render_menu(source: Path, proposed: Path, definition: Path) -> None:
    """Insert the supplied primary and utility links into a fresh preview copy."""
    shutil.copytree(source, proposed)
    menu = json.loads(definition.read_text())
    for file in sorted(proposed.rglob("*.html")):
        page = file.read_text(encoding="utf-8")
        if page.count(PRIMARY) != 1 or page.count(UTILITY) != 1:
            raise ValueError(f"Unexpected navigation template in {file.relative_to(proposed)}.")
        before, _, remainder = page.partition(PRIMARY)
        _, _, after = remainder.partition(UTILITY)
        parent = file.relative_to(proposed).parent
        groups = "".join(menu_entry(label, entries, parent) for label, entries in menu["primary"].items())
        utility = "".join(menu_entry(label, entries, parent) for label, entries in menu["utility"].items())
        file.write_text(before + PRIMARY + groups + "</ul>\n" + UTILITY + utility + after, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Strict MkDocs build of reviewed revision 2f196e8.")
    parser.add_argument("output", type=Path, help="New private output directory.")
    options = parser.parse_args()
    render(options.source.resolve(), options.output.resolve())
