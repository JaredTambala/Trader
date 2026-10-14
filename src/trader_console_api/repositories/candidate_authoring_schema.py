"""Explicit storage installation for immutable human candidate comparisons."""

from argparse import ArgumentParser
import os

import psycopg

COLUMNS = {"comparison_id": "text", "scope_id": "text", "owner": "text", "payload_sha256": "text",
           "payload": "jsonb", "created_at": "timestamptz"}
CATALOG_SQL = "SELECT column_name, udt_name FROM information_schema.columns WHERE table_schema = 'console_app' AND table_name = 'candidate_comparisons'"
INSTALL_SQL = """
CREATE TABLE IF NOT EXISTS console_app.candidate_comparisons (
    comparison_id text PRIMARY KEY,
    scope_id text NOT NULL,
    owner text NOT NULL,
    payload_sha256 text NOT NULL CHECK (length(payload_sha256) = 64),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
)
"""


class CandidateAuthoringStorageUnavailable(RuntimeError):
    """The explicitly installed candidate comparison store is unavailable."""


def install_candidate_authoring_schema(connection: psycopg.Connection) -> None:
    """Install only the Console comparison binding; Research owns artifact schemas."""
    connection.execute("CREATE SCHEMA IF NOT EXISTS console_app")
    connection.execute(INSTALL_SQL)
    if dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
        raise CandidateAuthoringStorageUnavailable("Candidate comparison storage has an incompatible shape")


def main(arguments: list[str] | None = None) -> None:
    """Install or inspect the comparison binding through an explicit operator command."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "status"))
    options = parser.parse_args(arguments)
    dsn = os.environ.get("TRADER_CONSOLE_DATABASE_URL")
    if not dsn:
        parser.error("Set TRADER_CONSOLE_DATABASE_URL explicitly")
    with psycopg.connect(dsn, connect_timeout=5) as connection:
        if options.action == "status":
            connection.execute("SET TRANSACTION READ ONLY")
        connection.execute("SET LOCAL statement_timeout = '10s'")
        if options.action == "install":
            install_candidate_authoring_schema(connection)
        elif dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
            raise CandidateAuthoringStorageUnavailable("Install candidate comparison storage explicitly")
    print("Candidate comparison storage is available.")


if __name__ == "__main__":
    main()
