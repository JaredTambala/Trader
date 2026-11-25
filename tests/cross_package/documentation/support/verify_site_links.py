"""Verify the reader's article links and navigation menus in a rendered MkDocs site."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit


REPO_ROOT = Path(__file__).resolve().parents[4]
_CONTENT_TAGS = {"article", "div", "main"}


class _Page(HTMLParser):
    """Collect fragment targets, article links, local navigation and Reference entries."""

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.anchors: set[str] = set()
        self.article_links: set[str] = set()
        self.reference_links: set[str] = set()
        self.local_menu_links: set[str] = set()
        self._menu_depth = 0
        self.has_article = False
        self._content_depth = 0
        self._list_items: list[bool] = []
        self._menu_title: list[str] | None = None
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        anchor_attributes = ("id", "name") if tag == "a" else ("id",)
        for key in anchor_attributes:
            if anchor := attributes.get(key):
                self.anchors.add(anchor)
        if tag in _CONTENT_TAGS and (self._content_depth or tag in {"main", "article"} or attributes.get("role") == "main"):
            self._content_depth += 1
            self.has_article = True
        if tag == "ul" and (self._menu_depth or "navbar-nav" in (attributes.get("class") or "").split()):
            self._menu_depth += 1
        if tag == "li":
            self._list_items.append(False)
        if tag != "a" or not (href := attributes.get("href")):
            return
        if self._menu_depth and href != "#":
            url = urlsplit(href)
            if not url.scheme and not url.netloc:
                self.local_menu_links.add(href)
        if self._content_depth:
            if "headerlink" not in (attributes.get("class") or "").split():
                self.article_links.add(href)
        elif self._list_items:
            if attributes.get("role") == "button":
                self._menu_title = []
            elif any(self._list_items):
                self.reference_links.add(href)

    def handle_data(self, data: str) -> None:
        if self._menu_title is not None:
            self._menu_title.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._menu_title is not None:
            self._list_items[-1] = "".join(self._menu_title).strip() == "Reference"
            self._menu_title = None
        if tag == "ul" and self._menu_depth:
            self._menu_depth -= 1
        if tag == "li" and self._list_items:
            self._list_items.pop()
        if tag in _CONTENT_TAGS and self._content_depth:
            self._content_depth -= 1


def _site_target(site: Path, source: Path, href: str) -> tuple[Path, str]:
    url = urlsplit(urljoin("/" + source.relative_to(site).as_posix(), href))
    target = (site / unquote(url.path).lstrip("/")).resolve()
    if target.is_dir():
        target /= "index.html"
    return target, unquote(url.fragment)


def verify_site(site: Path, repo_root: Path = REPO_ROOT) -> list[str]:
    """Return broken rendered destinations and a missing homepage Reference entry."""
    site = site.resolve()
    repo_root = repo_root.resolve()
    home = site / "index.html"
    chooser = site / "reference" / "index.html"
    if not home.is_file():
        return [f"Missing site homepage: {home}"]
    pages = {path: _Page(path) for path in sorted(site.rglob("*.html"))}
    failures: list[str] = []
    if not pages[home].has_article:
        failures.append("Homepage has no rendered article")
    menu_targets = [
        _site_target(site, home, href)
        for href in pages[home].reference_links
        if not urlsplit(href).netloc and not urlsplit(href).scheme
    ]
    if chooser not in pages or not any(
        target == chooser and (not fragment or fragment in pages[chooser].anchors)
        for target, fragment in menu_targets
    ):
        failures.append("Homepage Reference menu does not link to reference/index.html")

    for source, page in pages.items():
        for href in sorted(page.article_links | page.local_menu_links):
            url = urlsplit(href)
            error = ""
            if url.netloc.casefold() == "github.com" and url.path.startswith("/JaredTambala/Trader/"):
                parts = unquote(url.path).split("/", 5)
                if len(parts) != 6 or parts[3] not in {"blob", "tree"} or parts[4] != "main":
                    continue
                target = (repo_root / parts[5]).resolve()
                matches_kind = target.is_file() if parts[3] == "blob" else target.is_dir()
                if not target.is_relative_to(repo_root) or not matches_kind:
                    error = f"checkout has no matching {parts[3]} destination"
            elif url.scheme or url.netloc:
                continue
            else:
                target, fragment = _site_target(site, source, href)
                if not target.is_relative_to(site) or not target.is_file():
                    error = "missing site file"
                elif fragment and target in pages and fragment not in pages[target].anchors:
                    error = f"missing HTML fragment {fragment!r}"
            if error:
                failures.append(f"{source.relative_to(site)}: {href} ({error})")
    return failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path, help="Output directory from mkdocs build.")
    args = parser.parse_args()
    errors = verify_site(args.site)
    if errors:
        raise SystemExit("\n".join(errors))
    print("Published article links, local navigation and the homepage Reference menu passed.")
