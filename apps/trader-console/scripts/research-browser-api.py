"""Serve an isolated, authenticated real research API for browser qualification.

This engineering fixture uses actual domain services and PostgreSQL repositories.
It does not simulate assistant replies or install global Console runtime views.
The private credential file is read only by the browser harness, never evidence.
"""

import argparse
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import secrets
import re
from uuid import uuid4

from fastapi import FastAPI
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg_pool import AsyncConnectionPool
import uvicorn

from trader_console_api.authentication import LocalAuthenticationSettings, LocalBasicAuthenticationProvider
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.repositories.component_library import ComponentLibraryRepository
from trader_console_api.repositories.database import ConsoleDatabase
from trader_console_api.repositories.research_authoring import ResearchAuthoringRepository
from trader_console_api.routers.authentication import router as authentication_router
from trader_console_api.routers.component_library import router as library_router
from trader_console_api.routers.research_authoring import router as authoring_router
from trader_console_api.services.component_library import ComponentLibraryService
from trader_console_api.services.research_authoring import ResearchAuthoringService
from trader_research.experiments import submit_python_revision
from trader_research.infrastructure.postgres import (
    PostgresComponentDecisionStore, PostgresConversationStore, PostgresResearchArtifactStore,
)
from tests.cross_package.qualification.support.development_postgres import (
    assert_development_connection, load_runtime,
)
from tests.trader_research.experiments.support.component_authoring import OWNER, SCOPE, _arguments, _setup


def main() -> None:
    """Create, resume or explicitly clean up one guarded disposable browser fixture.

    Process termination preserves the fixture. Only its recorded owner marker permits
    resume or cleanup, allowing qualification to exercise real fresh-process recovery.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-dir", type=Path, required=True)
    parser.add_argument("--api-port", type=int, default=8128)
    parser.add_argument("--web-port", type=int, default=3128)
    parser.add_argument("--checked", action="store_true")
    parser.add_argument("--cleanup", action="store_true")
    args = parser.parse_args()
    runtime = load_runtime(Path(os.environ["TRADER_DEVELOPMENT_PG_MANIFEST"]))
    directory = args.runtime_dir.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    lifecycle_file = directory / "lifecycle.json"
    credential_file = directory / "browser-auth.private.json"
    api_origin = f"http://127.0.0.1:{args.api_port}"
    browser_origin = f"http://127.0.0.1:{args.web_port}"
    with psycopg.connect(**runtime.settings(), autocommit=True) as admin:
        assert_development_connection(admin, runtime)
        if lifecycle_file.exists():
            lifecycle = json.loads(lifecycle_file.read_text(encoding="utf-8"))
            schema = lifecycle["schema"]
            if not re.fullmatch(r"browser_research_[0-9a-f]{32}", schema):
                raise RuntimeError("Invalid fixture schema identity")
            row = admin.execute(sql.SQL("SELECT owner FROM {}.browser_fixture_owner").format(sql.Identifier(schema))).fetchone()
            if row != (lifecycle["owner"],):
                raise RuntimeError("Fixture ownership marker does not match; refusing resume or cleanup")
            if args.cleanup:
                admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
                credential_file.unlink(missing_ok=True)
                lifecycle_file.unlink()
                print("Owned browser fixture cleaned up", flush=True)
                return
            public = json.loads((directory / "fixture.json").read_text(encoding="utf-8"))
            if args.checked and not public["checked"]:
                raise RuntimeError("Existing fixture was not checked; create a new fixture directory")
            if (public["api_origin"], public["browser_origin"]) != (api_origin, browser_origin):
                raise RuntimeError("Resume must use the fixture's original API and browser ports")
            password = json.loads(credential_file.read_text(encoding="utf-8"))["password"]
        else:
            if args.cleanup:
                raise RuntimeError("No owned fixture exists in this directory")
            if (directory / "fixture.json").exists() or credential_file.exists():
                raise RuntimeError("Directory contains an older unowned fixture; use a new directory")
            schema = "browser_research_" + uuid4().hex
            lifecycle = {"schema": schema, "owner": uuid4().hex}
            password = secrets.token_urlsafe(32)
            admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            admin.execute(sql.SQL("CREATE TABLE {}.browser_fixture_owner (owner TEXT PRIMARY KEY)").format(sql.Identifier(schema)))
            admin.execute(sql.SQL("INSERT INTO {}.browser_fixture_owner VALUES (%s)").format(sql.Identifier(schema)), (lifecycle["owner"],))
            lifecycle_file.write_text(json.dumps(lifecycle), encoding="utf-8")
            with credential_file.open("w", encoding="utf-8") as handle:
                os.chmod(credential_file, 0o600)
                json.dump({"username": OWNER.partition(":")[2], "password": password}, handle)
            dsn = make_conninfo(**runtime.settings(), options=f"-c search_path={schema}")
            artifacts = PostgresResearchArtifactStore(dsn=dsn)
            with psycopg.connect(dsn, autocommit=True) as connection:
                decisions = PostgresComponentDecisionStore(connection)
                decisions.ensure_schema()
                PostgresConversationStore(connection).ensure_schema()
                composite = _setup("composite", authorize=False, artifacts=artifacts, decisions=decisions)
                allocator = _setup("equal", authorize=args.checked, artifacts=artifacts, decisions=decisions)
                if args.checked:
                    checked = submit_python_revision(**_arguments(allocator))
                    if not checked.ok:
                        raise RuntimeError("Real fixture source qualification failed; inspect the retained check")
                public = {"signal_id": composite["working_id"], "allocation_id": allocator["working_id"],
                          "checked": args.checked, "api_origin": api_origin, "browser_origin": browser_origin}
            artifacts.close()
            (directory / "fixture.json").write_text(json.dumps(public), encoding="utf-8")
        dsn = make_conninfo(**runtime.settings(), options=f"-c search_path={schema}")
        settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": dsn,
                "TRADER_CONSOLE_SCOPE_ID": SCOPE, "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})

        @asynccontextmanager
        async def lifespan(app):
            async with AsyncConnectionPool(dsn, min_size=1, max_size=4, open=False) as pool:
                database = ConsoleDatabase(pool, settings)
                app.state.research_authoring_service = ResearchAuthoringService(ResearchAuthoringRepository(database, SCOPE))
                app.state.component_library_service = ComponentLibraryService(ComponentLibraryRepository(database, SCOPE))
                yield

        app = FastAPI(lifespan=lifespan)
        app.state.scope = settings.scope
        app.state.authentication_provider = LocalBasicAuthenticationProvider(LocalAuthenticationSettings(
            principal_id=OWNER, password=password, scope_id=SCOPE, api_origin=api_origin,
            browser_origin=browser_origin), SCOPE)
        for router in (authentication_router, library_router, authoring_router):
            app.include_router(router)
        print("Isolated research browser fixture ready (schema retained until --cleanup)", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=args.api_port, access_log=False, log_level="warning")


if __name__ == "__main__":
    main()
