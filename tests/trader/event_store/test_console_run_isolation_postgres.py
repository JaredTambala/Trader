"""Selected-run Console reconstruction remains isolated from unrelated accounts.

Subject: Producer-owned run detail and comparison evidence projections.
Level: PostgreSQL integration contract.
Collaborators: Guarded database, real runtime source rows and installed SQL views.
Guarantees: Selected runs retain exact accounting and direct-evidence precedence;
unrelated invalid account configuration cannot enter their reconstruction.
Non-goals: Database-wide validation, browser behavior or wall-clock benchmarking.
"""

from datetime import UTC, datetime, timedelta
import json

import pytest
from psycopg.types.json import Jsonb

from trader.event_store import PostgresEventStore
from tests.trader.event_store.test_console_read_contract_postgres import (
    installed_console_read_contract as installed_console_read_contract,
)

pytestmark = pytest.mark.postgres


@pytest.fixture
def isolated_review_runs(
    installed_console_read_contract: PostgresEventStore,
) -> tuple[PostgresEventStore, datetime]:
    """Retain two valid accounts alongside an unrelated unreconstructable account."""
    connection = installed_console_read_contract.connection()
    start = datetime(2026, 8, 1, tzinfo=UTC)
    end = start + timedelta(minutes=2)
    for run_id, symbol, initial_cash, quantity in (
        ("review_selected_a", "SELECTED", 1000, 1),
        ("review_selected_b", "SELECTED", 2000, 2),
        ("review_unrelated", "UNRELATED", "unrelated-invalid-account", 1),
    ):
        config = {
            "backtest": {
                "asset_class": "stock",
                "timeframe": "1Min",
                "initial_cash": initial_cash,
            },
            "market_data": {"source": "fixture"},
        }
        connection.execute(
            "INSERT INTO runs (run_id,run_type,started_at,finished_at,status,"
            "config_snapshot,mode,symbols,timeframe,start_ts,end_ts) VALUES "
            "(%s,'backtest',%s,%s,'success',%s,'backtest',%s,'1Min',%s,%s)",
            [run_id, start, end, Jsonb(config), [symbol], start, end],
        )
        connection.execute(
            "INSERT INTO metrics_snapshots (run_id,session_id,ts,payload) "
            "VALUES (%s,%s,%s,%s)",
            [
                run_id,
                run_id,
                end,
                json.dumps({
                    "review_scope": {"scope_fingerprint": "scope:selected"},
                    "equity_curve": [{"ts": start.isoformat(), "equity": 999999}],
                    "realized_pnl": 12.5,
                    "strategy_performance": {
                        "trade_count": 7,
                        "hit_rate": 0.75,
                        "profit_factor": 2.0,
                    },
                }),
            ],
        )
        connection.execute(
            "INSERT INTO order_events "
            "(order_event_id,client_order_id,run_id,cycle_id,symbol,side,qty,status,created_at) "
            "VALUES (%s,%s,%s,'shared-cycle',%s,'buy',%s,'filled',%s)",
            ["order:" + run_id, "shared-order", run_id, symbol, quantity, start + timedelta(minutes=1)],
        )
        connection.execute(
            "INSERT INTO fill_events "
            "(fill_event_id,client_order_id,run_id,cycle_id,fill_ts,fill_qty,"
            "raw_fill_price,fill_price,fee_amount,slippage_amount) "
            "VALUES (%s,'shared-order',%s,'shared-cycle',%s,%s,100,100,%s,0)",
            ["fill:" + run_id, run_id, start + timedelta(minutes=1), quantity, quantity],
        )
    connection.execute(
        "INSERT INTO stock_bar_events "
        "(symbol,timeframe,ts,open,high,low,close,volume,source) "
        "SELECT symbol,'1Min',%s::timestamptz + point * interval '1 minute',"
        "100+point,100+point,100+point,100+point,1,'fixture' "
        "FROM unnest(ARRAY['SELECTED','UNRELATED']) symbol CROSS JOIN generate_series(0,2) point",
        [start],
    )
    return installed_console_read_contract, start


def test_run_detail_reconstructs_only_the_requested_account(
    isolated_review_runs: tuple[PostgresEventStore, datetime],
) -> None:
    """A requested account retains exact equity, fees and fills without unrelated evaluation."""
    store, start = isolated_review_runs
    connection = store.connection()
    performance = connection.execute(
        "SELECT strategy_start_equity,strategy_end_equity,total_fees,realized_pnl,"
        "strategy_trade_count,strategy_hit_rate,strategy_profit_factor "
        "FROM console_read.backtest_performance WHERE run_id=%s",
        ["review_selected_a"],
    ).fetchone()
    assert performance == (1000, 1001, 1, 12.5, 7, 0.75, 2.0)
    curves = connection.execute(
        "SELECT point_index,ts,strategy_equity FROM console_read.backtest_equity_curve "
        "WHERE run_id=%s ORDER BY point_index",
        ["review_selected_a"],
    ).fetchall()
    assert curves == [
        (0, start, 1000),
        (1, start + timedelta(minutes=1), 1000),
        (2, start + timedelta(minutes=2), 1001),
    ]
    trades = connection.execute(
        "SELECT trade_index,symbol,side,fill_qty,fill_price,fee_amount "
        "FROM console_read.backtest_trades WHERE run_id=%s ORDER BY trade_index",
        ["review_selected_a"],
    ).fetchall()
    assert trades == [(0, "SELECTED", "buy", 1, 100, 1)]


def test_comparison_reconstructs_only_the_selected_cohort(
    isolated_review_runs: tuple[PostgresEventStore, datetime],
) -> None:
    """A selected cohort preserves independent accounting and excludes unrelated reconstruction."""
    store, _ = isolated_review_runs
    connection = store.connection()
    selected = ["review_selected_a", "review_selected_b"]
    summaries = connection.execute(
        "SELECT run_id,scope_fingerprint,strategy_total_return,strategy_trade_count "
        "FROM console_read.backtest_comparison_runs WHERE run_id=ANY(%s) ORDER BY run_id",
        [selected],
    ).fetchall()
    assert summaries == [
        ("review_selected_a", "scope:selected", pytest.approx(0.001), 1),
        ("review_selected_b", "scope:selected", pytest.approx(0.001), 1),
    ]
    curves = connection.execute(
        "SELECT run_id,point_index,strategy_normalized "
        "FROM console_read.backtest_comparison_curves "
        "WHERE run_id=ANY(%s) ORDER BY run_id,point_index",
        [selected],
    ).fetchall()
    assert curves == [
        ("review_selected_a", 0, 1),
        ("review_selected_a", 1, 1),
        ("review_selected_a", 2, pytest.approx(1.001)),
        ("review_selected_b", 0, 1),
        ("review_selected_b", 1, 1),
        ("review_selected_b", 2, pytest.approx(1.001)),
    ]


def test_unstarted_experiment_retains_null_run_warning_and_provenance(
    installed_console_read_contract: PostgresEventStore,
) -> None:
    """Failed experiment metadata remains readable before a runtime run ID exists."""
    connection = installed_console_read_contract.connection()
    connection.execute(
        "INSERT INTO experiment_runs "
        "(experiment_run_id,experiment_id,run_id,status,created_at,strategy_id,"
        "strategy_version,symbols,asset_class,timeframe,error_message) VALUES "
        "('unstarted-review','review-experiment',NULL,'failed',%s,'selected-strategy',"
        "'v1',ARRAY['SELECTED'],'stock','1Min','Failed before runtime creation')",
        [datetime(2026, 8, 1, tzinfo=UTC)],
    )
    assert connection.execute(
        "SELECT experiment_run_id,run_id,warning FROM console_read.backtest_warnings "
        "WHERE experiment_run_id='unstarted-review'"
    ).fetchall() == [("unstarted-review", None, "Failed before runtime creation")]
    assert connection.execute(
        "SELECT run_id,provenance_key,provenance_value "
        "FROM console_read.backtest_provenance WHERE experiment_run_id='unstarted-review' "
        "ORDER BY provenance_key"
    ).fetchall() == [
        (None, "asset_class", "stock"),
        (None, "strategy_id", "selected-strategy"),
        (None, "strategy_version", "v1"),
        (None, "symbols", "SELECTED"),
        (None, "timeframe", "1Min"),
    ]


def test_direct_evidence_does_not_decode_an_unused_result_snapshot(
    isolated_review_runs: tuple[PostgresEventStore, datetime],
) -> None:
    """Direct curves, trades and exposure remain independent of an unreadable unused fallback."""
    store, start = isolated_review_runs
    connection = store.connection()
    connection.execute(
        "UPDATE metrics_snapshots SET payload=%s WHERE run_id='review_selected_a'",
        ["unreadable unused result snapshot"],
    )
    assert connection.execute(
        "SELECT point_index,ts,strategy_equity FROM console_read.backtest_equity_curve "
        "WHERE run_id='review_selected_a' ORDER BY point_index"
    ).fetchall() == [
        (0, start, 1000),
        (1, start + timedelta(minutes=1), 1000),
        (2, start + timedelta(minutes=2), 1001),
    ]
    assert connection.execute(
        "SELECT trade_index,symbol,side,fill_qty,fill_price,fee_amount "
        "FROM console_read.backtest_trades WHERE run_id='review_selected_a' ORDER BY trade_index"
    ).fetchall() == [(0, "SELECTED", "buy", 1, 100, 1)]
    assert connection.execute(
        "SELECT final_net_notional FROM console_read.backtest_exposure "
        "WHERE run_id='review_selected_a'"
    ).fetchall() == [(102,)]
