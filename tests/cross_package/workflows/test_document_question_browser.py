"""Subject: saved document questions across the Console and researcher workflow.
Level: signed-in browser integration on a disposable PostgreSQL schema.
Collaborators: real Next, FastAPI, worker, MCP and PDF reader, controlled model and embeddings.
Guarantees: retry, exact edition, citation return and reuse across independent worker sessions.
Non-goals: live provider reliability or the scientific value of the scripted answer.
"""

import asyncio
import json
import os
import secrets
import subprocess
import threading
import time

import psycopg
from psycopg.conninfo import make_conninfo
import pytest
import uvicorn

from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from tests.cross_package.workflows.console_stack import REPO_ROOT, free_port, server
from tests.trader_console_api.application.test_selected_document_questions_postgres import OWNER, _run
from trader.event_store.console_read_contract import install_console_read_contract
from trader.event_store.schema import POSTGRES_SCHEMA_STATEMENTS
from trader_console_api.repositories.source_attachments_schema import install_source_attachment_schema
from trader_research.infrastructure.postgres.artifact_store import RESEARCH_ARTIFACT_SCHEMA_STATEMENTS
from trader_agents import open_postgres_checkpointer
from trader_console_api import source_attachment_composition
from trader_console_api.application import create_app
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.repositories.agent_sessions_schema import INSTALL_PUBLIC_STATE_SQL
from trader_research.infrastructure.postgres import (
    PostgresComponentDecisionStore, PostgresConversationStore, PostgresResearchArtifactStore,
)
from trader_research.knowledge.embeddings import DeterministicEmbeddingProvider, EmbeddingRequestError

pytestmark = [pytest.mark.postgres, pytest.mark.skipif(
    os.environ.get("CONSOLE_BROWSER_TESTS") != "1", reason="Requires Next.js, Chromium and private pgvector",
)]


class _InterruptedIndex(DeterministicEmbeddingProvider):
    calls = 0

    def embed_many(self, texts):
        self.calls += 1
        if self.calls == 1:
            raise EmbeddingRequestError("First indexing attempt unavailable")
        return super().embed_many(texts)


async def _setup(dsn):
    async with open_postgres_checkpointer(dsn=dsn, setup=True):
        pass


def _serve_turns(process, settings, dsn):
    deadline = time.monotonic() + 180
    with psycopg.connect(dsn, autocommit=True) as connection:
        while process.poll() is None and time.monotonic() < deadline:
            row = connection.execute("""
                SELECT t.conversation_id, t.payload FROM research_conversation_turns t
                JOIN research_conversations c USING(conversation_id)
                WHERE c.requested_by=%s AND c.scope_id=%s AND t.payload->>'role'='human'
                AND EXISTS (SELECT 1 FROM jsonb_array_elements(c.projection->'dispatches') AS dispatch
                  WHERE dispatch->>'turn_id'=t.turn_id AND dispatch->>'status' IN ('ready','queued'))
                LIMIT 1""", (OWNER, settings.scope.scope_id)).fetchone()
            if row is None:
                time.sleep(0.2)
                continue
            identity, turn = row
            summary = ("The lookback is twelve months." if turn["sequence"] > 1
                       else "The author uses twelve months.")
            asyncio.run(_run(settings, identity, turn["context"]["document_editions"], summary))
    assert process.wait(timeout=5) == 0


def test_saved_document_question_in_browser(development_postgres_settings, tmp_path, monkeypatch):
    """A failed import never sends a draft, and later questions reuse the same edition."""
    dsn = make_conninfo(**development_postgres_settings)
    scope = "document_" + secrets.token_hex(12)
    with psycopg.connect(dsn) as db:
        assert_selected_development_connection(db)
        if not db.execute("SELECT 1 FROM pg_extension WHERE extname='vector'").fetchone():
            pytest.fail("Document browser qualification requires pgvector on the disposable development database.")
        for statement in POSTGRES_SCHEMA_STATEMENTS + RESEARCH_ARTIFACT_SCHEMA_STATEMENTS:
            db.execute(statement)
        install_console_read_contract(db)
        install_source_attachment_schema(db)
    app = REPO_ROOT / "apps/trader-console"
    api_port, web_port = free_port(), free_port()
    while web_port == api_port:
        web_port = free_port()
    api, web = f"http://127.0.0.1:{api_port}", f"http://127.0.0.1:{web_port}"
    auth = {"username": "alice", "password": secrets.token_urlsafe(24)}
    (tmp_path / "browser-auth.private.json").write_text(json.dumps(auth))
    settings = ConsoleApiSettings.from_environment({
        "TRADER_CONSOLE_DATABASE_URL": dsn, "TRADER_CONSOLE_SCOPE_ID": scope,
        "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest", "TRADER_CONSOLE_SOURCE_ATTACHMENT_ROOT": str(tmp_path),
        "TRADER_CONSOLE_LOCAL_AUTH_PRINCIPAL_ID": OWNER, "TRADER_CONSOLE_LOCAL_AUTH_SCOPE_ID": scope,
        "TRADER_CONSOLE_LOCAL_AUTH_USERNAME": auth["username"], "TRADER_CONSOLE_LOCAL_AUTH_PASSWORD": auth["password"],
        "TRADER_CONSOLE_LOCAL_AUTH_API_ORIGIN": api, "TRADER_CONSOLE_LOCAL_AUTH_BROWSER_ORIGIN": web,
    })
    PostgresResearchArtifactStore(dsn=dsn).close()
    with psycopg.connect(dsn, autocommit=True) as db:
        PostgresComponentDecisionStore(db).ensure_schema()
        PostgresConversationStore(db).ensure_schema()
        db.execute(INSTALL_PUBLIC_STATE_SQL)
    asyncio.run(_setup(dsn))
    provider = _InterruptedIndex()
    monkeypatch.setattr(source_attachment_composition, "build_embedding_provider_from_env", lambda: provider)
    env = dict(os.environ, TRADER_CONSOLE_API_ORIGIN=api, CONSOLE_TEST_WEB_ORIGIN=web,
               CONSOLE_SOURCE_ATTACHMENT_RUNTIME=str(tmp_path), CONSOLE_DOCUMENT_QUESTION_FIXTURE="1")
    next_cli = ["node", "node_modules/next/dist/bin/next"]
    subprocess.run([*next_cli, "build", "--webpack"], cwd=app, env=env, timeout=180, check=True)
    service = uvicorn.Server(uvicorn.Config(create_app(settings), host="127.0.0.1", port=api_port))
    thread = threading.Thread(target=service.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 20
        while not service.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert service.started, "Console API failed to start"
        with server([*next_cli, "start", "--hostname", "127.0.0.1", "--port", str(web_port)],
                    web + "/signals", environment=env, cwd=app):
            cmd = ["node", "node_modules/@playwright/test/cli.js", "test", "tests/e2e/source-attachments-real.spec.ts",
                   "-g", "a question keeps", "--project=chromium", "--reporter=line"]
            with subprocess.Popen(cmd, cwd=app, env=env) as process:
                try:
                    _serve_turns(process, settings, dsn)
                finally:
                    if process.poll() is None:
                        process.terminate()
        assert provider.calls == 2
    finally:
        service.should_exit = True
        thread.join(timeout=10)
