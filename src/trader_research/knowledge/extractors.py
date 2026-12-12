"""Extract text and locators from supported local knowledge-source formats.

Adapters normalize PDFs and plain-text documents into a common page-aware shape
for chunking. Extraction is deterministic and read-only; unsupported formats or
unreadable content produce actionable failures before ingestion publication.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO, TextIOWrapper
from pathlib import Path
import re


@dataclass(frozen=True)
class ExtractedSection:
    """Text span extracted from a source with enough locator data for citation.

    Extractors fill page, heading, section, and byte/character offsets when the
    source format exposes them. Chunking preserves these fields so retrieval
    results and citation-validation reports can point back to the source span that
    produced a piece of evidence.
    """

    text: str
    page: int | None = None
    section: str | None = None
    heading: str | None = None
    start_offset: int = 0
    end_offset: int = 0


@dataclass(frozen=True)
class ExtractedDocument:
    """Result of extracting text from one local source file.

    `sections` contains non-empty extracted spans in source order; `warnings`
    records recoverable extraction limitations such as empty PDF pages or disabled
    OCR. Ingestion can continue when some sections are present while still
    surfacing these warnings in the final report.
    """

    sections: tuple[ExtractedSection, ...]
    warnings: tuple[str, ...] = tuple()


def extract_text(path: str | Path, *, expected_file_hash: str | None = None) -> ExtractedDocument:
    """Dispatch deterministic extraction for markdown, plain text, or PDF sources.

    Markdown is split by headings, text files are treated as a single section, and
    PDFs use embedded text from `pypdf` with page-level locators. Unsupported
    suffixes fail at this boundary so ingestion does not produce chunks with
    unknown provenance semantics. When an edition digest is supplied, extraction
    uses the exact bytes checked against it, including if the path is replaced.
    """
    source_path = Path(path)
    suffix = source_path.suffix.lower()
    if suffix in {".md", ".txt"}:
        with TextIOWrapper(_source_stream(source_path, expected_file_hash), encoding="utf-8") as stream:
            text = stream.read()
        document = _extract_markdown(source_path, text) if suffix == ".md" else _extract_plain_text(source_path, text)
    elif suffix == ".pdf":
        document = _extract_pdf(source_path, expected_file_hash)
    else:
        raise ValueError(f"unsupported source file type: {suffix}")
    return _replace_invalid_unicode_surrogates(document)


def _source_stream(path: Path, expected_file_hash: str | None) -> BytesIO:
    content = path.read_bytes()
    if expected_file_hash is not None and sha256(content).hexdigest() != expected_file_hash:
        raise ValueError("Source bytes differ from the registered edition. Register the changed file as a new source.")
    return BytesIO(content)


def _replace_invalid_unicode_surrogates(document: ExtractedDocument) -> ExtractedDocument:
    replacement_count = 0
    sections: list[ExtractedSection] = []
    for section in document.sections:
        characters: list[str] = []
        for character in section.text:
            if 0xD800 <= ord(character) <= 0xDFFF:
                characters.append("\ufffd")
                replacement_count += 1
            else:
                characters.append(character)
        sections.append(
            ExtractedSection(
                text="".join(characters),
                page=section.page,
                section=section.section,
                heading=section.heading,
                start_offset=section.start_offset,
                end_offset=section.end_offset,
            )
        )
    if replacement_count == 0:
        return document
    warning = f"replaced {replacement_count} invalid Unicode surrogate code points during text extraction"
    return ExtractedDocument(sections=tuple(sections), warnings=(*document.warnings, warning))


def _extract_plain_text(path: Path, text: str) -> ExtractedDocument:
    cleaned = text.strip()
    if not cleaned:
        return ExtractedDocument(sections=tuple(), warnings=("source text is empty",))
    return ExtractedDocument(
        sections=(
            ExtractedSection(
                text=cleaned,
                section=path.stem,
                heading=path.stem,
                start_offset=0,
                end_offset=len(text),
            ),
        )
    )


def _extract_markdown(path: Path, text: str) -> ExtractedDocument:
    sections: list[ExtractedSection] = []
    current_heading = path.stem
    current_lines: list[str] = []
    current_start = 0
    offset = 0
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("#"):
            if "".join(current_lines).strip():
                content = "".join(current_lines).strip()
                sections.append(
                    ExtractedSection(
                        text=content,
                        section=current_heading,
                        heading=current_heading,
                        start_offset=current_start,
                        end_offset=offset,
                    )
                )
            current_heading = stripped.lstrip("#").strip() or path.stem
            current_lines = []
            current_start = offset + len(line)
        else:
            current_lines.append(line)
        offset += len(line)
    if "".join(current_lines).strip():
        content = "".join(current_lines).strip()
        sections.append(
            ExtractedSection(
                text=content,
                section=current_heading,
                heading=current_heading,
                start_offset=current_start,
                end_offset=len(text),
            )
        )
    if not sections and text.strip():
        sections.append(
            ExtractedSection(
                text=text.strip(),
                section=path.stem,
                heading=path.stem,
                start_offset=0,
                end_offset=len(text),
            )
        )
    warnings = tuple() if sections else ("source text is empty",)
    return ExtractedDocument(sections=tuple(sections), warnings=warnings)


def _pdf_empty_page_warning(page: int) -> str:
    return f"page {page} has no extractable text; OCR is disabled"


def pdf_pages_without_text(warnings: tuple[str, ...]) -> tuple[int, ...] | None:
    """Read physical page numbers from an archived PDF extraction, or report unknown coverage."""
    pages = []
    for warning in warnings:
        match = re.match(r"page ([1-9][0-9]{0,8}) ", warning)
        if not match or warning != _pdf_empty_page_warning(int(match[1])):
            return None
        pages.append(int(match[1]))
    return tuple(pages)


def _extract_pdf(path: Path, expected_file_hash: str | None) -> ExtractedDocument:
    try:
        from pypdf import PdfReader
    except ModuleNotFoundError as exc:
        if exc.name != "pypdf":
            raise
        raise ImportError("Install trader[knowledge] to extract PDF text") from exc

    reader = PdfReader(_source_stream(path, expected_file_hash))
    sections: list[ExtractedSection] = []
    warnings: list[str] = []
    for page_index, page in enumerate(reader.pages, start=1):
        page_text = page.extract_text() or ""
        cleaned = page_text.strip()
        if not cleaned:
            warnings.append(_pdf_empty_page_warning(page_index))
            continue
        sections.append(
            ExtractedSection(
                text=cleaned,
                page=page_index,
                section=f"page-{page_index}",
                heading=f"Page {page_index}",
                start_offset=0,
                end_offset=len(page_text),
            )
        )
    if not sections and not warnings:
        warnings.append("PDF has no pages with extractable text; OCR is disabled")
    return ExtractedDocument(sections=tuple(sections), warnings=tuple(warnings))
