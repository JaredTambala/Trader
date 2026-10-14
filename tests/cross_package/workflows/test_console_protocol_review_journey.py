"""Human protocol approval through the real browser, API and canonical PostgreSQL.

Subject: Prospective plan inspection, owner decisions and retained receipt recovery.
Level: Cross-package browser/API/PostgreSQL workflow.
Collaborators: Actual Console app, production Next build, Chromium and Research stores;
one seeded canonical proposal and fixed loopback human authentication.
Guarantees: Browser approval preserves exact displayed pins and survives API/browser restart.
Non-goals: Human candidate/proposal authoring, deployed IAM, model qualification or execution.
"""

import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlparse

import psycopg
import pytest

from trader.event_store.console_read_contract import install_console_read_contract
from trader.event_store.schema import POSTGRES_SCHEMA_STATEMENTS
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.cross_package.qualification.support.postgres_verification import assert_verification_database, load_test_settings
from tests.cross_package.workflows.console_stack import REPO_ROOT, free_port, server
from tests.trader_console_api.repositories.test_protocol_reviews_postgres import _prepare

pytestmark = pytest.mark.postgres


def test_human_protocol_approval_and_fresh_process_reopen(tmp_path):
    """The browser approves only displayed prospective pins and reopens the same durable receipt."""
    if os.environ.get("PROTOCOL_CONSOLE_REQUIRED") != "1":
        pytest.skip("Set PROTOCOL_CONSOLE_REQUIRED=1 with guarded PG_TEST_* and Chromium")
    profile = load_test_settings()
    assert profile is not None, "Required protocol browser campaign needs guarded PG_TEST_*"
    assert_verification_database(profile)
    postgres_settings = profile.connect_kwargs()
    with psycopg.connect(**postgres_settings) as connection:
        for statement in POSTGRES_SCHEMA_STATEMENTS:
            connection.execute(statement)
        install_console_read_contract(connection)
    store = PostgresResearchArtifactStore(**postgres_settings)
    try:
        proposal_id, _ = _prepare(store, postgres_settings)
    finally:
        store.close()
    api_port, web_port = free_port(), free_port()
    reuse = os.environ.get("PROTOCOL_CONSOLE_REUSE_BUILD") == "1"
    if reuse:
        manifest = json.loads((REPO_ROOT / "apps/trader-console/.next/routes-manifest.json").read_text())
        rewrites = manifest["rewrites"]
        entries = rewrites if isinstance(rewrites, list) else [item for group in rewrites.values() for item in group]
        destination = next(item["destination"] for item in entries if item["source"] == "/api/protocol-proposals/:proposal_id")
        api_port = urlparse(destination).port
        assert api_port is not None
    api_origin, web_origin = f"http://127.0.0.1:{api_port}", f"http://127.0.0.1:{web_port}"
    receipt_path = tmp_path / "protocol-browser-receipt.json"
    environment = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src"),
        "PROTOCOL_CONSOLE_API_PORT": str(api_port), "PROTOCOL_CONSOLE_BROWSER": "1",
        "PROTOCOL_CONSOLE_PROPOSAL_ID": proposal_id, "PROTOCOL_CONSOLE_RECEIPT": str(receipt_path),
        "CONSOLE_TEST_WEB_ORIGIN": web_origin, "TRADER_CONSOLE_API_ORIGIN": api_origin, "NEXT_TELEMETRY_DISABLED": "1"}
    if not reuse:
        subprocess.run(["npm", "run", "build"], cwd=REPO_ROOT / "apps/trader-console", env=environment, check=True, timeout=240)
    api_command = [sys.executable, "-m", "tests.cross_package.workflows.protocol_review_process"]
    def browser(phase):
        subprocess.run(["npm", "run", "test:e2e", "--", "tests/e2e/protocol-review.spec.ts"],
            cwd=REPO_ROOT / "apps/trader-console", env={**environment, "PROTOCOL_CONSOLE_PHASE": phase}, check=True, timeout=150)
    with server(["npm", "run", "start", "--", "--port", str(web_port)], f"{web_origin}/research/protocols/{proposal_id}",
                cwd=REPO_ROOT / "apps/trader-console", environment=environment):
        with server(api_command, f"{api_origin}/health/ready", environment=environment):
            browser("approve")
        with server(api_command, f"{api_origin}/health/ready", environment=environment):
            browser("reopen")
    receipt = json.loads(receipt_path.read_text())
    store = PostgresResearchArtifactStore(**postgres_settings, ensure_schema=False)
    try:
        protocol = store.load_artifact("experiment_protocol", receipt["protocol_id"])
        assert protocol["status"] == "approved"
        assert all(item["decided_by"] == "operator:jared" for item in protocol["approvals"])
        assert not store.list_artifacts(artifact_type="experiment_job_request")
    finally:
        store.close()
    report = {"workflow": "human-prospective-protocol-approve-reopen", "receipt": receipt,
        "actual_api_browser_and_postgres": True, "fresh_api_and_browser_reopen": True,
        "seeded_proposal": True, "execution_started": False,
        "limitations": ["One seeded canonical proposal; no complete authoring journey", "Fixed loopback human authentication"]}
    output = Path(os.environ.get("PROTOCOL_CONSOLE_EVIDENCE_PATH", str(tmp_path / "protocol-verifier.json")))
    output.write_text(json.dumps(report, sort_keys=True), encoding="utf-8")
