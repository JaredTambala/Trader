"""Explicit installer for ordinary owner-bound execution observations."""

from __future__ import annotations

from argparse import ArgumentParser
import os

import psycopg


COLUMNS = {
    "scope_id": "text", "observation_id": "uuid", "experiment_id": "uuid",
    "execution_id": "uuid", "run_id": "text", "owner": "text", "observation": "text",
    "next_action": "text", "idempotency_key": "text", "fingerprint": "text", "created_at": "timestamptz",
}
CATALOG_SQL = """
SELECT column_name, udt_name FROM information_schema.columns
WHERE table_schema = 'console_app' AND table_name = 'run_observations'
"""
INSTALL_SQL = """
CREATE TABLE IF NOT EXISTS console_app.run_observations (
    scope_id text NOT NULL,
    observation_id uuid NOT NULL,
    experiment_id uuid NOT NULL,
    execution_id uuid NOT NULL,
    run_id text,
    owner text NOT NULL CHECK (length(owner) BETWEEN 1 AND 200),
    observation text NOT NULL CHECK (length(observation) BETWEEN 1 AND 5000),
    next_action text CHECK (length(next_action) <= 2000),
    idempotency_key text NOT NULL CHECK (length(idempotency_key) BETWEEN 1 AND 200),
    fingerprint text NOT NULL CHECK (fingerprint ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (scope_id, observation_id),
    FOREIGN KEY (scope_id, experiment_id) REFERENCES console_app.named_experiments(scope_id, experiment_id),
    FOREIGN KEY (scope_id, execution_id) REFERENCES console_app.backtest_executions(scope_id, execution_id),
    UNIQUE (scope_id, owner, execution_id, idempotency_key)
)
"""

class RunObservationStorageUnavailable(RuntimeError):
    """Run observation storage is absent or incompatible; install it explicitly."""


def install_run_observation_schema(connection: psycopg.Connection) -> None:
    """Install the additive observation table after named experiment and execution storage."""
    connection.execute("CREATE SCHEMA IF NOT EXISTS console_app")
    connection.execute(INSTALL_SQL)
    if dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
        raise RunObservationStorageUnavailable(
            "Run observation storage has an incompatible column shape"
        )


def main(arguments: list[str] | None = None) -> None:
    """Install or inspect run observation storage using only the explicit API DSN."""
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
                install_run_observation_schema(connection)
            elif dict(connection.execute(CATALOG_SQL).fetchall()) != COLUMNS:
                raise RunObservationStorageUnavailable(
                    "Run observation storage is missing or incompatible"
                )
    except (psycopg.Error, RunObservationStorageUnavailable) as exc:
        parser.exit(
            1,
            f"Run observation storage {options.action} failed ({type(exc).__name__}).\n",
        )
    print("Run observation storage version 1 is available.")


if __name__ == "__main__":
    main()
