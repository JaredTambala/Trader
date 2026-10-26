"""Explicit durable qualification command storage, separate from immutable receipts."""

import psycopg

from .data_qualifications_schema import DataQualificationStorageUnavailable

COLUMNS = {
    "scope_id": "text", "owner": "text", "qualification_id": "uuid", "idempotency_key": "text",
    "request_digest": "text", "request": "jsonb", "status": "text", "phase": "text", "attempt": "int4",
    "worker_id": "text", "lease_expires_at": "timestamptz", "created_at": "timestamptz",
    "started_at": "timestamptz", "heartbeat_at": "timestamptz", "finished_at": "timestamptz",
    "processed_items": "int8", "total_items": "int8", "error": "jsonb", "result": "jsonb",
}
CATALOG_SQL = """SELECT column_name,udt_name FROM information_schema.columns
WHERE table_schema='console_app' AND table_name='data_qualification_jobs'"""
INSTALL_SQL = """CREATE TABLE IF NOT EXISTS console_app.data_qualification_jobs (
    scope_id text NOT NULL, owner text NOT NULL, qualification_id uuid NOT NULL,
    idempotency_key text NOT NULL, request_digest text NOT NULL, request jsonb NOT NULL,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','completed','failed')),
    phase text NOT NULL DEFAULT 'queued', attempt integer NOT NULL DEFAULT 0,
    worker_id text, lease_expires_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(), started_at timestamptz,
    heartbeat_at timestamptz, finished_at timestamptz,
    processed_items bigint, total_items bigint, error jsonb, result jsonb,
    PRIMARY KEY(scope_id,owner,qualification_id), UNIQUE(scope_id,owner,idempotency_key)
)"""


def install_data_qualification_jobs_schema(connection: psycopg.Connection) -> None:
    """Install commands explicitly without modifying retained receipts or source bars."""
    connection.execute("CREATE SCHEMA IF NOT EXISTS console_app")
    connection.execute(INSTALL_SQL)
    if dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
        raise DataQualificationStorageUnavailable("Qualification command storage has incompatible columns")
