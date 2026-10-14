"""Browser-authored manual research through real execution and persisted decision.

Subject: Manual accepted question → reviewed candidate → proposal → approval → run → decision.
Level: Cross-package browser/API/worker/PostgreSQL qualification.
Collaborators: Real Chromium, production Next build, API, canonical admission/Data
producers, maintained strategy/risk implementations, core runner and persistence.
Guarantees: No seeded human intent or proposals, exact durable lineage, explicit
negative compatibility/scope/replay cases and fresh-process/browser reopening.
Non-goals: Model-backed research, deployment IAM, profitability or the full failure matrix.
"""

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
from trader_console_api.repositories.candidate_authoring_schema import install_candidate_authoring_schema
from trader_console_api.repositories.candidate_executions_schema import install_candidate_executions_schema
from trader_console_api.repositories.hypothesis_briefs_schema import install_hypothesis_briefs_schema
from trader_console_api.repositories.protocol_proposals_schema import install_protocol_proposals_schema
from trader_console_api.repositories.protocol_reviews_schema import install_protocol_review_schema
from trader_console_api.repositories.saved_data_scopes_schema import install_saved_data_scope_schema
from tests.cross_package.qualification.support.postgres_verification import assert_verification_database, load_test_settings
from tests.cross_package.qualification.test_uj09_postgres_browser_campaign import _checkout_identity
from tests.cross_package.workflows.console_stack import REPO_ROOT, free_port, server
from tests.cross_package.workflows.manual_research_inputs import seed_ingredients

pytestmark = pytest.mark.postgres
PROCESS = "tests.cross_package.workflows.manual_research_process"


def _browser(environment: dict[str, str], phase: str) -> None:
    subprocess.run(["npm", "run", "test:e2e", "--", "tests/e2e/manual-research.spec.ts"],
                   cwd=REPO_ROOT / "apps/trader-console", check=True, timeout=180,
                   env={**environment, "MANUAL_CONSOLE_PHASE": phase})


def _process(environment: dict[str, str], action: str) -> dict | list:
    result = subprocess.run([sys.executable, "-m", PROCESS, action], cwd=REPO_ROOT,
                            env=environment, check=False, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, f"{action} failed: {result.stderr}"
    return json.loads(result.stdout)


@pytest.fixture
def manual_postgres_settings():
    """Fail required qualification when guarded PostgreSQL is missing."""
    if os.environ.get("MANUAL_CONSOLE_REQUIRED") != "1":
        pytest.skip("Set MANUAL_CONSOLE_REQUIRED=1 with guarded PG_TEST_* and installed Chromium")
    settings = load_test_settings()
    if settings is None:
        pytest.fail("Required manual journey needs guarded PG_TEST_* settings")
    assert_verification_database(settings)
    return settings


def test_manual_question_to_actual_execution_decision_and_restart(manual_postgres_settings, tmp_path):
    """A human creates and executes exact research inputs, retains limits and recovers the same chain."""
    postgres = manual_postgres_settings
    ingredients = seed_ingredients(postgres.conninfo())
    with psycopg.connect(postgres.conninfo()) as connection:
        install_console_read_contract(connection)
        for install in (install_saved_data_scope_schema, install_hypothesis_briefs_schema,
                        install_candidate_authoring_schema, install_protocol_review_schema,
                        install_protocol_proposals_schema, install_candidate_executions_schema):
            install(connection)
    api_port, web_port = free_port(), free_port()
    while web_port == api_port:
        web_port = free_port()
    api_origin, web_origin = f"http://127.0.0.1:{api_port}", f"http://127.0.0.1:{web_port}"
    receipt_path = tmp_path / "manual-browser-receipt.json"
    input_path = tmp_path / "manual-browser-inputs.json"
    source_before = _checkout_identity()
    environment = {
        **os.environ, "PYTHONPATH": str(REPO_ROOT / "src"), "MANUAL_CONSOLE_API_PORT": str(api_port),
        "MANUAL_CONSOLE_SCOPE": f"manual-browser-{uuid4().hex}", "MANUAL_CONSOLE_RECEIPT": str(receipt_path),
        "MANUAL_CONSOLE_INPUTS": str(input_path), "MANUAL_CONSOLE_BROWSER": "1",
        "MANUAL_CODE_IDENTITY": source_before["source_tree_sha256"],
        "CONSOLE_TEST_WEB_ORIGIN": web_origin, "TRADER_CONSOLE_API_ORIGIN": api_origin,
        "NEXT_TELEMETRY_DISABLED": "1",
    }
    subprocess.run(["npm", "run", "build"], cwd=REPO_ROOT / "apps/trader-console",
                   env=environment, check=True, timeout=240)
    api_command = [sys.executable, "-m", PROCESS, "api"]
    with server(["npm", "run", "start", "--", "--port", str(web_port)], f"{web_origin}/research",
                cwd=REPO_ROOT / "apps/trader-console", environment=environment):
        with server(api_command, f"{api_origin}/health/ready", environment=environment):
            with httpx.Client(base_url=api_origin, timeout=20) as client:
                saved = client.post("/api/data-scopes", json=ingredients["scope_request"])
                assert saved.status_code == 201, saved.text
                ingredients["saved_scope"] = saved.json()
                assert ingredients["saved_scope"]["evidence_status"] == "active", saved.text
            input_path.write_text(json.dumps(ingredients))
            _browser(environment, "author")
            worker_result = _process(environment, "worker")
            _browser(environment, "review")
            before = _process(environment, "verify")
        with server(api_command, f"{api_origin}/health/ready", environment=environment):
            _browser(environment, "reopen")
            assert _process(environment, "verify") == before
    source_after = _checkout_identity()
    report = {
        "workflow": "manual-question-candidate-proposal-approval-execution-decision",
        "checkout_before": source_before, "checkout_after": source_after,
        "source_unchanged_during_run": source_before["source_tree_sha256"] == source_after["source_tree_sha256"],
        "browser_receipt": json.loads(receipt_path.read_text()), "canonical_chain": before,
        "worker_result": worker_result, "seeded_human_intent_or_proposals": False,
        "fresh_api_browser_and_canonical_reopen": True,
        "limitations": ["Deterministic exploratory fixture, not evidence of trading profitability",
                        "Fixed loopback human authentication, not deployed IAM",
                        "Independent scientific review remains unavailable; human decision retains that blocker"],
    }
    output = Path(os.environ.get("MANUAL_CONSOLE_EVIDENCE_PATH", str(tmp_path / "manual-verifier.json")))
    output.write_text(json.dumps(report, sort_keys=True), encoding="utf-8")
    assert report["source_unchanged_during_run"], "Sources changed during qualification; freeze and rerun the exact checkout"
