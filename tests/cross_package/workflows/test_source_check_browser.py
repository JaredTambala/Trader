"""Read a saved revision and its source evidence through the real Console.

Subject: Research review, scoped Library reads and original document rendering.
Level: Browser integration on a guarded disposable development database.
Collaborators: Real Next.js, Chromium, HTTP routes and PostgreSQL. The signed-in
    principal, book registry and source documents are synthetic.
Guarantees: One revision survives opening two different originals and a missing source.
Non-goals: Provider inference, user authentication, uploads, indexing or live orders.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
import socket
import subprocess

import pytest
import uvicorn

from tests.cross_package.workflows.console_stack import REPO_ROOT, server
from tests.trader_console_api.repositories.test_component_library_postgres import (
    library_database as library_database,
    repository,
)
from tests.trader_console_api.routers.test_component_sources import fixture_app, link_test_book


def _browser(identity: str, book_id: str) -> None:
    """Launch only the candidate frontend; no database login reaches Node."""
    app = REPO_ROOT / "apps/trader-console"
    allowed = ("PATH", "HOME", "LANG", "TMPDIR", "PLAYWRIGHT_BROWSERS_PATH", "TRADER_DEV_OUTPUT_DIR",
               "TRADER_CONSOLE_API_ORIGIN", "PORT")
    env = {name: os.environ[name] for name in allowed if name in os.environ}
    origin = f"http://127.0.0.1:{env['PORT']}"
    env.update(CONSOLE_TEST_WEB_ORIGIN=origin, TRADER_TEST_DEFINITION_ID=identity, TRADER_TEST_BOOK_ID=book_id, NEXT_TELEMETRY_DISABLED="1")
    # Run in the dedicated landing worktree, never against the operator's build.
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", int(env["PORT"])))
    with server(
        ["node", "node_modules/next/dist/bin/next", "dev", "--hostname", "127.0.0.1", "--port", env["PORT"]],
        origin + "/signals", environment=env, cwd=app,
    ):
        subprocess.run(
            ["npm", "run", "test:e2e", "--", "tests/e2e/source-check.spec.ts"],
            env=env, cwd=app, check=True, timeout=120,
        )


@pytest.mark.postgres
@pytest.mark.skipif(os.environ.get("TRADER_SOURCE_BROWSER") != "1", reason="Select the isolated Source check journey")
def test_researcher_opens_originals_and_returns_to_the_saved_revision(library_database, tmp_path: Path, monkeypatch) -> None:
    """Read a real PDF page and Word paragraph, then reopen the same persisted definition."""
    dsn, store = library_database

    async def exercise() -> None:
        async with repository(dsn) as (_, database):
            app = fixture_app(tmp_path, database=database, store=store)
            book_id, _, _ = link_test_book(app, store, tmp_path, monkeypatch)
            port = int(os.environ["UVICORN_PORT"])
            assert os.environ["TRADER_CONSOLE_API_ORIGIN"] == f"http://127.0.0.1:{port}"
            api = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
            with socket.socket() as listener:
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                listener.bind(("127.0.0.1", port))
                task = asyncio.create_task(api.serve(sockets=[listener]))
                try:
                    async with asyncio.timeout(10):
                        while not api.started:
                            if task.done():
                                await task
                                raise RuntimeError("Source check API stopped before it was ready")
                            await asyncio.sleep(0.05)
                    await asyncio.to_thread(_browser, app.state.definition_id, book_id)
                finally:
                    api.should_exit = True
                    await asyncio.wait_for(task, timeout=15)

    asyncio.run(exercise())
