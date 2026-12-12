"""Passive previews of local editions selected explicitly for one human and revision."""

from __future__ import annotations

import base64
import io
import os
import stat
import subprocess
import zlib
from hashlib import sha256
from pathlib import Path
from typing import Literal
from xml.etree import ElementTree
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile

import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from trader_research.foundation import BookLink
from trader_research.infrastructure.postgres import PostgresKnowledgeStore
from trader_research.knowledge.component_evidence import ComponentSourcePin, component_source_grant
from trader_research.knowledge.store import KnowledgeStoreError

from ..component_library_contracts import ComponentSourceCheck, SourceCitation, SourcePassage
from .source_attachments import scoped_attachment_pins
from .source_attachments_schema import select_attachment_knowledge


class _Location(BaseModel):
    """An operator's retrospective reading link, never a machine-checked claim."""

    model_config = ConfigDict(extra="forbid", strict=True)
    definition_id: str = Field(pattern=r"^component_[0-9a-f]{16}$")
    note_index: int = Field(ge=0, lt=16)
    field: str | None = Field(default=None, min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=300)
    edition: str = Field(min_length=1, max_length=300)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    format: Literal["pdf", "docx"]
    number: int = Field(ge=1, le=100_000)

    def citation(self) -> SourceCitation:
        unit = "PDF page" if self.format == "pdf" else "Word paragraph"
        return SourceCitation(
            citation_id=sha256(self.model_dump_json().encode()).hexdigest(),
            title=self.title, edition=self.edition, note_index=self.note_index,
            location=f"{unit} {self.number}", status="available", reason=None,
        )


class _Grant(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    requested_by: str
    scope_id: str
    passages: list[_Location] = Field(max_length=128)


def read_regular_file(path: Path, limit: int) -> bytes:
    """Read an absolute regular file through directories that cannot redirect the open."""
    if not path.is_absolute() or ".." in path.parts or not hasattr(os, "O_NOFOLLOW"):
        raise OSError("Unsafe document path")
    directory = os.open(path.anchor, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for name in path.parts[1:-1]:
            child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                raise OSError("Invalid document file")
            data = stream.read(limit + 1)
            if len(data) > limit:
                raise OSError("Document exceeds preview limit")
            return data
    finally:
        os.close(directory)


def _word(data: bytes, number: int) -> str:
    """Read only the numbered top-level paragraph from Word's main document body."""
    with ZipFile(io.BytesIO(data)) as doc:
        member = doc.getinfo("word/document.xml")
        if member.file_size > 8_000_000 or member.compress_type not in {ZIP_STORED, ZIP_DEFLATED}:
            raise ValueError("Unsupported Word body")
        xml = doc.read(member).decode("utf-8")
    if "<!DOCTYPE" in xml or "\x00" in xml:
        raise ValueError("Unsupported XML")
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragraph = ElementTree.fromstring(xml).findall(f"{w}body/{w}p")[number - 1]
    if any(node.tag.rsplit("}", 1)[-1] in {"oMath", "drawing", "object", "pict", "sym", "altChunk"}
           for node in paragraph.iter()):
        raise ValueError("This paragraph cannot be represented as plain text")
    parts = {w+"tab": "\t", w+"br": "\n", w+"cr": "\n"}
    text = "".join((node.text or "") if node.tag == w+"t" else parts.get(node.tag, "")
                   for node in paragraph.iter())
    if not text.strip() or len(text) > 64_000:
        raise ValueError("Unsupported Word passage")
    return text


def _check_page(data: bytes, number: int) -> int:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        pdf = PdfReader(io.BytesIO(data))
        if pdf.is_encrypted or not 1 <= number <= len(pdf.pages):
            raise ValueError("The PDF page is unavailable")
        return len(pdf.pages)
    except PyPdfError as exc:
        raise ValueError("Invalid PDF") from exc


def _pdf(data: bytes, number: int) -> str:
    """Render one page from the verified bytes without passing a filename or shell."""
    result = subprocess.run(
        ["/usr/bin/gs", "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dPDFSTOPONERROR",
         "-sDEVICE=png16m", "-dTextAlphaBits=4", "-dGraphicsAlphaBits=4",
         "-g1200x1600", "-dFIXEDMEDIA", "-dPDFFitPage",
         f"-dFirstPage={number}", f"-dLastPage={number}", "-sOutputFile=-", "-"],
        input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd="/", env={},
        timeout=12, check=True,
    )
    if not result.stdout.startswith(b"\x89PNG\r\n\x1a\n") or len(result.stdout) > 8_000_000:
        raise ValueError("PDF page could not be rendered")
    return base64.b64encode(result.stdout).decode("ascii")


def _preview(path: Path, definition_id: str, digest: str, kind: Literal["pdf", "docx"],
             start: int, citation: SourceCitation, opening: bool) -> SourcePassage | None:
    try:
        data = read_regular_file(path, 64_000_000)
        if sha256(data).hexdigest() != digest:
            raise ValueError("Changed edition")
        image, text = None, ""
        if kind == "docx":
            text = _word(data, start)
        else:
            if not data.startswith(b"%PDF-"):
                raise ValueError("Invalid PDF")
            _check_page(data, start)
            if not os.access("/usr/bin/gs", os.X_OK):
                citation.status, citation.reason = "unavailable", "The PDF page renderer is unavailable."
                return None
            if opening:
                image = _pdf(data, start)
        if opening:
            return SourcePassage(definition_id=definition_id, citation_id=citation.citation_id,
                                 format=kind, image_base64=image, text=text)
    except ImportError:
        citation.status, citation.reason = "unavailable", "The PDF reader is unavailable."
    except OSError:
        citation.status, citation.reason = "unavailable", "The local original cannot be opened."
    except (ValueError, TypeError, KeyError, IndexError, BadZipFile, ElementTree.ParseError, zlib.error, RuntimeError,
            subprocess.SubprocessError):
        citation.status, citation.reason = "unverified", "The original edition or passage could not be verified."
    return None


def document_context(path: Path | None, owner: str, scope: str, review: ComponentSourceCheck,
                     citation_id: str | None) -> SourcePassage | None:
    """Resolve only explicitly linked notes and fields, rereading the grant on each open."""
    if path is None:
        return None
    grant = _Grant.model_validate_json(read_regular_file(path, 131_072))
    if (grant.requested_by, grant.scope_id) != (owner, scope):
        return None
    rules = {rule.field: rule for rule in review.rules}
    entries = [entry for entry in grant.passages if entry.definition_id == review.definition_id]
    if len(entries) > 16 or any(entry.note_index >= len(review.notes) or
                                (entry.field is not None and entry.field not in rules) for entry in entries):
        raise ValueError("Document links do not match this revision")
    for entry in entries:
        citation = entry.citation()
        if citation_id is not None and citation.citation_id != citation_id:
            continue
        result = _preview(path.parent / f"{entry.sha256}.{entry.format}", review.definition_id,
                          entry.sha256, entry.format, entry.number, citation, opening=citation_id is not None)
        citations = review.context if entry.field is None else rules[entry.field].citations
        citations.append(citation)
        if result is not None:
            return result
    return None


def _registered_path(dsn: SecretStr, link: BookLink, *, attachment_owner: tuple[str, str] | None = None) -> Path | None:
    with psycopg.connect(dsn.get_secret_value(), connect_timeout=5, row_factory=dict_row) as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL statement_timeout = 5000")
        if attachment_owner is not None:
            owner, scope = attachment_owner
            pin = ComponentSourcePin(link.source_id, link.file_sha256, link.generation_sha256)
            if pin not in scoped_attachment_pins(db, owner, scope, source_id=link.source_id):
                return None
            select_attachment_knowledge(db)
        source = PostgresKnowledgeStore.from_connection(db).load_source(link.source_id)
    if (source is None or source.status not in {"registered", "approved"}
            or source.source_type != "method_textbook" or source.file_hash != link.file_sha256
            or Path(source.path).suffix.lower() != ".pdf"):
        raise ValueError("This exact textbook is unavailable")
    return Path(source.path)


def book_context(grant: Path | None, dsn: SecretStr | None, owner: str, scope: str,
                 review: ComponentSourceCheck, links: tuple[BookLink, ...],
                 citation_id: str | None, attachment_dsn: SecretStr | None = None) -> bytes | None:
    """Resolve revision-local bookmarks to the granted original, with no page store."""
    for index, link in enumerate(links):
        key = sha256(f"{review.definition_id}/book/{index}".encode()).hexdigest()
        if citation_id is not None and key != citation_id:
            continue
        citation = SourceCitation(citation_id=key, title=link.title, edition=link.file_sha256,
                                  status="unavailable", reason="Access to this edition is unavailable.",
                                  location=f"PDF page {link.page}", document_start=link.page)
        review.context.append(citation)
        try:
            path = (_registered_path(attachment_dsn, link, attachment_owner=(owner, scope))
                    if attachment_dsn is not None else None)
            if path is None:
                selected = component_source_grant(grant, owner, scope, link.conversation_id)
                pin = ComponentSourcePin(link.source_id, link.file_sha256, link.generation_sha256)
                if dsn is None or selected is None or not selected[1] or pin not in selected[0]:
                    continue
                path = _registered_path(dsn, link)
            assert path is not None
        except (OSError, ValueError, TypeError, psycopg.Error, KnowledgeStoreError):
            continue
        try:
            data = read_regular_file(path, 64_000_000)
            if sha256(data).hexdigest() != link.file_sha256 or not data.startswith(b"%PDF-"):
                raise ValueError("Changed or invalid PDF")
            _check_page(data, link.page)
        except (OSError, ImportError):
            citation.reason = "The local PDF cannot be opened."
            continue
        except (ValueError, TypeError, KeyError, IndexError, RuntimeError, zlib.error):
            citation.status, citation.reason = "unverified", "The original edition or bookmark could not be verified."
            continue
        citation.status, citation.reason = "available", None
        if citation_id is not None:
            return data
    return None
