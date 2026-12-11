"""Operation-bound receipts for PostgreSQL stock-bar batches."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
import re
from typing import Any

from psycopg import Error as PostgresError

from trader.event_store import PostgresEventStore

from .backfill_payloads import _normalize_stock_feed


@dataclass(frozen=True)
class StockBackfillBatch:
    """One prepared operation and the stock request actually sent to its provider."""

    operation_id: str
    lineage_hash: str
    feed: str
    symbols: tuple[str, ...]
    timeframe: str
    start: datetime
    end: datetime
    limit: int | None

    def __post_init__(self) -> None:
        """Reject an unbound operation before reading, fetching or writing a batch."""
        if not self.operation_id.strip() or not re.fullmatch(r"[0-9a-f]{64}", self.lineage_hash):
            raise ValueError("A stock batch requires an operation ID and a SHA-256 lineage digest.")

    @classmethod
    def from_request(
        cls, operation_id: str, lineage_hash: str, *, feed: str, symbols: Sequence[str],
        timeframe: str, start: datetime, end: datetime, limit: int | None,
    ) -> "StockBackfillBatch":
        """Bind a normalized provider request to its caller's immutable lineage."""
        return cls(operation_id, lineage_hash, _normalize_stock_feed(feed).value,
                   tuple(symbols), timeframe, start, end, limit)

    def to_dict(self) -> dict[str, Any]:
        """Return the credential-free identity persisted by both journals."""
        return {
            **asdict(self), "provider": "alpaca", "asset_class": "stocks",
            "symbols": list(self.symbols), "start": self.start.isoformat(), "end": self.end.isoformat(),
        }


@dataclass(frozen=True)
class StockBackfillReceipt:
    """Counts observed by one committed stock-bar transaction."""

    batch: StockBackfillBatch
    accepted: int
    inserted: int

    def to_dict(self) -> dict[str, Any]:
        """Return the local effect separately from aggregate inventory or provider charges."""
        return {"batch": self.batch.to_dict(), "rows_accepted": self.accepted, "rows_inserted": self.inserted}


class StockBackfillIdentityConflict(ValueError):
    """A retained local receipt belongs to another download identity."""


class StockBackfillReceiptUnavailable(RuntimeError):
    """The local receipt store could not establish whether the batch committed."""


def read_stock_backfill_receipt(
    store: PostgresEventStore, batch: StockBackfillBatch,
) -> StockBackfillReceipt | None:
    """Reopen the original local counts and reject a conflicting operation identity."""
    try:
        row = store.connection().execute(
            "SELECT batch, rows_accepted, rows_inserted FROM stock_backfill_receipts WHERE operation_id = %s",
            (batch.operation_id,),
        ).fetchone()
    except PostgresError as exc:
        raise StockBackfillReceiptUnavailable("Unable to read the stock backfill receipt.") from exc
    if row is None:
        return None
    if row[0] != batch.to_dict():
        raise StockBackfillIdentityConflict("Backfill operation ID belongs to a different batch.")
    return StockBackfillReceipt(batch, row[1], row[2])
