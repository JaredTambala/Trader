"""Explicit durable idempotency bindings for human protocol proposal requests."""

from argparse import ArgumentParser
import os
import psycopg

COLUMNS = {"scope_id": "text", "owner": "text", "idempotency_key": "text", "request_digest": "text", "proposal_id": "text", "payload": "jsonb"}
CATALOG_SQL = "SELECT column_name, udt_name FROM information_schema.columns WHERE table_schema = 'console_app' AND table_name = 'protocol_proposals'"
INSTALL_SQL = """
CREATE SCHEMA IF NOT EXISTS console_app;
CREATE TABLE IF NOT EXISTS console_app.protocol_proposals (
 scope_id TEXT NOT NULL, owner TEXT NOT NULL, idempotency_key TEXT NOT NULL,
 request_digest TEXT NOT NULL, proposal_id TEXT NOT NULL, payload JSONB NOT NULL,
 PRIMARY KEY (scope_id, owner, idempotency_key)
)
"""


class HumanProtocolProposalStorageUnavailable(RuntimeError):
    """The explicitly installed human proposal binding is missing or incompatible."""


def install_protocol_proposals_schema(connection: psycopg.Connection) -> None:
    """Install only the Console request ledger, without migrating Research artifacts."""
    connection.execute(INSTALL_SQL)
    if dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
        raise HumanProtocolProposalStorageUnavailable("Protocol proposal storage is incompatible")


def main(arguments: list[str] | None = None) -> None:
    """Install or inspect the proposal request ledger with an explicit Console DSN."""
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
            install_protocol_proposals_schema(connection)
        elif dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
            raise HumanProtocolProposalStorageUnavailable("Install human protocol proposal storage explicitly")
    print("Human protocol proposal storage is available.")


if __name__ == "__main__":
    main()
