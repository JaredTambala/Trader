"""Explicit installer for immutable Console ownership and brief digest bindings."""

from __future__ import annotations

from argparse import ArgumentParser
import os

import psycopg

COLUMNS = {
    "brief_id": "text", "revision": "int4", "scope_id": "text", "owner": "text",
    "artifact_id": "text", "payload_sha256": "text", "created_at": "timestamptz",
}
CATALOG_SQL = """
SELECT column_name, udt_name FROM information_schema.columns
WHERE table_schema = 'console_app' AND table_name = 'hypothesis_brief_revisions'
"""
INSTALL_SQL = """
CREATE TABLE IF NOT EXISTS console_app.hypothesis_brief_revisions (
    brief_id text NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    scope_id text NOT NULL,
    owner text NOT NULL,
    artifact_id text NOT NULL UNIQUE,
    payload_sha256 text NOT NULL CHECK (length(payload_sha256) = 64),
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (brief_id, revision)
)
"""


class HypothesisBriefStorageUnavailable(RuntimeError):
    """Canonical or Console brief storage must be explicitly installed."""


def install_hypothesis_briefs_schema(connection: psycopg.Connection) -> None:
    """Install only Console bindings; the Research owner installs canonical storage."""
    connection.execute("CREATE SCHEMA IF NOT EXISTS console_app")
    connection.execute(INSTALL_SQL)
    if dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
        raise HypothesisBriefStorageUnavailable("Hypothesis brief storage has an incompatible shape")


def main(arguments: list[str] | None = None) -> None:
    """Install or inspect bindings using the explicit Console database URL."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "status"))
    options = parser.parse_args(arguments)
    dsn = os.environ.get("TRADER_CONSOLE_DATABASE_URL")
    if not dsn:
        parser.error("Set TRADER_CONSOLE_DATABASE_URL explicitly")
    with psycopg.connect(dsn, connect_timeout=5) as connection:
        connection.execute("SET LOCAL statement_timeout = '10s'")
        if options.action == "install":
            install_hypothesis_briefs_schema(connection)
        elif dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
            raise HypothesisBriefStorageUnavailable("Hypothesis brief storage is missing or incompatible")
    print("Hypothesis brief bindings are available.")


if __name__ == "__main__":
    main()
