#!/usr/bin/env python3
"""Validate the structural syntax of Mermaid sources used by the documentation site.

Subject: repository Mermaid sources and fenced Mermaid blocks.
Level: focused documentation integration check.
Collaborator reality: reads repository files only; it does not render a browser diagram.
Guarantees: every source has a supported declaration, balanced delimiters, unique node IDs,
and no malformed Mermaid arrows. Non-goal: proving semantic fidelity to the implementation.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SUPPORTED = ("flowchart ", "graph ", "sequenceDiagram", "stateDiagram-v2", "classDiagram")
FENCE = re.compile(r"```mermaid\s*\n(?P<body>.*?)(?:\n```|\Z)", re.DOTALL)
NODE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_]*)\s*(?:\[|\(|\{)", re.MULTILINE)


def _blocks(path: Path) -> list[tuple[str, str]]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".mmd":
        if text.startswith("```mermaid"):
            text = text[len("```mermaid"):].lstrip(" \n")
            if text.endswith("```"):
                text = text[:-3].rstrip()
        return [(str(path), text)]
    return [(f"{path}:{match.start()}", match.group("body")) for match in FENCE.finditer(text)]


def _validate(name: str, body: str) -> list[str]:
    lines = [line.strip() for line in body.splitlines() if line.strip() and not line.lstrip().startswith("%%")]
    errors: list[str] = []
    if not lines or not any(lines[0].startswith(prefix) for prefix in SUPPORTED):
        errors.append("missing supported Mermaid declaration")
    if "%% Source:" not in body or "Scope:" not in body:
        errors.append("missing Source and Scope ownership comment")
    if body.count("{") != body.count("}") or body.count("(") != body.count(")") or body.count("[") != body.count("]"):
        errors.append("unbalanced delimiters")
    ids = [match.group(1) for match in NODE.finditer(body) if match.group(1) not in {"participant", "as", "subgraph"}]
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates:
        errors.append("duplicate node identifiers: " + ", ".join(duplicates))
    if re.search(r"(?:-{1,2}>|-->|---)\s*$", body, re.MULTILINE):
        errors.append("arrow has no target")
    return [f"{name}: {error}" for error in errors]


def main() -> int:
    paths = sorted((ROOT / "docs").rglob("*.mmd"))
    paths += sorted((ROOT / "docs").rglob("*.md"))
    errors = [error for path in paths for name, body in _blocks(path) for error in _validate(name, body)]
    if errors:
        print("Mermaid validation failed:", file=sys.stderr)
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"Validated {len([block for path in paths for block in _blocks(path)])} Mermaid source/block(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
