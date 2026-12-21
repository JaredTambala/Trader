"""Contracts for startup order recovery and operator-requested local cleanup.

Subject: Recovery payloads, missing-local closure, broker-order adoption, fail-closed scope, and clean start.
Level: Deterministic unit and temporary-DuckDB broker-integration contracts.
Collaborators: Real recovery shell and Alpaca adapter with shared broker fakes and a DuckDB event store.
Guarantees: Broker truth yields append-only local evidence while out-of-scope ambiguity remains visible and closed.
Non-goals: Provider networking, cancelling broker orders, concurrent reconciliation, Postgres, or service scheduling.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from trader.broker import AlpacaPaperBroker
from trader.runtime.orders import (
    build_fill_event_payload,
    build_order_event_payload,
    inspect_recovery_state,
    run_local_clean_start,
    run_startup_recovery,
)
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.broker.test_alpaca_broker import FakeOrder, FakeTradingClient


def _broker(store, client):
    return AlpacaPaperBroker(
        api_key="key", secret_key="secret", event_store=store, client=client
    )


def test_build_order_event_payload_is_deterministic_without_mutating_input() -> None:
    """Ensure local recovery records are deterministic and leave broker mappings unchanged."""
    order = {
        "client_order_id": "cid_1",
        "run_id": "run_1",
        "cycle_id": "cycle_1",
        "symbol": "BTC/USD",
        "side": "buy",
        "qty": 0.25,
        "broker_order_id": "broker_1",
    }
    original = dict(order)
    event_ts = datetime(2026, 1, 20, 12, 30, tzinfo=timezone.utc)

    payload = build_order_event_payload(
        order,
        status="canceled",
        rejection_reason="reconciled_missing",
        event_ts=event_ts,
        order_event_id="order_evt_fixed",
    )

    assert order == original
    assert payload.to_record() == {
        "order_event_id": "order_evt_fixed",
        "client_order_id": "cid_1",
        "run_id": "run_1",
        "session_id": "run_1",
        "cycle_id": "cycle_1",
        "symbol": "BTC/USD",
        "side": "buy",
        "qty": 0.25,
        "order_type": "market",
        "status": "canceled",
        "broker_order_id": "broker_1",
        "rejection_reason": "reconciled_missing",
        "created_at": event_ts,
    }


def test_build_fill_event_payload_requires_fill_fields_and_uses_explicit_fallback_time() -> (
    None
):
    """Ensure fill evidence needs quantity and price and uses the supplied fallback clock."""
    fallback_ts = datetime(2026, 1, 20, 12, 30, tzinfo=timezone.utc)
    order = {
        "client_order_id": "cid_1",
        "run_id": "run_1",
        "cycle_id": "cycle_1",
        "fill_qty": "0.5",
        "fill_price": "41000.25",
    }
    original = dict(order)

    payload = build_fill_event_payload(order, fallback_fill_ts=fallback_ts)

    assert order == original
    assert payload is not None
    assert payload.to_record() == {
        "client_order_id": "cid_1",
        "run_id": "run_1",
        "session_id": "run_1",
        "cycle_id": "cycle_1",
        "fill_ts": fallback_ts,
        "fill_qty": 0.5,
        "fill_price": 41000.25,
    }
    assert (
        build_fill_event_payload({"fill_qty": 1.0}, fallback_fill_ts=fallback_ts)
        is None
    )
    assert (
        build_fill_event_payload({"fill_price": 100.0}, fallback_fill_ts=fallback_ts)
        is None
    )


def test_startup_recovery_closes_missing_local_open(tmp_path) -> None:
    """Ensure local-open orders absent at the broker receive an appended terminal event."""
    store = DuckDBEventStore(str(tmp_path / "events.duckdb"))
    client = FakeTradingClient()
    broker = _broker(store, client)
    base_ts = datetime(2026, 1, 20, tzinfo=timezone.utc)
    store.record_event(
        "order_events",
        {
            "order_event_id": "evt_open",
            "client_order_id": "cid_local_missing",
            "run_id": "run_1",
            "session_id": "run_1",
            "cycle_id": "cycle_1",
            "symbol": "BTC/USD",
            "side": "buy",
            "qty": 1.0,
            "order_type": "market",
            "status": "submitted",
            "broker_order_id": None,
            "rejection_reason": None,
            "created_at": base_ts,
        },
    )

    report = run_startup_recovery(
        event_store=store,
        broker=broker,
        configured_symbols=("BTC/USD",),
        configured_asset_class="crypto",
        mode="resume",
        run_id="run_recovery",
    )

    assert report.local_closed_missing == 1
    latest = (
        store.connection()
        .execute(
            """
        SELECT status, rejection_reason
        FROM order_events
        WHERE client_order_id = 'cid_local_missing'
        ORDER BY created_at DESC
        LIMIT 1
        """
        )
        .fetchone()
    )
    assert latest == ("canceled", "reconciled_missing")


def test_startup_recovery_adopts_broker_open_order_in_scope(tmp_path) -> None:
    """Ensure an in-scope broker-open order missing locally is adopted into audit history."""
    store = DuckDBEventStore(str(tmp_path / "events.duckdb"))
    client = FakeTradingClient()
    client.listed.append(
        FakeOrder(
            id="alpaca_open_1",
            status="accepted",
            client_order_id="cid_broker_open",
            symbol="BTC/USD",
            asset_class="crypto",
            qty=0.01,
            side="buy",
            order_type="market",
            submitted_at=datetime(2026, 1, 20, tzinfo=timezone.utc),
        )
    )
    broker = _broker(store, client)

    report = run_startup_recovery(
        event_store=store,
        broker=broker,
        configured_symbols=("BTC/USD",),
        configured_asset_class="crypto",
        mode="resume",
        run_id="run_recovery",
    )

    assert report.adopted_broker_open == 1
    latest = (
        store.connection()
        .execute(
            """
        SELECT status, rejection_reason, broker_order_id
        FROM order_events
        WHERE client_order_id = 'cid_broker_open'
        ORDER BY created_at DESC
        LIMIT 1
        """
        )
        .fetchone()
    )
    assert latest == ("accepted", "adopted_from_broker", "alpaca_open_1")


def test_startup_recovery_fail_closed_on_broker_open_in_scope(tmp_path) -> None:
    """Ensure fail-closed startup rejects unresolved in-scope broker-open order state."""
    store = DuckDBEventStore(str(tmp_path / "events.duckdb"))
    client = FakeTradingClient()
    client.listed.append(
        FakeOrder(
            id="alpaca_open_2",
            status="accepted",
            client_order_id="cid_fail",
            symbol="BTC/USD",
            asset_class="crypto",
            qty=0.01,
            side="buy",
            order_type="market",
            submitted_at=datetime(2026, 1, 20, tzinfo=timezone.utc),
        )
    )
    broker = _broker(store, client)

    with pytest.raises(
        ValueError, match="Broker open orders exist in configured universe"
    ):
        run_startup_recovery(
            event_store=store,
            broker=broker,
            configured_symbols=("BTC/USD",),
            configured_asset_class="crypto",
            mode="fail_closed",
            run_id="run_recovery",
        )


def test_clean_start_closes_local_open_orders_without_touching_broker(tmp_path) -> None:
    """Ensure operator clean-start appends local closures without requesting broker mutation."""
    store = DuckDBEventStore(str(tmp_path / "events.duckdb"))
    client = FakeTradingClient()
    base_ts = datetime(2026, 1, 20, tzinfo=timezone.utc)
    store.record_event(
        "order_events",
        {
            "order_event_id": "evt_local_clean",
            "client_order_id": "cid_clean",
            "run_id": "run_1",
            "session_id": "run_1",
            "cycle_id": "cycle_1",
            "symbol": "BTC/USD",
            "side": "buy",
            "qty": 0.01,
            "order_type": "market",
            "status": "accepted",
            "broker_order_id": "alpaca_open_3",
            "rejection_reason": None,
            "created_at": base_ts,
        },
    )

    report = run_local_clean_start(
        event_store=store,
        configured_symbols=("BTC/USD",),
        configured_asset_class="crypto",
        run_id=None,
    )

    assert report.local_clean_start_closed == 1
    assert client.canceled == []
    latest = (
        store.connection()
        .execute(
            """
        SELECT status, rejection_reason, broker_order_id
        FROM order_events
        WHERE client_order_id = 'cid_clean'
        ORDER BY created_at DESC
        LIMIT 1
        """
        )
        .fetchone()
    )
    assert latest == ("canceled", "local_clean_start", "alpaca_open_3")


def test_report_identifies_out_of_scope_broker_orders(tmp_path) -> None:
    """Ensure recovery reports broker positions outside the configured trading universe."""
    store = DuckDBEventStore(str(tmp_path / "events.duckdb"))
    client = FakeTradingClient()
    client.listed.append(
        FakeOrder(
            id="alpaca_open_4",
            status="accepted",
            client_order_id="cid_other",
            symbol="AAPL",
            asset_class="us_equity",
            qty=1.0,
            side="buy",
            order_type="market",
            submitted_at=datetime(2026, 1, 20, tzinfo=timezone.utc),
        )
    )
    broker = _broker(store, client)

    report = inspect_recovery_state(
        event_store=store,
        broker=broker,
        configured_symbols=("BTC/USD",),
        configured_asset_class="crypto",
    )

    assert report.broker_open_in_scope == 0
    assert report.broker_open_out_of_scope == 1


@pytest.mark.parametrize(
    ("mode", "closures"),
    [
        ("resume", [("AAPL", "reconciled_missing"), ("SPY", "reconciled_missing")]),
        ("clean_start", [("SPY", "local_clean_start")]),
    ],
)
def test_recovery_local_write_scope(tmp_path, mode, closures) -> None:
    """Reconcile all local opens; clean-start only the configured symbol."""
    store = DuckDBEventStore(str(tmp_path / "events.duckdb"))
    baseline = [("AAPL", "submitted", None), ("SPY", "submitted", None)]
    for symbol, status, reason in baseline:
        store.record_event(
            "order_events",
            {
                "order_event_id": f"evt_{symbol}",
                "client_order_id": f"cid_{symbol}",
                "run_id": f"run_{symbol}",
                "session_id": f"run_{symbol}",
                "cycle_id": f"cycle_{symbol}",
                "symbol": symbol,
                "side": "buy",
                "qty": 1.0,
                "order_type": "market",
                "status": status,
                "broker_order_id": None,
                "rejection_reason": reason,
                "created_at": datetime(2026, 1, 20, tzinfo=timezone.utc),
            },
        )

    if mode == "resume":
        report = run_startup_recovery(
            event_store=store,
            broker=_broker(store, FakeTradingClient()),
            configured_symbols=("SPY",),
            configured_asset_class="us_equity",
            mode=mode,
        )
        assert report.local_closed_missing == 2
    else:
        report = run_local_clean_start(
            event_store=store,
            configured_symbols=("SPY",),
            configured_asset_class="us_equity",
        )
        assert report.local_clean_start_closed == 1

    assert {row["client_order_id"] for row in report.local_open} == {
        "cid_AAPL",
        "cid_SPY",
    }
    history = store.connection().execute(
        """
        SELECT symbol, status, rejection_reason
        FROM order_events
        ORDER BY symbol, created_at
        """
    ).fetchall()
    expected = baseline + [(symbol, "canceled", reason) for symbol, reason in closures]
    assert history == sorted(expected, key=lambda row: row[0])
