"""Bounded PostgreSQL reads for paper startup; never called by risk decisions."""

from collections.abc import Mapping, Sequence
from datetime import datetime
import json
from math import isfinite

from psycopg.errors import QueryCanceled

from trader.event_store import EventStore
from trader.market_data.availability import fixed_bar_duration
from trader.symbols import normalize_asset_class
from .models import PaperRecoveryError, PaperRecoverySettings


class RecoveryRepository:
    """Read bounded account evidence using one startup transaction and SQL deadlines.

    A budget overflow blocks startup rather than dropping old active obligations.
    This is intentionally a bounded raw-evidence reader, not a latest-order projection.
    """

    def __init__(self, store: EventStore, settings: PaperRecoverySettings) -> None:
        store.flush()
        self.connection = getattr(store, "connection", lambda: None)()
        if self.connection is None or not hasattr(self.connection, "info"):
            raise PaperRecoveryError("postgres_recovery_store_required")
        from psycopg.pq import TransactionStatus
        if not self.connection.autocommit or self.connection.info.transaction_status != TransactionStatus.IDLE:
            raise PaperRecoveryError("recovery_requires_commit_boundary")
        self.settings = settings

    def read(self, sql: str, params: tuple = ()) -> list[dict]:
        """Read at most the caller's bounded SQL result under a statement deadline."""
        try:
            with self.connection.transaction():
                self.connection.execute("SELECT set_config('statement_timeout', %s, true)",
                                        (str(self.settings.query_timeout_ms),))
                cursor = self.connection.execute(sql, params)
                columns = [column.name for column in cursor.description]
                return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
        except QueryCanceled as exc:
            raise PaperRecoveryError("recovery_query_timeout") from exc

    def orders(self, *, as_of: datetime) -> list[dict]:
        """Load all scoped lifecycle evidence up to budget, refusing missing ownership."""
        rows = self.read("""
            SELECT o.*, r.config_snapshot->'paper_account'->>'account_id' AS account_id,
                   r.config_snapshot->'paper_account'->>'broker' AS broker,
                   t.strategy_id AS source_strategy_id
            FROM order_events o LEFT JOIN runs r ON r.run_id = o.run_id
            LEFT JOIN trading_sessions t ON t.session_id = o.run_id
            WHERE (r.run_type = 'trading' OR r.run_id IS NULL)
              AND (r.config_snapshot->'paper_account'->>'account_id' = %s
                   OR r.config_snapshot->'paper_account'->>'account_id' IS NULL)
            ORDER BY o.created_at DESC, o.order_event_id DESC LIMIT %s
        """, (self.settings.account_id, self.settings.max_order_events + 1))
        if len(rows) > self.settings.max_order_events:
            raise PaperRecoveryError("order_event_budget_exceeded")
        if any(row["account_id"] != self.settings.account_id or row["broker"] != "alpaca" for row in rows):
            raise PaperRecoveryError("unscoped_local_order_history")
        for row in rows:
            if not isinstance(row["created_at"], datetime) or row["created_at"] > as_of:
                raise PaperRecoveryError("future_or_invalid_local_order_time")
            evidence = row.get("decision_evidence")
            evidence = json.loads(evidence) if isinstance(evidence, str) else evidence
            if isinstance(evidence, Mapping) and evidence.get("source_strategy_id"):
                row["source_strategy_id"] = evidence["source_strategy_id"]
            if not row["source_strategy_id"]:
                raise PaperRecoveryError("local_order_strategy_provenance_missing")
        return rows

    def assert_run_scope(self, run_id: str) -> None:
        """Require durable current-session scope before publishing adopted evidence."""
        rows = self.read("SELECT config_snapshot->'paper_account' AS scope FROM runs WHERE run_id=%s AND run_type='trading'",
                         (run_id,))
        if not rows or not isinstance(rows[0]["scope"], Mapping) or rows[0]["scope"].get("account_id") != self.settings.account_id or rows[0]["scope"].get("broker") != "alpaca":
            raise PaperRecoveryError("current_run_account_scope_missing")

    def fills(self, ids: Sequence[str], *, as_of: datetime) -> dict[str, tuple[float, float, float]]:
        """Load bounded confirmed fill deltas and preserve cumulative quantity/notional/fees."""
        if not ids:
            return {}
        rows = self.read("""
            SELECT f.client_order_id, f.fill_qty, f.fill_price, f.fee_amount, f.fill_ts,
                   r.config_snapshot->'paper_account'->>'account_id' AS account_id
            FROM fill_events f LEFT JOIN runs r ON r.run_id=f.run_id
            WHERE f.client_order_id = ANY(%s) ORDER BY f.fill_ts DESC, f.fill_event_id DESC LIMIT %s
        """, (list(ids), self.settings.max_order_events + 1))
        if len(rows) > self.settings.max_order_events:
            raise PaperRecoveryError("fill_event_budget_exceeded")
        values: dict[str, tuple[float, float, float]] = {}
        for row in rows:
            if not isinstance(row["fill_ts"], datetime) or row["fill_ts"] > as_of:
                raise PaperRecoveryError("future_or_invalid_fill_time")
            if row["account_id"] != self.settings.account_id:
                raise PaperRecoveryError("foreign_fill_history")
            key = row["client_order_id"]
            old = values.get(key, (0.0, 0.0, 0.0))
            qty, price, fee = float(row["fill_qty"]), float(row["fill_price"]), float(row["fee_amount"] or 0)
            if not all(isfinite(value) for value in (qty, price, fee)) or qty <= 0 or price <= 0 or fee < 0:
                raise PaperRecoveryError("invalid_local_fill_evidence")
            values[key] = (old[0] + qty, old[1] + qty * price, old[2] + fee)
        return values

    def assert_client_scope(self, ids: Sequence[str]) -> None:
        """Refuse remote client IDs known locally under another or missing account."""
        rows = self.read("""
            SELECT o.client_order_id FROM order_events o LEFT JOIN runs r ON r.run_id = o.run_id
            WHERE o.client_order_id = ANY(%s)
              AND (r.config_snapshot->'paper_account'->>'account_id' IS DISTINCT FROM %s
                   OR r.config_snapshot->'paper_account'->>'broker' IS DISTINCT FROM 'alpaca') LIMIT 1
        """, (list(ids), self.settings.account_id))
        if rows:
            raise PaperRecoveryError("foreign_client_order_identity", unresolved_orders=(rows[0]["client_order_id"],))

    def marks(self, symbols: Sequence[str], *, asset_class: str, timeframe: str,
              as_of: datetime, max_age_seconds: float) -> tuple[Mapping[str, float], datetime]:
        """Read one recent persisted completed bar per required symbol."""
        table = "crypto_bar_events" if normalize_asset_class(asset_class) == "crypto" else "stock_bar_events"
        prices: dict[str, float] = {}
        marked_at = as_of
        duration = fixed_bar_duration(timeframe)
        for symbol in sorted(set(symbols)):
            rows = self.read(f"""
                WITH latest AS (
                    SELECT ts FROM {table} WHERE symbol=%s AND timeframe=%s AND ts <= %s
                      AND (ingested_at IS NULL OR ingested_at <= %s) ORDER BY ts DESC LIMIT 1
                )
                SELECT MIN(close) AS close, MAX(close) AS maximum,
                       COUNT(*) FILTER (WHERE close IS NULL) AS missing, b.ts
                FROM {table} b JOIN latest ON b.ts=latest.ts
                WHERE b.symbol=%s AND b.timeframe=%s AND (b.ingested_at IS NULL OR b.ingested_at <= %s)
                GROUP BY b.ts
            """, (symbol, timeframe, as_of - duration, as_of, symbol, timeframe, as_of))
            if not rows or (as_of - (rows[0]["ts"] + duration)).total_seconds() > max_age_seconds:
                raise PaperRecoveryError("recovery_mark_missing_or_stale")
            if rows[0]["missing"] or rows[0]["close"] != rows[0]["maximum"]:
                raise PaperRecoveryError("ambiguous_recovery_mark")
            prices[symbol] = float(rows[0]["close"])
            marked_at = min(marked_at, rows[0]["ts"] + duration)
        return prices, marked_at
