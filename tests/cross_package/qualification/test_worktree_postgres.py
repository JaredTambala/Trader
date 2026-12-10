"""Verify two worktrees on a single, newly created local PostgreSQL server.

Subject: Development database access, administration and fixture admission.
Level: Local integration. Collaborators: Real Git, harness CLI, PostgreSQL and libpq.
Guarantees: Restricted dev/test access, refusal of stale identity and preservation
of peer data through reset and retirement. Non-goals: Release qualification,
production databases, protection from a hostile process under the same OS user.
"""

from dataclasses import replace
import os
import shutil
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import psycopg
from psycopg import sql
import pytest

from tests.cross_package.qualification.support.development_postgres import (
    MANIFEST_ENV,
    REPO_ROOT,
    DevelopmentPostgresError,
    assert_selected_development_connection,
    development_settings,
    provision_runtime,
    stop_runtime,
)
from tests.cross_package.qualification.support.worktree_postgres import (
    Worktree,
    load_database,
    manage_databases,
)
from tools import development_harness as harness


@pytest.fixture
def shared_server():
    """Allocate a new private run even when other Postgres settings are present."""
    binaries = os.environ.get("TRADER_SHARED_PG_BIN")
    if not binaries:
        pytest.skip(
            "Set TRADER_SHARED_PG_BIN to extracted PostgreSQL binaries under artifacts"
        )
    server = provision_runtime(
        binary_directory=Path(binaries),
        root=REPO_ROOT / "artifacts" / uuid4().hex[:8],
        shared=True,
    )
    try:
        yield server
    finally:
        stop_runtime(server)
        shutil.rmtree(server.parent)


def _config(root):
    subprocess.run(["git", "init", "-b", "develop"], cwd=root, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "--allow-empty",
            "-m",
            "seed",
        ],
        cwd=root,
        check=True,
    )
    original = harness.load_config(
        REPO_ROOT / "plans/development_tracks.yaml", REPO_ROOT
    )
    checks = (
        harness.Check(
            name="identity",
            command='echo "$PG_PASSWORD"; test -z "${PG_ADMIN_PASSWORD-}"',
            profile="postgres",
            requires_database=True,
        ),
    )
    return replace(
        original,
        root=root,
        worktrees_dir=root / ".worktrees",
        state_dir=root / ".state",
        tracks=tuple(
            replace(
                original.tracks[0],
                track_id=item,
                ports=(20641, 20642, 20643, 20644) if item == 'a' else (20645, 20646, 20647, 20648),
                branch=f"codex/{item}",
                workspace_files=(),
                checks=checks,
                depends_on=(),
            )
            for item in ("a", "b")
        ),
    )


@pytest.mark.postgres
def test_reset_preserves_other_worktrees_and_development_data(
    shared_server, tmp_path, monkeypatch
):
    """Same-named tables are independent and only a verified test reset can clear one."""
    config = _config(tmp_path)
    monkeypatch.setenv("PG_ADMIN_PASSWORD", "not-for-workers")
    monkeypatch.setenv("PG_OPERATOR_DB", "unreachable")
    pairs = []
    try:
        for item in ("a", "b"):
            tree = Worktree.inspect(item, harness.start_track(config, item))
            manage_databases(tree, shared_server, "provision")
            pairs.append(tree)
        a, b = pairs
        with monkeypatch.context() as patch:
            patch.setattr(harness, "load_config", lambda _: config)
            assert (
                harness.main(["provision-db", "a", "--server", str(shared_server)]) == 0
            )
            assert harness.main(["test-env", "a"]) == 0
            check_dev = (
                "import os, psycopg; "
                "conn = psycopg.connect(os.environ['TRADER_CONSOLE_DATABASE_URL']); "
                "assert conn.info.dbname == os.environ['PG_DB'] == os.environ['PG_USER']; "
                "assert conn.info.dbname.endswith('_dev')"
            )
            assert (
                harness.main(["run-dev", "a", "--", sys.executable, "-c", check_dev])
                == 0
            )
        with pytest.raises(DevelopmentPostgresError, match="control database"):
            development_settings({MANIFEST_ENV: str(shared_server)})
        with pytest.raises(DevelopmentPostgresError, match="Retire"):
            stop_runtime(shared_server)
        dev = harness.development_environment(config, "a")
        test = harness.check_environment(config, "a", requires_database=True)
        other = harness.check_environment(config, "b", requires_database=True)
        for key in (
            "TMPDIR",
            "HOME",
            "PG_DB",
            "PG_USER",
            "PG_PASSWORD",
            "TRADER_DEV_OUTPUT_DIR",
        ):
            assert len({env[key] for env in (dev, test, other)}) == 3
        assert "PG_ADMIN_PASSWORD" not in test and "PG_OPERATOR_DB" not in dev
        assert "PG_TEST_DB" not in test
        assert "TRADER_WORKTREE_TEST_FILE" not in dev
        assert test["PG_PASSWORD"] not in str(harness.test_environment(config, "a"))
        state = harness.run_checks(config, "a", "postgres")
        assert test["PG_PASSWORD"] not in str(state) and "[redacted]" in str(state)
        databases = [
            load_database(tree, mode) for tree in pairs for mode in ("test", "dev")
        ]
        for db in databases:
            with psycopg.connect(**db.settings()) as conn:
                conn.execute("CREATE TABLE public.proof (item TEXT)")
                conn.execute("INSERT INTO public.proof VALUES (%s)", (db.name,))
            for peer in databases:
                if peer != db:
                    with pytest.raises(
                        psycopg.OperationalError, match="permission denied"
                    ):
                        psycopg.connect(**{**db.settings(), "dbname": peer.name})

        monkeypatch.chdir(a.path)
        for key in ("TRADER_DEV_TRACK_ID", "TRADER_WORKTREE_TEST_FILE"):
            monkeypatch.setenv(key, test[key])
        assert development_settings(test) == databases[0].settings()
        with pytest.raises(DevelopmentPostgresError, match="current worktree"):
            development_settings(other)
        with psycopg.connect(**databases[1].settings()) as dev_conn:
            with pytest.raises(DevelopmentPostgresError, match="identity"):
                assert_selected_development_connection(dev_conn)
        with psycopg.connect(**databases[0].settings()) as test_conn:
            assert_selected_development_connection(test_conn)
            with (
                pytest.raises(psycopg.errors.InsufficientPrivilege),
                test_conn.transaction(),
            ):
                test_conn.execute(
                    sql.SQL("COMMENT ON DATABASE {} IS 'changed'").format(
                        sql.Identifier(databases[0].name)
                    )
                )
            with pytest.raises(DevelopmentPostgresError, match="active connections"):
                manage_databases(a, shared_server, "reset")

        receipt = a.receipt("test")
        saved = receipt.read_text()
        try:
            receipt.write_bytes(b.receipt("test").read_bytes())
            with pytest.raises(DevelopmentPostgresError, match="mismatch"):
                manage_databases(a, shared_server, "reset")
            receipt.write_text(saved.replace(databases[0].marker, "0" * 32))
            with pytest.raises(DevelopmentPostgresError, match="identity"):
                manage_databases(a, shared_server, "retire")
        finally:
            receipt.write_text(saved)

        with psycopg.connect(**databases[2].settings()) as peer_conn:
            manage_databases(a, shared_server, "reset")
            assert peer_conn.execute("SELECT item FROM public.proof").fetchone() == (
                databases[2].name,
            )
        for index, db in enumerate(databases):
            with psycopg.connect(**db.settings()) as conn:
                if index:
                    assert conn.execute("SELECT item FROM public.proof").fetchone() == (
                        db.name,
                    )
                else:
                    assert conn.execute(
                        "SELECT to_regclass('public.proof')"
                    ).fetchone() == (None,)
    finally:
        for tree in pairs:
            manage_databases(tree, shared_server, "retire")
            assert (
                not tree.receipt("test").exists() and not tree.receipt("dev").exists()
            )
