"""Insertion evidence for fresh, single-writer transport qualification schemas.

Heap location is not append order: later inserts can reuse earlier free space.
This harness uses transaction/command identity only while it remains unambiguous.
It is not a recovery reader for arbitrary, rewritten or long-lived databases.
"""

import psycopg
from psycopg.rows import dict_row


def fingerprint_commands(rows: list[dict], *, next_transaction: int) -> dict:
    """Hash all order facts in verified command order, rejecting ambiguous identity."""
    from tests.trader_research.experiments.transport_profile.campaign import imports

    imports()
    from hot_path_evidence import fingerprint_rows

    commands = []
    for row in rows:
        transaction, command = row["_transaction"], row["_command"]
        if not 3 <= transaction < next_transaction < 2**32 or command < 0:
            raise AssertionError("Insertion evidence requires fresh, unfrozen, non-wrapped transaction IDs")
        commands.append((transaction, command))
    if commands != sorted(set(commands)):
        raise AssertionError("Insertion evidence requires unique ordered transaction/command identities")
    facts = [{key: value for key, value in row.items() if key not in {"_transaction", "_command"}}
             for row in rows]
    return fingerprint_rows("order_events", facts)


def order_insertion_evidence(dsn: str) -> dict:
    """Read exact append order for this harness's fresh, serially written schema."""
    with psycopg.connect(dsn, row_factory=dict_row) as connection:
        next_transaction = connection.execute(
            "SELECT pg_snapshot_xmax(pg_current_snapshot())::text::bigint AS next_transaction"
        ).fetchone()["next_transaction"]
        rows = connection.execute(
            "SELECT *, xmin::text::bigint AS _transaction, cmin::text::bigint AS _command "
            "FROM order_events ORDER BY xmin::text::bigint, cmin::text::bigint"
        ).fetchall()
    return fingerprint_commands(rows, next_transaction=next_transaction)
