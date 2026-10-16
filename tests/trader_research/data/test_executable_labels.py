"""Executable outcome chronology and action arithmetic.

Subject: Supplied holding windows under shared raw-open execution policies.
Level: Deterministic producer tests with independent numerical expectations.
Collaborators: Real source/calendar/action models and simulator price selector.
Guarantees: No pre-entry gain, fabricated fills or hidden label maturity.
Non-goals: Strategy estimation, net account economics or historical liquidity.
"""

from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from trader.backtest.execution.policy import RecordedOpenPolicy
from trader.market_data.equity.corporate_actions import CorporateActionEvidence
from trader_research.data import ExecutableLabelRequest, build_executable_label_series
from tests.trader.market_data.test_sessions import session_inputs
from tests.trader.market_data.test_corporate_actions import action_inputs

NY = ZoneInfo("America/New_York")


def label_inputs(records=None):
    """Supply complete sessions and explicit no-action coverage for raw prices."""
    snapshot, calendar = session_inputs(records or [{"date": "2023-03-13", "open": "09:30", "close": "16:00"}])
    actions = CorporateActionEvidence("fixture", "1", calendar.extracted_at, snapshot.start,
                snapshot.end+timedelta(minutes=1), ("fixture-spy",), True, ())
    return snapshot, calendar, actions


def derive(inputs, requests, policy=None, normal=True):
    """Call the public deterministic producer with explicit fixture assumptions."""
    snapshot, calendar, actions = inputs
    return build_executable_label_series(snapshot=snapshot, calendar=calendar, actions=actions,
        requests=requests, execution_policy=policy or RecordedOpenPolicy("full_minute_delay"),
        normal_sessions_only=normal)


def window(key, start, end):
    """Create an explicitly New York timed label request."""
    return ExecutableLabelRequest(key, "fixture-spy", datetime.fromisoformat(start).replace(tzinfo=NY),
                                  datetime.fromisoformat(end).replace(tzinfo=NY))


def test_final_half_hour_uses_only_delayed_entry_to_scheduled_exit():
    """E1 earns 489/461-1, not the price rise before the 15:31 entry."""
    inputs = label_inputs()
    request = window("E1", "2023-03-13T15:30", "2023-03-13T15:59")
    result = derive(inputs, [request])["observations"][0]
    assert result["entry_price"] == 461
    assert result["exit_price"] == 489
    assert result["gross_return"] == pytest.approx(489/461-1)
    assert result["horizon_seconds"] == 28*60
    assert result["available_at"] == "2023-03-13T20:00:00+00:00"
    delayed = derive(inputs, [request], RecordedOpenPolicy("full_minute_delay", 3))["observations"][0]
    assert delayed["entry_price"] == 463 and delayed["horizon_seconds"] == 26*60
    optimistic = derive(inputs, [request], RecordedOpenPolicy("optimistic_next_open", 0))["observations"][0]
    assert optimistic["entry_price"] == 460
    assert optimistic["gross_return"] != result["gross_return"]


@pytest.mark.parametrize("defect,reason", [("missing", "missing_exact_recorded_open"),
                                         ("zero", "zero_or_unknown_activity")])
def test_missing_and_inactive_opens_never_shift_to_available_prices(defect, reason):
    """An otherwise valid next bar cannot repair an ineligible declared entry."""
    snapshot, calendar, actions = label_inputs()
    target = snapshot.start+timedelta(minutes=361)
    bars = tuple(r for r in snapshot.bars if r.ts != target) if defect == "missing" else tuple(
        replace(r, volume=0) if r.ts == target else r for r in snapshot.bars)
    row = derive((replace(snapshot, bars=bars), calendar, actions),
        [window("E1", "2023-03-13T15:30", "2023-03-13T15:59")])["observations"][0]
    assert row["exclusions"] == ["entry:"+reason]
    assert not row["eligible"] and row["gross_return"] is None and row["entry_at"] is None


def test_daily_and_multi_period_windows_retain_dst_and_actual_horizon():
    """Same-clock daily references cross a 71-hour weekend and support supplied later exits."""
    inputs = label_inputs([{"date": d, "open": "09:30", "close": "16:00"}
                           for d in ("2023-03-10", "2023-03-13", "2023-03-14")])
    requests = [window("daily", "2023-03-10T11:30", "2023-03-13T12:30"),
                window("multi", "2023-03-10T11:30", "2023-03-14T12:30")]
    rows = derive(inputs, requests, RecordedOpenPolicy("intervening_hour_delay"))["observations"]
    assert [r["horizon_seconds"] for r in rows] == [71*3600, 95*3600]
    assert [r["gross_return"] for r in rows] == [0, 0]
    assert rows[0]["entry_at"] == "2023-03-10T17:30:00+00:00"
    assert rows[0]["actual_exit_at"] == "2023-03-13T16:30:00+00:00"


def test_early_closes_and_holidays_are_excluded_without_moving_exit():
    """Calendar policy remains explicit even where raw bars happen to be present."""
    inputs = label_inputs([{"date": "2023-07-03", "open": "09:30", "close": "13:00"},
                           {"date": "2023-07-05", "open": "09:30", "close": "16:00"}])
    early = window("early", "2023-07-03T11:30", "2023-07-03T12:00")
    assert not derive(inputs, [early])["observations"][0]["eligible"]
    assert derive(inputs, [early], normal=False)["observations"][0]["eligible"]
    holiday = window("holiday", "2023-07-03T11:30", "2023-07-04T12:00")
    row = derive(inputs, [holiday], normal=False)["observations"][0]
    assert "exit:outside_regular_session" in row["exclusions"] and row["gross_return"] is None


def test_splits_and_dividends_use_account_share_basis_without_reinvestment():
    """One share at 100 becomes two at 49 plus two cash; entry on split avoids double counting."""
    snapshot, grid, actions = action_inputs()
    request = window("before", "2023-03-13T09:30", "2023-03-13T09:32")
    row = derive((snapshot, grid.calendar, actions), [request],
                 RecordedOpenPolicy("optimistic_next_open", 0))["observations"][0]
    assert row["terminal_shares"] == 2 and row["cash_distributions"] == 2
    assert row["gross_return"] == 0 and row["applied_action_ids"] == ["split", "dividend"]
    delayed = derive((snapshot, grid.calendar, actions), [request])["observations"][0]
    assert delayed["entry_price"] == 50 and delayed["terminal_shares"] == 1
    assert delayed["cash_distributions"] == 1 and delayed["gross_return"] == 0
    assert delayed["applied_action_ids"] == ["dividend"]


def test_unavailable_actions_and_nonpositive_horizons_fail_closed():
    """Incomplete economics and a delay after exit cannot produce usable labels."""
    snapshot, grid, actions = action_inputs()
    request = window("one", "2023-03-13T09:30", "2023-03-13T09:32")
    with pytest.raises(ValueError, match="knowledge"):
        derive((snapshot, grid.calendar, replace(actions, actions=(replace(actions.actions[0], known_at=None),))),
               [request])
    with pytest.raises(ValueError, match="holding horizon"):
        derive((snapshot, grid.calendar, actions), [request], RecordedOpenPolicy("full_minute_delay", 2))
    with pytest.raises(ValueError, match="unique"):
        derive((snapshot, grid.calendar, actions), [request, request])


def test_label_matches_actual_delayed_entry_and_terminal_replay(tmp_path):
    """The public runner fills at the label's 461/489 prices and earns exactly 28 cash."""
    from trader.backtest import BacktestRunner, BacktestSpec, TerminalPositionPolicy
    from trader.config import build_config
    from trader_standard.risk import NoOpRiskManager
    from tests.support.duckdb_store import DuckDBEventStore
    from tests.trader.backtest.test_recorded_open_execution import BuyOnce

    snapshot, calendar, actions = label_inputs()
    request = window("E1", "2023-03-13T15:30", "2023-03-13T15:59")
    row = derive((snapshot, calendar, actions), [request])["observations"][0]
    store = DuckDBEventStore(str(tmp_path/"label-parity.duckdb"))
    try:
        result = BacktestRunner(build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}}),
            BacktestSpec(request.decision_at, request.exit_at, "1Min"), strategy=BuyOnce(),
            risk_manager=NoOpRiskManager(), event_store=store, data_snapshot=snapshot,
            execution_policy=RecordedOpenPolicy("full_minute_delay"), initial_cash=1000,
            terminal_position_policy=TerminalPositionPolicy("liquidate_at_end_open", "fail")).run()
        prices = store.connection().execute("SELECT raw_fill_price FROM fill_events ORDER BY fill_ts").fetchall()
        assert prices == [(row["entry_price"],), (row["exit_price"],)]
        assert result.equity_curve[-1].equity == 1028
        assert row["gross_return"]*row["entry_price"] == pytest.approx(28)
    finally:
        store.close()
