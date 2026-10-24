"""MkDocs fence formatter for Mermaid source blocks."""

from __future__ import annotations

from html import escape
from typing import Any

from pymdownx.superfences import fence_code_format


def mermaid_fence_format(
    source: str,
    language: str,
    class_name: str | None,
    options: dict[str, Any],
    md: Any,
    **kwargs: Any,
) -> str:
    """Render Mermaid fences without the code element Mermaid cannot parse."""
    if language == "mermaid":
        return f'<div class="mermaid">{escape(source)}</div>'
    return fence_code_format(source, language, class_name, options, md, **kwargs)
