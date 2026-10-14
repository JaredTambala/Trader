"""Explicit installation of the Console protocol decision ledger."""

from argparse import ArgumentParser
import os

import psycopg

COLUMNS = {
    "scope_id": "text", "proposal_id": "text", "decision_id": "uuid",
    "idempotency_key": "text", "request_digest": "text", "payload": "jsonb",
}
CATALOG_SQL = """
SELECT column_name, udt_name FROM information_schema.columns
WHERE table_schema = 'console_app' AND table_name = 'protocol_decisions'
"""
INSTALL_SQL = """
CREATE SCHEMA IF NOT EXISTS console_app;
CREATE TABLE IF NOT EXISTS console_app.protocol_decisions (
 scope_id TEXT NOT NULL, proposal_id TEXT NOT NULL, decision_id UUID NOT NULL,
 idempotency_key TEXT NOT NULL, request_digest TEXT NOT NULL,
 payload JSONB NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
 PRIMARY KEY (scope_id, proposal_id), UNIQUE (scope_id, idempotency_key),
 UNIQUE (decision_id)
);
"""


class ProtocolReviewStorageUnavailable(RuntimeError):
    """Required explicit protocol decision storage is absent or incompatible."""


def install_protocol_review_schema(connection: psycopg.Connection) -> None:
    """Install only the additive Console ledger; never migrate Research storage."""
    connection.execute(INSTALL_SQL)
    if dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
        raise ProtocolReviewStorageUnavailable("Protocol decision storage has an incompatible shape")


def main(arguments: list[str] | None = None) -> None:
    """Install or inspect the ledger using the explicit Console database URL."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "status"))
    options = parser.parse_args(arguments)
    dsn = os.environ.get("TRADER_CONSOLE_DATABASE_URL")
    if not dsn:
        parser.error("Set TRADER_CONSOLE_DATABASE_URL explicitly")
    with psycopg.connect(dsn, connect_timeout=5) as connection:
        connection.execute("SET LOCAL statement_timeout = '10s'")
        connection.execute("SET LOCAL lock_timeout = '3s'")
        if options.action == "install":
            install_protocol_review_schema(connection)
        elif dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
            raise ProtocolReviewStorageUnavailable("Install protocol decision storage explicitly")
    print("Protocol decision storage version 1 is available.")


if __name__ == "__main__":
    main()
