"""Immutable references to locally registered books, independent of their file paths."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class BookLink:
    """Identify a selected edition and a one-based starting page in the original."""

    conversation_id: str
    source_id: str
    file_sha256: str
    generation_sha256: str
    title: str
    page: int

    def __post_init__(self) -> None:
        """Reject incomplete identities and invalid physical page numbers."""
        for value, limit in ((self.conversation_id, 200), (self.source_id, 200), (self.title, 300)):
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise ValueError("Invalid book identity or title")
        for digest in (self.file_sha256, self.generation_sha256):
            if not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
                raise ValueError("Invalid book digest")
        if type(self.page) is not int or not 1 <= self.page <= 100_000:
            raise ValueError("Invalid book starting page")
