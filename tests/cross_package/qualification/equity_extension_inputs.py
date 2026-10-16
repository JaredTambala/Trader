"""Known-answer inputs and public strategy consumers for equity extension qualification.

These are labelled engineering fixtures, not research estimators. Market values,
supplied forecasts and planned targets are deliberately simple enough to check
by hand. Every trading policy uses the normal Strategy/TargetRebalance interface.
"""

from dataclasses import replace
from datetime import datetime, time, timedelta

from trader.backtest import RecordedOpenPolicy
from trader.market_data import RecentBarRequest
from trader.market_data.equity.corporate_actions import CorporateActionEvidence, EquityCorporateAction
from trader.market_data.equity.sessions import NEW_YORK
from trader.portfolio.targets import TargetContribution, ExposureInputs, ExposureRange, PortfolioMandate
from trader.predictions import ModelIdentity
from trader_research.foundation import ExecutableLabelRequest
from trader_research.experiments import SuppliedForecast, SuppliedForecastSequence, ForecastReplayRequest
from tests.trader.market_data.test_sessions import session_inputs


PROFILES = tuple(f"E{i}" for i in range(1, 9))


def profile_inputs(profile, *, negative=False):
    """Construct exact capture/calendar/action inputs and declared decision/terminal clocks."""
    days = ["2023-03-13", "2023-03-14"] if profile in {"E2", "E6", "E7", "E8"} else ["2023-03-13"]
    if profile == "E1":
        days = ["2023-03-10", "2023-03-13"]
    snapshot, calendar = session_inputs([{"date": d, "open": "09:30", "close": "16:00"} for d in days])
    if profile in {"E1", "E3"}:
        start = datetime(2023, 3, 13, 15, 30 if profile == "E1" else 0, tzinfo=NEW_YORK)
        end = datetime(2023, 3, 13, 15, 59 if profile == "E1" else 3, tzinfo=NEW_YORK)
    else:
        symbols = ("A", "B", "C") if profile == "E4" else (("SPY",) if profile == "E2" else ("A", "B"))
        rows = []
        for symbol in symbols:
            for row in snapshot.bars:
                local = row.ts.astimezone(NEW_YORK)
                if profile == "E4" and local.time() not in {time(9, 30+i) for i in range(5)}:
                    continue
                if profile not in {"E4", "E7"} and local.time() not in {time(11, 29+i) for i in range(4)}:
                    continue
                day = (local.date()-calendar.start_date).days
                price = 100 if day == 0 else (110 if symbol == "SPY" else
                    (60 if profile == "E7" and symbol == "A" else (120 if symbol == "A" else 90)))
                rows.append(replace(row, symbol=symbol, open=price, high=price, low=price, close=price))
        snapshot = replace(snapshot, bars=tuple(rows), start=min(r.ts for r in rows), end=max(r.ts for r in rows),
            source=replace(snapshot.source, security_ids=tuple((s, "id-"+s) for s in symbols)))
        start = datetime.combine(calendar.start_date, time(9, 31) if profile == "E4" else time(11, 30), NEW_YORK)
        end = datetime.combine(calendar.end_date, time(9, 34) if profile == "E4" else time(11, 32), NEW_YORK)
    action_rows = ()
    if profile == "E7":
        effective = calendar.sessions[1].opens_at
        action_rows = (EquityCorporateAction("split-A", "id-A", "split", effective, 2, snapshot.start),
                       EquityCorporateAction("dividend-A", "id-A", "cash_dividend", effective, 1, snapshot.start))
    if negative:
        if profile == "E1":
            snapshot = replace(snapshot, bars=tuple(r for r in snapshot.bars if r.ts != start+timedelta(minutes=1)))
        elif profile == "E2":
            snapshot = replace(snapshot, bars=tuple(replace(r, volume=0) if r.ts == start+timedelta(minutes=1)
                                                    else r for r in snapshot.bars))
        elif profile == "E3":
            snapshot = replace(snapshot, bars=snapshot.bars[:65]+snapshot.bars[66:])
        elif profile == "E4":
            snapshot = replace(snapshot, bars=tuple(r for r in snapshot.bars
                if not (r.symbol == "B" and r.ts >= start+timedelta(minutes=1))))
    actions = CorporateActionEvidence("engineering-fixture-actions", "1", calendar.extracted_at, snapshot.start,
        snapshot.end+timedelta(minutes=1), tuple(i for _, i in snapshot.source.security_ids), True, action_rows)
    return snapshot, calendar, actions, start, end


def common_mandate():
    """Declare broad explicit known-answer limits; no estimated exposure model is implied."""
    return PortfolioMandate("engineering-fixture-mandate", 2, ExposureRange(-1, 2), 1,
        {"fixture-sector": ExposureRange(-1, 2)}, ExposureRange(-2, 2), timedelta(days=2))


def exposures(context, securities):
    """Read completed marks under the cutoff and supply declared constant beta/sector assumptions."""
    prices = {symbol: context.recent_bar_reader.read(
        RecentBarRequest(symbol, "stocks", "1Min", context.decision_at, 1))[0].close for symbol in securities.values()}
    return ExposureInputs(context.decision_at, context.decision_at, "engineering-fixture-exposure-model",
                          prices, {s: "fixture-sector" for s in prices}, {s: 1 for s in prices})


def supplied_sequence(profile, calendar, securities):
    """Supply gross expected-return fixtures with explicit chronological/executable identity."""
    points = []
    for day, session in enumerate(calendar.sessions):
        decision = datetime.combine(session.session_date, time(11, 30), NEW_YORK)
        for security, symbol in securities.items():
            value = (.01 if symbol == "A" else .02) if profile == "E5" else (
                (.02 if symbol == "A" else .01) if day == 0 else (.04 if symbol == "A" else .02))
            window = ExecutableLabelRequest(f"{symbol}-{day}", security, decision, decision+timedelta(minutes=2))
            points.append(SuppliedForecast(window, symbol, decision-timedelta(minutes=1), decision,
                                          value, f"fixture-input-{day}", f"fixture-risk-{day}"))
    identity = ModelIdentity("engineering-fixture", "1", "fixture-v1", "sha256:fixture-values",
                              "sha256:scalar-returns", "fixture-source", "supplied", "1")
    return SuppliedForecastSequence(identity, RecordedOpenPolicy("full_minute_delay"), "expected_gross_return",
                                    "engineering_fixture", tuple(points))


class ScheduledTargets:
    """A deliberately simple public target consumer with explicit decision state.

    Between scheduled decisions it preserves actual holdings, including split
    share changes. Pending account orders remain subject to normal netting.
    E8 selects only the first supplied planned action at each decision; future
    planned actions are never placed or fed to current-state construction.
    """

    def __init__(self, profile, securities, calendar, *, sequence=None, capped=False, poison_future=False, return_observations=()):
        self.profile, self.securities, self.calendar = profile, securities, calendar
        self.sequence, self.capped, self.poison_future = sequence, capped, poison_future
        self.decisions, self.batches = [], []
        self.return_observations = tuple(return_observations)

    def __call__(self, context):
        """Consume only completed observations and return the declared first/current target."""
        local = context.decision_at.astimezone(NEW_YORK)
        scheduled = local.time() == (time(9, 31) if self.profile == "E4" else time(11, 30))
        if not scheduled:
            return tuple(TargetContribution("hold", security,
                context.account.positions[symbol].qty if symbol in context.account.positions else 0,
                "fixture:actual-holdings") for security, symbol in self.securities.items())
        prices = exposures(context, self.securities).prices
        rejected_future = False
        try:
            symbol = next(iter(self.securities.values()))
            context.recent_bar_reader.read(RecentBarRequest(symbol, "stocks", "1Min",
                                                            context.decision_at+timedelta(minutes=1), 1))
        except ValueError:
            rejected_future = True
        if not rejected_future:
            raise AssertionError("The public reader exposed future data")
        day = (local.date()-self.calendar.start_date).days
        if self.profile == "E2":
            desired = {"SPY": 2 if day == 0 else 0}
        elif self.profile == "E4":
            self.decisions.append({"timestamp": context.decision_at.isoformat(), "prices": dict(prices),
                                   "future_read_rejected": rejected_future})
            return (TargetContribution("pair-AB", "id-A", 10, "fixture:pair-AB"),
                    TargetContribution("pair-AB", "id-B", -5, "fixture:pair-AB"),
                    TargetContribution("pair-AC", "id-A", -4, "fixture:pair-AC"),
                    TargetContribution("pair-AC", "id-C", 3, "fixture:pair-AC"))
        elif self.profile in {"E5", "E6"}:
            windows = tuple(ExecutableLabelRequest(f"{symbol}-{day}", security, context.decision_at,
                context.decision_at+timedelta(minutes=2)) for security, symbol in self.securities.items())
            request = ForecastReplayRequest(windows, f"fixture-input-{day}", f"fixture-risk-{day}",
                                            RecordedOpenPolicy("full_minute_delay"), "expected_gross_return")
            batch = self.sequence.read(request)
            self.batches.append(batch.to_dict())
            desired = {o.symbol: min(2, o.value*100) if self.capped else o.value*100 for o in batch.observations}
        elif self.profile == "E7":
            known = [row for row in self.return_observations
                     if datetime.fromisoformat(row["available_at"]) <= context.decision_at]
            if not known:
                raise ValueError("No completed statistical inputs at this E7 decision")
            latest = {s: max((row for row in known if row["symbol"] == s), key=lambda r: r["available_at"])
                      for s in self.securities.values()}
            self.batches.append({"decision_at": context.decision_at.isoformat(), "statistical_inputs": latest})
            desired = {"A": 2, "B": 1} if day == 0 else {"A": 0, "B": 2}
        elif self.profile == "E8":
            first = {"A": 2, "B": 1} if day == 0 else {"A": 1, "B": 0}
            planned = [first, {"A": -999 if self.poison_future else 99, "B": 999}]
            desired = planned[0]
        else:
            raise ValueError("Unexpected scheduled target profile")
        self.decisions.append({"timestamp": context.decision_at.isoformat(), "prices": dict(prices),
            "positions_before": {s: p.qty for s, p in context.account.positions.items()},
            "cash_before": context.account.cash_balance, "selected_targets": desired,
            "future_read_rejected": rejected_future})
        return tuple(TargetContribution("fixture", security, desired.get(symbol, 0), "fixture:first-action")
                     for security, symbol in self.securities.items())
