"""Own and verify a disposable PostgreSQL cluster for development integration.

This is deliberately separate from frozen-release verification. A private run
manifest, local process identity and a real server-side development marker bind
the connection to a cluster created by this helper. No PG_TEST, legacy PG or
operator settings are consumed, and no release marker is created or trusted.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import subprocess
from typing import Any, Mapping

import psycopg
from psycopg import sql
from psycopg.rows import dict_row


REPO_ROOT = Path(__file__).resolve().parents[4]
MANIFEST_ENV = "TRADER_DEVELOPMENT_PG_MANIFEST"
WORKTREE_TEST_ENV = "TRADER_WORKTREE_TEST_FILE"
MANIFEST_KIND = "owned_disposable_development_postgres_v1"
SHARED_KIND = "shared_worktree_development_postgres_v1"


class DevelopmentPostgresError(RuntimeError):
    """The explicit development runtime is absent, unsafe or inconsistent."""


@dataclass(frozen=True)
class DevelopmentRuntime:
    """Private identity of one helper-created local database and server process.

    Attributes:
        password: Private random test-role credential, omitted from repr/reports.
        system_identifier: Actual PostgreSQL cluster identifier read at setup.
        run_id: Random run identity shared by the private file and server marker.
    """

    kind: str
    run_id: str
    root: str
    data_directory: str
    binary_directory: str
    uid: int
    pid: int
    host: str
    port: int
    database: str
    role: str
    password: str = field(repr=False)
    system_identifier: str = ""
    server_version: str = ""

    def __post_init__(self) -> None:
        """Reject malformed manifest scalars before any process or network access."""
        integer_fields = {"uid", "pid", "port"}
        for name, value in asdict(self).items():
            expected = int if name in integer_fields else str
            if type(value) is not expected:
                raise DevelopmentPostgresError(
                    f"manifest field {name} has an invalid type"
                )
        if self.pid <= 0 or self.uid < 0:
            raise DevelopmentPostgresError("manifest process identity is invalid")

    def settings(self) -> dict[str, Any]:
        """Return only this explicit development connection, with a short timeout."""
        return {
            "host": self.host,
            "port": self.port,
            "dbname": self.database,
            "user": self.role,
            "password": self.password,
            "connect_timeout": 5,
        }

    def public_report(self) -> dict[str, Any]:
        """Return diagnostic identities without credentials or release claims."""
        return {key: value for key, value in asdict(self).items() if key != "password"}


def load_runtime(path: Path) -> DevelopmentRuntime:
    """Validate the private manifest and current owned server process before SQL."""
    path = _owned_private_path(path, directory=False)
    try:
        payload = json.loads(path.read_text())
        runtime = DevelopmentRuntime(**payload)
    except (TypeError, ValueError, OSError) as exc:
        raise DevelopmentPostgresError("invalid development runtime manifest") from exc
    root = _owned_private_path(Path(runtime.root), directory=True)
    if path != root / "runtime.json":
        raise DevelopmentPostgresError(
            "manifest must be runtime.json in its owned run root"
        )
    if runtime.kind not in (MANIFEST_KIND, SHARED_KIND) or not re.fullmatch(
        r"[0-9a-f]{24}", runtime.run_id
    ):
        raise DevelopmentPostgresError("manifest is not an owned development run")
    if runtime.host != "127.0.0.1" or not 1024 <= runtime.port <= 65535:
        raise DevelopmentPostgresError(
            "development runtime must use an explicit loopback port"
        )
    if (
        runtime.database != f"trader_dev_{runtime.run_id}_test"
        or runtime.role != f"trader_dev_{runtime.run_id}"
    ):
        raise DevelopmentPostgresError(
            "database and role must belong to this random development run"
        )
    if runtime.uid != os.getuid() or len(runtime.password) < 32:
        raise DevelopmentPostgresError("runtime owner or private credential is invalid")
    data = _owned_private_path(Path(runtime.data_directory), directory=True)
    if data != root / "data":
        raise DevelopmentPostgresError("data directory is outside the owned run root")
    binary = Path(runtime.binary_directory).resolve() / "postgres"
    if not binary.is_file() or not binary.is_relative_to(REPO_ROOT / "artifacts"):
        raise DevelopmentPostgresError(
            "server executable must be extracted under repository artifacts"
        )
    try:
        process = Path(f"/proc/{runtime.pid}")
        if process.stat().st_uid != runtime.uid:
            raise DevelopmentPostgresError("server process has a different owner")
        if (process / "exe").resolve() != binary:
            raise DevelopmentPostgresError(
                "server process executable does not match the run"
            )
        command = (process / "cmdline").read_bytes().split(b"\0")
        if b"-D" not in command or command[command.index(b"-D") + 1].decode() != str(
            data
        ):
            raise DevelopmentPostgresError(
                "server process data directory does not match the run"
            )
        pid_file = (data / "postmaster.pid").read_text().splitlines()
        if int(pid_file[0]) != runtime.pid or Path(pid_file[1]).resolve() != data:
            raise DevelopmentPostgresError("postmaster identity does not match the run")
    except (OSError, ValueError, IndexError) as exc:
        raise DevelopmentPostgresError(
            "owned development server is not running"
        ) from exc
    return runtime


def assert_development_connection(
    connection: psycopg.Connection, runtime: DevelopmentRuntime
) -> None:
    """Verify actual server, role, data path, cluster and run marker before writes.

    This function must be repeated immediately before destructive cleanup. It
    accepts no freeze override and never falls back to a different connection.
    """
    with connection.cursor(row_factory=dict_row) as cursor:
        identity = cursor.execute(
            "SELECT current_database() AS database, current_user AS role, "
            "host(inet_server_addr()) AS host, inet_server_port() AS port, "
            "current_setting('TimeZone') AS timezone, current_setting('data_directory') AS data_directory, "
            "current_setting('listen_addresses') AS listen_addresses, "
            "current_setting('server_version') AS server_version, "
            "(SELECT system_identifier::text FROM pg_control_system()) AS system_identifier, "
            "(SELECT rolsuper FROM pg_roles WHERE rolname=current_user) AS superuser"
        ).fetchone()
        expected = {
            "database": runtime.database,
            "role": runtime.role,
            "host": "127.0.0.1",
            "port": runtime.port,
            "timezone": "UTC",
            "data_directory": runtime.data_directory,
            "listen_addresses": "127.0.0.1",
            "system_identifier": runtime.system_identifier,
            "server_version": runtime.server_version,
            "superuser": False,
        }
        if identity != expected:
            mismatches = sorted(
                key
                for key, value in expected.items()
                if identity is None or identity.get(key) != value
            )
            raise DevelopmentPostgresError(
                "development server identity mismatch: " + ", ".join(mismatches)
            )
        marker = cursor.execute(
            "SELECT run_id, owner_uid, database_name, role_name, data_directory, system_identifier "
            "FROM development_control.runtime_identity"
        ).fetchall()
        expected_marker = {
            "run_id": runtime.run_id,
            "owner_uid": runtime.uid,
            "database_name": runtime.database,
            "role_name": runtime.role,
            "data_directory": runtime.data_directory,
            "system_identifier": runtime.system_identifier,
        }
        if marker != [expected_marker]:
            raise DevelopmentPostgresError(
                "development run marker does not match the private manifest"
            )
        if (
            cursor.execute(
                "SELECT to_regclass('verification_control.runtime_marker') AS release_marker"
            ).fetchone()["release_marker"]
            is not None
        ):
            raise DevelopmentPostgresError(
                "development runtime must not impersonate a frozen-release marker"
            )


def development_settings(
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any] | None:
    """Admit the explicit development manifest or return absent, without fallback."""
    values = os.environ if environ is None else environ
    if WORKTREE_TEST_ENV in values:
        from .worktree_postgres import selected_test

        return selected_test(values).settings()
    selected = values.get(MANIFEST_ENV, "").strip()
    if not selected:
        return None
    runtime = load_runtime(Path(selected))
    if runtime.kind == SHARED_KIND:
        raise DevelopmentPostgresError("Select a worktree test login, not the shared control database")
    try:
        with psycopg.connect(**runtime.settings(), hostaddr=runtime.host) as connection:
            assert_development_connection(connection, runtime)
    except psycopg.Error as exc:
        raise DevelopmentPostgresError(
            "cannot verify the explicit development server"
        ) from exc
    return runtime.settings()


def assert_selected_development_connection(connection: psycopg.Connection) -> None:
    """Recheck the selected owned process and actual connection before cleanup."""
    if WORKTREE_TEST_ENV in os.environ:
        from .worktree_postgres import selected_test

        selected_test(os.environ, connection=connection)
        return
    selected = os.environ.get(MANIFEST_ENV, "").strip()
    if not selected:
        raise DevelopmentPostgresError("no development runtime is explicitly selected")
    runtime = load_runtime(Path(selected))
    if runtime.kind == SHARED_KIND:
        raise DevelopmentPostgresError("Cannot clean up the shared control database")
    assert_development_connection(connection, runtime)


def provision_runtime(*, binary_directory: Path, root: Path, shared: bool = False) -> Path:
    """Create a new private loopback-only cluster; refuse an existing run root.

    No global packages, service configuration or operator databases are changed.
    The caller supplies already-downloaded/extracted PostgreSQL binaries. The
    shared option reserves this server for worktree databases and retains a
    private administrator credential. Its control database cannot run tests.
    """
    binary_directory = binary_directory.resolve()
    if not binary_directory.is_relative_to(REPO_ROOT / "artifacts"):
        raise DevelopmentPostgresError("extract binaries under repository artifacts")
    for program in ("postgres", "initdb", "pg_ctl"):
        if not (binary_directory / program).is_file():
            raise DevelopmentPostgresError(f"missing extracted program: {program}")
    root = root.absolute()
    if root.exists() or not root.resolve().is_relative_to(REPO_ROOT / "artifacts"):
        raise DevelopmentPostgresError(
            "a new run root under repository artifacts is required"
        )
    root.mkdir(parents=True, mode=0o700)
    root = root.resolve()
    run_id = secrets.token_hex(12)
    role, database = f"trader_dev_{run_id}", f"trader_dev_{run_id}_test"
    password, admin_password = secrets.token_urlsafe(36), secrets.token_urlsafe(36)
    password_file = root / "init-password"
    _write_private(password_file, admin_password)
    data = root / "data"
    with socket.socket() as candidate:
        candidate.bind(("127.0.0.1", 0))
        port = candidate.getsockname()[1]
    share = binary_directory.parents[3] / "share/postgresql" / binary_directory.parent.name
    init = [
        str(binary_directory / "initdb"),
        "-D",
        str(data),
        "-U",
        "development_admin",
        "--encoding=UTF8",
        "--locale=C",
        "--auth-local=scram-sha-256",
        "--auth-host=scram-sha-256",
        f"--pwfile={password_file}",
    ]
    if share.exists():
        init += ["-L", str(share)]
    try:
        _run(init)
    finally:
        password_file.unlink(missing_ok=True)
    with (data / "postgresql.conf").open("a") as configuration:
        configuration.write(f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n")
        # Clients use loopback TCP. Deep worktree paths can exceed the Unix socket path limit.
        configuration.write("unix_socket_directories = ''\n")
        configuration.write("timezone = 'UTC'\npassword_encryption = 'scram-sha-256'\n")
    _run(
        [
            str(binary_directory / "pg_ctl"),
            "-D",
            str(data),
            "-l",
            str(root / "postgres.log"),
            "-w",
            "start",
        ]
    )
    started = True
    try:
        admin = {
            "host": "127.0.0.1",
            "hostaddr": "127.0.0.1",
            "port": port,
            "dbname": "postgres",
            "user": "development_admin",
            "password": admin_password,
            "connect_timeout": 5,
        }
        with psycopg.connect(**admin, autocommit=True) as connection:
            connection.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE"
                ).format(sql.Identifier(role), sql.Literal(password))
            )
            connection.execute(
                sql.SQL(
                    "CREATE DATABASE {} OWNER {} TEMPLATE template0 ENCODING 'UTF8'"
                ).format(sql.Identifier(database), sql.Identifier(role))
            )
            connection.execute(
                sql.SQL("ALTER DATABASE {} SET timezone = 'UTC'").format(
                    sql.Identifier(database)
                )
            )
            connection.execute(
                sql.SQL("GRANT pg_read_all_settings TO {}").format(sql.Identifier(role))
            )
        admin["dbname"] = database
        with psycopg.connect(**admin, autocommit=True) as connection:
            system_identifier = str(
                connection.execute(
                    "SELECT system_identifier FROM pg_control_system()"
                ).fetchone()[0]
            )
            server_version = connection.execute("SHOW server_version").fetchone()[0]
            connection.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            connection.execute(
                sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {}").format(
                    sql.Identifier(role)
                )
            )
            connection.execute(
                sql.SQL("GRANT EXECUTE ON FUNCTION pg_control_system() TO {}").format(
                    sql.Identifier(role)
                )
            )
            connection.execute("CREATE SCHEMA development_control")
            connection.execute(
                "CREATE TABLE development_control.runtime_identity (run_id TEXT PRIMARY KEY, owner_uid INTEGER NOT NULL, database_name TEXT NOT NULL, role_name TEXT NOT NULL, data_directory TEXT NOT NULL, system_identifier TEXT NOT NULL)"
            )
            connection.execute(
                "INSERT INTO development_control.runtime_identity VALUES (%s,%s,%s,%s,%s,%s)",
                [run_id, os.getuid(), database, role, str(data), system_identifier],
            )
            connection.execute(
                sql.SQL("GRANT USAGE ON SCHEMA development_control TO {}").format(
                    sql.Identifier(role)
                )
            )
            connection.execute(
                sql.SQL(
                    "GRANT SELECT ON development_control.runtime_identity TO {}"
                ).format(sql.Identifier(role))
            )
        runtime = DevelopmentRuntime(
            kind=SHARED_KIND if shared else MANIFEST_KIND,
            run_id=run_id,
            root=str(root),
            data_directory=str(data),
            binary_directory=str(binary_directory),
            uid=os.getuid(),
            pid=int((data / "postmaster.pid").read_text().splitlines()[0]),
            host="127.0.0.1",
            port=port,
            database=database,
            role=role,
            password=password,
            system_identifier=system_identifier,
            server_version=server_version,
        )
        manifest = root / "runtime.json"
        _write_private(manifest, json.dumps(asdict(runtime), indent=2) + "\n")
        with psycopg.connect(**runtime.settings(), hostaddr=runtime.host) as connection:
            assert_development_connection(connection, load_runtime(manifest))
        if shared:
            with psycopg.connect(**admin) as connection:
                for name in ("postgres", "template1", database):
                    connection.execute(
                        sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(name))
                    )
            _write_private(root / "worktree-admin", admin_password)
        started = False
        return manifest
    finally:
        if started:
            _run(
                [
                    str(binary_directory / "pg_ctl"),
                    "-D",
                    str(data),
                    "-m",
                    "fast",
                    "-w",
                    "stop",
                ]
            )


def stop_runtime(manifest: Path) -> dict[str, Any]:
    """Verify ownership/server identity, then stop only this disposable cluster."""
    runtime = load_runtime(manifest)
    with psycopg.connect(**runtime.settings(), hostaddr=runtime.host) as connection:
        assert_development_connection(connection, runtime)
        if runtime.kind == SHARED_KIND and connection.execute(
            "SELECT 1 FROM pg_database WHERE NOT datistemplate AND datname NOT IN ('postgres', %s)",
            [runtime.database],
        ).fetchone():
            raise DevelopmentPostgresError("Retire all worktree databases before stopping the shared server")
    _run(
        [
            str(Path(runtime.binary_directory) / "pg_ctl"),
            "-D",
            runtime.data_directory,
            "-m",
            "fast",
            "-w",
            "stop",
        ]
    )
    return {"status": "stopped", "run_id": runtime.run_id, "database": runtime.database}


def _owned_private_path(path: Path, *, directory: bool) -> Path:
    if not path.is_absolute() or path.is_symlink() or path.resolve() != path:
        raise DevelopmentPostgresError(
            "runtime paths must be absolute without symlinks"
        )
    if not path.is_relative_to(REPO_ROOT / "artifacts"):
        raise DevelopmentPostgresError(
            "runtime paths must be under repository artifacts"
        )
    try:
        details = path.stat()
    except OSError as exc:
        raise DevelopmentPostgresError("runtime path is missing") from exc
    valid_kind = (
        stat.S_ISDIR(details.st_mode) if directory else stat.S_ISREG(details.st_mode)
    )
    if not valid_kind or details.st_uid != os.getuid() or details.st_mode & 0o077:
        raise DevelopmentPostgresError(
            "runtime paths must be private and owned by the current user"
        )
    return path


def _write_private(path: Path, content: str) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        stream.write(content)


def _run(command: list[str]) -> None:
    environment = dict(os.environ)
    binary_directory = Path(command[0]).parent
    library_directory = binary_directory.parents[3] / "lib/x86_64-linux-gnu"
    environment["LD_LIBRARY_PATH"] = str(library_directory)
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env=environment,
    )
    if result.returncode:
        raise DevelopmentPostgresError(
            f"{Path(command[0]).name} failed: {result.stderr[-2000:]}"
        )


def main() -> None:
    """Provision, inspect or stop an explicit development runtime without secrets."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    provision = commands.add_parser("provision")
    provision.add_argument("--binary-directory", type=Path, required=True)
    provision.add_argument("--root", type=Path, required=True)
    provision.add_argument("--shared", action="store_true", help="Reserve this server for isolated worktree databases.")
    for name in ("inspect", "stop"):
        command = commands.add_parser(name)
        command.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "provision":
        path = provision_runtime(binary_directory=args.binary_directory, root=args.root, shared=args.shared)
        print(
            json.dumps(
                {
                    "status": "provisioned",
                    "manifest": str(path),
                    **load_runtime(path).public_report(),
                },
                indent=2,
            )
        )
    elif args.command == "stop":
        print(json.dumps(stop_runtime(args.manifest), indent=2))
    else:
        runtime = load_runtime(args.manifest)
        with psycopg.connect(**runtime.settings(), hostaddr=runtime.host) as connection:
            assert_development_connection(connection, runtime)
        print(json.dumps(runtime.public_report(), indent=2))


if __name__ == "__main__":
    main()
