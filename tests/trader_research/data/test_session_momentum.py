"""Session-momentum research variables with independent price/clock oracles.

Subject: E1 paper association versus tradable outcome labels.
Level: Deterministic producer tests.
Collaborators: Real retained-source models, calendars, action accounting and labels.
Guarantees: Exact completed references, separate maturity, explicit exclusions.
Non-goals: Provider qualification, model fitting, net P&L or scientific acceptance.
"""

from dataclasses import replace
from datetime import timedelta
import math

import pytest

from trader.market_data.equity.corporate_actions import EquityCorporateAction
from trader_research.data import build_session_momentum_labels
from tests.trader_research.data.test_executable_labels import label_inputs


def momentum_inputs():
    """Provide Friday and Monday around the spring DST transition."""
    return label_inputs([{"date": d, "open": "09:30", "close": "16:00"}
                         for d in ("2023-03-10", "2023-03-13")])


def derive(inputs):
    """Use the public producer with explicit calendar and action evidence."""
    snapshot, calendar, actions = inputs
    return build_session_momentum_labels(snapshot=snapshot, calendar=calendar, actions=actions)


def test_association_and_executable_outcomes_have_independent_oracles():
    """10:00 uses 09:59 close; paper close gains differ from 15:31–15:59 raw opens."""
    series = derive(momentum_inputs())
    first, monday = series["observations"]
    assert not first["association_eligible"]
    assert "x:previous_session_unavailable" in first["association_exclusions"]
    assert first["executable"]["eligible"]
    assert monday["association_eligible"]
    variables = monday["variables"]
    assert variables["x"]["log_return"] == pytest.approx(math.log(129.5 / 489.5))
    assert variables["z"]["log_return"] == pytest.approx(math.log(459.5 / 489.5))
    assert variables["y"]["log_return"] == pytest.approx(math.log(489.5 / 459.5))
    assert variables["x"]["start_at"] == "2023-03-10T21:00:00+00:00"
    assert variables["x"]["available_at"] == "2023-03-13T14:00:00+00:00"
    assert variables["z"]["available_at"] == "2023-03-13T19:30:00+00:00"
    assert variables["y"]["available_at"] == "2023-03-13T20:00:00+00:00"
    executable = monday["executable"]
    assert executable["entry_price"] == 461 and executable["exit_price"] == 489
    assert executable["gross_return"] == pytest.approx(489 / 461 - 1)
    assert executable["horizon_seconds"] == 1680
    assert executable["available_at"] == "2023-03-13T20:00:00+00:00"


def test_future_price_cannot_change_morning_predictor():
    """Poisoning the bar beginning 10:00 cannot leak into the 10:00 predictor."""
    snapshot, calendar, actions = momentum_inputs()
    target = calendar.sessions[-1].opens_at + timedelta(minutes=30)
    changed = replace(snapshot, bars=tuple(replace(r, open=9999, high=9999, low=9999, close=9999)
                      if r.ts == target else r for r in snapshot.bars))
    original = derive((snapshot, calendar, actions))["observations"][-1]["variables"]["x"]
    assert derive((changed, calendar, actions))["observations"][-1]["variables"]["x"] == original


@pytest.mark.parametrize("minute,variable", [(29, "x"), (359, "z"), (389, "y"), (10, "x")])
def test_missing_references_and_intermediate_minutes_are_reported(minute, variable):
    """No stale close or bridge across an absent minute produces a statistical label."""
    snapshot, calendar, actions = momentum_inputs()
    target = calendar.sessions[-1].opens_at + timedelta(minutes=minute)
    changed = replace(snapshot, bars=tuple(r for r in snapshot.bars if r.ts != target))
    row = derive((changed, calendar, actions))["observations"][-1]
    assert not row["association_eligible"]
    assert row["variables"][variable]["log_return"] is None
    assert row["variables"][variable]["exclusions"]


def test_missing_entry_does_not_erase_available_morning_information():
    """The executable target and still-observable morning predictor retain separate validity."""
    snapshot, calendar, actions = momentum_inputs()
    target = calendar.sessions[-1].opens_at + timedelta(minutes=361)
    changed = replace(snapshot, bars=tuple(r for r in snapshot.bars if r.ts != target))
    row = derive((changed, calendar, actions))["observations"][-1]
    assert row["variables"]["x"]["log_return"] is not None
    assert not row["executable"]["eligible"]
    assert row["executable"]["exclusions"] == ["entry:missing_exact_recorded_open"]


def test_early_close_excluded_but_is_the_next_normal_sessions_previous_close():
    """July 3 is reported and July 5 uses its actual 13:00 close across the holiday."""
    inputs = label_inputs([{"date": "2023-07-03", "open": "09:30", "close": "13:00"},
                           {"date": "2023-07-05", "open": "09:30", "close": "16:00"}])
    early, normal = derive(inputs)["observations"]
    assert not early["normal_session"] and not early["association_eligible"]
    assert "y:not_normal_session" in early["association_exclusions"]
    assert not early["executable"]["eligible"]
    assert normal["association_eligible"]
    assert normal["variables"]["x"]["log_return"] == pytest.approx(math.log(129.5 / 309.5))
    assert normal["variables"]["x"]["start_at"] == "2023-07-03T17:00:00+00:00"


def test_action_adjustment_does_not_adjust_raw_execution_prices():
    """An opening split changes statistical overnight return but never executable raw opens."""
    snapshot, calendar, actions = momentum_inputs()
    effective = calendar.sessions[-1].opens_at
    action = EquityCorporateAction("split", "fixture-spy", "split", effective, 2, effective-timedelta(days=1))
    row = derive((snapshot, calendar, replace(actions, actions=(action,))))["observations"][-1]
    assert row["variables"]["x"]["log_return"] == pytest.approx(math.log(2 * 129.5 / 489.5))
    assert row["variables"]["y"]["log_return"] == pytest.approx(math.log(489.5 / 459.5))
    assert row["executable"]["entry_price"] == 461
    assert row["executable"]["gross_return"] == pytest.approx(489 / 461 - 1)
    with pytest.raises(ValueError, match="knowledge"):
        derive((snapshot, calendar, replace(actions, actions=(replace(action, known_at=None),))))
    with pytest.raises(ValueError, match="coverage"):
        derive((snapshot, calendar, replace(actions, complete=False)))


def test_missing_previous_close_never_skips_back_to_an_earlier_session():
    """An absent immediately preceding close excludes x/z despite older prices being present."""
    snapshot, calendar, actions = label_inputs([{"date": d, "open": "09:30", "close": "16:00"}
        for d in ("2023-03-09", "2023-03-10", "2023-03-13")])
    missing = calendar.sessions[1].closes_at-timedelta(minutes=1)
    snapshot = replace(snapshot, bars=tuple(r for r in snapshot.bars if r.ts != missing))
    row = derive((snapshot, calendar, actions))["observations"][-1]
    assert row["variables"]["x"]["log_return"] is None
    assert row["variables"]["z"]["log_return"] is None
    assert row["variables"]["y"]["log_return"] is not None


def test_dividend_reinvestment_is_statistical_and_execution_remains_gross_raw():
    """The minute total-return convention reinvests opening cash at the first completed close."""
    snapshot, calendar, actions = momentum_inputs()
    effective = calendar.sessions[-1].opens_at
    action = EquityCorporateAction("dividend", "fixture-spy", "cash_dividend", effective, 1,
                                  effective-timedelta(days=1))
    row = derive((snapshot, calendar, replace(actions, actions=(action,))))["observations"][-1]
    assert row["variables"]["x"]["log_return"] == pytest.approx(math.log((101.5 / 489.5) * (129.5 / 100.5)))
    assert row["executable"]["cash_distributions"] == 0
    assert row["executable"]["gross_return"] == pytest.approx(489 / 461 - 1)


def test_interval_end_capture_preserves_completed_clock_meaning():
    """Equivalent interval-end timestamps produce the same predictors and raw-open outcomes."""
    snapshot, calendar, actions = momentum_inputs()
    changed = replace(snapshot, source=replace(snapshot.source, timestamp_convention="interval_end"),
        start=snapshot.start+timedelta(minutes=1), end=snapshot.end+timedelta(minutes=1),
        bars=tuple(replace(r, ts=r.ts+timedelta(minutes=1)) for r in snapshot.bars))
    assert derive((changed, calendar, actions))["observations"] == derive((snapshot, calendar, actions))["observations"]


def test_symbols_keep_separate_price_histories():
    """A different second-symbol morning move cannot borrow the first symbol's denominator."""
    snapshot, calendar, actions = momentum_inputs()
    second = tuple(replace(r, symbol="QQQ", open=r.open+100, high=r.high+100, low=r.low+100,
                           close=r.close+100) for r in snapshot.bars)
    snapshot = replace(snapshot, source=replace(snapshot.source,
        security_ids=(("SPY", "fixture-spy"), ("QQQ", "fixture-qqq"))), bars=snapshot.bars+second)
    actions = replace(actions, security_ids=("fixture-spy", "fixture-qqq"))
    rows = derive((snapshot, calendar, actions))["observations"]
    last = {r["symbol"]: r for r in rows if r["session_date"] == "2023-03-13"}
    assert last["SPY"]["variables"]["x"]["log_return"] == pytest.approx(math.log(129.5/489.5))
    assert last["QQQ"]["variables"]["x"]["log_return"] == pytest.approx(math.log(229.5/589.5))
    assert last["QQQ"]["executable"]["gross_return"] == pytest.approx(589/561-1)


def test_documented_example_emits_actual_computed_labels():
    """The tutorial command executes without fixtures and exposes both outcome definitions."""
    import json
    import subprocess
    import sys
    from pathlib import Path

    process = subprocess.run([sys.executable, "examples/session_momentum_labels.py"], capture_output=True,
                             text=True, check=True, timeout=30, cwd=Path(__file__).resolve().parents[3])
    rows = json.loads(process.stdout)["observations"]
    assert not rows[0]["association_eligible"]
    assert rows[1]["variables"]["y"]["log_return"] == pytest.approx(math.log(489.5 / 459.5))
    assert rows[1]["executable"]["gross_return"] == pytest.approx(489 / 461 - 1)
