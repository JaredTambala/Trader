"""Durable equity capture persistence against guarded PostgreSQL.

Subject: Atomic retention, restart identity and corruption detection.
Level: Adapter integration, including a fresh Python process.
Collaborators: Real PostgreSQL in a uniquely owned disposable schema.
Guarantees: Corrections coexist; missing/tampered data never falls back to live bars.
Non-goals: Provider ingestion, full strategy economics and study qualification.
"""

from dataclasses import replace
import json
import subprocess
import sys
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
import pytest

from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from tests.trader.market_data.test_snapshots import capture


@pytest.mark.postgres
def test_snapshot_survives_process_restart_and_correction(postgres_settings):
    """A fresh process retrieves the original despite a later corrected capture."""
    schema = "snapshot_test_" + uuid4().hex
    with psycopg.connect(**postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            store = PostgresEquitySnapshotStore(connection)
            store.install_schema()
            original = capture()
            original_id = store.save(original)
            assert store.save(original) == original_id
            corrected = replace(original, bars=(replace(original.bars[0], close=101), *original.bars[1:]))
            corrected_id = store.save(corrected)
            assert corrected_id != original_id
            script = '''
import json, sys
import psycopg
from psycopg import sql
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
request = json.load(sys.stdin)
with psycopg.connect(**request["settings"]) as connection:
    connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(request["schema"])))
    snapshot = PostgresEquitySnapshotStore(connection).load(request["id"])
    replay = snapshot.replay_bars(symbols=["SPY"], timeframe="1Min",
                                  start=snapshot.start, end=snapshot.end)["SPY"]
    print(json.dumps({"visible_closes": [bar.close for bar in replay],
                      "last_available": replay[-1].timing.available_at.isoformat(),
                      "id": snapshot.snapshot_id, "close": snapshot.bars[0].close,
                      "feed": snapshot.source.feed, "adjustment": snapshot.source.adjustment}))
'''
            result = subprocess.run(
                [sys.executable, "-c", script], input=json.dumps({"settings": postgres_settings,
                    "schema": schema, "id": original_id}), text=True, capture_output=True, check=True,
            )
            assert json.loads(result.stdout) == {
                "id": original_id, "close": 100, "feed": "sip", "adjustment": "raw",
                "visible_closes": [100, 101], "last_available": original.end.isoformat(),
            }
            assert store.load(corrected_id).bars[0].close == 101
            with psycopg.connect(**postgres_settings, row_factory=dict_row) as mapping_connection:
                mapping_connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
                assert PostgresEquitySnapshotStore(mapping_connection).load(original_id) == original
            with pytest.raises(ValueError, match="not found"):
                store.load("absent")
            connection.execute(
                "UPDATE equity_snapshot_bars SET payload = jsonb_set(payload, '{close}', '101') "
                "WHERE snapshot_id = %s AND ordinal = 0", (original_id,),
            )
            with pytest.raises(ValueError, match="digest"):
                store.load(original_id)
            with pytest.raises(ValueError, match="digest"):
                store.save(original)
            connection.execute("DELETE FROM equity_snapshot_bars WHERE snapshot_id = %s AND ordinal = 0",
                               (corrected_id,))
            with pytest.raises(ValueError, match="row count"):
                store.load(corrected_id)
        finally:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
