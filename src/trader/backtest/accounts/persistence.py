"""Publish daily account evidence from completed replay ledgers and retained raw inputs."""

from datetime import datetime, timezone
import hashlib
import json
from typing import Mapping

from trader.event_store import EventStore
from trader.market_data.availability import fixed_bar_duration, utc_timestamp
from trader.market_data.equity.sessions import ExchangeCalendar, NEW_YORK
from trader.market_data.equity.snapshots import EquitySnapshot
from trader.portfolio import PortfolioState, Position
from trader.portfolio.financing import CashFinancingPolicy, CashRatePoint
from ..completion import completion_payload, load_backtest_completion
from .daily import DailyAccountPolicy, add_net_return, value_account_observation


def _json_record(value: object) -> dict[str, object]:
    return json.loads(value) if isinstance(value, str) else dict(value)


def _account_at(connection, *, run_id: str, timestamp: datetime):
    header = connection.execute("""SELECT snapshot_id, asof_ts, cash_balance, position_count
        FROM portfolio_snapshots WHERE run_id=%s AND asof_ts<=%s
        ORDER BY asof_ts DESC,snapshot_sequence DESC LIMIT 1""", [run_id,timestamp]).fetchone()
    if header is None:
        raise ValueError("Daily account requires a complete run-scoped snapshot")
    identity, at, cash, count = header
    rows = connection.execute("""SELECT symbol,qty,avg_price FROM position_snapshots
        WHERE snapshot_id=%s AND symbol IS NOT NULL ORDER BY symbol""", [identity]).fetchall()
    if len(rows) != count or len({row[0] for row in rows}) != count:
        raise ValueError("Daily account snapshot membership is incomplete or duplicated")
    return identity, utc_timestamp(at), PortfolioState({s:Position(s,q,p) for s,q,p in rows},cash)


def _financing(payload: Mapping[str, object]) -> CashFinancingPolicy:
    return CashFinancingPolicy(datetime.fromisoformat(payload["start"]), datetime.fromisoformat(payload["end"]),
        tuple(CashRatePoint(datetime.fromisoformat(row["effective_at"]), datetime.fromisoformat(row["available_at"]),
                           row["cash_rate"],row["borrowing_rate"],row["source_ref"]) for row in payload["rates"]),
        payload["accrual_convention"],payload["settlement_convention"])


def daily_series_identity(payload: Mapping[str, object]) -> str:
    """Bind account observations, exclusions, raw capture, calendar and rate/policy assumptions."""
    return "daily-account:" + hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def publish_daily_account_series(*, event_store: EventStore, run_id: str, snapshot: EquitySnapshot,
                                 calendar: ExchangeCalendar, policy: DailyAccountPolicy) -> dict[str, object]:
    """Retain same-clock session NAV/returns from actual complete replay account records.

    Requires successful funded/terminal replay and its exact raw source capture,
    explicit cash-rate policy (zero is allowed) and no external flows. Shorts
    additionally require conditional loan evidence and exact charged account clocks.
    First/last partial periods are labelled inception/terminal stubs separately
    from daily observations. Excluded sessions break daily return adjacency.
    This read/derive/write service never changes the execution account.
    """
    if snapshot.source.adjustment != "raw":
        raise ValueError("Daily account holdings require raw price inputs")
    if not event_store.supports_admitted_events(("daily_account_series",)):
        raise ValueError("Daily evidence requires atomic artifact retention")
    connection = event_store.connection()
    run = connection.execute("SELECT status FROM runs WHERE run_id=%s",[run_id]).fetchone()
    if run is None or run[0] != "success":
        raise ValueError("Daily evidence requires a successful completed run")
    completion = load_backtest_completion(event_store, run_id)
    boundaries = {kind:(utc_timestamp(at),_json_record(value)) for kind,at,value in connection.execute(
        "SELECT kind,occurred_at,evidence FROM backtest_account_boundaries WHERE run_id=%s",[run_id]).fetchall()}
    if set(boundaries) != {"funded","terminal"}:
        raise ValueError("Daily evidence requires funded and terminal account boundaries")
    start,funded = boundaries["funded"]
    end,terminal = boundaries["terminal"]
    if funded.get("data_snapshot_id") != snapshot.snapshot_id:
        raise ValueError("Daily marks must use the funded replay's exact retained snapshot")
    if terminal["outcome"] == "truncated_policy_not_applied":
        raise ValueError("Daily evidence cannot qualify a truncated terminal policy")
    if not calendar.start_date <= start.astimezone(NEW_YORK).date() <= end.astimezone(NEW_YORK).date() <= calendar.end_date:
        raise ValueError("Exchange calendar must cover the entire funded account window")
    row = connection.execute("SELECT policy FROM cash_financing_policies WHERE run_id=%s",[run_id]).fetchone()
    if row is None:
        raise ValueError("Daily evidence requires retained cash-rate treatment, including explicit zero")
    financing = _financing(_json_record(row[0]))
    loan_row = connection.execute("SELECT policy FROM short_borrow_policies WHERE run_id=%s",[run_id]).fetchone()
    loan_policy = _json_record(loan_row[0]) if loan_row else None
    financing.validate_window(start,end)
    duration = fixed_bar_duration(snapshot.timeframe)
    completion_end = snapshot.end + duration if snapshot.source.timestamp_convention == "interval_start" else snapshot.end
    bars = snapshot.replay_bars(symbols=[s for s,_ in snapshot.source.security_ids],timeframe=snapshot.timeframe,
                               start=snapshot.start,end=completion_end)
    actions = connection.execute("SELECT symbol,effective_at FROM account_action_events WHERE run_id=%s ORDER BY effective_at",[run_id]).fetchall()
    observations=[]
    prior_nav, prior_at = funded["initial_nav"],start
    if prior_nav <= 0:
        raise ValueError("Funded initial NAV must be positive")
    def observe(at):
        identity,state_at,state = _account_at(connection,run_id=run_id,timestamp=at)
        applicable = {symbol:utc_timestamp(effective) for symbol,effective in actions if utc_timestamp(effective)<=at}
        result = value_account_observation(timestamp=at,state_at=state_at,state=state,bars=bars,policy=policy,
                                          financing=financing,action_times=applicable,conditional_short_evidence=loan_policy is not None)
        return {**result,"account_snapshot_id":identity}
    for session in calendar.sessions:
        at = datetime.combine(session.session_date,policy.local_clock,NEW_YORK).astimezone(timezone.utc)
        if not start <= at <= end:
            continue
        if not session.opens_at <= at <= session.closes_at:
            observation = {"timestamp":at.isoformat(),"nav":None,"eligible":False,"exclusions":["clock_outside_session"]}
        else:
            observation = observe(at)
        observation = add_net_return(observation,prior_nav=prior_nav,prior_at=prior_at,initial_nav=funded["initial_nav"],
                                     kind="inception" if not observations else "daily")
        observation.update({"session_date":session.session_date.isoformat(),"normal_session":session.is_normal})
        observations.append(observation)
        prior_nav,prior_at = observation["nav"],at
    tail = None
    if not observations or prior_at < end:
        tail = add_net_return(observe(end),prior_nav=prior_nav,prior_at=prior_at,initial_nav=funded["initial_nav"],kind="terminal_stub")
    payload = {"schema_version":1,"run_id":run_id,"completion":completion_payload(completion),"source_snapshot_id":snapshot.snapshot_id,
               "calendar":calendar.to_dict(),"calendar_id":calendar.calendar_id,"policy":policy.to_dict(),
               "financing_policy":financing.to_dict(),"short_borrow_policy":loan_policy,"funded":funded,"terminal":terminal,
               "observations":observations,"terminal_stub":tail}
    identity = daily_series_identity(payload)
    if connection.execute("SELECT 1 FROM daily_account_series WHERE series_id=%s",[identity]).fetchone() is None:
        with event_store.transaction():
            event_store.record_event("daily_account_series",{"series_id":identity,"run_id":run_id,
                "payload":json.dumps(payload,sort_keys=True,allow_nan=False)})
    return {"series_id":identity,**payload}


def load_daily_account_series(event_store: EventStore, series_id: str) -> dict[str, object]:
    """Reopen retained producer evidence and reject content/identity corruption."""
    row = event_store.connection().execute("SELECT payload FROM daily_account_series WHERE series_id=%s",[series_id]).fetchone()
    if row is None:
        raise ValueError("Daily account series not found")
    payload = _json_record(row[0])
    if daily_series_identity(payload) != series_id:
        raise ValueError("Daily account series identity does not match retained content")
    return {"series_id":series_id,**payload}
