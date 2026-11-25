"""Render Console HTTP contracts and browser client JSDoc in the formal manuals."""

from collections import defaultdict
import json
from pathlib import Path
import re

from mkdocs.structure.pages import Page

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts/trader-console/openapi.json"
FEATURES = ROOT / "apps/trader-console/src/features"
HTTP_MARKER = "<!-- console-http-reference -->"
BROWSER_MARKER = "<!-- console-browser-reference -->"

# Feature clients use openapi-fetch with literal paths checked against its paths type.
CLIENT_OPERATION = re.compile(
    r"""\bclient\.(GET|POST|PUT|PATCH|DELETE)\(\s*["']([^"']+)["']"""
)
DOCUMENTED_FUNCTION = re.compile(
    r"/\*\*((?:[^*]|\*(?!/))*)\*/\s*export\s+(?:async\s+)?function\s+"
    r"(\w+)(\([^{}]*?\)(?:\s*:\s*[^{}]*?)?)\s*\{",
    re.DOTALL,
)


def _schema_name(schema: dict) -> str:
    if "$ref" in schema:
        return schema["$ref"].split("/")[-1]
    if schema.get("type") == "array":
        return f"list of {_schema_name(schema['items'])}"
    return schema.get("type", "JSON")


def _content_type(message: dict) -> str:
    media = message.get("content", {}).get("application/json")
    return f"`{_schema_name(media['schema'])}`" if media else "—"


def _http_reference(paths: dict) -> str:
    groups = defaultdict(list)
    for path, methods in paths.items():
        for method, operation in methods.items():
            groups[operation["tags"][0]].append((path, method.upper(), operation))

    lines = []
    for tag, operations in sorted(groups.items()):
        lines.extend([f"### {tag.replace('-', ' ').capitalize()}", ""])
        for path, method, operation in operations:
            lines.extend([f"#### `{method} {path}`", "", operation["description"], ""])
            params = operation.get("parameters", [])
            if params:
                arguments = [f"`{p['name']}` ({p['in']})" for p in params]
                lines.extend([f"**Parameters** {', '.join(arguments)}.", ""])
            if "requestBody" in operation:
                lines.extend(
                    [f"**JSON body** {_content_type(operation['requestBody'])}.", ""]
                )
            responses = [
                f"{code} {_content_type(response)}"
                for code, response in operation["responses"].items()
            ]
            lines.extend([f"**Responses** {', '.join(responses)}.", ""])
    return "\n".join(lines)


def _browser_reference(paths: dict) -> str:
    lines = []
    for source in sorted(FEATURES.glob("*/client.ts")):
        client = source.read_text(encoding="utf-8")
        name = source.parent.name.replace("-", " ").capitalize()
        lines.extend([f"### {name}", ""])
        for comment, symbol, signature in DOCUMENTED_FUNCTION.findall(client):
            description = " ".join(
                part.strip().lstrip("*").strip()
                for part in comment.strip().splitlines()
            )
            lines.extend(
                [f"**`{symbol}{' '.join(signature.split())}`**", "", description, ""]
            )
        operations = sorted(
            set(CLIENT_OPERATION.findall(client)),
            key=lambda entry: (entry[1], entry[0]),
        )
        for method, path in operations:
            operation = paths[path][method.lower()]
            summary = operation["description"].split("\n\n", 1)[0]
            lines.append(f"- `{method} {path}` — {' '.join(summary.split())}")
        lines.append("")
    return "\n".join(lines)


def on_page_markdown(markdown: str, *, page: Page, **kwargs: object) -> str:
    """Expand the two Console reference pages from their maintained source contracts."""
    references = {
        "packages/trader_console_api/api.md": (HTTP_MARKER, _http_reference),
        "packages/trader_console/api.md": (BROWSER_MARKER, _browser_reference),
    }
    if page.file.src_uri not in references:
        return markdown
    marker, render = references[page.file.src_uri]
    if markdown.count(marker) != 1:
        raise ValueError(f"Expected one {marker} in {page.file.src_uri}")
    paths = json.loads(CONTRACT.read_text(encoding="utf-8"))["paths"]
    return markdown.replace(marker, render(paths))
