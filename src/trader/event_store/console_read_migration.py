"""Bounded producer migration from the Console version 9 scope layout.

The caller owns one transaction spanning preparation, canonical view installation,
metadata restoration, and version publication. This module never uses CASCADE or
changes source rows, roles, or the consumer's admitted current layout.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from psycopg import errors, sql


_REBUILT_VIEWS = (
    "backtest_scope",
    "indicator_series",
    "backtest_comparison_curves",
    "backtest_comparison_runs",
)
_SCOPE_V9_TYPES = (
    "text",
    "text",
    "text",
    "timestamp with time zone",
    "text",
    "text",
    "text[]",
    "text",
    "timestamp with time zone",
    "timestamp with time zone",
    "text",
    "text",
    "text",
    "text",
    "double precision",
    "integer",
    "text",
    "double precision",
    "double precision",
    "double precision",
    "double precision",
    "double precision",
    "boolean",
    "boolean",
    "text",
    "text",
    "text",
    "text",
)


@dataclass(frozen=True)
class ViewAccess:
    """Existing authority and options to restore after one producer view is rebuilt.

    Attributes:
        name: Checked producer-owned relation name in console_read.
        owner: Existing database owner, never a newly provisioned role.
        options: Existing PostgreSQL view options.
        grants: Grantor, grantee, privilege, grant option, and optional column name.
    """

    name: str
    owner: str
    options: tuple[str, ...]
    grants: tuple[tuple[str, str | None, str, bool, str | None], ...]


def prepare_scope_upgrade(
    connection: Any,
    installed_version: int | None,
    current_columns: Mapping[str, tuple[str, ...]],
) -> tuple[ViewAccess, ...]:
    """Check and remove the supported old view dependency set inside a transaction.

    Fresh/current installs require no replacement. Only version 9 with the exact
    old scope layout is supported here. Locks protect checked views from concurrent
    dependency changes; DROP RESTRICT also guards dependencies outside view rules.
    Any refusal must escape the caller's transaction to roll back every DDL change.
    """
    if installed_version != 9:
        return ()
    for name in _REBUILT_VIEWS:
        relation = connection.execute(
            "SELECT relkind, pg_get_userbyid(relowner) FROM pg_class WHERE oid = to_regclass(%s)",
            [f"console_read.{name}"],
        ).fetchone()
        if relation is None or relation[0] != "v":
            raise RuntimeError(
                f"Refusing Console scope upgrade: expected ordinary view console_read.{name}."
            )
        # A no-op owner ALTER takes the view's exclusive DDL lock without LOCK
        # TABLE's recursive source-table locks under each historical view owner.
        connection.execute(
            sql.SQL("ALTER VIEW console_read.{} OWNER TO {}").format(
                sql.Identifier(name), sql.Identifier(relation[1])
            )
        )

    for name in _REBUILT_VIEWS:
        rows = connection.execute(
            """
            SELECT attname, format_type(atttypid, atttypmod)
            FROM pg_attribute WHERE attrelid = to_regclass(%s)
                AND attnum > 0 AND NOT attisdropped ORDER BY attnum
            """,
            [f"console_read.{name}"],
        ).fetchall()
        expected = current_columns[name]
        if name == "backtest_scope":
            expected = tuple(
                column
                for column in expected
                if column not in {"data_scope_fingerprint", "saved_scope_id"}
            )
        if tuple(row[0] for row in rows) != expected or (
            name == "backtest_scope"
            and tuple(row[1] for row in rows) != _SCOPE_V9_TYPES
        ):
            raise RuntimeError(
                f"Refusing Console scope upgrade: unsupported version 9 layout for console_read.{name}."
            )

    dependencies = _view_dependencies(connection)
    drop_order: list[str] = []
    visiting: set[str] = set()

    def visit(name: str) -> None:
        if name in drop_order:
            return
        if name in visiting:
            raise RuntimeError(
                f"Refusing Console scope upgrade: cyclic producer dependencies at {name}."
            )
        visiting.add(name)
        for dependent in sorted(dependencies[name]):
            visit(dependent)
        visiting.remove(name)
        drop_order.append(name)

    for name in _REBUILT_VIEWS:
        visit(name)
    snapshots = tuple(_view_access(connection, name) for name in reversed(drop_order))
    for name in drop_order:
        try:
            connection.execute(
                sql.SQL("DROP VIEW console_read.{} RESTRICT").format(
                    sql.Identifier(name)
                )
            )
        except errors.DependentObjectsStillExist as exc:
            raise RuntimeError(
                f"Refusing Console scope upgrade: unexpected dependency on console_read.{name}: {exc.diag.message_detail}"
            ) from exc
    return snapshots


def _view_dependencies(connection: Any) -> dict[str, set[str]]:
    dependencies: dict[str, set[str]] = {name: set() for name in _REBUILT_VIEWS}
    for name in _REBUILT_VIEWS:
        rows = connection.execute(
            """
            SELECT n.nspname, c.relname, c.relkind, r.rulename,
                   pg_describe_object(d.classid, d.objid, d.objsubid)
            FROM pg_depend AS d
            JOIN pg_rewrite AS r ON d.classid = 'pg_rewrite'::regclass AND d.objid = r.oid
            JOIN pg_class AS c ON c.oid = r.ev_class
            JOIN pg_namespace AS n ON n.oid = c.relnamespace
            WHERE d.refclassid = 'pg_class'::regclass AND d.refobjid = to_regclass(%s)
                AND NOT (r.ev_class = d.refobjid AND r.rulename = '_RETURN')
            """,
            [f"console_read.{name}"],
        ).fetchall()
        for schema, dependent, kind, rule, description in rows:
            if (
                schema != "console_read"
                or dependent not in dependencies
                or kind != "v"
                or rule != "_RETURN"
            ):
                raise RuntimeError(
                    f"Refusing Console scope upgrade: external or unexpected dependent {description} on console_read.{name}."
                )
            dependencies[name].add(dependent)
    return dependencies


def _view_access(connection: Any, name: str) -> ViewAccess:
    owner, options = connection.execute(
        "SELECT pg_get_userbyid(relowner), reloptions FROM pg_class WHERE oid = to_regclass(%s)",
        [f"console_read.{name}"],
    ).fetchone()
    grants = connection.execute(
        """
        SELECT pg_get_userbyid(acl.grantor),
               CASE WHEN acl.grantee = 0 THEN NULL ELSE pg_get_userbyid(acl.grantee) END,
               acl.privilege_type, acl.is_grantable, NULL::text
        FROM pg_class AS c, LATERAL aclexplode(COALESCE(c.relacl, acldefault('r', c.relowner))) AS acl
        WHERE c.oid = to_regclass(%s)
        UNION ALL
        SELECT pg_get_userbyid(acl.grantor),
               CASE WHEN acl.grantee = 0 THEN NULL ELSE pg_get_userbyid(acl.grantee) END,
               acl.privilege_type, acl.is_grantable, a.attname
        FROM pg_attribute AS a, LATERAL aclexplode(a.attacl) AS acl
        WHERE a.attrelid = to_regclass(%s) AND a.attnum > 0 AND NOT a.attisdropped
        """,
        [f"console_read.{name}"] * 2,
    ).fetchall()
    return ViewAccess(name, owner, tuple(options or ()), tuple(grants))


def restore_view_access(connection: Any, snapshots: tuple[ViewAccess, ...]) -> None:
    """Restore existing owners, options, and grants without provisioning authority.

    Default privileges on newly created views are cleared before the captured ACL
    is replayed under its original grantors, including column grants by name. The
    migration identity must be allowed to assume those roles; failure rolls back.
    Canonical current security options override the historical barrier/invoker flags.
    """
    if not snapshots:
        return
    original_role = connection.execute("SELECT current_user").fetchone()[0]
    for snapshot in snapshots:
        relation = sql.Identifier("console_read", snapshot.name)
        current = _view_access(connection, snapshot.name)
        for grantee in {grant[1] for grant in current.grants}:
            connection.execute(
                sql.SQL("REVOKE ALL ON {} FROM {} RESTRICT").format(
                    relation,
                    sql.Identifier(grantee)
                    if grantee is not None
                    else sql.SQL("PUBLIC"),
                )
            )
        connection.execute(
            sql.SQL("ALTER VIEW {} OWNER TO {}").format(
                relation, sql.Identifier(snapshot.owner)
            )
        )
        if current.options:
            connection.execute(
                sql.SQL("ALTER VIEW {} RESET ({})").format(
                    relation,
                    sql.SQL(", ").join(
                        sql.Identifier(option.split("=", 1)[0])
                        for option in current.options
                    ),
                )
            )
        retained_options = tuple(
            option
            for option in snapshot.options
            if option.split("=", 1)[0] not in {"security_barrier", "security_invoker"}
        ) + tuple(
            option
            for option in current.options
            if option.split("=", 1)[0] in {"security_barrier", "security_invoker"}
        )
        if retained_options:
            connection.execute(
                sql.SQL("ALTER VIEW {} SET ({})").format(
                    relation,
                    sql.SQL(", ").join(
                        sql.SQL("{} = {}").format(
                            sql.Identifier(key), sql.Literal(value)
                        )
                        for key, value in (
                            option.split("=", 1) for option in retained_options
                        )
                    ),
                )
            )
        pending = list(snapshot.grants)
        # Replay grant-option roots before their delegated grants. Unsupported
        # grant chains fail atomically instead of broadening the final ACL.
        while pending:
            remaining = []
            for grantor, grantee, privilege, grantable, column in pending:
                connection.execute(
                    sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(grantor))
                )
                try:
                    with connection.transaction():
                        connection.execute(
                            sql.SQL("GRANT {}{} ON {} TO {}{}").format(
                                sql.SQL(privilege),
                                sql.SQL(" ({})").format(sql.Identifier(column))
                                if column
                                else sql.SQL(""),
                                relation,
                                sql.Identifier(grantee)
                                if grantee is not None
                                else sql.SQL("PUBLIC"),
                                sql.SQL(" WITH GRANT OPTION")
                                if grantable
                                else sql.SQL(""),
                            )
                        )
                except errors.InsufficientPrivilege:
                    remaining.append((grantor, grantee, privilege, grantable, column))
                else:
                    # PostgreSQL may warn and omit a GRANT before its grant-option
                    # ancestor exists; retry it after other roots are restored.
                    grant = (grantor, grantee, privilege, grantable, column)
                    if grant not in _view_access(connection, snapshot.name).grants:
                        remaining.append(grant)
                connection.execute(
                    sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(original_role))
                )
            if len(remaining) == len(pending):
                raise RuntimeError(
                    f"Refusing Console scope upgrade: cannot restore grant chain on {snapshot.name}."
                )
            pending = remaining
        restored = _view_access(connection, snapshot.name)
        if (
            restored.owner != snapshot.owner
            or set(restored.options) != set(retained_options)
            or set(restored.grants) != set(snapshot.grants)
        ):
            raise RuntimeError(
                f"Refusing Console scope upgrade: authority/options restoration mismatch on {snapshot.name}."
            )
