"""Durable researcher revision admission.

Subject: Revision source and representative evidence persistence.
Level: PostgreSQL and fresh-interpreter integration.
Collaborators: Real managed workers and PostgresResearchArtifactStore.
Guarantees: Failed and fixed revisions remain independently inspectable after restart.
Non-goals: Backtest restart or scientific E1 acceptance.
"""

import json
import subprocess
import sys
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.trader_research.experiments.test_python_authoring import submit


@pytest.mark.postgres
def test_revision_evidence_reopens(postgres_settings):
    """A fresh interpreter resolves admitted code and still rejects its failed parent."""
    schema = "authoring_" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        store = None
        try:
            dsn = make_conninfo(**postgres_settings, options=f"-c search_path={schema}")
            store = PostgresResearchArtifactStore(dsn=dsn)
            failed = submit(store, helper="threshold = 9")
            passed = submit(
                store,
                previous=failed.data["implementation_version"][
                    "implementation_version_id"
                ],
            )
            assert not failed.ok and passed.ok
            code = """import json, sys
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from trader_research.experiments.implementations import load_passed_implementation
request = json.load(sys.stdin)
store = PostgresResearchArtifactStore(dsn=request["dsn"], ensure_schema=False)
try:
    implementation, report = load_passed_implementation(store, request["passed"], expected_kind="strategy")
    assert implementation.metadata["previous_implementation_version_id"] == request["parent"]
    assert report["fixture"]["behavior_cases"][0]["actual"][0]["orders"][0]["qty"] == 4
    try:
        load_passed_implementation(store, request["failed"], expected_kind="strategy")
    except ValueError:
        pass
    else:
        raise AssertionError("failed revision became admissible")
    print("PASS: immutable failed/fixed revision evidence reopens")
finally:
    store.close()
"""
            request = {
                "dsn": dsn,
                "parent": failed.data["implementation_version"][
                    "implementation_version_id"
                ],
                "passed": passed.data["implementation_validation_report"][
                    "validation_id"
                ],
                "failed": failed.data["implementation_validation_report"][
                    "validation_id"
                ],
            }
            process = subprocess.run(
                [sys.executable, "-c", code],
                input=json.dumps(request),
                capture_output=True,
                text=True,
                timeout=60,
                check=True,
            )
            assert "PASS:" in process.stdout
        finally:
            if store is not None:
                store.close()
            connection.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema))
            )
