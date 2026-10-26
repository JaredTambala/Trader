"""Explicit installation of owner-bound maintained implementation command receipts."""

from argparse import ArgumentParser
import os

import psycopg

COLUMNS = {"scope_id": "text", "owner": "text", "admission_id": "uuid", "idempotency_key": "text",
           "request_digest": "text", "payload": "jsonb"}
CATALOG_SQL = """SELECT column_name,udt_name FROM information_schema.columns
WHERE table_schema='console_app' AND table_name='implementation_admissions'"""
INSTALL_SQL = """CREATE TABLE IF NOT EXISTS console_app.implementation_admissions (
    scope_id text NOT NULL, owner text NOT NULL, admission_id uuid NOT NULL,
    idempotency_key text NOT NULL, request_digest text NOT NULL, payload jsonb NOT NULL,
    PRIMARY KEY (scope_id, owner, admission_id), UNIQUE (scope_id, owner, idempotency_key)
)"""


class ImplementationAdmissionStorageUnavailable(RuntimeError):
    """Receipt storage is missing or incompatible; no admission was retained."""


def install_implementation_admission_schema(connection: psycopg.Connection) -> None:
    """Install command storage explicitly without changing canonical research evidence."""
    connection.execute("CREATE SCHEMA IF NOT EXISTS console_app")
    connection.execute(INSTALL_SQL)
    if dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
        raise ImplementationAdmissionStorageUnavailable("Implementation admission storage has incompatible columns")


def main(arguments: list[str] | None = None) -> None:
    """Install or inspect receipt storage using the explicit Console database URL."""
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
            install_implementation_admission_schema(connection)
        elif dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
            raise ImplementationAdmissionStorageUnavailable("Install implementation admission storage explicitly")
    print("Console implementation admission storage is available.")


if __name__ == "__main__":
    main()
