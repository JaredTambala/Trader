"""Explicit installation of owner-bound existing-data qualification receipts."""

from argparse import ArgumentParser
import os

import psycopg

COLUMNS = {
    "scope_id": "text", "owner": "text", "qualification_id": "uuid",
    "idempotency_key": "text", "request_digest": "text", "payload": "jsonb",
}
CATALOG_SQL = """SELECT column_name,udt_name FROM information_schema.columns
WHERE table_schema='console_app' AND table_name='data_qualifications'"""
INSTALL_SQL = """CREATE TABLE IF NOT EXISTS console_app.data_qualifications (
    scope_id text NOT NULL,
    owner text NOT NULL,
    qualification_id uuid NOT NULL,
    idempotency_key text NOT NULL,
    request_digest text NOT NULL,
    payload jsonb NOT NULL,
    PRIMARY KEY (scope_id, owner, qualification_id),
    UNIQUE (scope_id, owner, idempotency_key)
)"""


class DataQualificationStorageUnavailable(RuntimeError):
    """Required qualification storage or configured evidence is unavailable."""


def install_data_qualification_schema(connection: psycopg.Connection) -> None:
    """Install receipt storage explicitly; preserve existing receipts and source bars."""
    connection.execute("CREATE SCHEMA IF NOT EXISTS console_app")
    connection.execute(INSTALL_SQL)
    if dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
        raise DataQualificationStorageUnavailable("Qualification storage has incompatible columns")


def main(arguments: list[str] | None = None) -> None:
    """Install or inspect receipt storage using the explicit Console DSN."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "status"))
    options = parser.parse_args(arguments)
    dsn = os.environ.get("TRADER_CONSOLE_DATABASE_URL")
    if not dsn:
        parser.error("Set TRADER_CONSOLE_DATABASE_URL explicitly")
    with psycopg.connect(dsn, connect_timeout=5) as connection:
        connection.execute("SET LOCAL statement_timeout='10s'")
        connection.execute("SET LOCAL lock_timeout='3s'")
        if options.action == "install":
            install_data_qualification_schema(connection)
        elif dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
            raise DataQualificationStorageUnavailable("Install qualification storage explicitly")
    print("Console data qualification storage is available.")


if __name__ == "__main__":
    main()
