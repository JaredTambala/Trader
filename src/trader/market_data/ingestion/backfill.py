"""Historical market data backfill using Alpaca REST APIs."""

from __future__ import annotations

from trader.symbols import require_equity_asset_class

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping, Sequence

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from psycopg.pq import TransactionStatus
from psycopg.types.json import Jsonb
from trader.config import Config
from trader.event_store import EventStore, PostgresEventStore, build_event_store
from trader.runtime.notifications import notify_market_data
from trader.market_data.domain import StockBarEvent
from trader.market_data.ingestion.backfill_receipts import (
    StockBackfillBatch, StockBackfillIdentityConflict, read_stock_backfill_receipt,
)
from trader.market_data.ingestion.backfill_payloads import (
    _build_bar_event as _build_bar_event,
    _normalize_bars as _normalize_bars,
    _normalize_stock_feed as _normalize_stock_feed,
    _parse_datetime as _parse_datetime,
    _parse_symbols_value as _parse_symbols_value,
    _parse_timeframe as _parse_timeframe,
    _resolve_since as _resolve_since,
    _resolve_window_from_config as _resolve_window_from_config,
    _subtract_months as _subtract_months,
)


from trader.market_data.diagnostics import emit, observed


@dataclass(frozen=True)
class BackfillSpec:
    """Bounded historical bar request for market-data backfill.

    Attributes:
        start: Inclusive UTC start timestamp requested from Alpaca.
        end: Inclusive UTC end timestamp requested from Alpaca.
        timeframe: Alpaca timeframe used for returned bars and persisted labels.
        limit: Optional provider result limit; `None` fetches all available bars
            in the requested window.
    """

    start: datetime
    end: datetime
    timeframe: TimeFrame
    limit: int | None


class MarketDataBackfillRunner:
    """Run a historical backfill and persist Alpaca bars to the event store."""

    def __init__(
        self,
        config: Config,
        spec: BackfillSpec,
        symbols: Sequence[str] | None = None,
        asset_class: str | None = None,
        event_store: EventStore | None = None,
        notify_channel: str | None = None,
    ) -> None:
        """Resolve backfill dependencies, symbol scope, asset class, and notification settings.

        Args:
            config: Loaded configuration values.
            spec: Backfill window/timeframe configuration.
            symbols: Optional symbol override.
            asset_class: Optional asset class override.
            event_store: Optional event store override.
            notify_channel: Optional Postgres notify channel override.

        Raises:
            ValueError: If the asset class is unsupported.
        """
        self._config = config
        self._spec = spec
        self._asset_class = require_equity_asset_class(asset_class or config.market_data_asset_class)
        self._symbols = list(symbols) if symbols else list(config.market_data_symbols)
        self._event_store = event_store or build_event_store(config)
        self._owns_event_store = event_store is None
        self._client = _build_client(self._asset_class, config)
        self._notify_channel = notify_channel

    @observed("data.backfill")
    def run(self, *, batch: StockBackfillBatch | None = None) -> int:
        """Execute the backfill and persist bars.

        Args:
            batch: Optional operation identity for a PostgreSQL stock backfill.

        Returns:
            Number of normalized bars accepted, including existing keys.

        Raises:
            ValueError: If configuration is incomplete.
        """
        try:
            return self._run(batch)
        finally:
            if self._owns_event_store:
                self._event_store.close()

    def _run(self, batch: StockBackfillBatch | None) -> int:
        """Fetch and commit the batch, or reopen the first write of an identical operation."""
        if not self._symbols:
            emit("data.backfill.skipped", "No symbols to backfill", level="WARNING", reason="empty_symbols")
            return 0
        emit("data.backfill.request", "Requesting historical provider window", source="alpaca",
             asset_class=self._asset_class, symbol_count=len(self._symbols),
             timeframe=str(self._spec.timeframe), window_start=self._spec.start.isoformat(),
             window_end=self._spec.end.isoformat(), limit=self._spec.limit)

        request = _build_request(
            self._asset_class,
            self._symbols,
            self._spec,
            self._config.market_data_stock_feed,
        )
        if batch is not None:
            if not isinstance(self._event_store, PostgresEventStore):
                raise ValueError("A stock batch receipt requires a PostgreSQL event store.")
            if self._event_store.connection().info.transaction_status != TransactionStatus.IDLE:
                raise ValueError("A receipted stock backfill must own its commit transaction.")
            effective = StockBackfillBatch.from_request(
                batch.operation_id, batch.lineage_hash, feed=self._config.market_data_stock_feed,
                symbols=self._symbols, timeframe=str(self._spec.timeframe), start=self._spec.start,
                end=self._spec.end, limit=self._spec.limit,
            )
            if batch != effective:
                raise StockBackfillIdentityConflict("Configured provider scope differs from the prepared stock batch.")
            prior = read_stock_backfill_receipt(self._event_store, batch)
            if prior is not None:
                return prior.accepted
        response = _fetch_bars(self._client, self._asset_class, request)
        data = _extract_bar_data(response)
        ingested_at = datetime.now(timezone.utc)

        count = excluded = 0
        events_by_table: dict[str, list[StockBarEvent]] = {}
        for symbol, bars in data.items():
            symbol_count = 0
            for bar in _normalize_bars(bars):
                event = _build_bar_event(
                    self._asset_class,
                    symbol,
                    bar,
                    ingested_at,
                    source="alpaca",
                    timeframe=str(self._spec.timeframe),
                )
                if event is None:
                    excluded += 1
                    continue
                if batch is not None and (event.symbol not in batch.symbols or not batch.start <= event.ts <= batch.end):
                    raise ValueError("Provider returned a bar outside the prepared stock batch.")
                events_by_table.setdefault(event.table_name, []).append(event)
                count += 1
                symbol_count += 1
            emit("data.backfill.staged", "Symbol batch normalized", level="DEBUG", symbol=symbol, rows_accepted=symbol_count)

        emit("data.backfill.persistence_started", "Writing normalized provider batch", rows_accepted=count, rows_excluded=excluded)
        with self._event_store.transaction():
            if isinstance(self._event_store, PostgresEventStore):
                connection = self._event_store.connection()
                if batch is not None:
                    # Serialize duplicate delivery before either contender writes bars.
                    connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (batch.operation_id,))
                    prior = read_stock_backfill_receipt(self._event_store, batch)
                    if prior is not None:
                        return prior.accepted
                inserted = 0
                for table_name, events in events_by_table.items():
                    emit("data.backfill.writing", "Writing normalized batch", level="DEBUG", rows_attempted=len(events))
                    inserted += _upsert_events_postgres(connection, table_name, events)
                if batch is not None:
                    connection.execute(
                        "INSERT INTO stock_backfill_receipts (operation_id, batch, rows_accepted, rows_inserted) "
                        "VALUES (%s, %s, %s, %s)",
                        (batch.operation_id, Jsonb(batch.to_dict()), count, inserted),
                    )
            else:
                for events in events_by_table.values():
                    for event in events:
                        self._event_store.record_event(event.table_name, event.to_payload())

        emit("data.backfill.result", "Backfill transaction completed; accepted rows may include existing keys",
             level="WARNING" if excluded else "INFO", rows_accepted=count, rows_excluded=excluded,
             missing_symbols=sum(not data.get(symbol) for symbol in self._symbols))

        self._notify_backfill(events_by_table)
        return count

    def _notify_backfill(
        self,
        events_by_table: Mapping[str, Sequence[StockBarEvent]],
    ) -> None:
        """Send a notification for the latest bar per symbol."""
        latest_by_symbol: dict[str, datetime] = {}
        for events in events_by_table.values():
            for event in events:
                current = latest_by_symbol.get(event.symbol)
                if current is None or event.ts > current:
                    latest_by_symbol[event.symbol] = event.ts

        if not latest_by_symbol:
            return

        notified_count = 0
        for symbol, ts in latest_by_symbol.items():
            if notify_market_data(
                self._event_store,
                {
                    "symbol": symbol,
                "timeframe": str(self._spec.timeframe),
                "ts": ts.isoformat(),
                "asset_class": self._asset_class,
                "source": "backfill",
            },
            channel=self._notify_channel,
        ):
                notified_count += 1
        if notified_count:
            emit("data.backfill.notified", "Latest-symbol notifications sent", level="DEBUG", notification_count=notified_count)


def _build_client(asset_class: str, config: Config) -> object:
    """Construct the Alpaca historical data client."""
    asset_class = require_equity_asset_class(asset_class)
    if asset_class in {"stocks", "stock"}:
        if not config.alpaca_api_key or not config.alpaca_secret_key:
            raise ValueError("Alpaca API key and secret are required for stock backfill")
        return StockHistoricalDataClient(
            config.alpaca_api_key,
            config.alpaca_secret_key,
            url_override=config.alpaca_data_base_url,
        )
    raise ValueError(f"Unsupported asset class: {asset_class}")


def _build_request(
    asset_class: str,
    symbols: Sequence[str],
    spec: BackfillSpec,
    stock_feed: str,
) -> object:
    """Build the Alpaca bars request."""
    require_equity_asset_class(asset_class)
    feed = _normalize_stock_feed(stock_feed)
    return StockBarsRequest(
        symbol_or_symbols=list(symbols),
        timeframe=spec.timeframe,
        start=spec.start,
        end=spec.end,
        limit=spec.limit,
        feed=feed,
    )


def _fetch_bars(client: object, asset_class: str, request: object) -> object:
    """Fetch historical bars from Alpaca."""
    require_equity_asset_class(asset_class)
    return client.get_stock_bars(request)


def _extract_bar_data(response: object) -> Mapping[str, Sequence[object]]:
    """Normalize Alpaca responses into a symbol-to-bars mapping."""
    if hasattr(response, "data"):
        return response.data
    if isinstance(response, Mapping):
        return response
    return {}


def _upsert_events_postgres(
    connection: object,
    table_name: str,
    events: Sequence[StockBarEvent],
) -> int:
    """Return the number of newly inserted keys for this batch."""
    if not events:
        return 0
    payloads = [event.to_payload() for event in events]
    columns = list(payloads[0].keys())
    from psycopg import sql

    query = sql.SQL(
        "INSERT INTO {table} ({fields}) VALUES ({values}) "
        "ON CONFLICT (symbol, timeframe, ts, source) DO NOTHING"
    ).format(
        table=sql.Identifier(table_name),
        fields=sql.SQL(", ").join(sql.Identifier(col) for col in columns),
        values=sql.SQL(", ").join(sql.Placeholder() for _ in columns),
    )
    with connection.cursor() as cursor:
        cursor.executemany(query, [list(payload.values()) for payload in payloads])
        return cursor.rowcount


if __name__ == "__main__":
    raise SystemExit(
        "trader.market_data.ingestion.backfill is a library module. "
        "Use run_market_data_backfill.py (external entrypoint) to start backfills."
    )
