"""Persisted specialist evidence through the real Console and process recovery.

Subject: Canonical Data/Strategy evidence and branch receipt read projection.
Level: Cross-package PostgreSQL/API/browser qualification.
Collaborators: Real artifact producers, persistence, API, Next.js and Chromium;
deterministic public branch receipts and process-owned test authentication.
Guarantees: Exact ownership, provenance, hashes and branch/attempt identity survive
reopening; missing, stale and altered records cannot become available evidence.
Non-goals: Live model execution, concurrent model scheduling, scientific judgment,
deployment authentication, or strategy construction-path behavioral qualification.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Iterator
from uuid import uuid4

import httpx
import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
import pytest

from tests.cross_package.qualification.support.uj08_campaign import REPO_ROOT
from tests.cross_package.qualification.test_uj09_postgres_browser_campaign import (
    _checkout_identity,
)
from tests.cross_package.qualification.support.specialist_console_process import (
    SESSION_ID,
    CASES,
)
from tests.cross_package.workflows.console_stack import free_port, server


@contextmanager
def _database() -> Iterator[str]:
    """Create and remove one unique database from an explicit disposable profile."""
    keys = {
        key: os.environ.get(f"SPECIALIST_CONSOLE_PG_{env}", "")
        for key, env in (
            ("host", "HOST"),
            ("port", "PORT"),
            ("dbname", "DB"),
            ("user", "USER"),
            ("password", "PASSWORD"),
        )
    }
    if not all(keys.values()):
        if os.environ.get("SPECIALIST_CONSOLE_REQUIRED") == "1":
            pytest.fail(
                "SPECIALIST_CONSOLE_REQUIRED needs every SPECIALIST_CONSOLE_PG_* setting"
            )
        pytest.skip(
            "Disposable specialist Console PostgreSQL profile is not configured"
        )
    if not keys["dbname"].endswith("_test"):
        raise pytest.UsageError(
            "Specialist Console admin profile must name a disposable _test database"
        )
    database = f"trader_uj07_{uuid4().hex}_test"
    with psycopg.connect(**keys, autocommit=True) as admin:
        admin.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(
                sql.Identifier(database)
            )
        )
    try:
        yield psycopg.conninfo.make_conninfo(**{**keys, "dbname": database})
    finally:
        with psycopg.connect(**keys, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(
                    sql.Identifier(database)
                )
            )


def _process(environment: dict[str, str], action: str) -> dict[str, Any]:
    """Run an independent producer or verifier against the same persisted database."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tests.cross_package.qualification.support.specialist_console_process",
            action,
        ],
        cwd=REPO_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return json.loads(result.stdout)


def _browser(environment: dict[str, str], phase: str) -> None:
    """Run genuine Chromium fetches without route interception or response fixtures."""
    subprocess.run(
        ["npm", "run", "test:e2e", "--", "tests/e2e/specialist-evidence.spec.ts"],
        cwd=REPO_ROOT / "apps/trader-console",
        env={**environment, "SPECIALIST_CONSOLE_PHASE": phase},
        check=True,
        timeout=120,
    )


def _projection(client: httpx.Client) -> dict[str, Any]:
    """Require the persisted session response to remain usable and explicit."""
    response = client.get(f"/api/agent-sessions/{SESSION_ID}")
    assert response.status_code == 200, response.text
    return response.json()


def _tamper_checks(dsn: str, client: httpx.Client, artifact_id: str) -> list[str]:
    """Alter one stored lineage fact at a time and require fail-closed projection."""
    checked = []
    with psycopg.connect(dsn, autocommit=True) as connection:
        for column, changed, expected in (
            ("domain_owner", "wrong owner", "incompatible"),
            ("producer_tool", "wrong producer", "incompatible"),
            ("requested_by", "wrong requester", "incompatible"),
            ("actor", "wrong actor", "incompatible"),
            ("source_hash", "0" * 64, "stale"),
            ("artifact_type", "unrelated_type", "missing"),
            ("artifact_id", "missing-artifact", "missing"),
        ):
            original = connection.execute(
                sql.SQL(
                    "SELECT {} FROM research_artifacts WHERE artifact_type='dataset_manifest' AND artifact_id=%s"
                ).format(sql.Identifier(column)),
                [artifact_id],
            ).fetchone()[0]
            connection.execute(
                sql.SQL(
                    "UPDATE research_artifacts SET {}=%s WHERE artifact_type='dataset_manifest' AND artifact_id=%s"
                ).format(sql.Identifier(column)),
                [changed, artifact_id],
            )
            try:
                refs = _projection(client)["evidence_refs"]
                assert (
                    next(ref for ref in refs if ref["artifact_id"] == artifact_id)[
                        "status"
                    ]
                    == expected
                )
            finally:
                connection.execute(
                    sql.SQL("UPDATE research_artifacts SET {}=%s WHERE {}=%s").format(
                        sql.Identifier(column), sql.Identifier(column)
                    ),
                    [original, changed],
                )
            checked.append(column)
        payload = connection.execute(
            "SELECT payload FROM research_artifacts WHERE artifact_type='dataset_manifest' AND artifact_id=%s",
            [artifact_id],
        ).fetchone()[0]
        connection.execute(
            "UPDATE research_artifacts SET payload=%s WHERE artifact_type='dataset_manifest' AND artifact_id=%s",
            [Jsonb({**payload, "tampered": True}), artifact_id],
        )
        try:
            assert (
                next(
                    ref
                    for ref in _projection(client)["evidence_refs"]
                    if ref["artifact_id"] == artifact_id
                )["status"]
                == "stale"
            )
        finally:
            connection.execute(
                "UPDATE research_artifacts SET payload=%s WHERE artifact_type='dataset_manifest' AND artifact_id=%s",
                [Jsonb(payload), artifact_id],
            )
        checked.append("payload_hash")
        for field in ("branch_id", "attempt_id", "actor"):
            connection.execute(
                "UPDATE research_agent_decision_receipts SET payload=jsonb_set(payload,%s,%s) WHERE branch_id='data-ready'",
                [[field], Jsonb("wrong-identity")],
            )
            try:
                assert (
                    client.get(f"/api/agent-sessions/{SESSION_ID}").status_code == 503
                )
            finally:
                connection.execute(
                    "UPDATE research_agent_decision_receipts SET payload=(SELECT payload FROM research_artifacts WHERE artifact_type='agent_decision_receipt' AND artifact_id=research_agent_decision_receipts.receipt_id) WHERE branch_id='data-ready'"
                )
            checked.append(f"receipt_{field}")
    return checked


@pytest.mark.postgres
def test_persisted_specialist_evidence_browser_and_restart(tmp_path: Path) -> None:
    """Canonical specialist identities and mixed outcomes survive actual API/browser restart."""
    app = REPO_ROOT / "apps/trader-console"
    api_port, web_port = free_port(), free_port()
    api_origin, web_origin = (
        f"http://127.0.0.1:{api_port}",
        f"http://127.0.0.1:{web_port}",
    )
    web_env = {
        **os.environ,
        "TRADER_CONSOLE_API_ORIGIN": api_origin,
        "CONSOLE_TEST_WEB_ORIGIN": web_origin,
        "CONSOLE_TEST_STACK": "1",
        "SPECIALIST_CONSOLE_BROWSER": "1",
    }
    subprocess.run(
        ["npm", "run", "build"], cwd=app, env=web_env, check=True, timeout=240
    )
    checkout = _checkout_identity()
    with _database() as dsn:
        env = {
            **web_env,
            "SPECIALIST_CONSOLE_DSN": dsn,
            "SPECIALIST_CONSOLE_API_PORT": str(api_port),
            "PYTHONPATH": f"{REPO_ROOT / 'src'}{os.pathsep}{REPO_ROOT}",
        }
        seeded = _process(env, "seed")
        before = _process(env, "verify")
        command = [
            sys.executable,
            "-m",
            "tests.cross_package.qualification.support.specialist_console_process",
            "api",
        ]
        web_command = [
            "node",
            "node_modules/next/dist/bin/next",
            "start",
            "--hostname",
            "127.0.0.1",
            "--port",
            str(web_port),
        ]
        with server(web_command, web_origin, environment=web_env, cwd=app):
            with server(command, f"{api_origin}/health/ready", environment=env):
                with httpx.Client(base_url=api_origin, timeout=30) as client:
                    original = _projection(client)
                    expected = [
                        "complete" if item[2] == "ready" else item[2] for item in CASES
                    ]
                    actual = {
                        item["branch_id"]: item for item in original["delegations"]
                    }
                    for case, status in zip(CASES, expected, strict=True):
                        branch = actual[case[0]]
                        assert branch["specialist_status"] == status
                        assert branch["handoff"]["construction_mode"] == case[3]
                        assert branch["attempt_id"] == f"attempt-{case[0]}-1"
                    assert all(
                        ref["status"] == "available"
                        for ref in original["evidence_refs"]
                    )
                    _browser(web_env, "available")
                    assertions = _tamper_checks(dsn, client, seeded["data"])
                    with psycopg.connect(dsn) as connection:
                        connection.execute(
                            "UPDATE research_artifacts SET status='stale' WHERE artifact_type='dataset_manifest' AND artifact_id=%s",
                            [seeded["data"]],
                        )
                    _browser(web_env, "stale")
                    with psycopg.connect(dsn) as connection:
                        connection.execute(
                            "UPDATE research_artifacts SET status='captured' WHERE artifact_type='dataset_manifest' AND artifact_id=%s",
                            [seeded["data"]],
                        )
                    for column, changed, phase in (
                        ("artifact_id", "missing-browser-artifact", "missing"),
                        ("domain_owner", "wrong browser owner", "incompatible"),
                    ):
                        with psycopg.connect(dsn) as connection:
                            original_value = connection.execute(
                                sql.SQL(
                                    "SELECT {} FROM research_artifacts WHERE artifact_type='dataset_manifest' AND artifact_id=%s"
                                ).format(sql.Identifier(column)),
                                [seeded["data"]],
                            ).fetchone()[0]
                            connection.execute(
                                sql.SQL(
                                    "UPDATE research_artifacts SET {}=%s WHERE artifact_type='dataset_manifest' AND artifact_id=%s"
                                ).format(sql.Identifier(column)),
                                [changed, seeded["data"]],
                            )
                        try:
                            _browser(web_env, phase)
                        finally:
                            with psycopg.connect(dsn) as connection:
                                connection.execute(
                                    sql.SQL(
                                        "UPDATE research_artifacts SET {}=%s WHERE {}=%s"
                                    ).format(
                                        sql.Identifier(column), sql.Identifier(column)
                                    ),
                                    [original_value, changed],
                                )
            assert _process(env, "verify") == before
            with server(command, f"{api_origin}/health/ready", environment=env):
                with httpx.Client(base_url=api_origin, timeout=30) as client:
                    assert _projection(client) == original
                _browser(web_env, "reopen")
        assert (
            _checkout_identity()["source_tree_sha256"] == checkout["source_tree_sha256"]
        )
        report = {
            "fixture_id": "persisted-specialist-console-v1",
            "checkout": checkout,
            "producer_mode": "deterministic canonical producers and public receipt fixtures; no model execution",
            "cases": CASES,
            "tamper_assertions": assertions,
            "browser": ["available", "stale", "missing", "incompatible", "reopen"],
            "fresh_process_canonical_recovery": True,
            "api_restart_exact_projection": True,
            "limitations": [
                "No model, construction-path behavior or deployment-authentication qualification"
            ],
        }
        evidence_path = Path(
            os.environ.get(
                "SPECIALIST_CONSOLE_EVIDENCE_PATH",
                str(tmp_path / "specialist-console-verifier.json"),
            )
        )
        evidence_path.write_text(json.dumps(report, sort_keys=True), encoding="utf-8")
