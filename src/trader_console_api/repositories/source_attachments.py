"""Own atomic attachment admission, indexing state, and exact scoped grants."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from threading import BoundedSemaphore
from typing import Any

import psycopg
from psycopg.rows import dict_row

from trader_research.infrastructure.postgres import PostgresKnowledgeStore
from trader_research.knowledge.component_evidence import ComponentSourcePin, chunk_identity_digest
from trader_research.knowledge.extractors import pdf_pages_without_text
from trader_research.knowledge.ingestion import ingestion_report_id
from trader_research.knowledge.store import KnowledgeStoreError

from ..source_attachment_contracts import (
    SourceAttachment, SourceAttachmentConflict, SourceAttachmentInspection, SourceAttachmentNotFound, SourceAttachments, SourceAttachmentsUnavailable,
)
from .source_attachments_schema import select_attachment_knowledge


_PUBLIC = (
    "attachment_id, title, content_sha256, replaces_attachment_id, status, "
    "source_id, is_current, failure_code, failure_message"
)
_OWNED = "owner_id = %s AND scope_id = %s"
_EXACT = _OWNED + " AND attachment_id = %s"


def _required_row(cursor: psycopg.Cursor[dict[str, Any]]) -> dict[str, Any]:
    """Require the result of a single-row write or advisory lock query."""
    row = cursor.fetchone()
    if row is None:
        raise SourceAttachmentsUnavailable("The attachment store did not return the expected result.")
    return row


@dataclass(frozen=True)
class AttachmentWork:
    """Bytes and lineage held by exactly one active indexing connection."""

    state: SourceAttachment
    data: bytes
    _connection: psycopg.Connection[dict[str, Any]]

    def open_index(self) -> PostgresKnowledgeStore:
        """Open the private Knowledge index on the connection holding this edition's claim."""
        return _open_index(self._connection)


class SourceAttachmentRepository:
    """Keep every mutation and read within an explicit principal and scope."""

    def __init__(self, dsn: str, scope_id: str, *, max_connections: int = 4) -> None:
        self._dsn = dsn
        self.scope_id = scope_id
        self._slots = BoundedSemaphore(max_connections)

    @contextmanager
    def _connect(self) -> Iterator[psycopg.Connection[dict[str, Any]]]:
        try:
            with self._slots, psycopg.connect(self._dsn, autocommit=True, row_factory=dict_row, connect_timeout=5) as db:
                yield db
        except psycopg.Error as exc:
            raise SourceAttachmentsUnavailable("The private research attachment store is unavailable.") from exc

    def _read(self, db: psycopg.Connection[dict[str, Any]], owner: str, attachment_id: str) -> dict[str, Any] | None:
        return db.execute(
            f"SELECT {_PUBLIC} FROM console_app.source_attachments WHERE {_EXACT}",
            (owner, self.scope_id, attachment_id),
        ).fetchone()

    def _lock_edition(self, db: psycopg.Connection[dict[str, Any]], owner: str, digest: str) -> None:
        # A retry and a fresh upload can publish the same bytes under different operation keys.
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"{owner}:{self.scope_id}:{digest}",))

    def submit(self, owner: str, attachment_id: str, *, title: str, digest: str, data: bytes,
               replaces: str | None) -> SourceAttachment:
        """Save bytes with the queued command, or reopen the exact same submission."""
        with self._connect() as db, db.transaction():
            db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (attachment_id,))
            request = db.execute(
                f"""SELECT attachment_id, title, replaces_attachment_id FROM console_app.source_attachment_requests
                    WHERE {_OWNED} AND request_id = %s""",
                (owner, self.scope_id, attachment_id),
            ).fetchone()
            if request:
                prior = self._read(db, owner, request["attachment_id"])
                if prior is None:
                    raise SourceAttachmentsUnavailable("The saved attachment receipt is unavailable.")
                if (request["title"], prior["content_sha256"], request["replaces_attachment_id"]) != (title, digest, replaces):
                    raise SourceAttachmentConflict("The operation key belongs to a different attachment request.")
                return SourceAttachment.model_validate(prior)
            # Publication also locks the digest before updating the predecessor row.
            self._lock_edition(db, owner, digest)
            lineage = attachment_id
            if replaces is not None:
                predecessor = db.execute(
                    f"""SELECT lineage_id, is_current FROM console_app.source_attachments
                        WHERE {_EXACT} FOR UPDATE""",
                    (owner, self.scope_id, replaces),
                ).fetchone()
                if predecessor is None:
                    raise SourceAttachmentNotFound("The attachment is unavailable.")
                if not predecessor["is_current"]:
                    raise SourceAttachmentConflict("Only a current indexed edition can be replaced.")
                lineage = predecessor["lineage_id"]
            existing = db.execute(
                f"""SELECT {_PUBLIC} FROM console_app.source_attachments
                    WHERE owner_id=%s AND scope_id=%s AND content_sha256=%s
                    AND (is_current OR status IN ('queued','indexing')
                         OR (status='failed' AND replaces_attachment_id IS NOT DISTINCT FROM %s))
                    ORDER BY is_current DESC, created_at DESC, attachment_id LIMIT 1""",
                (owner, self.scope_id, digest, replaces),
            ).fetchone()
            if existing:
                if replaces and replaces not in (existing["attachment_id"], existing["replaces_attachment_id"]):
                    raise SourceAttachmentConflict("This PDF belongs to another saved edition.")
                row = existing
            else:
                row = _required_row(db.execute(
                    f"""INSERT INTO console_app.source_attachments
                        (attachment_id, owner_id, scope_id, title, content_sha256, original_bytes,
                         lineage_id, replaces_attachment_id, status)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'queued') RETURNING {_PUBLIC}""",
                    (attachment_id, owner, self.scope_id, title, digest, data, lineage, replaces),
                ))
            db.execute(
                """INSERT INTO console_app.source_attachment_requests
                    (owner_id, scope_id, request_id, title, replaces_attachment_id, attachment_id)
                    VALUES (%s,%s,%s,%s,%s,%s)""",
                (owner, self.scope_id, attachment_id, title, replaces, row["attachment_id"]),
            )
            return SourceAttachment.model_validate(row)

    def retry(self, owner: str, attachment_id: str) -> SourceAttachment:
        """Requeue a failed or interrupted claim before returning the admission receipt."""
        with self._connect() as db, db.transaction():
            row = db.execute(
                f"SELECT {_PUBLIC} FROM console_app.source_attachments WHERE {_EXACT} FOR UPDATE",
                (owner, self.scope_id, attachment_id),
            ).fetchone()
            if row is None:
                raise SourceAttachmentNotFound("The attachment is unavailable.")
            if row["status"] == "indexing":
                lease = _required_row(db.execute(
                    "SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 0)) AS obtained", (attachment_id,)
                ))
                if not lease["obtained"]:
                    return SourceAttachment.model_validate(row)
            if row["status"] == "failed":
                # The previous worker may still hold its session lease after publishing failure.
                db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (attachment_id,))
            if row["status"] in {"failed", "indexing"}:
                row = _required_row(db.execute(
                    f"""UPDATE console_app.source_attachments
                        SET status='queued', failure_code=NULL, failure_message=NULL
                        WHERE {_EXACT} RETURNING {_PUBLIC}""",
                    (owner, self.scope_id, attachment_id),
                ))
            return SourceAttachment.model_validate(row)

    def inspect(self, owner: str, attachment_id: str) -> SourceAttachmentInspection:
        """Reopen a scoped receipt and the extraction report for its exact published generation."""
        with self._connect() as db:
            row = db.execute(
                f"SELECT {_PUBLIC}, generation_sha256 FROM console_app.source_attachments WHERE {_EXACT}",
                (owner, self.scope_id, attachment_id),
            ).fetchone()
            if row is None:
                raise SourceAttachmentNotFound("The attachment is unavailable.")
            generation = row.pop("generation_sha256")
            pages = None
            if row["status"] == "indexed":
                try:
                    pages = _archived_pages(db, row["source_id"], row["content_sha256"], generation)
                except KnowledgeStoreError:
                    # Earlier installations may retain the original and receipt without its searchable index.
                    pass
            return SourceAttachmentInspection(**row, pages_without_text=pages)

    def original(self, owner: str, attachment_id: str) -> bytes:
        """Return only the authenticated edition's retained, digest-checked PDF."""
        with self._connect() as db:
            row = db.execute(
                f"SELECT content_sha256, original_bytes FROM console_app.source_attachments WHERE {_EXACT}",
                (owner, self.scope_id, attachment_id),
            ).fetchone()
        if row is None:
            raise SourceAttachmentNotFound("The attachment is unavailable.")
        data = bytes(row["original_bytes"])
        if sha256(data).hexdigest() != row["content_sha256"]:
            raise SourceAttachmentConflict("The retained PDF does not match this edition.")
        return data

    def list(self, owner: str, *, query: str, offset: int, limit: int,
             source_id: str | None = None) -> SourceAttachments:
        """Read bounded owner history, optionally narrowed by literal title text."""
        with self._connect() as db:
            rows = db.execute(
                f"""SELECT {_PUBLIC} FROM console_app.source_attachments
                    WHERE {_OWNED} AND position(lower(%s) in lower(title)) > 0
                      AND (%s::text IS NULL OR source_id = %s)
                    ORDER BY created_at DESC, attachment_id DESC OFFSET %s LIMIT %s""",
                (owner, self.scope_id, query, source_id, source_id, offset, limit + 1),
            ).fetchall()
        return SourceAttachments(
            items=tuple(SourceAttachment.model_validate(row) for row in rows[:limit]),
            next_offset=offset + limit if len(rows) > limit and offset + limit <= 10_000 else None,
        )

    @contextmanager
    def claim(self, owner: str, attachment_id: str) -> Iterator[AttachmentWork | None]:
        """Fence duplicate processing with a connection-lifetime lock and reopen interrupted work."""
        with self._connect() as db:
            lock = db.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s, 0)) AS obtained", (attachment_id,)
            ).fetchone()
            if lock is None or not lock["obtained"]:
                yield None
                return
            row = db.execute(
                f"""UPDATE console_app.source_attachments
                    SET status='indexing', failure_code=NULL, failure_message=NULL
                    WHERE {_EXACT} AND status = 'queued'
                    RETURNING {_PUBLIC}, original_bytes""",
                (owner, self.scope_id, attachment_id),
            ).fetchone()
            if row is None:
                yield None
                return
            data = bytes(row.pop("original_bytes"))
            yield AttachmentWork(SourceAttachment.model_validate(row), data, db)

    def finish(self, owner: str, work: AttachmentWork, pin: ComponentSourcePin) -> None:
        """Activate the exact new generation, leaving the prior indexed edition intact."""
        if pin.file_sha256 != work.state.content_sha256:
            raise SourceAttachmentConflict("The indexed source does not match the uploaded edition.")
        identity = work.state.attachment_id
        db = work._connection
        with db.transaction():
            self._lock_edition(db, owner, pin.file_sha256)
            if db.execute(
                f"SELECT 1 FROM console_app.source_attachments WHERE {_OWNED} AND content_sha256=%s AND is_current",
                (owner, self.scope_id, pin.file_sha256),
            ).fetchone():
                raise SourceAttachmentConflict("This PDF already has a current edition in your Library.")
            if work.state.replaces_attachment_id is not None:
                retired = db.execute(
                    f"UPDATE console_app.source_attachments SET is_current=FALSE WHERE {_EXACT} AND is_current",
                    (owner, self.scope_id, work.state.replaces_attachment_id),
                )
                if retired.rowcount != 1:
                    raise SourceAttachmentConflict("Another edition already replaced the selected predecessor.")
            db.execute(
                f"""UPDATE console_app.source_attachments
                    SET status='indexed', is_current=TRUE, source_id=%s, generation_sha256=%s
                    WHERE {_EXACT} AND status='indexing'""",
                (pin.source_id, pin.generation_sha256, owner, self.scope_id, identity),
            )

    def fail(self, owner: str, work: AttachmentWork, code: str, message: str) -> None:
        """Record a bounded public failure without advancing the active edition."""
        work._connection.execute(
            f"""UPDATE console_app.source_attachments
                SET status='failed', failure_code=%s, failure_message=%s
                WHERE {_EXACT} AND status='indexing'""",
            (code, message, owner, self.scope_id, work.state.attachment_id),
        )


def _archived_pages(db: psycopg.Connection[dict[str, Any]], source_id: str, file_sha: str,
                    generation: str) -> tuple[int, ...] | None:
    store = _open_index(db)
    source = store.load_source(source_id)
    if source is None or source.file_hash != file_sha:
        return None
    rows = db.execute(
        """SELECT chunk_id, text_hash, chunker_version FROM console_attachment_knowledge.knowledge_chunks
           WHERE source_id = %s AND active ORDER BY ordinal, chunk_id LIMIT 8193""", (source_id,),
    ).fetchall()
    if not 1 <= len(rows) <= 8192:
        return None
    identities = [(row["chunk_id"], row["text_hash"], row["chunker_version"]) for row in rows]
    if chunk_identity_digest(identities) != generation:
        return None
    key = ingestion_report_id((source_id,), [row["chunk_id"] for row in rows], force=False)
    # The general report reader normalizes legacy missing warnings to an empty list.
    # Coverage needs the original distinction between a recorded empty array and no evidence.
    report = db.execute(
        """SELECT payload->'warnings' AS warnings FROM console_attachment_knowledge.knowledge_ingestion_runs
           WHERE ingestion_id = %s AND source_ids = %s AND status = 'indexed' AND chunks_indexed = %s""",
        (key, [source_id], len(rows)),
    ).fetchone()
    if report is None or not isinstance(report["warnings"], list):
        return None
    warnings = report["warnings"]
    if not all(isinstance(warning, str) for warning in warnings):
        return None
    return pdf_pages_without_text(tuple(warnings))


def _open_index(connection: psycopg.Connection[dict[str, Any]]) -> PostgresKnowledgeStore:
    select_attachment_knowledge(connection)
    return PostgresKnowledgeStore.from_connection(connection)


@dataclass(frozen=True)
class AttachmentIndex:
    """Read exact grants and registered originals for one trusted owner and scope."""

    connection: psycopg.Connection[dict[str, Any]]
    owner: str
    scope_id: str

    def open_store(self) -> PostgresKnowledgeStore:
        """Open this connection's private index after verifying every required table."""
        return _open_index(self.connection)

    def pins(self, source_id: str | None = None, *, current_only: bool = False) -> tuple[ComponentSourcePin, ...]:
        """Select current discovery editions or an exact retained citation for this owner."""
        rows = self.connection.execute(
            f"""SELECT source_id, content_sha256, generation_sha256 FROM console_app.source_attachments
                WHERE {_OWNED} AND status='indexed'
                  AND (CASE WHEN %s::text IS NULL THEN is_current ELSE source_id=%s END)
                  AND (NOT %s OR is_current)
                ORDER BY created_at DESC, attachment_id DESC LIMIT 16""",
            (self.owner, self.scope_id, source_id, source_id, current_only),
        ).fetchall()
        return tuple(ComponentSourcePin(row["source_id"], row["content_sha256"], row["generation_sha256"]) for row in rows)
