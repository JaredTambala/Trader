"""Project model output without retaining inline private deliberation."""

from __future__ import annotations

from collections.abc import Mapping
import re


_TAG = re.compile(r"</?(think|analysis|reasoning)(?=[\s/>]|\Z)[^<>]*>?", re.IGNORECASE)
_DELIMITER = re.compile(r"</?(?:think|analysis|reasoning)\s*>", re.IGNORECASE)


class NonPublicModelOutput(ValueError):
    """The model attempted to include private content in a public value."""


def without_inline_deliberation(text: str) -> str:
    """Remove complete marked private blocks, rejecting malformed delimiters."""
    public_parts: list[str] = []
    open_tags: list[str] = []
    offset = 0
    for match in _TAG.finditer(text):
        marker = match.group()
        name = match[1].casefold()
        if not _DELIMITER.fullmatch(marker):
            raise NonPublicModelOutput
        if not open_tags:
            public_parts.append(text[offset:match.start()])
        if marker.startswith("</"):
            if not open_tags or open_tags.pop() != name:
                raise NonPublicModelOutput
        else:
            open_tags.append(name)
        offset = match.end()
    if open_tags:
        raise NonPublicModelOutput
    public_parts.append(text[offset:])
    return "".join(public_parts)


def require_public_payload(value: object) -> None:
    """Reject private markers in exact typed values, including mapping keys."""
    if isinstance(value, str):
        if _TAG.search(value):
            raise NonPublicModelOutput
    elif isinstance(value, Mapping):
        for key, child in value.items():
            require_public_payload(key)
            require_public_payload(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            require_public_payload(child)
