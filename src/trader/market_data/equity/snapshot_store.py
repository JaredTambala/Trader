"""PostgreSQL retention of source-aware equity snapshots.

Schema installation is explicit. Saving is atomic and append-only through this
adapter; reading verifies the complete content digest before exposing any bars.
Database administrators remain capable of altering storage, which is detected
on read rather than prevented by this application-level interface.
"""

from datetime import datetime

from psycopg import Connection
from psycopg.rows import tuple_row
from psycopg.types.json import Jsonb

from trader.market_data.queries.domain import BarRecord
from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource, bar_payload


class PostgresEquitySnapshotStore:
    """Retain exact inputs independently of mutable ingestion tables.

    Args:
        connection: Caller-owned psycopg connection. The caller controls its
            lifetime and any surrounding transaction.
    """

    def __init__(self, connection: Connection) -> None:
        """Bind a connection without installing schema or reading data."""
        self._connection = connection

    def install_schema(self) -> None:
        """Create retention tables explicitly in the connection's current schema."""
        with self._connection.transaction(), self._connection.cursor(row_factory=tuple_row) as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS equity_snapshot_manifests (
                    snapshot_id TEXT PRIMARY KEY,
                    metadata JSONB NOT NULL,
                    row_count BIGINT NOT NULL CHECK (row_count > 0)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS equity_snapshot_bars (
                    snapshot_id TEXT NOT NULL REFERENCES equity_snapshot_manifests(snapshot_id),
                    ordinal BIGINT NOT NULL CHECK (ordinal >= 0),
                    payload JSONB NOT NULL,
                    PRIMARY KEY (snapshot_id, ordinal)
                )
            """)

    def save(self, snapshot: EquitySnapshot) -> str:
        """Atomically retain a capture; identical saves verify existing contents.

        No ingestion rows are modified. A correction or changed source produces
        a new identity and leaves the original capture available for replay.
        """
        snapshot_id = snapshot.snapshot_id
        with self._connection.transaction(), self._connection.cursor(row_factory=tuple_row) as cursor:
            cursor.execute(
                "INSERT INTO equity_snapshot_manifests VALUES (%s, %s, %s) "
                "ON CONFLICT (snapshot_id) DO NOTHING RETURNING snapshot_id",
                (snapshot_id, Jsonb(snapshot.metadata()), len(snapshot.bars)),
            )
            inserted = cursor.fetchone() is not None
            if inserted:
                with cursor.copy("COPY equity_snapshot_bars (snapshot_id, ordinal, payload) FROM STDIN") as copy:
                    for ordinal, row in enumerate(snapshot.bars):
                        copy.write_row((snapshot_id, ordinal, Jsonb(bar_payload(row))))
            else:
                self.load(snapshot_id)
        return snapshot_id

    def load(self, snapshot_id: str) -> EquitySnapshot:
        """Read and validate exact retained data, failing closed on missing/corrupt inputs."""
        with self._connection.cursor(row_factory=tuple_row) as cursor:
            cursor.execute(
                "SELECT metadata, row_count FROM equity_snapshot_manifests WHERE snapshot_id = %s",
                (snapshot_id,),
            )
            manifest = cursor.fetchone()
            if manifest is None:
                raise ValueError(f"Equity snapshot not found: {snapshot_id}")
            metadata, expected_count = manifest
            if metadata.get("schema_version") != 1 or metadata.get("asset_class") != "stocks":
                raise ValueError("Unsupported equity snapshot schema")
            cursor.execute(
                "SELECT payload FROM equity_snapshot_bars WHERE snapshot_id = %s ORDER BY ordinal",
                (snapshot_id,),
            )
            bars = []
            for (payload,) in cursor:
                fields = dict(payload)
                fields["ts"] = datetime.fromisoformat(fields["ts"])
                bars.append(BarRecord(**fields))
        if len(bars) != expected_count:
            raise ValueError("Equity snapshot row count differs from retained manifest")
        snapshot = EquitySnapshot(
            source=EquitySnapshotSource.from_dict(metadata["source"]),
            timeframe=metadata["timeframe"],
            start=datetime.fromisoformat(metadata["start"]),
            end=datetime.fromisoformat(metadata["end"]),
            bars=tuple(bars),
        )
        if snapshot.snapshot_id != snapshot_id:
            raise ValueError("Equity snapshot digest differs from retained identity")
        return snapshot
