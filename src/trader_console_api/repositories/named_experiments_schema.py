"""Explicit installer for Console-owned editable named experiment metadata."""

from __future__ import annotations

from argparse import ArgumentParser
import os

import psycopg


COLUMNS = {
    "scope_id": "text", "experiment_id": "uuid", "owner": "text", "name": "text",
    "question": "text", "revision": "int4", "idempotency_key": "text",
    "creation_fingerprint": "text", "created_at": "timestamptz", "updated_at": "timestamptz",
}
CATALOG_SQL = """
SELECT column_name, udt_name FROM information_schema.columns
WHERE table_schema = 'console_app' AND table_name = 'named_experiments'
"""
INSTALL_SQL = """
CREATE TABLE IF NOT EXISTS console_app.named_experiments (
    scope_id text NOT NULL,
    experiment_id uuid NOT NULL,
    owner text NOT NULL CHECK (length(owner) BETWEEN 1 AND 200),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    question text CHECK (length(question) <= 2000),
    revision integer NOT NULL DEFAULT 1 CHECK (revision >= 1),
    idempotency_key text NOT NULL CHECK (length(idempotency_key) BETWEEN 1 AND 200),
    creation_fingerprint text NOT NULL CHECK (creation_fingerprint ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (scope_id, experiment_id),
    UNIQUE (scope_id, owner, idempotency_key)
)
"""

class NamedExperimentStorageUnavailable(RuntimeError):
    """Named experiment storage is absent or incompatible; install it explicitly."""


def install_named_experiment_schema(connection: psycopg.Connection) -> None:
    """Install only the additive named experiment table in the caller's transaction."""
    connection.execute("CREATE SCHEMA IF NOT EXISTS console_app")
    connection.execute(INSTALL_SQL)
    if dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
        raise NamedExperimentStorageUnavailable(
            "Named experiment storage has an incompatible column shape"
        )


def main(arguments: list[str] | None = None) -> None:
    """Install or inspect named experiment storage using only the explicit API DSN."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "status"))
    options = parser.parse_args(arguments)
    dsn = os.environ.get("TRADER_CONSOLE_DATABASE_URL")
    if not dsn:
        parser.error("Set TRADER_CONSOLE_DATABASE_URL explicitly")
    try:
        with psycopg.connect(dsn, connect_timeout=5) as connection:
            if options.action == "status":
                connection.execute("SET TRANSACTION READ ONLY")
            connection.execute("SET LOCAL statement_timeout = '10s'")
            connection.execute("SET LOCAL lock_timeout = '3s'")
            if options.action == "install":
                install_named_experiment_schema(connection)
            elif dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
                raise NamedExperimentStorageUnavailable(
                    "Named experiment storage is missing or incompatible"
                )
    except (psycopg.Error, NamedExperimentStorageUnavailable) as exc:
        parser.exit(
            1,
            f"Named experiment storage {options.action} failed ({type(exc).__name__}).\n",
        )
    print("Named experiment storage version 1 is available.")


if __name__ == "__main__":
    main()
