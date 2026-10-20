"""Real E1–E8 extension-point campaign composition and inspectable outputs.

The campaign supplies known-answer inputs to canonical runtime/data/artifact
services. It contains no alternate execution/account implementation and creates
no scientific pass verdict. Data readiness is a separate explicit limitation.
"""

from dataclasses import replace
from datetime import time, timedelta
import hashlib
import json
import math

from trader.backtest import (BacktestRunner, BacktestSpec, BacktestAssumptions, FeeAssumptions,
                            RecordedOpenPolicy, TerminalPositionPolicy, serialize_backtest_result)
from trader.backtest.accounts import DailyAccountPolicy, publish_daily_account_series
from trader.config import build_config
from trader.market_data import RecentBarRequest
from trader.market_data.equity.sessions import build_session_observation_grid, NEW_YORK
from trader.portfolio import Position
from trader.portfolio.corporate_actions import EquityAccountActions
from trader.portfolio.financing import CashFinancingPolicy, CashRatePoint, BorrowRatePoint, ShortBorrowPolicy
from trader.strategies.base import RuntimeStrategy
from trader_standard.risk import NoOpRiskManager
from trader_standard.strategies import NoOpRuntimeStrategy, TargetRebalanceRuntimeStrategy
from trader_research.data import create_executable_label_series, create_equity_return_series
from trader_research.foundation import ExecutableLabelRequest
from trader_research.experiments import retain_forecast_sequence, load_forecast_sequence
from tests.cross_package.qualification.equity_extension_inputs import profile_inputs, exposures, common_mandate, supplied_sequence, ScheduledTargets


class SessionFeatureEntry(RuntimeStrategy):
    """Use only completed session features to submit one known-answer E1 entry."""

    def __init__(self):
        self.feature = None

    @property
    def strategy_id(self):
        """Identify the feature-consumer engineering fixture."""
        return "engineering-fixture-session-feature-entry"

    @property
    def required_lookback(self):
        """Read the completed 09:30–15:30 session prefix."""
        return 361

    def generate_orders(self, **kwargs):
        """Require the public historical reader seam."""
        raise AssertionError("Session feature fixture requires reader injection")

    def generate_orders_for_symbol_with_recent_bar_reader(self, symbol, *, decision_ts, recent_bar_reader, **kwargs):
        """Build the first-half-hour feature from available data and place one delayed intent."""
        if self.feature is not None:
            return []
        bars = recent_bar_reader.read(RecentBarRequest(symbol, "stocks", "1Min", decision_ts, 361))
        chronological = sorted(bars, key=lambda b: b.ts)
        current_date = decision_ts.astimezone(NEW_YORK).date()
        session = [bar for bar in chronological if bar.ts.astimezone(NEW_YORK).date() == current_date]
        previous = [bar for bar in chronological if bar.ts.astimezone(NEW_YORK).date() < current_date]
        assert len(session) == 360 and previous
        previous_close = previous[-1].close
        assert max(b.timing.available_at for b in chronological) <= decision_ts
        self.feature = {"decision_at": decision_ts.isoformat(), "bar_count": len(bars),
                        "prior_session_close": previous_close,
                        "first_half_hour_return": session[29].close/session[0].open-1,
                        "first_half_hour_log_from_prior_close": math.log(session[29].close/previous_close),
                        "available_session_log_from_prior_close": math.log(session[-1].close/previous_close),
                        "last_completed_close": chronological[-1].close,
                        "last_available_at": chronological[-1].timing.available_at.isoformat()}
        return [{"symbol": symbol, "side": "buy", "qty": 1, "order_type": "market"}]


def _economic_result(result):
    return {"initial_nav": result.equity_curve[0].equity, "final_nav": result.equity_curve[-1].equity,
            "trades": [{"symbol": t.symbol, "side": t.side, "qty": t.fill_qty,
                        "price": t.fill_price, "raw_price": t.raw_fill_price,
                        "fee": t.fee_amount, "timestamp": t.fill_ts.isoformat()} for t in sorted(result.trades, key=lambda trade: (trade.fill_ts, trade.symbol, trade.side))]}


def run_profile(profile, *, event_store, artifact_store, snapshot_store, snapshot=None,
                negative=False, poison_future=False):
    """Execute one profile from an exact retained snapshot through public extension seams."""
    generated, calendar, actions, start, end = profile_inputs(profile, negative=negative)
    snapshot = snapshot or generated
    if snapshot.snapshot_id != generated.snapshot_id:
        raise ValueError("Campaign replay source differs from the declared fixture")
    snapshot_store.save(snapshot)
    snapshot = snapshot_store.load(snapshot.snapshot_id)
    securities = {identity: symbol for symbol, identity in snapshot.source.security_ids}
    execution = RecordedOpenPolicy("full_minute_delay")
    financing = CashFinancingPolicy(start, end, (CashRatePoint(start, start, 0, 0, "engineering-explicit-zero"),),
                                     "effective_annual_actual_365", "immediate")
    if negative and profile == "E7":
        actions = replace(actions, complete=False)
    account_actions = EquityAccountActions.for_snapshot(snapshot, actions, distribution_cash_timing="effective_at")
    evidence, consumers = {}, []
    if profile == "E1":
        label = create_executable_label_series(snapshot_id=snapshot.snapshot_id, snapshot_store=snapshot_store,
            calendar=calendar, actions=actions, requests=[ExecutableLabelRequest("E1-window", next(iter(securities)), start, end)],
            execution_policy=execution, normal_sessions_only=True, artifact_store=artifact_store)
        evidence["label"] = label["series"]
        consumers = [SessionFeatureEntry()]
    elif profile == "E3":
        grid = build_session_observation_grid(snapshot, calendar, interval_minutes=60)
        rows = grid.observations
        valid = [i for i in range(1, len(rows)-3)
                 if all(r.complete and not r.partial_interval for r in rows[i-1:i+4])]
        evidence["event_grid"] = {"grid_id": grid.grid_id, "full_intervals": sum(r.complete and not r.partial_interval for r in rows),
                                  "valid_three_hour_response_indices": valid, "last_interval_partial": rows[-1].partial_interval}
        if negative:
            try:
                create_equity_return_series(snapshot_id=snapshot.snapshot_id, snapshot_store=snapshot_store,
                    calendar=calendar, actions=actions, artifact_store=artifact_store)
            except ValueError as exc:
                evidence["incomplete_series_rejected"] = str(exc)
            else:
                raise AssertionError("Incomplete descriptive interval was accepted")
        else:
            evidence["descriptive_series"] = create_equity_return_series(snapshot_id=snapshot.snapshot_id,
                snapshot_store=snapshot_store, calendar=calendar, actions=actions, artifact_store=artifact_store)["series"]
        consumers = [NoOpRuntimeStrategy()]
    else:
        sequence = None
        observations = ()
        if profile in {"E5", "E6"}:
            sequence = supplied_sequence(profile, calendar, securities)
            if negative and profile == "E5":
                replace(sequence.forecasts[0], available_at=sequence.forecasts[0].available_at+timedelta(seconds=1))
            if negative and profile == "E6":
                sequence = replace(sequence, forecasts=sequence.forecasts[:-1])
            retain_forecast_sequence(sequence=sequence, artifact_store=artifact_store)
            evidence["forecast_sequence_id"] = sequence.sequence_id
        if profile == "E7":
            series = create_equity_return_series(snapshot_id=snapshot.snapshot_id, snapshot_store=snapshot_store,
                        calendar=calendar, actions=actions, artifact_store=artifact_store)["series"]
            observations = series["series"]["observations"]
            evidence["statistical_series"] = series
        for capped in ([False, True] if profile == "E6" else [False]):
            restored = load_forecast_sequence(sequence_id=sequence.sequence_id, artifact_store=artifact_store) if sequence else None
            consumers.append(ScheduledTargets(profile, securities, calendar, sequence=restored, capped=capped,
                                               poison_future=poison_future, return_observations=observations))
    results, run_ids = [], []
    for index, consumer in enumerate(consumers):
        strategy = consumer if profile in {"E1", "E3"} else TargetRebalanceRuntimeStrategy(
            provider_id=f"engineering-{profile}-{index}", securities=securities, producer=consumer,
            mandate=common_mandate(), exposure_provider=lambda context: exposures(context, securities))
        loan = None
        if profile == "E4":
            loan = ShortBorrowPolicy(start, end, tuple(securities.items()),
                tuple(BorrowRatePoint(s, start, start, 1000, 0, "engineering-assumed-available-zero") for s in securities),
                1.5, timedelta(days=2), "assumed_available", "simple_actual_365_continuous", "zero")
        result = BacktestRunner(build_config({"market_data": {"asset_class": "stocks", "symbols": list(securities.values())}}),
            BacktestSpec(start, end, "1Min"), strategy=strategy, risk_manager=NoOpRiskManager(), event_store=event_store,
            data_snapshot=snapshot, initial_cash=2000 if profile == "E4" else (900 if profile == "E6" else 1000),
            initial_positions=[Position("A", 1, 100)] if profile == "E6" else [],
            execution_policy=execution, assumptions=BacktestAssumptions(fees=FeeAssumptions(fixed_per_order=1)),
            cash_financing=financing, account_actions=account_actions, short_borrow_policy=loan,
            terminal_position_policy=TerminalPositionPolicy("liquidate_at_end_open" if profile == "E1" else "retain", "fail"),
            rebalance_execution_policy="independent_legs" if profile in {"E1", "E3"} else "complete_basket").run()
        event_store.record_event("metrics_snapshots", {"ts": end, "run_id": result.run_id, "session_id": result.run_id,
            "cycle_id": None, "payload": json.dumps(serialize_backtest_result(result))})
        daily = publish_daily_account_series(event_store=event_store, run_id=result.run_id, snapshot=snapshot,
            calendar=calendar, policy=DailyAccountPolicy(time(15, 30) if profile in {"E1", "E3"} else
                (time(9, 32) if profile == "E4" else time(11, 30)), timedelta(0), "none"))
        economic = _economic_result(result)
        economic["daily_navs"] = [row["nav"] for row in daily["observations"]]
        if profile == "E1":
            economic["feature"] = consumer.feature
        elif profile not in {"E3"}:
            economic["decisions"] = consumer.decisions
            economic["consumed_batches"] = consumer.batches
        results.append(economic)
        run_ids.append(result.run_id)
    digest = hashlib.sha256(json.dumps(results, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"profile": profile, "classification": "engineering_extension_qualification_not_research_result",
            "source_snapshot_id": snapshot.snapshot_id, "calendar_id": calendar.calendar_id,
            "run_ids": run_ids, "results": results, "evidence": evidence, "economic_digest": digest,
            "data_readiness": "Known-answer fixture only; full cohort/window/provider/action/borrow readiness is separate."}
