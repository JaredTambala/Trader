"""Admission safety for a disposable development database.

Subject: Explicit development manifest, owned process and actual server identity.
Level: Boundary unit contracts plus opt-in real Postgres identity verification.
Collaborators: Real filesystem permission checks; real server for marked cases.
Guarantees: No legacy/operator fallback, private exact runtime selection, live
identity checks and a clear distinction from frozen-release qualification.
Non-goals: Production provisioning, release admission and application correctness.
"""

from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import shutil
from uuid import uuid4

import psycopg
import pytest

from tests.cross_package.qualification.support.development_postgres import (
    DevelopmentPostgresError,
    DevelopmentRuntime,
    MANIFEST_ENV,
    MANIFEST_KIND,
    REPO_ROOT,
    assert_development_connection,
    assert_selected_development_connection,
    development_settings,
    load_runtime,
    provision_runtime,
    stop_runtime,
)


@pytest.fixture
def private_manifest():
    """Construct private non-running manifest inputs without any database marker."""
    root = REPO_ROOT / "artifacts" / f"development_guard_{uuid4().hex}"
    root.mkdir(mode=0o700)
    (root / "data").mkdir(mode=0o700)
    (root / "bin").mkdir(mode=0o700)
    (root / "bin" / "postgres").touch()
    identity = "a" * 24
    value = DevelopmentRuntime(
        kind=MANIFEST_KIND,
        run_id=identity,
        root=str(root),
        data_directory=str(root / "data"),
        binary_directory=str(root / "bin"),
        uid=os.getuid(),
        pid=99999999,
        host="127.0.0.1",
        port=54321,
        database=f"trader_dev_{identity}_test",
        role=f"trader_dev_{identity}",
        password="p" * 40,
        system_identifier="123",
        server_version="test-input-only",
    )
    path = root / "runtime.json"

    def write(**changes):
        path.write_text(json.dumps({**asdict(value), **changes}))
        path.chmod(0o600)
        return path

    try:
        yield value, write
    finally:
        shutil.rmtree(root)


def test_unselected_profile_never_uses_legacy_or_operator_settings(monkeypatch) -> None:
    """Absent opt-in stays absent even if other database credentials are supplied."""

    def forbidden(**kwargs):
        raise AssertionError("must not connect")

    monkeypatch.setattr(psycopg, "connect", forbidden)
    assert (
        development_settings(
            {
                "PG_HOST": "operator",
                "PG_TEST_HOST": "test",
                "PG_OPERATOR_HOST": "operator",
            }
        )
        is None
    )


@pytest.mark.parametrize(
    "changes,match",
    [
        ({"kind": "frozen-release"}, "development run"),
        ({"host": "192.168.1.2"}, "loopback"),
        ({"database": "trader_live"}, "random development run"),
        ({"role": "operator"}, "random development run"),
        ({"uid": -1}, "process identity"),
        ({"port": "5432"}, "invalid type"),
        ({"password": "short"}, "private credential"),
    ],
)
def test_manifest_identity_rejects_unknown_or_operator_targets(
    private_manifest, changes, match
) -> None:
    """Unsafe identity fields fail before any connection can be attempted."""
    _, write = private_manifest
    with pytest.raises(DevelopmentPostgresError, match=match):
        load_runtime(write(**changes))


def test_manifest_requires_private_permissions_and_owned_running_process(
    private_manifest,
) -> None:
    """A readable manifest or stale PID cannot admit a database connection."""
    _, write = private_manifest
    path = write()
    path.chmod(0o644)
    with pytest.raises(DevelopmentPostgresError, match="private"):
        load_runtime(path)
    path.chmod(0o600)
    with pytest.raises(DevelopmentPostgresError, match="not running"):
        load_runtime(path)


def test_manifest_symlink_and_foreign_data_directory_fail_closed(
    private_manifest,
) -> None:
    """Manifest/data-path aliases cannot redirect checks to another local cluster."""
    value, write = private_manifest
    path = write()
    alias = Path(value.root) / "alias.json"
    alias.symlink_to(path)
    with pytest.raises(DevelopmentPostgresError, match="without symlinks"):
        load_runtime(alias)
    other = Path(value.root) / "other"
    other.mkdir(mode=0o700)
    with pytest.raises(DevelopmentPostgresError, match="outside the owned"):
        load_runtime(write(data_directory=str(other)))


def test_reports_and_repr_never_expose_private_password(private_manifest) -> None:
    """Diagnostic output carries identities without the private fixture credential."""
    value, _ = private_manifest
    assert value.password not in repr(value)
    assert value.password not in json.dumps(value.public_report())


@pytest.mark.postgres
def test_real_server_identity_and_marker_are_required(
    development_postgres_settings,
) -> None:
    """The selected real cluster passes; wrong server/marker identities do not."""
    runtime = load_runtime(Path(os.environ[MANIFEST_ENV]))
    with psycopg.connect(
        **development_postgres_settings, autocommit=True
    ) as connection:
        assert_selected_development_connection(connection)
        for changes in (
            {"system_identifier": "wrong"},
            {"data_directory": "/operator/data"},
            {"role": "operator"},
            {"port": 5432},
            {"run_id": "0" * 24},
        ):
            with pytest.raises(DevelopmentPostgresError, match="mismatch|marker"):
                assert_development_connection(connection, replace(runtime, **changes))
        assert (
            connection.execute(
                "SELECT to_regclass('verification_control.runtime_marker')"
            ).fetchone()[0]
            is None
        )


@pytest.mark.postgres
def test_development_test_role_cannot_rewrite_its_admission_marker(
    development_postgres_settings,
) -> None:
    """The test role can read but cannot forge the admin-owned run marker."""
    with psycopg.connect(
        **development_postgres_settings, autocommit=True
    ) as connection:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute(
                "UPDATE development_control.runtime_identity SET run_id = 'forged'"
            )
        assert_selected_development_connection(connection)


@pytest.mark.postgres
def test_provision_and_shutdown_own_a_separate_real_cluster(
    development_postgres_settings,
) -> None:
    """The executable helper starts/stops only its new cluster and leaves the selected one running."""
    selected = load_runtime(Path(os.environ[MANIFEST_ENV]))
    root = REPO_ROOT / "artifacts" / f"development_lifecycle_{uuid4().hex}"
    manifest = provision_runtime(
        binary_directory=Path(selected.binary_directory), root=root
    )
    stopped = False
    try:
        child = load_runtime(manifest)
        assert child.system_identifier != selected.system_identifier
        assert child.database != selected.database
        assert development_settings({MANIFEST_ENV: str(manifest)}) is not None
        report = stop_runtime(manifest)
        stopped = True
        assert report["status"] == "stopped"
        with pytest.raises(DevelopmentPostgresError, match="not running"):
            load_runtime(manifest)
        with psycopg.connect(**development_postgres_settings) as connection:
            assert_selected_development_connection(connection)
    finally:
        if not stopped:
            stop_runtime(manifest)
        shutil.rmtree(root)
