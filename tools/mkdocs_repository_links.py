"""Resolve checkout-relative guide links when MkDocs mounts repository documentation."""

from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit, urlunsplit

from mkdocs.config.defaults import MkDocsConfig
from mkdocs.structure.files import File, Files
from mkdocs.structure.pages import Page
from mkdocs.utils import get_relative_url


_CHECKOUT_LINK = re.compile(r'(<a\s+[^>]*?\bhref=")([^"]+)(")')
_SOURCE_FILES = {".md", ".py", ".ts", ".tsx", ".css", ".ipynb", ".yaml", ".yml", ".json"}
_SOURCE_TREES = {"src", "apps", "notebooks", "tests", "examples", "contracts", "configs"}
_MOUNTED_GUIDES = ("_packages/", "_plans/agent_designs/", "_examples/console_demo/")
_WORKBOOKS = {
    "_plans/agent_designs.md",
    "_plans/agentic_orchestration_redesign.md",
    "_plans/mcp_trading_research_tools_plan.md",
    "_plans/research_capability_roadmap.md",
}
_published_sources: dict[Path, File] = {}


def on_files(files: Files, **kwargs: object) -> None:
    """Index existing published pages by checkout identity, preferring nested guide paths."""
    _published_sources.clear()
    for file in sorted(files, key=lambda item: item.src_uri.count("/")):
        if file.is_documentation_page() and file.inclusion.is_included() and file.abs_src_path:
            _published_sources[Path(file.abs_src_path).resolve()] = file


def on_page_content(html: str, *, page: Page, config: MkDocsConfig, **kwargs: object) -> str:
    """Link mounted guides to published pages and source evidence to the configured repository."""
    uri = page.file.src_uri
    if uri not in _WORKBOOKS and not uri.startswith(_MOUNTED_GUIDES):
        return html
    source_directory = Path(page.file.abs_src_path).resolve().parent
    repo_root = Path(config.docs_dir).resolve().parent

    def published_href(match: re.Match[str]) -> str:
        link = urlsplit(match[2])
        if not link.path or link.path.endswith("/") or link.scheme or link.netloc or link.path.startswith("/"):
            return match[0]
        source = (source_directory / unquote(link.path)).resolve()
        target = _published_sources.get(source)
        if target is not None:
            href = get_relative_url(target.url, page.url)
        elif source.is_relative_to(repo_root):
            relative = source.relative_to(repo_root)
            if not relative.parts:
                return match[0]
            if source.is_dir() and relative.parts[0] == "src":
                view = "tree"
            elif source.is_file() and source.suffix in _SOURCE_FILES and (
                relative.parts[0] in _SOURCE_TREES
                or relative.parts[:2] == ("artifacts", "qualification")
                or (len(relative.parts) == 1 and source.suffix == ".py")
            ):
                view = "blob"
            else:
                return match[0]
            edit_uri = (config.edit_uri or "").strip("/")
            if not config.repo_url or not edit_uri.startswith("edit/"):
                return match[0]
            branch = edit_uri.removeprefix("edit/")
            href = f"{config.repo_url.rstrip('/')}/{view}/{branch}/{quote(relative.as_posix())}"
        else:
            return match[0]
        return match[1] + urlunsplit(("", "", href, link.query, link.fragment)) + match[3]

    return _CHECKOUT_LINK.sub(published_href, html)
