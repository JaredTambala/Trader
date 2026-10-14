"""Explicit installer for scope-owned links to canonical ResearchJob execution."""

from argparse import ArgumentParser
import os

import psycopg

COLUMNS = {"scope_id": "text", "owner": "text", "candidate_id": "text", "candidate_sha256": "text",
           "proposal_id": "text", "job_id": "text", "request_digest": "text"}
CATALOG_SQL = """SELECT column_name, udt_name FROM information_schema.columns
WHERE table_schema='console_app' AND table_name='candidate_executions'"""
INSTALL_SQL = """CREATE TABLE IF NOT EXISTS console_app.candidate_executions (
    scope_id text NOT NULL, owner text NOT NULL, candidate_id text NOT NULL,
    candidate_sha256 text NOT NULL, proposal_id text NOT NULL,
    job_id text NOT NULL UNIQUE, request_digest text NOT NULL,
    PRIMARY KEY(scope_id, candidate_id, proposal_id)
)"""


class CandidateExecutionStorageUnavailable(RuntimeError):
    """Explicit candidate execution storage or trusted worker pins are unavailable."""


def install_candidate_executions_schema(connection: psycopg.Connection) -> None:
    """Install immutable Console links; Research owns request and job tables."""
    connection.execute("CREATE SCHEMA IF NOT EXISTS console_app")
    connection.execute(INSTALL_SQL)
    if dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
        raise CandidateExecutionStorageUnavailable("Candidate execution storage is incompatible")


def main(arguments: list[str] | None = None) -> None:
    """Install or inspect explicitly using the configured Console DSN."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "status"))
    options = parser.parse_args(arguments)
    dsn = os.environ.get("TRADER_CONSOLE_DATABASE_URL")
    if not dsn:
        parser.error("Set TRADER_CONSOLE_DATABASE_URL explicitly")
    with psycopg.connect(dsn) as connection:
        if options.action == "install":
            install_candidate_executions_schema(connection)
        elif dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
            raise CandidateExecutionStorageUnavailable("Candidate execution storage is unavailable")
    print("Candidate execution storage is available.")


if __name__ == "__main__":
    main()
