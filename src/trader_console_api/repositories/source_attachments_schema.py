"""Explicit installation for the Console's private document attachment journal."""

from typing import Any

import psycopg
from psycopg.rows import dict_row, tuple_row

from trader_research.infrastructure.postgres.knowledge.record_store import PostgresKnowledgeRecordStore
from trader_research.knowledge.store import KnowledgeStoreError

from ..configuration import ConsoleApiSettings


_INDEX_TABLES = (
    "console_attachment_knowledge.knowledge_sources",
    "console_attachment_knowledge.knowledge_chunks",
    "console_attachment_knowledge.knowledge_embedding_indexes",
    "console_attachment_knowledge.knowledge_embeddings",
    "console_attachment_knowledge.knowledge_ingestion_runs",
)


def select_attachment_knowledge(connection: psycopg.Connection[Any]) -> None:
    """Use a dedicated attachment connection with no fallback into generic Knowledge."""
    with connection.cursor(row_factory=tuple_row) as cursor:
        ready = cursor.execute(
            "SELECT bool_and(pg_catalog.to_regclass(name) IS NOT NULL) FROM pg_catalog.unnest(%s::text[]) AS tables(name)",
            (list(_INDEX_TABLES),),
        ).fetchone()
    if ready != (True,):
        raise KnowledgeStoreError("Install the private Console attachment index before using it.")
    connection.execute("SET search_path TO console_attachment_knowledge, public")


def install_source_attachment_schema(connection: psycopg.Connection[Any]) -> None:
    """Install the journal and private canonical Knowledge tables together."""
    vector = connection.execute("""
        SELECT 1 FROM pg_catalog.pg_extension extension
        JOIN pg_catalog.pg_namespace namespace ON namespace.oid = extension.extnamespace
        WHERE extension.extname = 'vector' AND namespace.nspname = 'public'
    """).fetchone()
    if not vector:
        raise KnowledgeStoreError("Install pgvector in the public schema before installing Console attachments.")
    connection.execute("CREATE SCHEMA IF NOT EXISTS console_attachment_knowledge")
    connection.execute("SET LOCAL search_path TO console_attachment_knowledge, public")
    original_row_factory = connection.row_factory
    connection.row_factory = dict_row
    try:
        PostgresKnowledgeRecordStore.from_connection(connection).ensure_schema()
    finally:
        connection.row_factory = original_row_factory
    connection.execute("CREATE SCHEMA IF NOT EXISTS console_app")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS console_app.source_attachments (
            attachment_id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            scope_id TEXT NOT NULL,
            title TEXT NOT NULL,
            content_sha256 TEXT NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
            original_bytes BYTEA NOT NULL CHECK (octet_length(original_bytes) BETWEEN 1 AND 33554432),
            lineage_id TEXT NOT NULL,
            replaces_attachment_id TEXT,
            status TEXT NOT NULL CHECK (status IN ('queued','indexing','indexed','failed')),
            source_id TEXT,
            generation_sha256 TEXT CHECK (generation_sha256 ~ '^[0-9a-f]{64}$'),
            is_current BOOLEAN NOT NULL DEFAULT FALSE,
            failure_code TEXT,
            failure_message TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (owner_id, scope_id, attachment_id),
            UNIQUE (source_id),
            FOREIGN KEY (owner_id, scope_id, replaces_attachment_id)
                REFERENCES console_app.source_attachments (owner_id, scope_id, attachment_id),
            CHECK ((status = 'indexed') = (source_id IS NOT NULL AND generation_sha256 IS NOT NULL)),
            CHECK ((status = 'failed') = (failure_code IS NOT NULL AND failure_message IS NOT NULL)),
            CHECK (NOT is_current OR status = 'indexed')
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS console_app.source_attachment_requests (
            owner_id TEXT NOT NULL,
            scope_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            title TEXT NOT NULL,
            replaces_attachment_id TEXT,
            attachment_id TEXT NOT NULL,
            PRIMARY KEY (owner_id, scope_id, request_id),
            FOREIGN KEY (owner_id, scope_id, attachment_id)
                REFERENCES console_app.source_attachments (owner_id, scope_id, attachment_id) ON DELETE CASCADE
        )
    """)
    # Earlier journals derived each original receipt ID from the scoped operation key.
    connection.execute("""
        INSERT INTO console_app.source_attachment_requests
            (owner_id, scope_id, request_id, title, replaces_attachment_id, attachment_id)
        SELECT owner_id, scope_id, attachment_id, title, replaces_attachment_id, attachment_id
        FROM console_app.source_attachments
        ON CONFLICT (owner_id, scope_id, request_id) DO NOTHING
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS source_attachments_current
        ON console_app.source_attachments (owner_id, scope_id, lineage_id)
        WHERE is_current
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS source_attachments_owner_history
        ON console_app.source_attachments (owner_id, scope_id, created_at DESC, attachment_id DESC)
    """)


def main() -> None:
    """Provision the journal and canonical knowledge tables in the selected local database."""
    settings = ConsoleApiSettings.from_environment()
    if settings.source_attachment_root is None:
        raise SystemExit("Configure TRADER_CONSOLE_SOURCE_ATTACHMENT_ROOT before installing attachments.")
    dsn = settings.database_url.get_secret_value()
    with psycopg.connect(dsn, connect_timeout=5) as connection:
        install_source_attachment_schema(connection)


if __name__ == "__main__":
    main()
