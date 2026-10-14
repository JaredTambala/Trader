"""Browser-authored hypothesis intent through real PostgreSQL and API recovery.

Subject: Human Console hypothesis creation, acceptance and immutable revision journey.
Level: Cross-package PostgreSQL/API/browser workflow.
Collaborators: Real create_app, Research services and storage, Next production build and Chromium;
explicit fixed test-human authentication, no seeded briefs or HTTP interception.
Guarantees: Question/falsifier authoring, actionable invalid intent, exact accepted handoffs,
immutable historical reopening and fresh API/browser recovery preserve canonical evidence.
Non-goals: Deployment IAM, candidate/session creation, strategy generation or experiment execution.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import httpx
import psycopg
import pytest

from trader.event_store.console_read_contract import install_console_read_contract
from trader.event_store.schema import POSTGRES_SCHEMA_STATEMENTS
from trader_console_api.repositories.hypothesis_briefs_schema import install_hypothesis_briefs_schema
from trader_research.infrastructure.postgres import RESEARCH_ARTIFACT_SCHEMA_STATEMENTS
from tests.cross_package.qualification.test_uj09_postgres_browser_campaign import _checkout_identity
from tests.cross_package.qualification.support.postgres_verification import (
    assert_verification_database, load_test_settings,
)
from tests.cross_package.workflows.console_stack import REPO_ROOT, free_port, server

pytestmark = pytest.mark.postgres


def _browser(environment: dict[str, str], phase: str) -> None:
    subprocess.run(["npm", "run", "test:e2e", "--", "tests/e2e/hypotheses.spec.ts"],
                   cwd=REPO_ROOT / "apps/trader-console", check=True, timeout=150,
                   env={**environment, "HYPOTHESIS_CONSOLE_PHASE": phase})


def _canonical_reopen(environment: dict[str, str]) -> list[dict]:
    process = subprocess.run([sys.executable, "-m", "tests.cross_package.workflows.hypothesis_process", "verify"],
                             cwd=REPO_ROOT, env=environment, check=True, capture_output=True, text=True, timeout=45)
    return json.loads(process.stdout)


@pytest.fixture
def hypothesis_postgres_settings():
    """Required campaigns fail on absent credentials instead of silently skipping."""
    if os.environ.get("HYPOTHESIS_CONSOLE_REQUIRED") != "1":
        pytest.skip("Set HYPOTHESIS_CONSOLE_REQUIRED=1 with guarded PG_TEST_* and installed Chromium")
    settings = load_test_settings()
    if settings is None:
        pytest.fail("Required human hypothesis campaign needs guarded PG_TEST_* settings")
    assert_verification_database(settings)
    return settings.connect_kwargs()


def test_human_brief_creation_acceptance_history_and_restart(hypothesis_postgres_settings, tmp_path):
    """A browser-created question remains the same inspectable accepted intent after revision and process restart."""
    postgres_settings = hypothesis_postgres_settings
    with psycopg.connect(**postgres_settings) as connection:
        for statement in POSTGRES_SCHEMA_STATEMENTS:
            connection.execute(statement)
        for statement in RESEARCH_ARTIFACT_SCHEMA_STATEMENTS:
            connection.execute(statement)
        install_console_read_contract(connection)
        install_hypothesis_briefs_schema(connection)
    api_port, web_port = free_port(), free_port()
    while web_port == api_port:
        web_port = free_port()
    api_origin, web_origin = f"http://127.0.0.1:{api_port}", f"http://127.0.0.1:{web_port}"
    receipt_path = tmp_path / "hypothesis-browser-receipt.json"
    scope = f"hypothesis-browser-{uuid4().hex}"
    environment = {
        **os.environ, "PYTHONPATH": str(REPO_ROOT / "src"),
        "HYPOTHESIS_CONSOLE_API_PORT": str(api_port), "HYPOTHESIS_CONSOLE_SCOPE": scope,
        "HYPOTHESIS_CONSOLE_RECEIPT": str(receipt_path), "HYPOTHESIS_CONSOLE_BROWSER": "1",
        "CONSOLE_TEST_WEB_ORIGIN": web_origin, "TRADER_CONSOLE_API_ORIGIN": api_origin,
        "NEXT_TELEMETRY_DISABLED": "1",
    }
    source_before = _checkout_identity()
    subprocess.run(["npm", "run", "build"], cwd=REPO_ROOT / "apps/trader-console",
                   env=environment, check=True, timeout=240)
    api_command = [sys.executable, "-m", "tests.cross_package.workflows.hypothesis_process", "api"]
    try:
        with server(["npm", "run", "start", "--", "--port", str(web_port)], f"{web_origin}/research",
                    cwd=REPO_ROOT / "apps/trader-console", environment=environment):
            with server(api_command, f"{api_origin}/health/ready", environment=environment):
                _browser(environment, "create")
                receipt = json.loads(receipt_path.read_text())
                brief_id = receipt["revisions"][0]["hypothesis_brief"]["brief_id"]
                with httpx.Client(base_url=api_origin, timeout=10) as client:
                    before = [client.get(f"/api/hypothesis-briefs/{brief_id}", params={"revision": index}).json()
                              for index in (1, 2, 3)]
                canonical_before = _canonical_reopen(environment)
                with psycopg.connect(**postgres_settings) as connection:
                    assert connection.execute(
                        "SELECT count(*) FROM console_app.hypothesis_brief_revisions WHERE scope_id=%s", [scope],
                    ).fetchone()[0] == 3
            with server(api_command, f"{api_origin}/health/ready", environment=environment):
                with httpx.Client(base_url=api_origin, timeout=10) as client:
                    after = [client.get(f"/api/hypothesis-briefs/{brief_id}", params={"revision": index}).json()
                             for index in (1, 2, 3)]
                assert after == before
                _browser(environment, "reopen")
                assert _canonical_reopen(environment) == canonical_before
        source_after = _checkout_identity()
        report = {
            "workflow": "human-hypothesis-create-accept-revise-reopen",
            "checkout_before": source_before, "checkout_after": source_after,
            "source_unchanged_during_run": source_before["source_tree_sha256"] == source_after["source_tree_sha256"],
            "browser_receipt": receipt, "canonical_revisions": canonical_before,
            "api_restart_exact_revisions": True, "fresh_process_handoff_resolution": True,
            "browser_phases": ["create", "reopen"], "seeded_briefs": False,
            "limitations": ["Fixed loopback human authentication, not deployed IAM",
                            "No candidate/session handoff execution or experiment execution"],
        }
        output = Path(os.environ.get("HYPOTHESIS_CONSOLE_EVIDENCE_PATH", str(tmp_path / "hypothesis-verifier.json")))
        output.write_text(json.dumps(report, sort_keys=True), encoding="utf-8")
    finally:
        with psycopg.connect(**postgres_settings) as connection:
            connection.execute(
                "DELETE FROM research_artifacts WHERE artifact_type='hypothesis_card' AND artifact_id IN "
                "(SELECT artifact_id FROM console_app.hypothesis_brief_revisions WHERE scope_id=%s)", [scope],
            )
            connection.execute("DELETE FROM console_app.hypothesis_brief_revisions WHERE scope_id=%s", [scope])
