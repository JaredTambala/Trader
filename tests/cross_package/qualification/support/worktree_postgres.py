"""Allocate and guard private application and test databases on an owned development server."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from psycopg.rows import tuple_row

from .development_postgres import (
    MANIFEST_ENV,
    SHARED_KIND,
    WORKTREE_TEST_ENV,
    DevelopmentPostgresError,
    DevelopmentRuntime,
    assert_development_connection,
    load_runtime,
)


def _private(path: Path) -> str:
    if not path.exists() or path.resolve() != path:
        raise DevelopmentPostgresError(
            "Missing private worktree credential. Check provision-db and --shared."
        )
    info = path.stat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise DevelopmentPostgresError("Credential must be an owned private file")
    return path.read_text(encoding="utf-8")


@dataclass(frozen=True)
class Worktree:
    """Registered item, branch and absolute worktree paths verified against Git."""

    item: str
    branch: str
    path: str
    git_dir: str

    @classmethod
    def inspect(cls, item: str, path: Path) -> Worktree:
        """Read actual linked-worktree identity, rejecting primary and detached checkouts."""
        result = subprocess.run(
            [
                "git",
                "rev-parse",
                "--show-toplevel",
                "--absolute-git-dir",
                "--abbrev-ref",
                "HEAD",
            ],
            cwd=path,
            text=True,
            capture_output=True,
            env={"PATH": os.environ["PATH"]},
        )
        if result.returncode or not item:
            raise DevelopmentPostgresError("Select a registered linked Git worktree")
        root, git_dir, branch = result.stdout.strip().splitlines()
        if branch in {"main", "HEAD"} or not (Path(git_dir) / "commondir").is_file():
            raise DevelopmentPostgresError(
                "A dedicated work-item branch and linked worktree are required"
            )
        return cls(item, branch, root, git_dir)

    def name(self, mode: str) -> str:
        """Use a short readable label plus the complete item's identity digest."""
        slug = re.sub("[^a-z0-9]+", "_", self.item.lower())[:26]
        digest = hashlib.sha256(
            json.dumps(asdict(self), sort_keys=True).encode()
        ).hexdigest()[:16]
        return f"trader_{slug}_{digest}_{mode}"

    def receipt(self, mode: str) -> Path:
        """Locate the private manifest outside both the index and the public report."""
        return Path(self.git_dir) / f"trader-{mode}.json"


@dataclass(frozen=True)
class Database:
    """One development or test login and its expected server-side identity."""

    name: str
    port: int
    system: str
    marker: str
    password: str = field(repr=False)

    def settings(self) -> dict[str, Any]:
        """Connect to loopback only using this database's restricted login."""
        return dict(
            host="127.0.0.1",
            port=self.port,
            dbname=self.name,
            user=self.name,
            password=self.password,
            connect_timeout=5,
        )

    def verify(self, connection: psycopg.Connection) -> None:
        """Check the live session, cluster, marker and database access in both directions."""
        with connection.cursor(row_factory=tuple_row) as cur:
            row = cur.execute("""
                SELECT current_database(), current_user, session_user, host(inet_server_addr()),
                       inet_server_port(), current_setting('TimeZone'),
                       (SELECT system_identifier::text FROM pg_catalog.pg_control_system()),
                       shobj_description(d.oid, 'pg_database'), pg_get_userbyid(d.datdba),
                       to_regclass('verification_control.runtime_marker'),
                       r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls
                       OR EXISTS (SELECT FROM pg_auth_members WHERE member = r.oid OR roleid = r.oid)
                       OR EXISTS (SELECT FROM pg_database other WHERE other.oid <> d.oid
                                  AND other.datallowconn AND has_database_privilege(r.oid, other.oid, 'CONNECT'))
                       OR EXISTS (SELECT FROM pg_roles other WHERE other.oid <> r.oid
                                  AND other.rolcanlogin AND NOT other.rolsuper
                                  AND has_database_privilege(other.oid, d.oid, 'CONNECT'))
                FROM pg_database d, pg_roles r WHERE d.datname = current_database() AND r.rolname = current_user
            """).fetchone()
        expected = (
            self.name,
            self.name,
            self.name,
            "127.0.0.1",
            self.port,
            "UTC",
            self.system,
            self.marker,
            "development_admin",
            None,
            False,
        )
        if row != expected:
            raise DevelopmentPostgresError(
                f"Database identity or isolation changed for {self.name}"
            )


def load_database(
    tree: Worktree, mode: str, *, connection: psycopg.Connection | None = None
) -> Database:
    """Require the exact private receipt and matching active database before use."""
    try:
        db = Database(**json.loads(_private(tree.receipt(mode))))
        if (
            db.name != tree.name(mode)
            or type(db.port) is not int
            or not 1024 <= db.port <= 65535
            or not re.fullmatch(r"[0-9a-f]{32}", db.marker)
            or len(db.password) != 48
        ):
            raise DevelopmentPostgresError("Worktree, purpose or credential mismatch")
        if connection is not None:
            db.verify(connection)
        else:
            with psycopg.connect(
                **db.settings(),
                hostaddr="127.0.0.1",
                options="-c search_path=pg_catalog",
            ) as conn:
                db.verify(conn)
        return db
    except (TypeError, ValueError, psycopg.Error) as exc:
        raise DevelopmentPostgresError(
            f"Cannot verify {tree.item} {mode} database"
        ) from exc


def selected_test(
    values: Mapping[str, str], *, connection: psycopg.Connection | None = None
) -> Database:
    """Admit destructive development fixtures only in the matching test worktree."""
    tree = Worktree.inspect(values.get("TRADER_DEV_TRACK_ID", ""), Path.cwd())
    if (
        values.get(MANIFEST_ENV)
        or values.get(WORKTREE_TEST_ENV) != str(tree.receipt("test"))
        or values.get("PGHOSTADDR", "127.0.0.1") != "127.0.0.1"
    ):
        raise DevelopmentPostgresError(
            "Select only the current worktree's test database"
        )
    return load_database(tree, "test", connection=connection)


def _create_database(
    admin: psycopg.Connection, settings: dict[str, Any], db: Database
) -> None:
    name = sql.Identifier(db.name)
    admin.execute(
        sql.SQL("CREATE DATABASE {} TEMPLATE template0 ALLOW_CONNECTIONS false").format(
            name
        )
    )
    with admin.transaction():
        admin.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(name))
        admin.execute(
            sql.SQL("COMMENT ON DATABASE {} IS {}").format(name, sql.Literal(db.marker))
        )
        admin.execute(sql.SQL("ALTER DATABASE {} ALLOW_CONNECTIONS true").format(name))
    with psycopg.connect(**{**settings, "dbname": db.name}) as conn:
        conn.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        conn.execute(sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {}").format(name))
        conn.execute(
            sql.SQL("GRANT EXECUTE ON FUNCTION pg_control_system() TO {}").format(name)
        )
        conn.execute(
            sql.SQL("GRANT CONNECT, CREATE, TEMP ON DATABASE {} TO {}").format(
                name, name
            )
        )


def _create_login(
    admin: psycopg.Connection, tree: Worktree, mode: str, runtime: DevelopmentRuntime
) -> Database:
    db = Database(
        tree.name(mode),
        runtime.port,
        runtime.system_identifier,
        secrets.token_hex(16),
        secrets.token_urlsafe(36),
    )
    with admin.transaction():
        admin.execute(
            sql.SQL("CREATE ROLE {} LOGIN NOINHERIT PASSWORD {}").format(
                sql.Identifier(db.name), sql.Literal(db.password)
            )
        )
        fd = os.open(tree.receipt(mode), os.O_EXCL | os.O_CREAT | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(asdict(db), f)
    return db


def _apply(
    admin: psycopg.Connection,
    settings: dict[str, Any],
    runtime: DevelopmentRuntime,
    tree: Worktree,
    action: str,
) -> None:
    modes = ("test", "dev") if action != "reset" else ("test",)
    # Check every target before changing any of them. Never adopt a pre-existing name.
    existing = {}
    for mode in modes:
        name = tree.name(mode)
        if tree.receipt(mode).exists():
            db = load_database(tree, mode)
            if (db.port, db.system) != (runtime.port, runtime.system_identifier):
                raise DevelopmentPostgresError(
                    "Database belongs to another development server"
                )
            existing[mode] = db
        elif (
            action != "provision"
            or admin.execute(
                "SELECT FROM pg_database WHERE datname=%s UNION ALL SELECT FROM pg_roles WHERE rolname=%s",
                [name, name],
            ).fetchone()
            is not None
        ):
            raise DevelopmentPostgresError(
                f"Missing receipt or unexpected database or role for {name}"
            )
        if (
            action != "provision"
            and admin.execute(
                "SELECT 1 FROM pg_stat_activity WHERE datname=%s AND backend_type='client backend'",
                [name],
            ).fetchone()
        ):
            raise DevelopmentPostgresError(
                f"Close active connections before {action} of {name}"
            )
    for mode in modes:
        db = existing.get(mode)
        if db and action == "provision":
            continue
        if db:
            load_database(tree, mode)
            # DROP without FORCE also refuses any client that reconnected since preflight.
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(db.name)))
            if action == "retire":
                admin.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(db.name)))
                tree.receipt(mode).unlink()
                continue
        else:
            db = _create_login(admin, tree, mode, runtime)
        _create_database(admin, settings, db)
        load_database(tree, mode)


def manage_databases(tree: Worktree, manifest: Path, action: str) -> None:
    """Provision a pair, reset only tests, or explicitly retire both on the verified server."""
    if action not in ("provision", "reset", "retire"):
        raise DevelopmentPostgresError("Unknown database action")
    runtime = load_runtime(manifest)
    if (
        runtime.kind != SHARED_KIND
        or Worktree.inspect(tree.item, Path(tree.path)) != tree
    ):
        raise DevelopmentPostgresError(
            "Select the shared development server and the current linked worktree"
        )
    password = _private(Path(runtime.root) / "worktree-admin")
    try:
        with psycopg.connect(**runtime.settings(), hostaddr=runtime.host) as control:
            assert_development_connection(control, runtime)
        settings = {
            **runtime.settings(),
            "hostaddr": runtime.host,
            "user": "development_admin",
            "password": password,
            "options": "-c search_path=pg_catalog",
        }
        with psycopg.connect(**settings, autocommit=True) as admin:
            identity = admin.execute(
                "SELECT system_identifier::text, current_setting('data_directory') FROM pg_control_system()"
            ).fetchone()
            if identity != (runtime.system_identifier, runtime.data_directory):
                raise DevelopmentPostgresError(
                    "Administrator connection reached an unexpected server"
                )
            admin.execute("SELECT pg_advisory_lock(hashtext('trader_worktrees'))")
            _apply(admin, settings, runtime, tree, action)
    except psycopg.Error as exc:
        raise DevelopmentPostgresError(
            f"Cannot {action} worktree databases ({type(exc).__name__}). Inspect the owned server and receipts."
        ) from exc
